# TempRGB

RGB-besturing én een temperatuur/FPS-overlay voor Windows in één programma.
Gemaakt voor ASUS ROG-moederborden, NVIDIA-videokaarten en Corsair RGB-geheugen,
maar alles wat OpenRGB en LibreHardwareMonitor kennen werkt ook.

## Wat het doet

**HW-scan en automatisch koppelen**
- Herkent moederbord, CPU, videokaart (incl. merk via PCI-subsystem) en RAM (Corsair-partnummers → Vengeance RGB Pro/RS/RT, Dominator)
- Zoekt OpenRGB, LibreHardwareMonitor en PresentMon; kan ze installeren (winget / GitHub)
- Start OpenRGB (SDK-server) en LibreHardwareMonitor (webserver aan, in het systeemvak)
- Zet automatisch de juiste sensoren in de overlay en koppelt de RGB aan temperaturen:
  moederbord ↔ CPU-temp, videokaart ↔ GPU-temp, geheugen ↔ RAM-temp
- Waarschuwt als Armoury Crate / Aura / iCUE draaien (die vechten om de leds)

**RGB**
- Per apparaat én per zone instelbaar: elke ARGB-header (= je fans) apart
- Aantal leds per ARGB-header instellen vanuit TempRGB
- Effecten: Uit, Statisch, Ademen, Puls (2 kleuren), Kleurwissel, Regenboog,
  Regenboog-golf, Komeet, Fonkelen, Vuur, Temperatuur, Hardware-modus
- Temperatuurmodus met 4 instelbare punten (standaard blauw 35° → groen 50° → geel 65° → rood 80°),
  vloeiende overgang ertussen en instelbare overgangstijd zodat de kleur rustig meeloopt
- "Alles synchroon" voor één instelling op alle apparaten

**Overlay**
- Doorzichtig, klik-door, altijd bovenop; sneltoets **Ctrl+Shift+F10**
- Elke sensor van LibreHardwareMonitor aan/uit met vinkjes: GPU core, **hotspot**,
  **memory junction (VRAM)**, CPU package/cores, RAM-modules, moederbord/VRM, fans, kloks, load, power
- FPS, frametijd en 1% low van het spel op de voorgrond (via Intel PresentMon)
- Eigen labels, volgorde slepen, hoek/scherm/lettertype/kleuren, oranje/rood bij warm/heet

**Ventilatoren** (tab Ventilatoren)
- Alle regelbare fans van moederbord (Super-I/O) en videokaart, via LibreHardwareMonitorLib
- Per fan: BIOS, vast %, of een sleepbare fancurve op elke temperatuursensor; voorkeuzes Stil/Normaal/Prestatie/Max
- Veilig: minimaal 25 %, boven 90 °C altijd 100 %, 100 % als de sensor wegvalt, bij afsluiten terug naar BIOS

**Overklokken** (tab Overklokken)
- NVIDIA via NVML: vermogenslimiet (binnen driver-grenzen), core- en geheugen-offset; elke wijziging met 15 s-test
- CPU via Windows-energiebeheer: boost-modus, min/max processorstatus
- PBO / Curve Optimizer / EXPO: alleen in de BIOS (wordt uitgelegd, niet aangestuurd)

**Geavanceerd** (met waarschuwing en ontgrendel-vinkje)
- Volledige hardwareboom met álle sensoren (incl. spanningen) en min/max
- Handmatige besturing van elk regelkanaal, fan-veiligheden uitschakelbaar, volledige NVML-bereiken, vaste GPU-klokken
- Volledig hardwarerapport als JSON
- Eigen RGB-besturing voor MSI-videokaarten (MSI GPU v2-chip, bv. RTX 50 Vanguard), ook als de kaart met een
  BIOS van een ander merk is geflasht en OpenRGB hem daardoor niet meer herkent. Protocol uit OpenRGB
  (MSIGPUv2Controller, GPL-2.0-or-later); TempRGB leest eerst of de chip echt antwoordt en schrijft anders niets.

## Standalone versie

`build.bat` (of `python build.py`) maakt `dist/TempRGB-portable.zip`: één map met `TempRGB.exe`, zonder
dat Python, LibreHardwareMonitor of OpenRGB los geïnstalleerd hoeven te zijn. Sensoren en fans komen uit de
ingebouwde LibreHardwareMonitorLib, RGB uit een onzichtbare OpenRGB-server, FPS uit PresentMon. Alleen de
PawnIO-driver wordt bij de eerste start aangeboden (één klik). Via GitHub Actions ("Standalone bouwen")
kan de zip ook online gebouwd worden.

## Installeren (vanuit de broncode)

1. Python 3.12+ (in PATH)
2. Dubbelklik `install.bat`
3. Dubbelklik `start.bat` → keur de administrator-vraag goed
4. Tabblad **HW-scan** → *Ontbrekende tools installeren + scan*

Administratorrechten zijn nodig: sensoren (PawnIO-driver), RAM-RGB (SMBus) en FPS (ETW) werken anders niet.

`scan_pc.bat` maakt los een `scan_rapport.txt` met alle hardware- en software-info.

## Goed om te weten

- Sluit **Armoury Crate / Aura Sync / iCUE** (of zet hun lichtservice uit), anders zetten die de kleuren steeds terug.
- De overlay is een gewoon venster: werkt over spellen in *randloos/venster volledig scherm*, niet over exclusief fullscreen.
- NVIDIA Founders Edition heeft alleen een wit logo; OpenRGB-ondersteuning daarvoor is beperkt. ASUS ROG Strix/TUF-kaarten werken via ASUS Aura GPU.
- ARGB-fans op het moederbord staan in OpenRGB eerst op 0 leds; vul het aantal leds per header in op het RGB-tabblad.

## Opbouw

| Bestand | Doel |
|---|---|
| `temprgb/hwscan.py` | hardware herkennen, tools zoeken/installeren/starten, koppelen |
| `temprgb/sensors.py` | LibreHardwareMonitor `data.json` uitlezen + standaardkeuze sensoren |
| `temprgb/fps.py` | PresentMon-uitvoer → FPS / frametijd / 1% low |
| `temprgb/rgb.py` | OpenRGB-verbinding, effecten, temperatuurkleuren |
| `temprgb/overlay.py` | de overlay |
| `temprgb/app.py` | instellingenvenster, systeemvak, sneltoets |

Instellingen staan in `config.json` naast het programma.
