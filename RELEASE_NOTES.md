## TempRGB – standalone

RGB-besturing, temperatuur/FPS-overlay, fancurves en overklokken in één programma. Geen Python, LibreHardwareMonitor of OpenRGB los nodig.

**Installeren**
1. Download `TempRGB-portable.zip` hieronder en pak hem uit.
2. Start `TempRGB.exe` en klik "Ja" bij de vraag om beheerdersrechten.
3. Bij de eerste start vraagt TempRGB of hij de PawnIO-driver mag installeren: klik "Ja" en start TempRGB daarna één keer opnieuw.

**Wat erin zit**
- RGB per apparaat en per zone (fans), 11 effecten, temperatuurkleuren
- Overlay met sensoren (GPU hotspot, VRAM, CPU, RAM …), FPS, frametijd en 1% low
- Fancurves voor moederbord en videokaart, met veilige grenzen
- Overklokken: NVIDIA via NVML (met een test van 15 seconden), CPU via Windows-energiebeheer
- Tabblad Geavanceerd, met waarschuwing
- **Nieuw in 0.5.3:** 'Egale kleur blijft staan na afsluiten': bij effect Statisch zet TempRGB de kleur bij het afsluiten in de Static-modus van het apparaat en slaat hem daar op (ook knop 'Nu vastzetten'). Tip: nieuwe ASUS-borden (bv. X870E-E Neo) reageren pas als 'Windows Dynamic Lighting' in de BIOS aan staat
- **Opgelost in 0.5.2:** sensoren laadden niet als een nieuwe zip over een oude map was uitgepakt ('Failed to resolve Python.Runtime.Loader.Initialize'); NOODSTOP-knop-opmaak. Zonetester heeft een Hardware-test (Static-modus)
- **Nieuw in 0.5.1:** Zonetester (RGB-tab → *Zones testen*): elke zone licht om de beurt op, zones markeren als 'niet gebruikt', led-teller om het echte aantal leds te vinden
- **Nieuw in 0.5.0:** klokcurve (offset + plafond) met test, NOODSTOP (knop of Ctrl+Shift+F12: alles naar standaard + fans 100 % tot de temperaturen weer goed zijn) en 'Alles terug naar standaard'
- **Opgelost in 0.4.2:** in de losse TempRGB.exe werkten sensoren en fans niet (Windows blokkeerde de DLL's uit de gedownloade zip)
- **Opgelost in 0.4.1:** HW-scan stopte met 'Event object is not callable'; moederbord-RGB ontbrak soms als OpenRGB het later vond dan het geheugen; crash bij afsluiten
- **Nieuw in 0.4.0:** tabblad Handleidingen – downloadt na de HW-scan de handleidingen van je onderdelen (automatisch bij ASUS ROG en MSI, anders via 'Online zoeken')
- **Nieuw in 0.3.0:** eigen RGB-besturing voor MSI-videokaarten (bv. RTX 50 Vanguard), ook na een cross-flash met een BIOS van een ander merk (Geavanceerd → *Eigen GPU-ledbesturing*)

**Let op:** overklokken en de geavanceerde instellingen zijn op eigen risico. Werkt iets niet? Dan staat `temprgb.log` naast `TempRGB.exe`.

Ingebouwde onderdelen en licenties: zie `LICENTIES.txt` (LibreHardwareMonitorLib MPL-2.0, OpenRGB GPL-2.0 – broncode op codeberg.org/OpenRGB, PresentMon MIT, PawnIO, Qt/PySide6 LGPL-3.0).
