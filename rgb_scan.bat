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
# blijvend gewijzigd; alleen tijdens de lichttest krijgen de leds even een testkleur.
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

Sec 'Rechtstreekse test met de RGB-module (OpenRGB, zonder TempRGB)'
$orgb = Get-ChildItem -LiteralPath $here -Recurse -Filter 'OpenRGB.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $orgb) {
  W 'OpenRGB.exe niet gevonden onder deze map; test overgeslagen.'
} else {
  while (Get-Process -Name 'TempRGB', 'OpenRGB' -ErrorAction SilentlyContinue) {
    Write-Host ''
    Write-Host 'TempRGB (of OpenRGB) draait nog. Sluit TempRGB helemaal (ook in het systeemvak) en druk dan op Enter.' -ForegroundColor Yellow
    Write-Host 'Typ "s" + Enter om deze test over te slaan.' -ForegroundColor Yellow
    if ((Read-Host) -eq 's') { break }
  }
  if (-not (Get-Process -Name 'TempRGB', 'OpenRGB' -ErrorAction SilentlyContinue)) {
    $tmp = Join-Path $env:TEMP ('temprgb_scan_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
    New-Item -ItemType Directory -Path $tmp | Out-Null
    function RunOrgb($argList, $secs) {
      $o = Join-Path $tmp 'out.txt'; $e = Join-Path $tmp 'err.txt'
      $p = Start-Process -FilePath $orgb.FullName -ArgumentList $argList -WorkingDirectory $orgb.DirectoryName `
           -RedirectStandardOutput $o -RedirectStandardError $e -NoNewWindow -PassThru
      if (-not $p.WaitForExit($secs * 1000)) { try { $p.Kill() } catch {}; W "(na $secs s afgebroken)" }
      $txt = @(); if (Test-Path $o) { $txt += Get-Content $o }; if (Test-Path $e) { $txt += Get-Content $e }
      return $txt
    }
    W ('OpenRGB: ' + $orgb.FullName)
    (RunOrgb @('--version') 20) | Select-Object -First 5 | ForEach-Object { W $_ }
    Write-Host 'Apparaten zoeken (kan tot een minuut duren)...'
    $list = @(RunOrgb @('--config', "`"$tmp`"", '--noautoconnect', '--list-devices') 90)
    W '--- gevonden apparaten ---'
    $list | ForEach-Object { W $_ }
    $mb = $null; $zones = @()
    for ($i = 0; $i -lt $list.Count; $i++) {
      if ($list[$i] -match '^\s*(\d+):\s*(.+)$') {
        $idx = $matches[1]; $name = $matches[2]
        $block = $list[($i + 1)..([Math]::Min($i + 12, $list.Count - 1))] -join "`n"
        if ($block -match 'Type:\s*Motherboard' -or $name -match 'ASUS') {
          $mb = $idx
          if ($block -match "Zones:\s*(.+)") { $zones = [regex]::Matches($matches[1], "'([^']+)'") | ForEach-Object { $_.Groups[1].Value } }
          break
        }
      }
    }
    if ($null -eq $mb) {
      W '>>> Moederbord NIET gevonden door de RGB-module.'
    } else {
      W ("Moederbord is apparaat {0}; zones: {1}" -f $mb, ($zones -join ' | '))
      $sizeArgs = @()
      for ($z = 0; $z -lt $zones.Count; $z++) { if ($zones[$z] -match 'Addressable') { $sizeArgs += @('--device', $mb, '--zone', $z, '--size', '60') } }
      $answers = @{}
      foreach ($t in @(
          @{ naam = 'Static ROOD (hardware-modus)'; args = @('--mode', 'static', '--color', 'FF0000') },
          @{ naam = 'Direct GROEN (zoals TempRGB stuurt)'; args = @('--mode', 'direct', '--color', '00FF00') })) {
        Write-Host ''
        Write-Host ("Test: " + $t.naam + ' ...') -ForegroundColor Cyan
        $a = @('--config', "`"$tmp`"", '--noautoconnect') + $sizeArgs + @('--device', $mb) + $t.args
        $res = RunOrgb $a 90
        $res | Select-Object -Last 8 | ForEach-Object { W ('  ' + $_) }
        Start-Sleep -Seconds 2
        $ans = Read-Host ('Kijk in de kast. Lichten de moederbord-/header-leds nu ' + ($(if ($t.naam -match 'ROOD') { 'ROOD' } else { 'GROEN' })) + ' op? (j = alles, d = deels, n = niets)')
        W ("Antwoord bij " + $t.naam + ': ' + $ans)
        $answers[$t.naam] = $ans
      }
      if ($zones.Count -gt 0) {
        Write-Host ''
        if ((Read-Host 'Wil je ook elke zone apart testen (wit), om te zien welke aansluiting wat is? (j/n)') -eq 'j') {
          for ($z = 0; $z -lt $zones.Count; $z++) {
            $a = @('--config', "`"$tmp`"", '--noautoconnect') + $sizeArgs + @('--device', $mb, '--mode', 'direct', '--color', '000000', '--device', $mb, '--zone', $z, '--color', 'FFFFFF')
            RunOrgb $a 90 | Out-Null
            $ans = Read-Host ("Zone '" + $zones[$z] + "' is nu WIT. Wat licht er op? (bv. 'fans boven', 'logo op bord', 'niets')")
            W ("Zone '{0}': {1}" -f $zones[$z], $ans)
          }
        }
      }
      $logs = Get-ChildItem -LiteralPath (Join-Path $tmp 'logs') -ErrorAction SilentlyContinue
      foreach ($lf in $logs) { W ('--- OpenRGB-log ' + $lf.Name + ' (laatste 60 regels) ---'); Get-Content $lf.FullName | Select-Object -Last 60 | ForEach-Object { W $_ } }
    }
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
  }
}

$lines | Out-File -FilePath $out -Encoding utf8
Write-Host ''
Write-Host ('Klaar. Rapport: ' + $out) -ForegroundColor Green
Write-Host 'Stuur rgb_rapport.txt op. Start TempRGB daarna gewoon weer.'
Start-Process notepad.exe $out
