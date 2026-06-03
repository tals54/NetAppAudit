#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
NetApp Audit -> Elasticsearch + Kibana  --  FULL OFFLINE SETUP
==============================================================
Single command:  python install.py

Steps performed:
  1. Install Python packages from pip_wheels\  (no internet needed)
  2. Extract Elasticsearch + Kibana from the zip files in this folder
  3. Write configuration (security disabled, single-node)
  4. Start Elasticsearch, wait until ready       (up to 5 min)
  5. Start Kibana, wait until ready              (up to 10 min)
  6. Generate 200 demo NetApp audit XML files    (20,000 events / 30 days)
  7. Index all events; apply 60-day ILM retention policy
  8. Create Kibana data view, visualizations, and 3 dashboards

NO username or password required -- security is disabled for the
standalone / air-gapped deployment.  Open http://localhost:5601 directly.

IMPORTANT -- path must be plain ASCII:
  The Elasticsearch JVM cannot start from a path that contains accented,
  Hebrew, Arabic, CJK, or other non-ASCII characters.
  Place this folder directly under C:\  (e.g. C:\NetAppAudit\).

Prerequisites:
  - Python 3.8 or newer (same OS architecture as pip_wheels\ wheels)
  - pip_wheels\  folder next to this script
  - elasticsearch-9.3.3-windows-x86_64.zip  next to this script
  - kibana-9.3.3-windows-x86_64.zip          next to this script
"""

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import zipfile

# ---------------------------------------------------------------------------
# Paths  --  always relative to wherever install.py lives
# ---------------------------------------------------------------------------
BASE       = os.path.dirname(os.path.abspath(__file__))
ES_VERSION = "9.3.3"
KB_VERSION = "9.3.3"
ES_ZIP     = os.path.join(BASE, "elasticsearch-{}-windows-x86_64.zip".format(ES_VERSION))
KB_ZIP     = os.path.join(BASE, "kibana-{}-windows-x86_64.zip".format(KB_VERSION))
ES_DIR     = os.path.join(BASE, "elasticsearch-{}".format(ES_VERSION))
KB_DIR     = os.path.join(BASE, "kibana-{}".format(KB_VERSION))
ES_EXE     = os.path.join(ES_DIR, "bin", "elasticsearch.bat")
KB_EXE     = os.path.join(KB_DIR, "bin", "kibana.bat")

ES_URL     = "http://localhost:9200"
KB_URL     = "http://localhost:5601"

ES_TIMEOUT_SEC = 300   # 5 min  -- JVM first-start can be slow on VMs
KB_TIMEOUT_SEC = 600   # 10 min -- Kibana bundle optimisation on first run


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def banner(title):
    print("\n" + "=" * 62)
    print("  {}".format(title))
    print("=" * 62)


def ok(msg):
    print("[+] {}".format(msg))


def info(msg):
    print("[*] {}".format(msg))


def warn(msg):
    print("[!] WARNING: {}".format(msg))


def err(msg):
    print("\nERROR: {}".format(msg))
    sys.exit(1)


def run_script(script_name, extra_args=None):
    """Run a sibling Python script via the same interpreter."""
    cmd = [sys.executable, os.path.join(BASE, script_name)]
    if extra_args:
        cmd += extra_args
    result = subprocess.run(cmd)
    if result.returncode != 0:
        err("{} exited with code {}.".format(script_name, result.returncode))


def http_get(url, timeout=4):
    try:
        return urllib.request.urlopen(url, timeout=timeout)
    except Exception:
        return None


def _port_free(port):
    """Return True if the given TCP port is not in use on 127.0.0.1."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) != 0


def _has_nonascii(path):
    try:
        path.encode("ascii")
        return False
    except UnicodeEncodeError:
        return True


def _free_gb(path):
    """Return free disk space in GB on the drive that contains path."""
    total, used, free = shutil.disk_usage(path)
    return free / (1024 ** 3)


def _wait_loop(check_fn, timeout_sec, label, poll_sec=5):
    """
    Poll check_fn() every poll_sec seconds until it returns truthy or timeout.
    Prints an elapsed/total counter on one line.  Returns True if check passed.
    """
    info("Waiting for {} (up to {}s) ...".format(label, timeout_sec))
    start    = time.time()
    deadline = start + timeout_sec
    while time.time() < deadline:
        result = check_fn()
        elapsed = int(time.time() - start)
        if result:
            print()   # end the counter line
            return True, elapsed
        msg = result if isinstance(result, str) else "waiting ..."
        print("\r    [{:>4}s / {}s]  {}".format(elapsed, timeout_sec, msg),
              end="", flush=True)
        time.sleep(poll_sec)
    print()
    return False, timeout_sec


def is_es_up():
    return http_get(ES_URL) is not None


def _kibana_status():
    """Return the Kibana overall status level string, or None if unreachable."""
    r = http_get("{}/api/status".format(KB_URL))
    if r is None:
        return None
    try:
        data = json.loads(r.read())
        return data.get("status", {}).get("overall", {}).get("level", None)
    except Exception:
        return None


def is_kibana_up():
    level = _kibana_status()
    return level in ("available", "degraded")


def start_minimized(exe, title):
    """Open exe in a new minimised cmd window (non-blocking)."""
    cmd = 'start "{}" /MIN cmd /c "{}"'.format(title, exe)
    subprocess.run(cmd, shell=True)


def extract_zip(zip_path):
    """Extract zip to BASE.  Try Windows built-in tar first, then zipfile."""
    try:
        result = subprocess.run(
            ["tar", "-xf", zip_path, "-C", BASE],
            capture_output=True, timeout=600
        )
        if result.returncode == 0:
            return
    except Exception:
        pass
    info("Using Python zipfile extractor (may take 1-2 min for large archives) ...")
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(BASE)


# ---------------------------------------------------------------------------
# Pre-flight checks
# ---------------------------------------------------------------------------
def preflight_checks():
    banner("Pre-flight checks")

    # Non-ASCII path -- JVM will crash
    if _has_nonascii(BASE):
        warn(
            "This script is running from a path containing non-ASCII\n"
            "       characters (Hebrew, Arabic, accented, CJK, etc.):\n"
            "         {}\n"
            "       The Elasticsearch JVM WILL FAIL to start from this path.\n"
            "       Move the entire folder to a plain ASCII location, e.g.:\n"
            "         C:\\NetAppAudit\\".format(BASE)
        )
        ans = input("\n       Continue anyway? [y/N]: ").strip().lower()
        if ans != "y":
            sys.exit(0)
    else:
        ok("Install path is ASCII-safe.")

    # Disk space
    free = _free_gb(BASE)
    if free < 4:
        err(
            "Only {:.1f} GB free on this drive.\n"
            "       At least 4 GB is required for the demo setup.\n"
            "       Free up space and try again.".format(free)
        )
    elif free < 15:
        warn(
            "{:.1f} GB free -- enough for the demo but NOT for production.\n"
            "       Production (15 M events/day, 2-month retention) needs ~500 GB.\n"
            "       See README_SETUP.txt -> PRODUCTION SIZING.".format(free)
        )
    else:
        ok("Disk space: {:.0f} GB free.".format(free))

    # Port availability
    for port, name in [(9200, "Elasticsearch"), (9300, "ES transport"), (5601, "Kibana")]:
        if not _port_free(port):
            warn("Port {} ({}) is already in use -- the script will reuse it if the service is already running.".format(port, name))
        else:
            ok("Port {} ({}) is free.".format(port, name))


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------
def step1_install_packages(skip=False):
    banner("Step 1/6 -- Install Python packages (offline, from pip_wheels\\)")
    if skip:
        ok("Skipped (--no-pip flag).")
        return

    wheels = os.path.join(BASE, "pip_wheels")
    reqs   = os.path.join(BASE, "requirements.txt")

    if not os.path.isdir(wheels):
        err(
            "pip_wheels\\ folder not found in {}\n"
            "       Copy the pip_wheels\\ folder to this directory.".format(BASE)
        )

    # PYTHONUTF8 + --no-color -q prevent pip's rich console from crashing on
    # non-ASCII paths while keeping output clean.
    env = dict(os.environ)
    env["PYTHONUTF8"]  = "1"
    env["PIP_NO_COLOR"] = "1"

    result = subprocess.run(
        [sys.executable, "-m", "pip", "install",
         "--no-index",
         "--find-links", wheels,
         "--no-color",
         "-q",
         "-r", reqs],
        env=env,
    )
    if result.returncode != 0:
        err("pip install failed. Check that pip_wheels\\ contains all required .whl files.")
    ok("All packages installed.")


def step2_extract_configure():
    banner("Step 2/6 -- Extract + configure Elasticsearch and Kibana")

    # ---- Elasticsearch ----
    if os.path.isfile(ES_EXE):
        info("Elasticsearch already extracted.")
    else:
        if not os.path.isfile(ES_ZIP):
            err("Zip not found: {}\nPlace it in: {}".format(ES_ZIP, BASE))
        info("Extracting {} ...".format(os.path.basename(ES_ZIP)))
        extract_zip(ES_ZIP)
        ok("Elasticsearch extracted.")

    # ---- Kibana ----
    if os.path.isfile(KB_EXE):
        info("Kibana already extracted.")
    else:
        if not os.path.isfile(KB_ZIP):
            err("Zip not found: {}\nPlace it in: {}".format(KB_ZIP, BASE))
        info("Extracting {} ...".format(os.path.basename(KB_ZIP)))
        extract_zip(KB_ZIP)
        ok("Kibana extracted.")

    # ---- elasticsearch.yml ----
    es_yml = os.path.join(ES_DIR, "config", "elasticsearch.yml")
    with open(es_yml, "w", encoding="utf-8") as fh:
        fh.write(
            "# NetApp Audit -- standalone offline configuration\n"
            "cluster.name: netapp-audit-cluster\n"
            "node.name: node-1\n"
            "network.host: 127.0.0.1\n"
            "http.port: 9200\n"
            "discovery.type: single-node\n"
            "xpack.security.enabled: false\n"
            "xpack.security.http.ssl.enabled: false\n"
            "xpack.security.transport.ssl.enabled: false\n"
            "xpack.license.self_generated.type: basic\n"
            # For production: set path.data to a dedicated drive, e.g.:
            # "path.data: D:\\ESData\n"
            # "path.logs: D:\\ESLogs\n"
        )
    ok("elasticsearch.yml written (security disabled).")

    # ---- kibana.yml ----
    kb_yml = os.path.join(KB_DIR, "config", "kibana.yml")
    with open(kb_yml, "w", encoding="utf-8") as fh:
        fh.write(
            '# NetApp Audit -- standalone offline configuration\n'
            'server.host: "127.0.0.1"\n'
            'server.port: 5601\n'
            'elasticsearch.hosts: ["http://127.0.0.1:9200"]\n'
            'server.name: "netapp-audit-kibana"\n'
            'xpack.security.encryptionKey: "netapp-audit-32char-key-ChangeMe!"\n'
            'xpack.encryptedSavedObjects.encryptionKey: "netapp-audit-32char-key-ChangeMe!"\n'
            'logging.root.level: warn\n'
        )
    ok("kibana.yml written.")


def step3_start_elasticsearch():
    banner("Step 3/6 -- Start Elasticsearch")

    if is_es_up():
        info("Elasticsearch is already running at {}.".format(ES_URL))
        return

    if not _port_free(9200):
        err(
            "Port 9200 is in use but Elasticsearch is not responding.\n"
            "       Another process is blocking the port. Free it and retry."
        )

    info("Launching Elasticsearch (minimised window) ...")
    start_minimized(ES_EXE, "Elasticsearch 9.3.3")

    ready, elapsed = _wait_loop(is_es_up, ES_TIMEOUT_SEC, "Elasticsearch")
    if not ready:
        err(
            "Elasticsearch did not respond within {}s.\n"
            "       Check the 'Elasticsearch 9.3.3' console window for errors.\n"
            "       Common causes:\n"
            "         - Non-ASCII characters in the install path (JVM limitation)\n"
            "         - Port 9200 already in use by another process\n"
            "         - Not enough RAM (ES needs at least 1 GB free)\n"
            "         - Java error (ES bundles its own JDK)".format(ES_TIMEOUT_SEC)
        )
    ok("Elasticsearch is up at {}  [{}s]".format(ES_URL, elapsed))


def step4_start_kibana():
    banner("Step 4/6 -- Start Kibana")

    if is_kibana_up():
        info("Kibana is already running at {}.".format(KB_URL))
        return

    if not is_es_up():
        err("Elasticsearch is not reachable. Cannot start Kibana without it.")

    if not _port_free(5601):
        err(
            "Port 5601 is in use but Kibana is not responding.\n"
            "       Free the port and retry."
        )

    info("Launching Kibana (minimised window) ...")
    start_minimized(KB_EXE, "Kibana 9.3.3")
    info("Kibana bundle optimisation on first run -- this can take up to {} min.".format(
        KB_TIMEOUT_SEC // 60))

    # Show live status string from /api/status during the wait
    def _kibana_check():
        level = _kibana_status()
        if level is None:
            return False      # not yet reachable
        if level in ("available", "degraded"):
            return True
        return "status: {}".format(level)   # truthy string shown in counter

    ready, elapsed = _wait_loop(_kibana_check, KB_TIMEOUT_SEC, "Kibana", poll_sec=6)
    if not ready:
        err(
            "Kibana did not become ready within {}s.\n"
            "       Check the 'Kibana 9.3.3' console window for errors.\n"
            "       Make sure Elasticsearch is running first.".format(KB_TIMEOUT_SEC)
        )
    ok("Kibana is up at {}  [{}s]".format(KB_URL, elapsed))


def step5_generate_and_index(audit_dir=None):
    if audit_dir:
        banner("Step 5/6 -- Index audit XML files from CIFS share")
        info("Source: {}".format(audit_dir))
        info("Indexing into Elasticsearch (applying 60-day ILM retention) ...")
        run_script("xml_to_elastic.py", ["--dir", audit_dir, "--yes"])
    else:
        banner("Step 5/6 -- Generate 200 demo XML files and index into Elasticsearch")
        info("Generating 200 NetApp audit XML files (20,000 events over last 30 days) ...")
        run_script("generate_200_xml.py")
        info("Indexing demo events into Elasticsearch (applying 60-day ILM retention) ...")
        run_script("xml_to_elastic.py", ["--yes"])


def step6_create_dashboards():
    banner("Step 6/6 -- Create Kibana data view, visualizations, and dashboards")
    run_script("create_kibana_objects.py")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="NetApp Audit full offline setup.")
    ap.add_argument("--no-pip", action="store_true",
                    help="Skip pip package installation (use when packages are already installed).")
    ap.add_argument("--dir", default=None,
                    help="CIFS share or folder with real audit XML files.  "
                         "If omitted, 200 demo files are generated instead.  "
                         "Example: --dir \"\\\\\\\\netapp-svm\\\\audit$\"")
    args = ap.parse_args()

    print()
    print("=" * 62)
    print("  NetApp Audit  --  Full Offline Setup")
    try:
        print("  Location: {}".format(BASE))
    except UnicodeEncodeError:
        print("  Location: {}".format(BASE.encode("ascii", errors="replace").decode()))
    print("=" * 62)
    print()
    print("  Steps:")
    print("    1. Install Python packages from pip_wheels\\")
    print("    2. Extract and configure Elasticsearch + Kibana")
    print("    3. Start Elasticsearch   (port 9200, up to 5 min)")
    print("    4. Start Kibana          (port 5601, up to 10 min)")
    if args.dir:
        print("    5. Index audit XML files from: {}".format(args.dir))
    else:
        print("    5. Generate 200 demo XML files and index them")
    print("    6. Create Kibana dashboards")
    print()
    print("  No username / password required.")
    print("  Data retention: 60 days (auto-deleted by ILM).")
    print("  Open http://localhost:5601 when done.")
    print()
    input("  Press ENTER to start, or Ctrl+C to cancel ...")

    preflight_checks()
    step1_install_packages(skip=args.no_pip)
    step2_extract_configure()
    step3_start_elasticsearch()
    step4_start_kibana()
    step5_generate_and_index(audit_dir=args.dir)
    step6_create_dashboards()

    print()
    print("=" * 62)
    print("  SETUP COMPLETE!")
    print()
    print("  Open in browser:  http://localhost:5601")
    print()
    print("  Dashboards:")
    print("    ->  NetApp Audit - Overview")
    print("    ->  NetApp Audit - Security Alerts")
    print("    ->  NetApp Audit - User Activity")
    print()
    if args.dir:
        print("  Tip: set the time picker to match your audit data date range.")
    else:
        print("  Tip: set the time picker to 'Last 30 days' to see demo data.")
    print()
    print("  ILM retention: events older than 60 days are auto-deleted.")
    print()
    print("  To index real audit XML files:")
    print("    python xml_to_elastic.py --dir <path-to-xml-folder>")
    print("=" * 62)
    print()
    input("  Press ENTER to close ...")


if __name__ == "__main__":
    main()
