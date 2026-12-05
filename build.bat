@echo off
cd /d "%~dp0"
echo TempRGB standalone bouwen (duurt een paar minuten)...
python build.py
if errorlevel 1 (
  echo Bouwen mislukt, zie de meldingen hierboven.
  pause
  exit /b 1
)
echo.
echo Klaar: dist\TempRGB\TempRGB.exe en dist\TempRGB-portable.zip
pause
