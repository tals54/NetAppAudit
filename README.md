# NetApp Audit → Elasticsearch + Kibana

Parse NetApp ONTAP NAS audit XML files from a CIFS share, index every event into Elasticsearch, and view live dashboards in Kibana — all running locally on Windows with no internet connection required after setup.

---

## What You Get

Three ready-made Kibana dashboards (created automatically during setup):

| Dashboard | What It Shows |
|---|---|
| **NetApp Audit - Overview** | Event timeline, top users, top IPs, top files |
| **NetApp Audit - Security Alerts** | Failed logins, deletes, permission changes |
| **NetApp Audit - User Activity** | Per-user patterns, file paths, protocols |

One optional add-on dashboard (run separately after setup):

| Dashboard | What It Shows |
|---|---|
| **NetApp Audit - Logon Failures** | Top 5 IPs and top 5 users behind event ID 4625 (logon failures) |

Events older than 60 days are deleted automatically by Elasticsearch ILM.  
The indexer is **incremental** — it only processes files it has not seen before.

---

## Requirements

| What | Minimum |
|---|---|
| OS | Windows 10 / 11 or Windows Server 2016+ |
| Python | 3.8 or newer — must be on PATH (`python --version` to check) |
| Java | Not needed — Elasticsearch 9.x bundles its own JDK |
| RAM | 4 GB for demo / testing — 32 GB for production |
| Disk | 4 GB free for demo — 500 GB for production (see sizing section) |

---

## Step 0 — Download the Zip Files (one-time)

These two files are too large to store in Git. Download them from Elastic and place them directly inside `C:\NetAppAudit\`:

| File | Download |
|---|---|
| `elasticsearch-9.3.3-windows-x86_64.zip` | https://www.elastic.co/downloads/elasticsearch |
| `kibana-9.3.3-windows-x86_64.zip` | https://www.elastic.co/downloads/kibana |

Select version **9.3.3** and the **Windows** platform on the download page.

After downloading, your folder should look like this:

```
C:\NetAppAudit\
    elasticsearch-9.3.3-windows-x86_64.zip   ← downloaded manually
    kibana-9.3.3-windows-x86_64.zip           ← downloaded manually
    pip_wheels\                                ← already included (offline packages)
    install.py
    xml_to_elastic.py
    ...
```

---

## Step 1 — First-Time Setup (run once)

Open **Command Prompt** and run one of the following:

**Option A — Use your real NetApp CIFS audit share:**
```cmd
python C:\NetAppAudit\install.py --dir "\\netapp-svm\audit$"
```
Replace `\\netapp-svm\audit$` with the actual path to your CIFS share.

**Option B — Run with demo data (no share needed, for testing):**
```cmd
python C:\NetAppAudit\install.py
```
This generates 200 synthetic XML audit files so you can explore the dashboards immediately.

**What happens automatically:**
1. Python packages installed from `pip_wheels\` (no internet needed)
2. Elasticsearch extracted and configured
3. Kibana extracted and configured
4. Elasticsearch started (waits up to 5 minutes)
5. Kibana started (waits up to 10 minutes on first run)
6. All XML files indexed into Elasticsearch
7. Kibana data view and all 3 dashboards created

**When done, open your browser:**
```
http://localhost:5601
```
Go to **Dashboards** → set the time picker (top right) to match your data date range.  
For demo data, set it to **Last 30 days**.

> **Important:** The install path must be plain ASCII — no Hebrew, Arabic, or accented characters.
> Always use `C:\NetAppAudit\` exactly as shown.

---

## Step 2 — Auto-Start After Reboot (run once, as Administrator)

By default, Elasticsearch and Kibana only run while their windows are open.
After a reboot you would need to start them manually.

To make them start automatically every time Windows logs in:

1. Right-click `setup_autostart.bat`
2. Select **Run as Administrator**

That is all. After this runs:

| Time after logon | What happens |
|---|---|
| 30 seconds | Elasticsearch starts (minimized window) |
| 2 minutes | Kibana starts (minimized window) |
| ~5 minutes | Kibana is fully ready — open http://localhost:5601 |

**To verify the auto-start tasks are registered:**
```cmd
schtasks /query /tn "NetAppAudit_Elasticsearch"
schtasks /query /tn "NetAppAudit_Kibana"
```

**To remove auto-start later:**
```cmd
schtasks /delete /tn "NetAppAudit_Elasticsearch" /f
schtasks /delete /tn "NetAppAudit_Kibana" /f
```

---

## Step 3 — Daily Automatic Indexing (run once, as Administrator)

This registers a Windows Scheduled Task that runs every night and indexes only new XML files from your share.

### Option A — Use the batch file (recommended)

1. Open `setup_scheduled_task.bat` in Notepad
2. Change `SHARE_PATH` to your real CIFS share path:
   ```
   set SHARE_PATH=\\netapp-svm\audit$
   ```
3. Change `RUN_TIME` if you want a different time (default is 2:00 AM):
   ```
   set RUN_TIME=02:00
   ```
4. Right-click the file → **Run as Administrator**

### Option B — Run the schtasks command manually

Open **Command Prompt as Administrator** and run:

```cmd
schtasks /create ^
  /tn "NetAppAuditDailyIndexer" ^
  /tr "python C:\NetAppAudit\xml_to_elastic.py --dir \"\\netapp-svm\audit$\"" ^
  /sc daily ^
  /st 02:00 ^
  /rl highest ^
  /f
```

**Example with a different share path and time (6:00 AM):**
```cmd
schtasks /create ^
  /tn "NetAppAuditDailyIndexer" ^
  /tr "python C:\NetAppAudit\xml_to_elastic.py --dir \"\\myserver\nasaudit\"" ^
  /sc daily ^
  /st 06:00 ^
  /rl highest ^
  /f
```

### Managing the daily task

| What you want to do | Command |
|---|---|
| **See task details** | `schtasks /query /tn "NetAppAuditDailyIndexer" /fo list` |
| **Run it right now manually** | `schtasks /run /tn "NetAppAuditDailyIndexer"` |
| **Delete the task** | `schtasks /delete /tn "NetAppAuditDailyIndexer" /f` |
| **Change the share path** | Delete the task and re-create it with the new path |

---

## Full Flow Summary

```
FIRST TIME ONLY (do these 3 steps once):
─────────────────────────────────────────
1. python install.py --dir "\\netapp-svm\audit$"   ← ~15 minutes, one command
2. setup_autostart.bat         (right-click → Run as Administrator)
3. setup_scheduled_task.bat    (right-click → Run as Administrator)


AFTER EVERY WINDOWS REBOOT (automatic, nothing to do):
────────────────────────────────────────────────────────
Log in → wait ~5 minutes → http://localhost:5601 is ready


EVERY NIGHT AT 02:00 (automatic):
───────────────────────────────────
xml_to_elastic.py connects to your share, skips already-indexed files,
and indexes only the new ones. Takes seconds to minutes depending on volume.


ONGOING:
─────────
Open http://localhost:5601 any time to view dashboards.
Data older than 60 days is deleted automatically.
```

---

## Running the Indexer Manually

To index files right now without waiting for the scheduled task:

```cmd
python C:\NetAppAudit\xml_to_elastic.py --dir "\\netapp-svm\audit$"
```

**Example — different share:**
```cmd
python C:\NetAppAudit\xml_to_elastic.py --dir "\\myfileserver\ontap-audit"
```

**To change the retention period (e.g. keep 90 days instead of 60):**
```cmd
python C:\NetAppAudit\xml_to_elastic.py --dir "\\netapp-svm\audit$" --retention-days 90
```

**To force a full reindex (wipes all data and starts over):**
```cmd
python C:\NetAppAudit\xml_to_elastic.py --dir "\\netapp-svm\audit$" --yes
```

---

## Optional Add-On: Logon Failure Dashboard

This dashboard is **not created automatically** during setup. Run it any time after the main setup is complete.

### What it shows

| Panel | Description |
|---|---|
| **Total Logon Failure Events** | KPI counter — total number of event ID 4625 events in the selected time range |
| **Top 5 Source IPs — Event ID 4625** | Bar chart of the 5 IP addresses that triggered the most logon failures |
| **Top 5 Users — Logon Failure Attempts** | Bar chart of the 5 user accounts with the most logon failures |
| **Top 5 IPs Detail** | Table view of the same IP data with exact counts |
| **Top 5 Users Detail** | Table view of the same user data with exact counts |

### How to run it

Make sure Elasticsearch and Kibana are running, then open **Command Prompt** and run:

```cmd
python C:\NetAppAudit\create_logon_failure_dashboard.py
```

**Expected output:**
```
========================================================
  NetApp Audit — Logon Failure Dashboard Setup
========================================================

[*] Checking Kibana at http://localhost:5601 ...
[+] Kibana is ready.

[1/2] Creating visualizations ...
    [OK] Total Logon Failure Events
    [OK] Top 5 Source IPs — Event ID 4625 (Logon Failure)
    [OK] Top 5 Users — Logon Failure Attempts
    [OK] Top 5 IPs Detail — Event ID 4625
    [OK] Top 5 Users Detail — Logon Failures

[2/2] Creating dashboard ...
    [OK] NetApp Audit - Logon Failures

========================================================
[+] Logon Failure dashboard created successfully!

Open Kibana:  http://localhost:5601
  -> Menu -> Dashboards -> NetApp Audit - Logon Failures
========================================================
```

### After running it

1. Open **http://localhost:5601**
2. Go to **Menu → Dashboards**
3. Click **NetApp Audit - Logon Failures**
4. Set the time picker (top right) to **Last 30 days** (for demo data) or your real data date range

### Safe to run more than once

If you run the script again, it updates the existing dashboard — it does not create duplicates.

### How the filters work

| Panel | Filter used |
|---|---|
| Top 5 Source IPs | `event_id: "4625"` — exact match on Windows event ID |
| Top 5 Users | `event_id: "4625" OR event_name: "Logon Failure" OR event_name: "Logon FAILED"` — covers both real NetApp ONTAP data and demo data |

> **Note:** Demo data (generated by `generate_200_xml.py`) stores this event as `event_name: "Logon FAILED"`.
> Real NetApp ONTAP audit XML files store it as `event_name: "Logon Failure"`.
> Both are matched automatically.

---

## Files in This Project

| File | What It Does |
|---|---|
| `install.py` | Full first-time setup — run this once |
| `xml_to_elastic.py` | Incremental indexer — run daily by Task Scheduler |
| `generate_200_xml.py` | Creates 200 demo XML files for testing |
| `create_kibana_objects.py` | Creates the Kibana data view and the 3 main dashboards |
| `create_logon_failure_dashboard.py` | **Optional** — creates the Logon Failures add-on dashboard |
| `setup_autostart.bat` | Registers auto-start tasks for ES + Kibana on logon |
| `setup_scheduled_task.bat` | Registers the daily indexer scheduled task |
| `run_all.bat` | Runs all setup steps non-interactively (alternative to install.py) |
| `requirements.txt` | Python package list |
| `pip_wheels\` | Offline .whl files — no internet needed for pip |
| `indexed_files.json` | Tracks which XML files have already been indexed (auto-created) |

---

## Ports Used

| Port | Service | Note |
|---|---|---|
| 9200 | Elasticsearch HTTP API | localhost only — not exposed to the network |
| 9300 | Elasticsearch transport | Not used in single-node mode |
| 5601 | Kibana | localhost only — not exposed to the network |

---

## Troubleshooting

**Elasticsearch fails to start (UnsatisfiedLinkError or classpath error)**
→ The install path contains non-ASCII characters. Move everything to `C:\NetAppAudit\` exactly.

**Port 9200 already in use**
```cmd
netstat -ano | findstr :9200
```
Find the process ID (last column) and end it in Task Manager.

**Kibana shows "No results" on dashboards**
→ Set the time picker (top right in Kibana) to match your audit data date range.

**Cannot access the CIFS share**
```cmd
net use \\netapp-svm\audit$
```
The logged-in Windows user must have read access to the share.

**Auto-start tasks not running after reboot**
```cmd
schtasks /query /tn "NetAppAudit_Elasticsearch"
schtasks /query /tn "NetAppAudit_Kibana"
```
If missing, re-run `setup_autostart.bat` as Administrator.

**Verify Elasticsearch is running:**
```cmd
curl http://localhost:9200
```

**Verify data is indexed:**
```cmd
curl http://localhost:9200/netapp-audit/_count
```

**Check which files have been indexed:**
Open `indexed_files.json` in Notepad — it lists every file path that has already been processed.

**Force reindex of one specific file:**
Open `indexed_files.json`, delete the line for that file, then run `xml_to_elastic.py` again.

---

## Production Sizing (15 million events/day, 60-day retention)

| Resource | Demo / Dev | Production |
|---|---|---|
| Disk (C:\\) | 4 GB free | 50 GB (OS + software only) |
| Data drive | Not needed | 500 GB dedicated drive (D:\\) |
| RAM | 4 GB | 32 GB minimum, 64 GB recommended |
| CPU | 2 cores | 8 cores minimum, 16 recommended |
| ES JVM heap | 512 MB | 16 GB |

**For production, add a dedicated data drive.** Edit `elasticsearch-9.3.3\config\elasticsearch.yml` and add:
```yaml
path.data: D:\ESData
path.logs: D:\ESLogs
```

**Set the JVM heap** in `elasticsearch-9.3.3\config\jvm.options`:
```
-Xms16g
-Xmx16g
```
