@echo off
:: =============================================================
::  NetApp Audit -- Auto-Start Elasticsearch and Kibana
::  on Windows Logon  (no extra software required)
:: =============================================================
::
::  Run this file ONCE (as Administrator) after the first setup.
::  After that, Elasticsearch and Kibana will start automatically
::  every time this Windows account logs in.
::
::  Requirements:
::    - install.py must have been run at least once so that
::      elasticsearch-9.3.3\ and kibana-9.3.3\ folders exist.
::    - Run this file as Administrator.
::
:: =============================================================

set SCRIPT_DIR=%~dp0
set ES_BAT=%SCRIPT_DIR%elasticsearch-9.3.3\bin\elasticsearch.bat
set KB_BAT=%SCRIPT_DIR%kibana-9.3.3\bin\kibana.bat

if not exist "%ES_BAT%" (
    echo ERROR: Elasticsearch not found at: %ES_BAT%
    echo        Run install.py first to extract Elasticsearch.
    pause
    exit /b 1
)

if not exist "%KB_BAT%" (
    echo ERROR: Kibana not found at: %KB_BAT%
    echo        Run install.py first to extract Kibana.
    pause
    exit /b 1
)

echo.
echo  NetApp Audit -- Registering Auto-Start Tasks
echo  =============================================
echo  ES  : %ES_BAT%
echo  KB  : %KB_BAT%
echo.

:: Elasticsearch: start 30 seconds after logon
schtasks /create ^
  /tn "NetAppAudit_Elasticsearch" ^
  /tr "cmd /c start \"Elasticsearch 9.3.3\" /MIN \"%ES_BAT%\"" ^
  /sc onlogon ^
  /delay 0000:30 ^
  /rl highest ^
  /f

:: Kibana: start 2 minutes after logon (gives ES time to be ready)
schtasks /create ^
  /tn "NetAppAudit_Kibana" ^
  /tr "cmd /c start \"Kibana 9.3.3\" /MIN \"%KB_BAT%\"" ^
  /sc onlogon ^
  /delay 0002:00 ^
  /rl highest ^
  /f

if %ERRORLEVEL% equ 0 (
    echo.
    echo  [OK] Auto-start tasks registered.
    echo.
    echo  After every logon:
    echo    ~30 sec  -> Elasticsearch starts  (http://localhost:9200)
    echo    ~2 min   -> Kibana starts         (http://localhost:5601)
    echo    ~5 min   -> Kibana fully ready    (bundle optimisation)
    echo.
    echo  To remove auto-start:
    echo    schtasks /delete /tn "NetAppAudit_Elasticsearch" /f
    echo    schtasks /delete /tn "NetAppAudit_Kibana" /f
    echo.
    echo  To verify tasks are registered:
    echo    schtasks /query /tn "NetAppAudit_Elasticsearch"
    echo    schtasks /query /tn "NetAppAudit_Kibana"
) else (
    echo.
    echo  [ERROR] Failed to register tasks.
    echo  Right-click this file and select "Run as Administrator".
)

echo.
pause
