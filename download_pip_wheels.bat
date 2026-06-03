@echo off
:: Run this script on a machine WITH internet access BEFORE moving to
:: the air-gapped VM.  It downloads all pip packages as wheel files
:: into the pip_wheels\ folder which you then copy together with the
:: rest of the project.

cd /D "%~dp0"

echo [*] Downloading pip packages into pip_wheels\ ...
pip download -r requirements.txt -d pip_wheels\

if errorlevel 1 (
    echo ERROR: pip download failed. Make sure pip and internet access are available.
    pause & exit /b 1
)

echo.
echo [+] Done.  pip_wheels\ now contains all required packages.
echo     Copy this entire project folder to the air-gapped VM.
echo     On the VM run:
echo       pip install --no-index --find-links pip_wheels\ -r requirements.txt
echo.
pause
