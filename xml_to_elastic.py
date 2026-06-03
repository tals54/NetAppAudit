#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Parse NetApp ONTAP audit XML files and bulk-index them into Elasticsearch.

INCREMENTAL by default:
  Tracks which files have already been indexed in a local state file
  (indexed_files.json next to this script).  On every run only NEW or
  CHANGED files are processed.  Safe to run hourly or daily.

Full reindex (wipes data stream and state):
  python xml_to_elastic.py --yes

Daily incremental against a live CIFS share:
  python xml_to_elastic.py --dir "\\\\netapp-svm\\audit$"

Usage:
    python xml_to_elastic.py --dir "\\\\netapp-svm\\audit$"
    python xml_to_elastic.py --dir "D:\\audit_xml" --retention-days 90
    python xml_to_elastic.py --yes          # full wipe + reindex
"""

import argparse
import datetime as dt
import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

try:
    from elasticsearch import Elasticsearch, helpers
except ImportError:
    print("ERROR: elasticsearch package missing.  Run:  pip install elasticsearch>=8")
    sys.exit(1)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DEFAULT_HOST   = "http://localhost:9200"
DATA_STREAM    = "netapp-audit"
ILM_POLICY     = "netapp-audit-policy"
INDEX_TEMPLATE = "netapp-audit-template"
DEFAULT_DIR    = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audit_xml")
STATE_FILE     = os.path.join(os.path.dirname(os.path.abspath(__file__)), "indexed_files.json")
BULK_SIZE      = 500
RETENTION_DAYS = 60

SECURITY_EIDS  = {"4660", "4659", "9998", "4670", "4907", "4913", "4625"}

# ---------------------------------------------------------------------------
# Field mappings
# ---------------------------------------------------------------------------
MAPPINGS = {
    "properties": {
        "@timestamp":        {"type": "date"},
        "event_id":          {"type": "keyword"},
        "event_name":        {"type": "keyword"},
        "event_result":      {"type": "keyword"},
        "protocol":          {"type": "keyword"},
        "user_name":         {"type": "keyword"},
        "user_domain":       {"type": "keyword"},
        "user_full":         {"type": "keyword"},
        "user_sid":          {"type": "keyword"},
        "user_uid":          {"type": "integer"},
        "source_ip":         {"type": "ip"},
        "object_name":       {"type": "keyword"},
        "object_type":       {"type": "keyword"},
        "desired_access":    {"type": "keyword"},
        "access_mask":       {"type": "keyword"},
        "is_failure":        {"type": "boolean"},
        "is_security_event": {"type": "boolean"},
        "computer":          {"type": "keyword"},
    }
}

# ---------------------------------------------------------------------------
# State file: tracks which files have already been indexed
# ---------------------------------------------------------------------------
def load_state(state_file):
    """Return {filename: file_size} for every file already indexed."""
    if not os.path.isfile(state_file):
        return {}
    try:
        with open(state_file, "r", encoding="utf-8") as fh:
            return json.load(fh).get("files", {})
    except Exception:
        return {}


def save_state(state_file, files_dict, newly_indexed):
    """Write updated state to disk."""
    try:
        existing = {}
        if os.path.isfile(state_file):
            with open(state_file, "r", encoding="utf-8") as fh:
                existing = json.load(fh)
        existing["files"]              = files_dict
        existing["last_run"]           = dt.datetime.now().isoformat(timespec="seconds")
        existing["total_ever_indexed"] = existing.get("total_ever_indexed", 0) + newly_indexed
        with open(state_file, "w", encoding="utf-8") as fh:
            json.dump(existing, fh, indent=2)
    except Exception as exc:
        print("[!] Could not save state file: {}".format(exc))


# ---------------------------------------------------------------------------
# XML helpers
# ---------------------------------------------------------------------------
_NS_RE          = re.compile(r"\{[^}]*\}")
_EVENT_BLOCK_RE = re.compile(rb"<Event\b.*?</Event\s*>", re.DOTALL | re.IGNORECASE)


def _ln(tag):
    return _NS_RE.sub("", tag) if tag else ""


def _parse_time(value):
    if not value:
        return None
    v = value.strip().rstrip("Z")
    if "." in v:
        head, frac = v.split(".", 1)
        frac = "".join(c for c in frac if c.isdigit())[:6]
        v    = head + ("." + frac if frac else "")
        fmt  = "%Y-%m-%dT%H:%M:%S.%f"
    else:
        fmt = "%Y-%m-%dT%H:%M:%S"
    try:
        return dt.datetime.strptime(v, fmt)
    except ValueError:
        return None


def _elem_to_doc(elem):
    eid = ename = result = protocol = computer = ts_str = ""
    user_name = user_domain = user_sid = source_ip = ""
    object_name = object_type = desired_access = access_mask = ""
    user_uid = None

    for child in elem:
        tag = _ln(child.tag)
        if tag == "System":
            for s in child:
                sn = _ln(s.tag)
                if   sn == "EventID":     eid      = (s.text or "").strip()
                elif sn == "EventName":   ename    = (s.text or "").strip()
                elif sn == "Result":      result   = (s.text or "").strip()
                elif sn == "Source":      protocol = (s.text or "").strip()
                elif sn == "Computer":    computer = (s.text or "").strip()
                elif sn == "TimeCreated": ts_str   = s.get("SystemTime", "")
        elif tag == "EventData":
            for d in child:
                dn  = d.get("Name", "")
                val = (d.text or "").strip()
                if   dn == "SubjectUserName":   user_name      = val
                elif dn == "SubjectDomainName": user_domain    = val
                elif dn == "SubjectUserSid":    user_sid       = val
                elif dn == "SubjectIP":         source_ip      = val
                elif dn == "ObjectName":        object_name    = val
                elif dn == "ObjectType":        object_type    = val
                elif dn == "DesiredAccess":     desired_access = val
                elif dn == "AccessMask":        access_mask    = val
                elif dn == "SubjectUnix":
                    try:
                        user_uid = int(d.get("Uid", ""))
                    except (ValueError, TypeError):
                        pass

    ts         = _parse_time(ts_str)
    is_failure = "fail" in result.lower()
    user_full  = (
        "{}\\{}".format(user_domain, user_name)
        if user_domain and user_name else (user_name or None)
    )

    doc = {
        "@timestamp":        ts.strftime("%Y-%m-%dT%H:%M:%S.000Z") if ts else None,
        "event_id":          eid or None,
        "event_name":        ename or None,
        "event_result":      result or None,
        "protocol":          protocol or None,
        "user_name":         user_name or None,
        "user_domain":       user_domain or None,
        "user_full":         user_full,
        "user_sid":          user_sid or None,
        "user_uid":          user_uid,
        "source_ip":         source_ip or None,
        "object_name":       object_name or None,
        "object_type":       object_type or None,
        "desired_access":    desired_access or None,
        "access_mask":       access_mask or None,
        "is_failure":        is_failure,
        "is_security_event": eid in SECURITY_EIDS or is_failure,
        "computer":          computer or None,
    }
    return {k: v for k, v in doc.items() if v is not None}


def _parse_streaming(path):
    docs = []
    for _, elem in ET.iterparse(path, events=("end",)):
        if _ln(elem.tag) == "Event":
            docs.append(_elem_to_doc(elem))
            elem.clear()
    return docs


def _parse_recovery(path):
    docs = []
    with open(path, "rb") as fh:
        blob = fh.read()
    for m in _EVENT_BLOCK_RE.finditer(blob):
        text = m.group(0).decode("utf-8", errors="replace")
        text = re.sub(r'\sxmlns(:\w+)?="[^"]*"', "", text)
        try:
            docs.append(_elem_to_doc(ET.fromstring(text)))
        except ET.ParseError:
            continue
    return docs


def parse_file(path):
    try:
        return _parse_streaming(path), False
    except Exception:
        try:
            return _parse_recovery(path), True
        except Exception:
            return [], True


# ---------------------------------------------------------------------------
# Elasticsearch: ILM + index template + data stream
# ---------------------------------------------------------------------------
def setup_ilm(es, retention_days):
    policy = {
        "phases": {
            "hot": {
                "min_age": "0ms",
                "actions": {
                    "rollover": {
                        "max_age":               "1d",
                        "max_primary_shard_size": "50gb",
                    }
                }
            },
            "warm": {
                "min_age": "7d",
                "actions": {
                    "readonly":     {},
                    "set_priority": {"priority": 50},
                }
            },
            "delete": {
                "min_age": "{}d".format(retention_days),
                "actions": {"delete": {}}
            }
        }
    }
    es.ilm.put_lifecycle(name=ILM_POLICY, policy=policy)
    print("[+] ILM policy '{}': rollover daily, warm 7d, delete {}d.".format(
        ILM_POLICY, retention_days))


def setup_index_template(es):
    es.indices.put_index_template(
        name=INDEX_TEMPLATE,
        index_patterns=["{}*".format(DATA_STREAM)],
        data_stream={},
        template={
            "settings": {
                "number_of_shards":     1,
                "number_of_replicas":   0,
                "index.lifecycle.name": ILM_POLICY,
            },
            "mappings": MAPPINGS,
        },
        priority=500,
    )
    print("[+] Index template '{}' ready.".format(INDEX_TEMPLATE))


def ensure_data_stream(es, force_yes=False):
    """Full reset path (--yes): wipe existing data stream if confirmed."""
    try:
        if es.indices.exists(index=DATA_STREAM):
            print("[!] Legacy index '{}' found -- deleting.".format(DATA_STREAM))
            es.indices.delete(index=DATA_STREAM)
    except Exception:
        pass

    try:
        existing = bool(es.indices.get_data_stream(name=DATA_STREAM).get("data_streams"))
    except Exception:
        existing = False

    if existing:
        try:
            count = es.count(index=DATA_STREAM)["count"]
        except Exception:
            count = 0
        print("[*] Data stream '{}' exists ({:,} docs).".format(DATA_STREAM, count))
        if force_yes:
            print("    --yes flag: wiping everything and reindexing from scratch.")
            ans = "y"
        else:
            ans = input("    Delete and re-index? [y/N]: ").strip().lower()
        if ans == "y":
            es.indices.delete_data_stream(name=DATA_STREAM)
            print("[*] Data stream deleted.")
        else:
            print("[*] Keeping existing data.")
            return

    print("[*] Data stream '{}' will be created on first write.".format(DATA_STREAM))


def ensure_data_stream_exists(es):
    """Incremental path: silently create data stream if it does not exist."""
    try:
        if es.indices.exists(index=DATA_STREAM):
            es.indices.delete(index=DATA_STREAM)
    except Exception:
        pass
    try:
        existing = bool(es.indices.get_data_stream(name=DATA_STREAM).get("data_streams"))
    except Exception:
        existing = False
    if not existing:
        print("[*] Data stream '{}' will be created on first write.".format(DATA_STREAM))


# ---------------------------------------------------------------------------
# Bulk indexing
# ---------------------------------------------------------------------------
def bulk_index(es, docs):
    actions = [
        {"_op_type": "create", "_index": DATA_STREAM, "_source": doc}
        for doc in docs
        if doc.get("@timestamp")
    ]
    if not actions:
        return 0
    ok_count, _ = helpers.bulk(es, actions, raise_on_error=False, chunk_size=BULK_SIZE)
    return ok_count


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(
        description="Index NetApp audit XML into Elasticsearch (incremental by default).")
    ap.add_argument("--host", default=DEFAULT_HOST,
                    help="Elasticsearch URL (default: {})".format(DEFAULT_HOST))
    ap.add_argument("--dir", default=DEFAULT_DIR,
                    help="Folder or UNC share with *.xml files  e.g. \\\\srv\\audit$")
    ap.add_argument("--yes", "-y", action="store_true",
                    help="Wipe data stream + state file and reindex ALL files from scratch.")
    ap.add_argument("--retention-days", type=int, default=RETENTION_DAYS,
                    help="ILM delete-after days (default: {}).".format(RETENTION_DAYS))
    ap.add_argument("--state-file", default=STATE_FILE,
                    help="JSON file tracking indexed files (default: indexed_files.json).")
    args = ap.parse_args()

    print("[*] Connecting to Elasticsearch at {} ...".format(args.host))
    es = Elasticsearch(args.host, request_timeout=30)

    if not es.ping():
        print("ERROR: Cannot reach Elasticsearch at {}".format(args.host))
        print("       Make sure Elasticsearch is running first.")
        return 1

    es_info = es.info()
    print("[+] Connected.  ES version: {}".format(es_info["version"]["number"]))

    setup_ilm(es, args.retention_days)
    setup_index_template(es)

    if args.yes:
        # Full reindex: wipe data stream and clear state file
        ensure_data_stream(es, force_yes=True)
        state = {}
        if os.path.isfile(args.state_file):
            os.remove(args.state_file)
            print("[*] State file cleared.")
    else:
        # Incremental: keep all existing data, only index new files
        ensure_data_stream_exists(es)
        state = load_state(args.state_file)
        if state:
            print("[*] State: {:,} file(s) already indexed.".format(len(state)))

    # Discover XML files
    xml_files = sorted(glob.glob(os.path.join(args.dir, "*.xml")))
    if not xml_files:
        print("ERROR: No *.xml files found in {}".format(args.dir))
        print("       Check the path and share accessibility.")
        return 1

    print("[*] Found {:,} XML file(s) in directory.".format(len(xml_files)))

    # Filter: skip files already indexed with the same size
    new_files = []
    skipped   = 0
    for fpath in xml_files:
        fname = os.path.basename(fpath)
        try:
            fsize = os.path.getsize(fpath)
        except OSError:
            fsize = -1
        if fname in state and state[fname] == fsize:
            skipped += 1
        else:
            new_files.append((fpath, fname, fsize))

    if skipped:
        print("[*] Skipping {:,} already-indexed file(s).".format(skipped))
    if not new_files:
        print("[+] Nothing new to index.  All files already processed.")
        print("    Use --yes to wipe everything and force a full reindex.")
        return 0

    print("[*] Processing {:,} new file(s) ...".format(len(new_files)))

    total_indexed = total_recovered = 0
    batch = []

    for i, (fpath, fname, fsize) in enumerate(new_files, 1):
        docs, recovered = parse_file(fpath)
        if recovered:
            total_recovered += 1
        batch.extend(docs)

        if len(batch) >= BULK_SIZE or i == len(new_files):
            indexed = bulk_index(es, batch)
            total_indexed += indexed
            batch = []

        # Record this file in state immediately (even if it had 0 events)
        state[fname] = fsize

        if i % 25 == 0 or i == len(new_files):
            print("    [{:>4}/{}]  {:,} events indexed".format(
                i, len(new_files), total_indexed))

    save_state(args.state_file, state, total_indexed)

    print("\n[+] Done.")
    print("    New files processed : {:,}".format(len(new_files)))
    print("    Events indexed      : {:,}".format(total_indexed))
    print("    Recovered (corrupt) : {}".format(total_recovered))
    print("    Total files tracked : {:,}".format(len(state)))
    print("    Data stream         : {}  ({} days retention)".format(
        DATA_STREAM, args.retention_days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
