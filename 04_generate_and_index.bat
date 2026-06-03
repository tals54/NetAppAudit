@echo off
setlocal
cd /D "%~dp0"

echo ============================================================
echo  Step 4 — Generate 200 XML files and index into Elasticsearch
echo ============================================================

:: Verify Elasticsearch is up
python -c "import urllib.request; urllib.request.urlopen('http://localhost:9200', timeout=5)" 2>nul
if errorlevel 1 (
    echo ERROR: Elasticsearch is not running at http://localhost:9200
    echo        Start it first with 02_start_elasticsearch.bat
    pause & exit /b 1
)

:: Generate 200 audit XML files
echo.
echo [*] Generating 200 NetApp audit XML files (20,000 events total) ...
python generate_200_xml.py
if errorlevel 1 (
    echo ERROR: generate_200_xml.py failed.
    pause & exit /b 1
)

:: Index into Elasticsearch
echo.
echo [*] Indexing XML events into Elasticsearch ...
python xml_to_elastic.py
if errorlevel 1 (
    echo ERROR: xml_to_elastic.py failed.
    pause & exit /b 1
)

echo.
echo [+] Step 4 complete!
echo     Next: run  05_create_dashboards.bat
echo.
pause
