===============================================================================
 NetApp Audit -> Elasticsearch + Kibana  --  Complete Setup Guide
===============================================================================

OVERVIEW
--------
This system parses NetApp ONTAP NAS audit XML files from a CIFS share,
indexes every event into Elasticsearch, and shows three live Kibana dashboards:

  1. NetApp Audit - Overview          (KPIs, timeline, top users/IPs/objects)
  2. NetApp Audit - Security Alerts   (failures, deletes, permission changes)
  3. NetApp Audit - User Activity     (per-user patterns, file paths, protocols)

Data older than 60 days is automatically deleted by Elasticsearch ILM.
The indexer is incremental -- it only processes files it has not seen before.

===============================================================================
 STEP 1 OF 3 -- FIRST-TIME SETUP  (run once)
===============================================================================

Open Command Prompt and run:

  python C:\NetAppAudit\install.py --dir "\\netapp-svm\audit$"

Replace  \\netapp-svm\audit$  with the real path to your CIFS audit share.

What happens:
  a) Pre-flight checks (path safety, disk space, ports 9200 / 5601)
  b) Python packages installed from pip_wheels\  (no internet needed)
  c) Elasticsearch extracted and configured
  d) Kibana extracted and configured
  e) Elasticsearch started  -- waits up to 5 min
  f) Kibana started         -- waits up to 10 min (first-run optimisation)
  g) All XML files from your share indexed into Elasticsearch
  h) Kibana data view + 3 dashboards created

When done, open:  http://localhost:5601
  -> Dashboards -> set the time picker to match your audit data date range.

NOTE: To test with demo data first (no real share needed):
  python C:\NetAppAudit\install.py
  (omit --dir to generate 200 synthetic files instead)

===============================================================================
 STEP 2 OF 3 -- AUTO-START AFTER VM REBOOT  (run once, as Administrator)
===============================================================================

By default, Elasticsearch and Kibana only run while their console windows
are open.  After a VM reboot they must be started again.

To make them start automatically on every Windows logon:

  Right-click  setup_autostart.bat  ->  "Run as Administrator"

That is all.  After running it:
  - Reboot or log off / log back in
  - Wait ~5 minutes
  - Open http://localhost:5601  -- it will be ready automatically

What the auto-start does:
  30 seconds after logon  ->  Elasticsearch starts (minimised window)
  2 minutes after logon   ->  Kibana starts       (minimised window)
  ~5 minutes after logon  ->  Kibana fully ready

To remove auto-start later:
  schtasks /delete /tn "NetAppAudit_Elasticsearch" /f
  schtasks /delete /tn "NetAppAudit_Kibana" /f

===============================================================================
 STEP 3 OF 3 -- DAILY INCREMENTAL INDEXING  (run once, as Administrator)
===============================================================================

Set up the daily scheduled task so new audit files are indexed automatically:

  1. Open  setup_scheduled_task.bat  in Notepad
  2. Change  SHARE_PATH  to your CIFS share path  (e.g. \\netapp-svm\audit$)
  3. Change  RUN_TIME   if needed  (default: 02:00 AM)
  4. Right-click ->  "Run as Administrator"

From then on, every night at 02:00:
  - The script connects to your share
  - Skips files already indexed  (tracked in indexed_files.json)
  - Indexes only new XML files
  - Completes in seconds or minutes depending on daily volume

To run the indexer manually at any time:
  python C:\NetAppAudit\xml_to_elastic.py --dir "\\netapp-svm\audit$"

To check when it last ran and how many files are tracked:
  Open  indexed_files.json  next to xml_to_elastic.py

===============================================================================
 FULL FLOW SUMMARY
===============================================================================

  FIRST TIME ONLY:
    1. python install.py --dir "\\netapp-svm\audit$"   (one command, ~15 min)
    2. setup_autostart.bat        (run as Admin -- ES+Kibana start on logon)
    3. setup_scheduled_task.bat   (run as Admin -- daily indexer at 02:00)

  AFTER EVERY VM REBOOT:
    Log in -> wait ~5 min -> http://localhost:5601 is ready automatically
    (nothing to do -- auto-start handles it)

  EVERY NIGHT AT 02:00 (automatic):
    xml_to_elastic.py indexes new files from the share silently

  ONGOING:
    Open http://localhost:5601 any time to view dashboards
    Data older than 60 days is deleted automatically

===============================================================================
 CHANGING THE RETENTION PERIOD
===============================================================================

Default is 60 days.  To change to 90 days for example:

  python xml_to_elastic.py --dir "\\netapp-svm\audit$" --retention-days 90

This updates the ILM policy immediately.  Existing data is not touched
until ILM's next background check (runs every 10 minutes automatically).

To make this permanent, edit setup_scheduled_task.bat and add
--retention-days 90 to the /tr line.

===============================================================================
 FORCE FULL REINDEX  (wipes all data and starts over)
===============================================================================

  python xml_to_elastic.py --dir "\\netapp-svm\audit$" --yes

Deletes the entire data stream, clears the state file, and re-indexes
everything found in the share from scratch.

===============================================================================
 CRITICAL -- INSTALL PATH MUST BE PLAIN ASCII
===============================================================================

The Elasticsearch JVM CANNOT start from a path containing non-ASCII
characters (Hebrew, Arabic, accented letters, CJK, etc.).

  WRONG:  C:\Users\user\Desktop\שולחן העבודה\NetAppAudit\
  RIGHT:  C:\NetAppAudit\   <-- always use this location

install.py checks for this automatically and warns you before anything runs.

===============================================================================
 REQUIREMENTS
===============================================================================

  Software:
    * Windows 10 / 11 or Windows Server 2016+
    * Python 3.8 or newer -- must be on PATH
        Verify:  python --version
    * Java is NOT required -- Elasticsearch 9.x bundles its own JDK

  Files required in C:\NetAppAudit\:
    * elasticsearch-9.3.3-windows-x86_64.zip
    * kibana-9.3.3-windows-x86_64.zip
    * pip_wheels\  folder  (all .whl dependency files)

===============================================================================
 PRODUCTION SIZING  (15,000,000 events per day, 60-day retention)
===============================================================================

  DISK SPACE
  ----------
  Per event stored (after ES LZ4 compression):    ~200 bytes
  Per day at 15M events:                          ~3 GB / day
  60 days retention:                              ~180 GB raw data
  With Lucene index overhead (+40%):              ~250 GB
  Recommended data disk (with growth buffer):     500 GB

  STRONGLY RECOMMENDED: dedicate a separate drive (D:\) for ES data.
  Add these two lines to elasticsearch-9.3.3\config\elasticsearch.yml:

    path.data: D:\ESData
    path.logs: D:\ESLogs

  With a dedicated data drive:  C:\ needs only ~50 GB free.
  Without a dedicated data drive: C:\ needs 300+ GB free.

  MEMORY (RAM)
  ------------
  Elasticsearch JVM heap:                   16 GB
  OS + Kibana + headroom:                   16 GB
  Total system RAM minimum:                 32 GB
  Total system RAM recommended:             64 GB

  Configure the ES heap in:
    elasticsearch-9.3.3\config\jvm.options
  Set both lines:
    -Xms16g
    -Xmx16g

  CPU
  ---
  Minimum:      8 cores
  Recommended: 16 cores

  SIZING TABLE
  ------------
  Component         Demo / Dev      Production (15M events/day, 60-day ILM)
  ----------------  --------------  ----------------------------------------
  C:\ free          4 GB            50 GB  (OS + software only)
  Data drive        not needed      500 GB  (dedicated D:\)
  RAM               4 GB            32 GB min  (64 GB recommended)
  CPU cores         2               8 min  (16 recommended)
  ES JVM heap       512 MB          16 GB

===============================================================================
 PORTS USED
===============================================================================

  9200  Elasticsearch HTTP API    (localhost only -- not exposed to network)
  9300  Elasticsearch transport   (unused in single-node mode)
  5601  Kibana                    (localhost only -- not exposed to network)

===============================================================================
 TROUBLESHOOTING
===============================================================================

  Elasticsearch fails immediately (UnsatisfiedLinkError / classpath error)
    -> Non-ASCII characters in the install path.
    -> Move the entire folder to C:\NetAppAudit\ and retry.

  Elasticsearch fails (port conflict)
    -> Port 9200 already in use.
    -> Find what is using it:  netstat -ano | findstr :9200

  Kibana takes a long time after reboot
    -> Normal. First request after restart triggers bundle reload (~5 min).
    -> setup_autostart.bat already accounts for this with a 2-min delay.

  Dashboards show "No results"
    -> Set the Kibana time picker (top right) to match your data date range.

  CIFS share not accessible
    -> Verify access:  net use \\netapp-svm\audit$
    -> The logged-in Windows user must have read access to the share.

  Auto-start tasks not running after reboot
    -> Verify tasks exist:
         schtasks /query /tn "NetAppAudit_Elasticsearch"
         schtasks /query /tn "NetAppAudit_Kibana"
    -> Re-run setup_autostart.bat as Administrator.

  Verify Elasticsearch is running:
    curl http://localhost:9200

  Verify data is indexed:
    curl http://localhost:9200/netapp-audit/_count

  Check ILM policy:
    curl http://localhost:9200/_ilm/policy/netapp-audit-policy

  Check data stream health:
    curl http://localhost:9200/_data_stream/netapp-audit

  Check which files have been indexed:
    Open  indexed_files.json  in Notepad

  Force reindex of one file:
    Delete its entry from indexed_files.json, then run xml_to_elastic.py.

===============================================================================
 FILES IN THIS FOLDER
===============================================================================

  install.py               First-time full setup (run once)
  setup_autostart.bat      Auto-start ES+Kibana on logon  (run once as Admin)
  setup_scheduled_task.bat Daily indexer via Task Scheduler (run once as Admin)
  xml_to_elastic.py        Incremental indexer  (run by Task Scheduler daily)
  generate_200_xml.py      Demo XML generator   (used without --dir flag)
  create_kibana_objects.py Creates Kibana data view + dashboards
  requirements.txt         Python dependency list
  pip_wheels\              Offline .whl files  (no internet needed)
  indexed_files.json       Tracks which files are already indexed (auto-created)
  elasticsearch-9.3.3\     ES installation    (created by install.py)
  kibana-9.3.3\            Kibana installation (created by install.py)
  audit_xml\               Demo XML files      (created only without --dir)

===============================================================================
