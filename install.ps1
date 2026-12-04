# TempRGB - installatie / reparatie
$ErrorActionPreference = 'Continue'
Set-Location $PSScriptRoot
Start-Transcript -Path (Join-Path $PSScriptRoot 'install_log.txt') -Force | Out-Null
function Step($t) { Write-Host ""; Write-Host "== $t ==" -ForegroundColor Cyan }

Step "Python"
$py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $py) { Write-Host "Python niet gevonden in PATH." -ForegroundColor Red; Stop-Transcript | Out-Null; exit 1 }
& python --version

Step "Microsoft Visual C++ runtime (nodig voor Qt/PySide6)"
if (Get-Command winget -ErrorAction SilentlyContinue) {
    winget install -e --id Microsoft.VCRedist.2015+.x64 --silent --accept-package-agreements --accept-source-agreements
} else {
    Write-Host "winget ontbreekt: installeer handmatig https://aka.ms/vs/17/release/vc_redist.x64.exe" -ForegroundColor Yellow
}

Step "Oude/halve PySide6-installatie opruimen"
& python -m pip uninstall -y PySide6 PySide6-Addons PySide6-Essentials shiboken6 2>$null | Out-Null

Step "Pakketten installeren"
& python -m pip install --upgrade --no-cache-dir -r requirements.txt

Step "Test: Qt laden"
& python -c "import PySide6, PySide6.QtCore, PySide6.QtWidgets; print('OK  PySide6', PySide6.__version__)"
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "Qt laadt nog steeds niet. Mogelijke botsing met andere Qt-bestanden in PATH:" -ForegroundColor Yellow
    $env:Path -split ';' | Where-Object { $_ -and ((Test-Path (Join-Path $_ 'Qt6Core.dll')) -or (Test-Path (Join-Path $_ 'Qt5Core.dll'))) } |
        ForEach-Object { Write-Host "   $_" }
    Write-Host "Tweede poging met PySide6 6.8 (LTS)..." -ForegroundColor Yellow
    & python -m pip uninstall -y PySide6-Essentials shiboken6 | Out-Null
    & python -m pip install --no-cache-dir "PySide6-Essentials~=6.8.0"
    & python -c "import PySide6, PySide6.QtCore, PySide6.QtWidgets; print('OK  PySide6', PySide6.__version__)"
}
Step "Test: hardwarebibliotheken"
& python -c "import pythonnet, clr_loader; print('OK  pythonnet')"
& python -c "import pynvml; print('OK  nvidia-ml-py')"
& python -c "import PySide6.QtCore"
if ($LASTEXITCODE -eq 0) {
    Write-Host ""
    Write-Host "Klaar. Start TempRGB met start.bat." -ForegroundColor Green
} else {
    Write-Host ""
    Write-Host "Nog niet gelukt - zeg het in de chat; de uitvoer hierboven helpt." -ForegroundColor Red
}
Stop-Transcript | Out-Null
