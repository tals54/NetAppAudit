@echo off
setlocal EnableDelayedExpansion
cd /D "%~dp0"

echo ============================================================
echo  Step 2 — Start Elasticsearch
echo ============================================================

set "ES_DIR=elasticsearch-9.3.3"
set "ES_EXE=%ES_DIR%\bin\elasticsearch.bat"

if not exist "%ES_EXE%" (
    echo ERROR: %ES_EXE% not found.
    echo        Run 01_extract_configure.bat first.
    pause & exit /b 1
)

:: Check if already running
python -c "import urllib.request; urllib.request.urlopen('http://localhost:9200', timeout=3)" 2>nul
if not errorlevel 1 (
    echo [*] Elasticsearch is already running at http://localhost:9200
    goto :DONE
)

echo [*] Starting Elasticsearch in a new window ...
start "Elasticsearch 9.3.3" /MIN cmd /c ""%ES_EXE%""

echo [*] Waiting for Elasticsearch to accept connections ...
echo     (first startup can take 30-60 seconds — JVM warm-up)

set /a TRIES=0
:WAIT
set /a TRIES+=1
if %TRIES% GTR 36 (
    echo.
    echo ERROR: Elasticsearch did not start within 3 minutes.
    echo        Check the Elasticsearch console window for errors.
    pause & exit /b 1
)
timeout /t 5 /nobreak > nul
python -c "import urllib.request; urllib.request.urlopen('http://localhost:9200', timeout=3)" 2>nul
if errorlevel 1 (
    set /p =. <nul
    goto :WAIT
)

:DONE
echo.
echo [+] Elasticsearch is running at http://localhost:9200
echo.
echo     Quick check:  curl http://localhost:9200
echo     Or open in browser:  http://localhost:9200
echo.
echo     Next: run  03_start_kibana.bat
echo.
pause
