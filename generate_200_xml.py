#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generate 200 realistic NetApp ONTAP NAS audit XML files.
Spreads events over the last 30 days so timeline dashboards have meaningful data.
Output folder: ./audit_xml/
"""

import datetime as dt
import os
import random
import sys

NS = "http://www.netapp.com/schemas/ONTAP/2007/AuditLog"

USERS = [
    ("CORP", "jsmith"),    ("CORP", "mjones"),    ("CORP", "achen"),
    ("CORP", "rsingh"),    ("CORP", "klee"),       ("CORP", "dgarcia"),
    ("CORP", "svc_backup"),("CORP", "administrator"),("CORP", "twilson"),
    ("CORP", "pnovak"),    ("CORP", "fmuller"),    ("CORP", "okafor"),
    ("CORP", "bwilliams"), ("CORP", "lchang"),     ("CORP", "mschmidt"),
]
USER_WEIGHTS = [30, 22, 18, 14, 12, 10, 40, 9, 7, 6, 5, 4, 8, 6, 5]

IPS = [
    "10.20.4.11", "10.20.4.12", "10.20.4.27", "10.20.5.40",
    "10.20.5.41", "10.20.7.88", "10.20.7.89", "172.16.3.5",
    "172.16.3.9", "10.20.9.200", "192.168.1.50", "192.168.1.51",
]
IP_WEIGHTS = [25, 20, 18, 14, 12, 10, 8, 6, 5, 4, 3, 3]

SHARES = [
    r"\finance\reports", r"\hr\personnel", r"\engineering\src",
    r"\shared\public",   r"\backup\nightly", r"\legal\contracts",
    r"\it\scripts",      r"\executive\confidential",
]
FILES = [
    "budget_2026.xlsx", "salary.csv",       "design.docx",       "notes.txt",
    "archive.zip",      "secret.pdf",        "config.xml",         "image.png",
    "payroll.xlsx",     "contract_v3.docx",  "report_q1.pptx",
    "database_backup.sql", "network_diagram.vsd", "policy.docx",
]

EVENTS = [
    ("4656", "Open Object",                  ["Read Data; List Directory", "Write Data; Add File", "Read Attributes"]),
    ("4663", "Read Object",                  ["Read Data", "Write Data", "Get Attributes", "Set Attributes"]),
    ("4658", "Close Object",                 [""]),
    ("4660", "Delete Object",                ["Delete"]),
    ("4659", "Open Object intent to delete", ["Delete"]),
    ("4670", "Object Permissions Changed",   ["Write DAC"]),
    ("9999", "Rename Object",                ["Write Data"]),
    ("9998", "Unlink Object",                ["Delete"]),
    ("4624", "Logon",                        [""]),
    ("4625", "Logon FAILED",                 [""]),
    ("4634", "Logoff",                       [""]),
    ("4907", "Object Auditing Settings Changed", ["Write DAC"]),
]
EVENT_WEIGHTS = [28, 40, 20, 3, 2, 2, 2, 1, 6, 3, 8, 1]

PROTOCOLS = ["CIFS", "CIFS", "CIFS", "NFSv3", "NFSv4.1"]
COMPUTER   = "4cf616e5-deec-11e5-9347-00a0988f86b6/e64ece12-df28-11e5-9348-00a0988f86b6"


def _sid(user):
    return "S-1-5-21-1004336348-1177238915-682003330-{}".format(1000 + (hash(user) % 9000))


def _weighted(items, weights):
    return random.choices(items, weights=weights, k=1)[0]


def _ts(base, offset_sec):
    t = base + dt.timedelta(seconds=offset_sec, microseconds=random.randint(0, 999999))
    return t.strftime("%Y-%m-%dT%H:%M:%S.%f000Z")


def _event_xml(base_time, seq):
    eid, ename, access_opts = _weighted(EVENTS, EVENT_WEIGHTS)
    domain, user = _weighted(
        list(zip([u[0] for u in USERS], [u[1] for u in USERS])), USER_WEIGHTS)
    ip    = _weighted(IPS, IP_WEIGHTS)
    proto = random.choice(PROTOCOLS)
    is_nfs = proto.startswith("NFS")

    result = "Audit Failure" if (eid == "4625" or random.random() < 0.07) else "Audit Success"

    share    = random.choice(SHARES).strip("\\").replace("\\", "/")
    obj_path = "/{}/{}".format(share, random.choice(FILES))
    access   = random.choice(access_opts)

    lines = [
        "  <Event>",
        "    <System>",
        '      <Provider Name="Netapp-Security-Auditing"/>',
        "      <EventID>{}</EventID>".format(eid),
        "      <EventName>{}</EventName>".format(ename),
        "      <Version>101.3</Version>",
        "      <Source>{}</Source>".format(proto),
        "      <Level>0</Level>",
        "      <Opcode>0</Opcode>",
        "      <Keywords>0x8020000000000000</Keywords>",
        "      <Result>{}</Result>".format(result),
        '      <TimeCreated SystemTime="{}"/>'.format(
            _ts(base_time, seq * 30 + random.randint(0, 29))),
        "      <Correlation/>",
        "      <Channel>Security</Channel>",
        "      <Computer>{}</Computer>".format(COMPUTER),
        "      <Security/>",
        "    </System>",
        "    <EventData>",
        '      <Data Name="SubjectIP" IPVersion="4">{}</Data>'.format(ip),
    ]
    if is_nfs:
        uid = 1000 + (hash(user) % 500)
        lines.append('      <Data Name="SubjectUnix" Uid="{}" Gid="100"></Data>'.format(uid))
    lines += [
        '      <Data Name="SubjectUserSid">{}</Data>'.format(_sid(user)),
        '      <Data Name="SubjectUserIsLocal">false</Data>',
        '      <Data Name="SubjectDomainName">{}</Data>'.format(domain),
        '      <Data Name="SubjectUserName">{}</Data>'.format(user),
        '      <Data Name="ObjectServer">Security</Data>',
        '      <Data Name="ObjectType">File</Data>',
        '      <Data Name="HandleID">{:016x}</Data>'.format(random.getrandbits(60)),
        '      <Data Name="ObjectName">{}</Data>'.format(obj_path),
    ]
    if access:
        lines.append('      <Data Name="DesiredAccess">{}</Data>'.format(access))
    lines += [
        '      <Data Name="AccessMask">0x{:x}</Data>'.format(
            random.choice([0x1, 0x81, 0x120089, 0x100, 0x10000])),
        "    </EventData>",
        "  </Event>",
    ]
    return "\n".join(lines)


def write_audit_file(path, base_time, events_per_file):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        fh.write('<Events xmlns="{}">\n'.format(NS))
        for seq in range(events_per_file):
            fh.write(_event_xml(base_time, seq) + "\n")
        fh.write("</Events>\n")
    return events_per_file


def main():
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audit_xml")
    os.makedirs(out_dir, exist_ok=True)

    random.seed(42)
    now       = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    num_files = 200
    days_back = 30
    epf       = 100  # events per file → 20 000 total

    total = 0
    print("[*] Generating {} XML audit files → {}".format(num_files, out_dir))
    for i in range(num_files):
        fraction   = i / num_files
        hours_back = fraction * days_back * 24 + random.uniform(0, 1)
        file_base  = now - dt.timedelta(hours=hours_back)

        fname = "audit_svm1_D{:%Y%m%d%H%M%S}_{:07d}.xml".format(file_base, i)
        fpath = os.path.join(out_dir, fname)
        n     = write_audit_file(fpath, file_base, epf)
        total += n

        if (i + 1) % 25 == 0 or i == num_files - 1:
            print("    [{:>3}/{}] {} events written".format(i + 1, num_files, n))

    print("\n[+] Done: {} files, {:,} total events".format(num_files, total))
    print("[*] Files written to: {}".format(out_dir))
    return 0


if __name__ == "__main__":
    sys.exit(main())
