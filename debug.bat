@echo off
cd /d "%~dp0"
rem Start TempRGB met zichtbaar venster; meldingen staan ook in temprgb.log
python "%~dp0TempRGB.pyw" --debug
echo.
echo --- laatste regels van temprgb.log ---
powershell -NoProfile -Command "Get-Content -Tail 40 '%~dp0temprgb.log'"
pause
