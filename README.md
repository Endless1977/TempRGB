# TempRGB

**RGB-besturing, temperatuur/FPS-overlay, fancurves en overklokken voor Windows, in één programma.**
Gemaakt voor ASUS ROG-moederborden, NVIDIA-videokaarten en Corsair RGB-geheugen, maar alles wat
OpenRGB en LibreHardwareMonitor kennen werkt ook.

**[⬇ Download de nieuwste versie (TempRGB-portable.zip)](https://github.com/Endless1977/TempRGB/releases/latest)**:
uitpakken, `TempRGB.exe` starten, klaar. Python of andere programma's zijn niet nodig.

![RGB-tabblad](docs/screenshots/3_rgb.png)

## Snel starten

1. Download `TempRGB-portable.zip` van de [releases-pagina](https://github.com/Endless1977/TempRGB/releases/latest) en pak hem uit.
2. Start `TempRGB.exe` en klik "Ja" bij de vraag om administratorrechten.
3. Bij de eerste start vraagt TempRGB om de **PawnIO-driver** te installeren: klik "Ja" en start TempRGB één keer opnieuw.
4. TempRGB scant je hardware en koppelt sensoren en verlichting automatisch.

## Wat het doet

### HW-scan en automatisch koppelen
![HW-scan](docs/screenshots/1_hw-scan.png)

- Herkent moederbord, CPU, videokaart (incl. merk via de PCI-subsystem-ID) en RAM (Corsair-partnummers → Vengeance RGB / RGB Pro / DDR5, Dominator)
- Zet automatisch de juiste sensoren in de overlay en koppelt de verlichting aan temperaturen:
  moederbord ↔ CPU, videokaart ↔ GPU, geheugen ↔ RAM
- Geeft lege ARGB-headers (fans) een startwaarde, signaleert EXPO/XMP dat uit staat, en waarschuwt als Armoury Crate / iCUE de leds overschrijven

### Overlay
![Overlay-instellingen](docs/screenshots/2_overlay.png)
![Overlay in een spel](docs/screenshots/7_overlay-in-game.png)

- Doorzichtig, klik-door, altijd bovenop. Aan/uit met **Ctrl+Shift+F10**
- Elke sensor met een vinkje: GPU core, **hotspot**, **memory junction (VRAM)**, CPU, RAM-modules, moederbord/VRM, fans, kloks, belasting, vermogen
- **FPS, frametijd, 1% low** en de naam van het spel op de voorgrond (via Intel PresentMon)
- Eigen labels, volgorde slepen, hoek/scherm/lettertype/kleuren; oranje en rood bij warm en heet

### RGB
- Per apparaat **én per zone** instelbaar: elke ARGB-header (je fans) apart, met het aantal leds per header
- Effecten: Uit, Statisch, Ademen, Puls, Kleurwissel, Regenboog, Regenboog-golf, Komeet, Fonkelen, Vuur, Temperatuur, Hardware-modus
- **Temperatuurkleuren** met 4 instelbare punten (blauw koud → groen normaal → geel warm → rood heet),
  vloeiende overgang en instelbare overgangstijd
- "Alles synchroon" voor één instelling op alle apparaten

### Ventilatoren
![Ventilatoren](docs/screenshots/4_ventilatoren.png)

- Alle regelbare fans van moederbord en videokaart
- Per fan: BIOS, vast %, of een **sleepbare fancurve** op elke temperatuursensor; voorkeuzes Stil / Normaal / Prestatie / Max
- Veilig: minimaal 25 %, boven 90 °C altijd 100 %, 100 % als de sensor wegvalt, en bij afsluiten terug naar de BIOS-regeling

### Overklokken
![Overklokken](docs/screenshots/5_overklokken.png)

- **NVIDIA** via de officiële driver-bibliotheek (NVML): vermogenslimiet binnen de grenzen van de driver, core- en geheugen-offset.
  Elke wijziging krijgt een **15 s-test**: zonder bevestiging wordt alles teruggezet
- **Egale kleur blijft staan**: bij effect *Statisch* wordt de kleur bij afsluiten in het apparaat opgeslagen
- Reageren de moederbord-leds niet op een nieuw ASUS-bord? Zet **Windows Dynamic Lighting** aan in de BIOS
- **rgb_scan.bat** (naast TempRGB.exe): rapport + lichttest als moederbord-leds niet reageren
- **Zonetester** (RGB-tab): laat elke aansluiting om de beurt oplichten, verberg zones die je niet gebruikt en
  zoek met de led-teller het echte aantal leds per ARGB-header
- **Klokcurve** (offset + plafond): sleep de hele curve omhoog en kap hem bovenaan af, de veilige manier van
  undervolten. *Curve testen* bewaakt ondertussen de temperaturen en de driver
- **Noodstop** (rode knop of **Ctrl+Shift+F12**, ook in een spel): alles terug naar standaard en alle fans op 100 %,
  minstens 10 s en daarna tot de temperaturen weer binnen de grens zitten. Gaat tijdens een test vanzelf af
  bij oververhitting of als de videokaartdriver wegvalt
- **Alles terug naar standaard** met één knop (GPU én de oorspronkelijke Windows-energie-instellingen)
- **CPU** via Windows-energiebeheer: boost-modus, min./max. processorstatus
- PBO, Curve Optimizer en EXPO/XMP horen in de BIOS; TempRGB legt dat uit maar stuurt het niet aan

### Handleidingen
![Handleidingen](docs/screenshots/8_handleidingen.png)

- Na de HW-scan haalt TempRGB de handleidingen van je onderdelen op (moederbord, videokaart, monitor …) en zet ze in de map `handleidingen`
- Automatisch bij **ASUS ROG** en **MSI** (officiële supportgegevens), in het Engels of Nederlands
- Voor andere merken opent *Online zoeken* de supportpagina van de fabrikant; klopt een modelnaam niet, pas hem dan aan in de lijst

### Geavanceerd (met waarschuwing)
![Geavanceerd](docs/screenshots/6_geavanceerd.png)

- Rode waarschuwing; je moet eerst *"Ik begrijp de risico's"* aanvinken en bevestigen
- Volledige hardwareboom met **alle** sensoren (incl. spanningen) en min/max
- Elk regelkanaal met de hand, fan-veiligheden uitschakelbaar, volledige NVML-bereiken, vaste GPU-klokken
- **Eigen RGB-besturing voor MSI-videokaarten** (MSI GPU v2-chip, bijv. RTX 5070 Ti / 5080 / 5090 Vanguard),
  ook als de kaart met de BIOS van een ander merk is geflasht en OpenRGB hem daardoor niet meer herkent.
  TempRGB leest eerst of er echt een MSI-ledchip antwoordt, en schrijft anders niets
- Volledig hardwarerapport als JSON

## Goed om te weten

- Sluit **Armoury Crate / Aura Sync / iCUE / MSI Center** (of zet hun lichtservice uit), anders zetten die de kleuren steeds terug.
- De overlay werkt over spellen in *randloos / venster volledig scherm*, niet over exclusief fullscreen.
- Crasht TempRGB terwijl een fan laag staat, dan blijft die zo tot je TempRGB herstart of de pc opnieuw opstart.
- Overklokken en de geavanceerde instellingen zijn **op eigen risico**.
- Problemen? Stuur `temprgb.log` mee; die staat naast `TempRGB.exe`.

## Vanuit de broncode

1. Python 3.12+ in PATH
2. `install.bat` (installeert de pakketten en de Visual C++ runtime)
3. `start.bat`, of `debug.bat` voor een zichtbaar venster met log
4. Tabblad **HW-Scan** → *Ontbrekende onderdelen installeren*

Zelf de standalone versie bouwen: `build.bat` (of `python build.py`) → `dist/TempRGB-portable.zip`.
Online bouwen kan via GitHub Actions → *Standalone bouwen*.

## Opbouw

| Bestand | Doel |
|---|---|
| `temprgb/app.py` | hoofdvenster, HW-scan, RGB- en overlay-tab, systeemvak, sneltoets |
| `temprgb/tabs.py` | tabbladen Ventilatoren, Overklokken en Geavanceerd |
| `temprgb/theme.py` | sci-fi-thema, glow en getekende iconen |
| `temprgb/hwcontrol.py` | ingebouwde LibreHardwareMonitorLib: sensoren, fanbesturing, fancurves |
| `temprgb/sensors.py` | sensoren voor de overlay + automatische keuze |
| `temprgb/rgb.py` | RGB-effecten, temperatuurkleuren, verbinding met de RGB-module |
| `temprgb/msi_gpu.py` | eigen MSI-GPU-ledbesturing via NvAPI I2C |
| `temprgb/tuning.py` | NVIDIA NVML en Windows-energiebeheer |
| `temprgb/safety.py` | noodstop, noodkoeling en terug naar standaard |
| `temprgb/fps.py` | PresentMon → FPS / frametijd / 1% low |
| `temprgb/hwscan.py` | hardware herkennen, onderdelen downloaden/starten |
| `temprgb/manuals.py` | handleidingen zoeken en downloaden |
| `build.py` | standalone `TempRGB.exe` + zip bouwen |

## Licenties van ingebouwde onderdelen

LibreHardwareMonitorLib (MPL-2.0), OpenRGB (GPL-2.0, broncode op [codeberg.org/OpenRGB](https://codeberg.org/OpenRGB/OpenRGB);
het MSI-GPU-protocol in `msi_gpu.py` komt uit OpenRGB's MSIGPUv2Controller, GPL-2.0-or-later),
Intel PresentMon (MIT), PawnIO, Qt / PySide6 (LGPL-3.0).
