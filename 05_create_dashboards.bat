@echo off
setlocal
cd /D "%~dp0"

echo ============================================================
echo  Step 5 — Create Kibana data view, visualizations & dashboards
echo ============================================================

:: Verify Kibana is up
python -c ^
 "import urllib.request, json; r=urllib.request.urlopen('http://localhost:5601/api/status',timeout=5); d=json.loads(r.read()); l=d.get('status',{}).get('overall',{}).get('level',''); exit(0 if l in ('available','degraded') else 1)" ^
 2>nul
if errorlevel 1 (
    echo ERROR: Kibana is not ready at http://localhost:5601
    echo        Start it first with 03_start_kibana.bat
    pause & exit /b 1
)

echo [*] Creating Kibana objects (data view + visualizations + dashboards) ...
python create_kibana_objects.py
if errorlevel 1 (
    echo ERROR: create_kibana_objects.py failed.
    pause & exit /b 1
)

echo.
echo [+] All done!  Open your browser:
echo     http://localhost:5601
echo.
echo     Navigate to:  Dashboards
echo       - NetApp Audit - Overview
echo       - NetApp Audit - Security Alerts
echo       - NetApp Audit - User Activity
echo.
echo     Remember to set the time picker to "Last 30 days".
echo.
pause
