@echo off
setlocal EnableDelayedExpansion
cd /D "%~dp0"

echo ============================================================
echo  Step 1 — Extract and configure Elasticsearch + Kibana
echo ============================================================

:: --------------------------------------------------------------------------
:: Paths
:: --------------------------------------------------------------------------
set "ES_ZIP=elasticsearch-9.3.3-windows-x86_64.zip"
set "KB_ZIP=kibana-9.3.3-windows-x86_64.zip"
set "ES_DIR=elasticsearch-9.3.3"
set "KB_DIR=kibana-9.3.3"

:: --------------------------------------------------------------------------
:: Verify zip files exist
:: --------------------------------------------------------------------------
if not exist "%ES_ZIP%" (
    echo ERROR: %ES_ZIP% not found in %CD%
    pause & exit /b 1
)
if not exist "%KB_ZIP%" (
    echo ERROR: %KB_ZIP% not found in %CD%
    pause & exit /b 1
)

:: --------------------------------------------------------------------------
:: Extract Elasticsearch
:: --------------------------------------------------------------------------
if exist "%ES_DIR%\bin\elasticsearch.bat" (
    echo [*] Elasticsearch already extracted, skipping.
) else (
    echo [*] Extracting %ES_ZIP% ...  (this may take a minute)
    tar -xf "%ES_ZIP%"
    if errorlevel 1 (
        echo WARN: tar failed, trying PowerShell Expand-Archive...
        powershell -NoProfile -Command "Expand-Archive -Path '%ES_ZIP%' -DestinationPath '.' -Force"
        if errorlevel 1 (
            echo ERROR: Could not extract %ES_ZIP%
            pause & exit /b 1
        )
    )
    echo [+] Elasticsearch extracted.
)

:: --------------------------------------------------------------------------
:: Extract Kibana
:: --------------------------------------------------------------------------
if exist "%KB_DIR%\bin\kibana.bat" (
    echo [*] Kibana already extracted, skipping.
) else (
    echo [*] Extracting %KB_ZIP% ...  (this may take a minute)
    tar -xf "%KB_ZIP%"
    if errorlevel 1 (
        echo WARN: tar failed, trying PowerShell Expand-Archive...
        powershell -NoProfile -Command "Expand-Archive -Path '%KB_ZIP%' -DestinationPath '.' -Force"
        if errorlevel 1 (
            echo ERROR: Could not extract %KB_ZIP%
            pause & exit /b 1
        )
    )
    echo [+] Kibana extracted.
)

:: --------------------------------------------------------------------------
:: Configure Elasticsearch  (disable security for dev/offline use)
:: --------------------------------------------------------------------------
set "ES_YML=%ES_DIR%\config\elasticsearch.yml"
echo [*] Writing %ES_YML% ...

(
echo # NetApp Audit Dev Configuration
echo cluster.name: netapp-audit-cluster
echo node.name: node-1
echo network.host: 127.0.0.1
echo http.port: 9200
echo discovery.type: single-node
echo xpack.security.enabled: false
echo xpack.security.http.ssl.enabled: false
echo xpack.security.transport.ssl.enabled: false
echo xpack.license.self_generated.type: basic
) > "%ES_YML%"
echo [+] elasticsearch.yml written.

:: --------------------------------------------------------------------------
:: Configure Kibana
:: --------------------------------------------------------------------------
set "KB_YML=%KB_DIR%\config\kibana.yml"
echo [*] Writing %KB_YML% ...

(
echo # NetApp Audit Dev Configuration
echo server.host: "127.0.0.1"
echo server.port: 5601
echo elasticsearch.hosts: ["http://127.0.0.1:9200"]
echo server.name: "netapp-audit-kibana"
echo xpack.security.encryptionKey: "netapp-audit-32char-key-CHANGEME"
echo xpack.encryptedSavedObjects.encryptionKey: "netapp-audit-32char-key-CHANGEME"
echo logging.root.level: warn
) > "%KB_YML%"
echo [+] kibana.yml written.

echo.
echo [+] Step 1 complete!
echo     Next: run  02_start_elasticsearch.bat
echo.
pause
