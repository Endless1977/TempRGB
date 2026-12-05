<# : TempRGB RGB-scan (batch + PowerShell in één bestand)
@echo off
setlocal
cd /d "%~dp0"
set "TRGB_HERE=%~dp0"
net session >nul 2>&1
if errorlevel 1 (
  echo Even als administrator opnieuw starten...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ((Get-Content -LiteralPath '%~f0' -Encoding UTF8) -join [Environment]::NewLine)"
pause
exit /b
#>

# ------------------------------------------------------------------------------------------
# TempRGB RGB-scan: zoekt uit waarom de moederbord-leds niet reageren.
# Zet dit bestand in de map met TempRGB.exe en dubbelklik. Er wordt niets geïnstalleerd of
# blijvend gewijzigd.
# Resultaat: rgb_rapport.txt in dezelfde map.
# ------------------------------------------------------------------------------------------
$ErrorActionPreference = 'Continue'
$here = $env:TRGB_HERE
$out = Join-Path $here 'rgb_rapport.txt'
$lines = New-Object System.Collections.Generic.List[string]
function W($t) { $lines.Add([string]$t); Write-Host $t }
function Sec($t) { W ''; W ('=== ' + $t + ' ===') }

W ("TempRGB RGB-scan  " + (Get-Date -Format 'yyyy-MM-dd HH:mm'))
W ("Map: " + $here)

Sec 'Systeem'
$bb = Get-CimInstance Win32_BaseBoard; $bios = Get-CimInstance Win32_BIOS
W ("Moederbord: " + $bb.Manufacturer + ' ' + $bb.Product + '   BIOS ' + $bios.SMBIOSBIOSVersion + ' (' + $bios.ReleaseDate + ')')
W ("Windows: " + (Get-CimInstance Win32_OperatingSystem).Caption + ' build ' + [Environment]::OSVersion.Version.Build)

Sec 'ASUS USB-apparaten (VID 0B05)'
$asus = Get-PnpDevice -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -match 'VID_0B05' }
if (-not $asus) { W 'GEEN ASUS USB-apparaten gevonden (Aura-controller onzichtbaar voor Windows?)' }
foreach ($d in $asus) {
  $prob = ''
  try { $prob = (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName 'DEVPKEY_Device_ProblemCode' -ErrorAction Stop).Data } catch {}
  W ("{0,-6} {1,-10} {2,-40} {3}  probleemcode={4}" -f $d.Status, $d.Class, $d.FriendlyName, $d.InstanceId, $prob)
}
$aura = $asus | Where-Object { $_.InstanceId -match 'PID_(18F3|1939|19AF|1AA6|1BED|1C[0-9A-F]{2})' }
if ($aura) { W ('Aura-controller(s): ' + (($aura | ForEach-Object { if ($_.InstanceId -match 'PID_([0-9A-F]{4})') { $matches[1] } }) | Sort-Object -Unique) -join ', ') }

Sec 'Andere RGB-software (kan de controller bezet houden)'
$svcPat = 'LightingService|ArmouryCrate|AsusCert|Aura|ROG Live|AsusFramework|ASUS.*(Com|Optimization|Switch)|iCUE|Corsair|SignalRgb|MSI.*(Center|Mystic)|RGBFusion|GigabyteUpdate|NZXT|LGHUB|SteelSeries'
$svcs = Get-Service -ErrorAction SilentlyContinue | Where-Object { $_.Name -match $svcPat -or $_.DisplayName -match $svcPat }
if (-not $svcs) { W 'Geen bekende RGB-services gevonden.' }
foreach ($s in $svcs) { W ("service  {0,-35} {1,-8} start={2}" -f $s.Name, $s.Status, $s.StartType) }
$procPat = 'ArmouryCrate|LightingService|AuraSync|Aura|AsusCertService|iCUE|SignalRgb|OpenRGB|MysticLight|MSI_Center|RGBFusion|NZXT|CAM|lghub|SteelSeriesGG|TempRGB'
$procs = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match $procPat }
foreach ($p in $procs) { $path = ''; try { $path = $p.Path } catch {}; W ("proces   {0,-25} pid {1,-6} {2}" -f $p.ProcessName, $p.Id, $path) }
$bad = @($svcs | Where-Object { $_.Status -eq 'Running' -and $_.Name -match 'LightingService|ArmouryCrate|Aura' }) + @($procs | Where-Object { $_.ProcessName -match 'ArmouryCrate|LightingService|AuraSync|iCUE|SignalRgb' })
if ($bad.Count) { W '>>> LET OP: ASUS/andere RGB-software draait nog. Die kan de Aura-controller bezet houden.' }

Sec 'TempRGB'
$exe = Get-ChildItem -LiteralPath $here -Filter 'TempRGB.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
W ('TempRGB.exe in deze map: ' + [bool]$exe)
$log = Join-Path $here 'temprgb.log'
if (Test-Path $log) {
  $all = Get-Content -LiteralPath $log -Encoding UTF8
  $start = ($all | Select-String -Pattern '^===== ' | Select-Object -Last 1).LineNumber
  if (-not $start) { $start = 1 }
  W '--- laatste start uit temprgb.log ---'
  $all[($start - 1)..($all.Count - 1)] | Select-Object -First 120 | ForEach-Object { W $_ }
} else { W 'geen temprgb.log gevonden' }
$cfgf = Join-Path $here 'config.json'
if (Test-Path $cfgf) {
  try {
    $cfg = Get-Content -LiteralPath $cfgf -Raw -Encoding UTF8 | ConvertFrom-Json
    W '--- RGB-instellingen (config.json) ---'
    W ('verborgen zones: ' + (@($cfg.rgb.hidden_zones) -join '; '))
    foreach ($p in $cfg.rgb.devices.PSObject.Properties) {
      if ($p.Name -match 'ASUS|Addressable|Aura|__alle__') { W ("{0}: effect={1} kleur={2}" -f $p.Name, $p.Value.effect, $p.Value.color) }
    }
  } catch { W ('config.json niet leesbaar: ' + $_) }
}

Sec 'Lichttest'
W 'Lichttest doe je in TempRGB zelf: RGB-tab -> Zones testen.'
W ' - gewone test: elke zone om de beurt in een eigen kleur (Direct-modus, zoals TempRGB stuurt)'
W ' - Hardware-test: het apparaat in zijn eigen Static-modus, rood'
W 'Schrijf erbij wat er bij elke zone oplicht, en of de Hardware-test wel/niet werkt.'
W 'Tip: reageert een nieuw ASUS-bord helemaal niet? Zet Windows Dynamic Lighting aan in de BIOS.'

$lines | Out-File -FilePath $out -Encoding utf8
Write-Host ''
Write-Host ('Klaar. Rapport: ' + $out) -ForegroundColor Green
Write-Host 'Stuur rgb_rapport.txt op. Start TempRGB daarna gewoon weer.'
Start-Process notepad.exe $out
