@echo off
setlocal EnableDelayedExpansion
cd /D "%~dp0"

echo ============================================================
echo  NetApp Audit / Elasticsearch / Kibana — Full Setup
echo  Runs all 5 steps non-interactively.
echo  Elasticsearch + Kibana will open in minimised windows.
echo ============================================================
echo.

:: ------------------------------------------------------------------
:: STEP 1 — Extract + configure
:: ------------------------------------------------------------------
echo [STEP 1/5] Extracting and configuring ...

set "ES_ZIP=elasticsearch-9.3.3-windows-x86_64.zip"
set "KB_ZIP=kibana-9.3.3-windows-x86_64.zip"
set "ES_DIR=elasticsearch-9.3.3"
set "KB_DIR=kibana-9.3.3"

if not exist "%ES_ZIP%" ( echo ERROR: %ES_ZIP% not found. & pause & exit /b 1 )
if not exist "%KB_ZIP%" ( echo ERROR: %KB_ZIP% not found. & pause & exit /b 1 )

if not exist "%ES_DIR%\bin\elasticsearch.bat" (
    echo    Extracting Elasticsearch ...
    tar -xf "%ES_ZIP%" 2>nul || powershell -NoProfile -Command "Expand-Archive -Path '%ES_ZIP%' -DestinationPath '.' -Force"
)
if not exist "%KB_DIR%\bin\kibana.bat" (
    echo    Extracting Kibana ...
    tar -xf "%KB_ZIP%" 2>nul || powershell -NoProfile -Command "Expand-Archive -Path '%KB_ZIP%' -DestinationPath '.' -Force"
)

(
echo cluster.name: netapp-audit-cluster
echo node.name: node-1
echo network.host: 127.0.0.1
echo http.port: 9200
echo discovery.type: single-node
echo xpack.security.enabled: false
echo xpack.security.http.ssl.enabled: false
echo xpack.security.transport.ssl.enabled: false
echo xpack.license.self_generated.type: basic
) > "%ES_DIR%\config\elasticsearch.yml"

(
echo server.host: "127.0.0.1"
echo server.port: 5601
echo elasticsearch.hosts: ["http://127.0.0.1:9200"]
echo server.name: "netapp-audit-kibana"
echo xpack.security.encryptionKey: "netapp-audit-32char-key-CHANGEME"
echo xpack.encryptedSavedObjects.encryptionKey: "netapp-audit-32char-key-CHANGEME"
echo logging.root.level: warn
) > "%KB_DIR%\config\kibana.yml"

echo    [+] Extract + configure done.

:: ------------------------------------------------------------------
:: STEP 2 — Start Elasticsearch
:: ------------------------------------------------------------------
echo [STEP 2/5] Starting Elasticsearch ...

python -c "import urllib.request; urllib.request.urlopen('http://localhost:9200', timeout=3)" 2>nul
if errorlevel 1 (
    start "Elasticsearch 9.3.3" /MIN cmd /c ""%ES_DIR%\bin\elasticsearch.bat""
    echo    Waiting for Elasticsearch (up to 3 min) ...
    set /a T=0
    :WAITES
    set /a T+=1
    if %T% GTR 36 ( echo ERROR: ES timeout. & pause & exit /b 1 )
    timeout /t 5 /nobreak >nul
    python -c "import urllib.request; urllib.request.urlopen('http://localhost:9200', timeout=3)" 2>nul
    if errorlevel 1 goto :WAITES
)
echo    [+] Elasticsearch is up.

:: ------------------------------------------------------------------
:: STEP 3 — Start Kibana
:: ------------------------------------------------------------------
echo [STEP 3/5] Starting Kibana ...

python -c "import urllib.request; urllib.request.urlopen('http://localhost:5601/api/status', timeout=3)" 2>nul
if errorlevel 1 (
    start "Kibana 9.3.3" /MIN cmd /c ""%KB_DIR%\bin\kibana.bat""
    echo    Waiting for Kibana (up to 4 min) ...
    set /a T=0
    :WAITKB
    set /a T+=1
    if %T% GTR 48 ( echo ERROR: Kibana timeout. & pause & exit /b 1 )
    timeout /t 5 /nobreak >nul
    python -c "import urllib.request, json; r=urllib.request.urlopen('http://localhost:5601/api/status',timeout=5); d=json.loads(r.read()); l=d.get('status',{}).get('overall',{}).get('level',''); exit(0 if l in ('available','degraded') else 1)" 2>nul
    if errorlevel 1 goto :WAITKB
)
echo    [+] Kibana is up.

:: ------------------------------------------------------------------
:: STEP 4 — Generate XML + index
:: ------------------------------------------------------------------
echo [STEP 4/5] Generating 200 XML files and indexing into Elasticsearch ...
python generate_200_xml.py
if errorlevel 1 ( echo ERROR: generate_200_xml.py failed. & pause & exit /b 1 )

python xml_to_elastic.py
if errorlevel 1 ( echo ERROR: xml_to_elastic.py failed. & pause & exit /b 1 )

:: ------------------------------------------------------------------
:: STEP 5 — Create Kibana objects
:: ------------------------------------------------------------------
echo [STEP 5/5] Creating Kibana data view, visualizations, and dashboards ...
python create_kibana_objects.py
if errorlevel 1 ( echo ERROR: create_kibana_objects.py failed. & pause & exit /b 1 )

:: ------------------------------------------------------------------
:: Done
:: ------------------------------------------------------------------
echo.
echo ============================================================
echo  ALL DONE!
echo.
echo  Open:  http://localhost:5601
echo  Go to: Dashboards
echo    - NetApp Audit - Overview
echo    - NetApp Audit - Security Alerts
echo    - NetApp Audit - User Activity
echo.
echo  Set time picker to: Last 30 days
echo ============================================================
echo.
pause
