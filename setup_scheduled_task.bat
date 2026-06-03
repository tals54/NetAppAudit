@echo off
:: =============================================================
::  NetApp Audit -- Daily Incremental Indexer
::  Windows Task Scheduler Setup
:: =============================================================
::
::  BEFORE RUNNING THIS FILE:
::    1. Edit SHARE_PATH below to your real CIFS audit share.
::    2. Edit RUN_TIME if you want a different daily schedule.
::    3. Double-click this file (or run as Administrator).
::
::  What it does:
::    Registers a Windows Scheduled Task that runs every day at
::    RUN_TIME and indexes only new XML files from the share.
::    Already-indexed files are skipped (tracked in indexed_files.json).
::
:: =============================================================

:: --- EDIT THESE THREE LINES -----------------------------------

:: Path to your NetApp CIFS audit share:
set SHARE_PATH=\\netapp-svm\audit$

:: Time to run daily (24-hour HH:MM):
set RUN_TIME=02:00

:: Python executable (usually just "python"):
set PYTHON_EXE=python

:: --------------------------------------------------------------

set SCRIPT=%~dp0xml_to_elastic.py
set TASK_NAME=NetAppAuditDailyIndexer

echo.
echo  NetApp Audit -- Registering Daily Scheduled Task
echo  =================================================
echo  Share    : %SHARE_PATH%
echo  Schedule : Daily at %RUN_TIME%
echo  Task     : %TASK_NAME%
echo  Script   : %SCRIPT%
echo.

schtasks /create ^
  /tn "%TASK_NAME%" ^
  /tr "\"%PYTHON_EXE%\" \"%SCRIPT%\" --dir \"%SHARE_PATH%\"" ^
  /sc daily ^
  /st %RUN_TIME% ^
  /rl highest ^
  /f

if %ERRORLEVEL% equ 0 (
    echo.
    echo  [OK] Task registered successfully.
    echo.
    echo  Useful commands:
    echo    View task   : schtasks /query /tn "%TASK_NAME%" /fo list
    echo    Run now     : schtasks /run /tn "%TASK_NAME%"
    echo    Delete task : schtasks /delete /tn "%TASK_NAME%" /f
    echo.
    echo  The indexer will run daily at %RUN_TIME% and process only
    echo  new XML files.  Progress is logged to the console and the
    echo  state is saved in indexed_files.json next to this script.
) else (
    echo.
    echo  [ERROR] Failed to create the scheduled task.
    echo  Try right-clicking this file and selecting "Run as Administrator".
)

echo.
pause
