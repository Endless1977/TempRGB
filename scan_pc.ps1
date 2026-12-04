# TempRGB - PC scan
# Schrijft scan_rapport.txt naast dit script: moederbord, GPU, RAM, RGB-software,
# sensor-tools en Python. Er wordt niets gewijzigd aan je pc.

$ErrorActionPreference = 'SilentlyContinue'
$out = Join-Path $PSScriptRoot 'scan_rapport.txt'
$lines = New-Object System.Collections.Generic.List[string]
function W($t) { $lines.Add([string]$t) }
function Sec($t) { W ''; W ('=== ' + $t + ' ===') }

W ('TempRGB scan  ' + (Get-Date -Format 'yyyy-MM-dd HH:mm'))
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
W ('Als administrator: ' + $isAdmin)

Sec 'Windows'
$os = Get-CimInstance Win32_OperatingSystem
W ($os.Caption + '  build ' + $os.BuildNumber)

Sec 'Moederbord'
$bb = Get-CimInstance Win32_BaseBoard
W ('Fabrikant: ' + $bb.Manufacturer)
W ('Model:     ' + $bb.Product)
$bios = Get-CimInstance Win32_BIOS
W ('BIOS:      ' + $bios.SMBIOSBIOSVersion + '  (' + $bios.ReleaseDate + ')')

Sec 'CPU'
Get-CimInstance Win32_Processor | ForEach-Object {
  W ($_.Name.Trim() + '  cores=' + $_.NumberOfCores + ' threads=' + $_.NumberOfLogicalProcessors + ' max=' + $_.MaxClockSpeed + 'MHz')
}

Sec 'Videokaart(en)'
Get-CimInstance Win32_VideoController | ForEach-Object {
  W ($_.Name + '  driver=' + $_.DriverVersion + '  PNP=' + $_.PNPDeviceID)
}
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if (-not $smi) { $p = 'C:\Windows\System32\nvidia-smi.exe'; if (Test-Path $p) { $smi = $p } }
if ($smi) {
  W '-- nvidia-smi --'
  & $smi --query-gpu=name,vbios_version,pci.sub_device_id,temperature.gpu,clocks.gr,clocks.mem,power.draw --format=csv 2>&1 | ForEach-Object { W $_ }
}
# Subsystem-ID zegt welke fabrikant de kaart maakte (ASUS=1043, NVIDIA FE=10DE, MSI=1462, Gigabyte=1458, EVGA=3842, Zotac=19DA, Palit/Gainward=1569, PNY=196E)
Get-CimInstance Win32_VideoController | Where-Object { $_.PNPDeviceID -match 'SUBSYS_([0-9A-F]{4})([0-9A-F]{4})' } | ForEach-Object {
  $null = $_.PNPDeviceID -match 'SUBSYS_([0-9A-F]{4})([0-9A-F]{4})'
  W ('Subsystem vendor: ' + $Matches[2] + '  device: ' + $Matches[1])
}

Sec 'Geheugen'
Get-CimInstance Win32_PhysicalMemory | ForEach-Object {
  W ($_.DeviceLocator + '  ' + [math]::Round($_.Capacity/1GB) + 'GB  ' + $_.Manufacturer + '  ' + ($_.PartNumber).Trim() + '  ' + $_.ConfiguredClockSpeed + 'MT/s')
}

Sec 'SMBus / chipset'
Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match 'SMBus|SM Bus|PCH|Chipset' } | ForEach-Object { W $_.Name }

Sec 'USB RGB-controllers (ASUS Aura / Corsair / NVIDIA)'
Get-CimInstance Win32_PnPEntity | Where-Object { $_.PNPDeviceID -match 'VID_0B05|VID_1B1C|VID_0955' } | ForEach-Object {
  W ($_.Name + '  ' + $_.PNPDeviceID)
}

Sec 'Geinstalleerde RGB / monitor software'
$keys = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
$pat = 'Armoury|Aura|iCUE|Corsair|OpenRGB|SignalRGB|LibreHardware|HWiNFO|Afterburner|RivaTuner|PresentMon|GeForce Experience|NVIDIA App|GPU Tweak|AI Suite|Lighting Service|FrameView|Wallpaper Engine'
Get-ItemProperty $keys | Where-Object { $_.DisplayName -match $pat } | Sort-Object DisplayName -Unique | ForEach-Object {
  W ($_.DisplayName + '  ' + $_.DisplayVersion)
}

Sec 'Draaiende processen die RGB/sensoren gebruiken'
Get-Process | Where-Object { $_.ProcessName -match 'Armoury|Aura|LightingService|iCUE|Corsair|OpenRGB|SignalRgb|LibreHardware|HWiNFO|MSIAfterburner|RTSS|PresentMon|NVIDIA app|GPUTweak|ArmourySocketServer' } | Sort-Object ProcessName -Unique | ForEach-Object {
  W ($_.ProcessName + '  ' + $_.Path)
}

Sec 'Losse exe-bestanden gevonden'
$search = @("$env:ProgramFiles", "${env:ProgramFiles(x86)}", "$env:LOCALAPPDATA\Programs", "$env:LOCALAPPDATA\Microsoft\WinGet\Packages", "$PSScriptRoot")
foreach ($name in 'OpenRGB.exe','LibreHardwareMonitor.exe','PresentMon*.exe','HWiNFO64.exe','RTSS.exe') {
  foreach ($s in $search) {
    if (Test-Path $s) {
      Get-ChildItem -Path $s -Filter $name -Recurse -Depth 4 -ErrorAction SilentlyContinue | Select-Object -First 3 | ForEach-Object { W $_.FullName }
    }
  }
}

Sec 'Python'
$py = Get-Command python -ErrorAction SilentlyContinue
if ($py) {
  W ('python: ' + $py.Source)
  W (& python --version 2>&1)
  W '-- relevante pakketten --'
  & python -m pip list 2>$null | Select-String -Pattern 'PySide6|PyQt|openrgb|pythonnet|psutil|requests' | ForEach-Object { W $_.Line }
} else { W 'python niet gevonden in PATH' }

Sec 'winget'
W ((Get-Command winget -ErrorAction SilentlyContinue) -ne $null)

Sec 'Windows Defender: blokkeert WinRing0 (oude sensor-driver)?'
Get-MpThreatDetection | Select-Object -First 10 | ForEach-Object {
  $t = Get-MpThreat -ThreatID $_.ThreatID
  if ($t.ThreatName -match 'WinRing|Vulnerable') { W ($t.ThreatName + '  ' + ($_.Resources -join ';')) }
}

$lines | Out-File -FilePath $out -Encoding utf8
Write-Host ''
Write-Host "Klaar. Rapport staat in: $out" -ForegroundColor Green
Write-Host 'Zeg in de chat "scan klaar", dan lees ik het.'
