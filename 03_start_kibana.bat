@echo off
setlocal EnableDelayedExpansion
cd /D "%~dp0"

echo ============================================================
echo  Step 3 — Start Kibana
echo ============================================================

set "KB_DIR=kibana-9.3.3"
set "KB_EXE=%KB_DIR%\bin\kibana.bat"

if not exist "%KB_EXE%" (
    echo ERROR: %KB_EXE% not found.
    echo        Run 01_extract_configure.bat first.
    pause & exit /b 1
)

:: Verify Elasticsearch is reachable
python -c "import urllib.request; urllib.request.urlopen('http://localhost:9200', timeout=5)" 2>nul
if errorlevel 1 (
    echo ERROR: Elasticsearch is not reachable at http://localhost:9200
    echo        Start it first with 02_start_elasticsearch.bat
    pause & exit /b 1
)
echo [+] Elasticsearch confirmed running.

:: Check if Kibana already running
python -c "import urllib.request; urllib.request.urlopen('http://localhost:5601/api/status', timeout=5)" 2>nul
if not errorlevel 1 (
    echo [*] Kibana is already running at http://localhost:5601
    goto :DONE
)

echo [*] Starting Kibana in a new window ...
start "Kibana 9.3.3" /MIN cmd /c ""%KB_EXE%""

echo [*] Waiting for Kibana to be ready ...
echo     (first startup can take 60-120 seconds — optimising bundles)

set /a TRIES=0
:WAIT
set /a TRIES+=1
if %TRIES% GTR 48 (
    echo.
    echo ERROR: Kibana did not start within 4 minutes.
    echo        Check the Kibana console window for errors.
    pause & exit /b 1
)
timeout /t 5 /nobreak > nul
python -c ^
 "import urllib.request, json; r=urllib.request.urlopen('http://localhost:5601/api/status',timeout=5); d=json.loads(r.read()); l=d.get('status',{}).get('overall',{}).get('level',''); exit(0 if l in ('available','degraded') else 1)" ^
 2>nul
if errorlevel 1 (
    set /p =. <nul
    goto :WAIT
)

:DONE
echo.
echo [+] Kibana is running at http://localhost:5601
echo.
echo     Next: run  04_generate_and_index.bat
echo.
pause
