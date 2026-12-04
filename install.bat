@echo off
cd /d "%~dp0"
echo TempRGB - Python-pakketten installeren...
python -m pip install --upgrade -r requirements.txt
if errorlevel 1 (
  echo.
  echo Installatie mislukt. Staat Python in je PATH?
  pause
  exit /b 1
)
echo.
echo Klaar. Start TempRGB met start.bat - de eerste keer doet hij zelf een HW-scan.
echo In het tabblad HW-scan kun je ontbrekende tools (OpenRGB, LibreHardwareMonitor, PresentMon) laten installeren.
pause
