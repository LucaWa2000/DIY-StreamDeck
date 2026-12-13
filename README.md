<div align="center">

<img src="bilder/banner.jpg" alt="DIY Stream Deck: ein selbst gebautes Touchdisplay mit 15 Kacheln für Windows" width="100%">

<br>

<img alt="Windows 10 und 11" src="https://img.shields.io/badge/Windows-10_%2F_11-0078D4?style=flat-square&logo=windows11&logoColor=white">
<img alt="ESP32-S3" src="https://img.shields.io/badge/ESP32--S3-Firmware-E7352C?style=flat-square&logo=espressif&logoColor=white">
<img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white">
<img alt="3D-Druck: STL-Dateien enthalten" src="https://img.shields.io/badge/3D--Druck-STL_enthalten-EE7A28?style=flat-square">
<img alt="Kein Löten nötig" src="https://img.shields.io/badge/L%C3%B6ten-nicht_n%C3%B6tig-2EA44F?style=flat-square">

<p>
<a href="#download"><b>Download</b></a> &nbsp;·&nbsp;
<a href="#das-programm">Programm</a> &nbsp;·&nbsp;
<a href="#aufbau">Aufbau</a> &nbsp;·&nbsp;
<a href="#firmware">Firmware</a> &nbsp;·&nbsp;
<a href="#fehlersuche">Fehlersuche</a>
</p>

</div>

---

## Auf einen Blick

<table>
<tr>
<td width="33%" valign="top">

**15 Kacheln**

Beschriftung, Farbe und Symbol stellst du pro Kachel ein. Die Belegung bleibt im Display gespeichert.

</td>
<td width="33%" valign="top">

**Eigene Aktionen**

Webseite oder App öffnen, Programm starten, Tastenkombination senden, Medientasten, Mikrofon stumm schalten, PC sperren.

</td>
<td width="33%" valign="top">

**Gedruckt statt gelötet**

Display in den gedruckten Rahmen kleben, auf den Ständer stecken, per USB-C anschließen. Kein Löten, keine Schrauben.

</td>
</tr>
</table>

### So funktioniert es

```mermaid
flowchart LR
    D["<b>Touchdisplay</b><br/>ESP32-S3, 15 Kacheln"] <-->|USB-C| P["<b>DIY-StreamDeck.exe</b><br/>läuft auf deinem PC"]
    P --> A1["Webseite oder App"]
    P --> A2["Programm oder Datei"]
    P --> A3["Tastenkombination"]
    P --> A4["Medien, Mikrofon, Sperren"]
```

Du tippst eine Kachel an, das Display meldet es an das Programm, und das Programm führt die Aktion unter Windows aus.

## Download

<p align="center">
<a href="../../releases/latest"><b>DIY-StreamDeck.exe unter „Releases“ herunterladen &nbsp;→</b></a>
</p>

Die aktuelle Version ist 1.0.0. Wie eine neue Version entsteht, steht unter [Für Entwickler](#für-entwickler).

> [!WARNING]
> Die EXE ist nicht digital signiert. Windows kann deshalb „Der Computer wurde durch Windows geschützt“ anzeigen, und manche Virenscanner schlagen bei solchen selbst gebauten Python-Programmen falsch an. Starte nur eine EXE aus einer Quelle, der du vertraust. Über **Weitere Informationen → Trotzdem ausführen** lässt sie sich dann öffnen.

> [!NOTE]
> Version 1.0.0 ist noch nicht an echter Hardware getestet. Was geprüft wurde und was nicht, steht unter [Teststand](#teststand).

## Das Programm

<p align="center">
<img src="bilder/programm.png" alt="Einstellungsfenster des Programms mit den 15 Kacheln und dem Editor für die ausgewählte Kachel (Testaufnahme mit simuliertem Deck)" width="880">
</p>

- Pro Kachel Beschriftung, Farbe, Symbol und Aktion einstellen
- Aktionen: Webseite oder App-Link, Programm oder Datei, Tastenkombination, Medientaste, Mikrofon stumm/an, PC sperren
- Beschriftung, Farbe und Symbol werden auf dem Display gespeichert
- Optional mit Windows starten

Das Einstellungsfenster öffnet sich mit Microsoft Edge als eigenes Fenster, sonst im Standardbrowser. Es ist nur auf deinem PC erreichbar.

> [!IMPORTANT]
> **Das Programm läuft weiter, wenn du das Fenster schließt.** Das ist nötig, damit die Kacheln funktionieren. Starte die EXE erneut, um das Fenster wieder zu öffnen, oder nutze **Programm beenden**. Ohne laufendes Programm tun die Kacheln nichts. Ein oranger Punkt oben links auf dem Display zeigt das an.

Lege die EXE an einen festen Ort, bevor du „Mit Windows starten“ aktivierst. Die Einstellungen liegen in `%APPDATA%\DIYStreamDeck`.

## Aufbau

### 1. Teile

| Teil | Hinweis |
|---|---|
| **Waveshare ESP32-S3-Touch-LCD-4.3, mit Touch** | Art.-Nr. 25948. Die Version 4.3B ist größer und passt nicht in den Rahmen. |
| USB-C-Kabel | Mit Datenleitungen, reine Ladekabel funktionieren nicht |
| Doppelseitiges Klebeband | 2 mm breit |
| 4 Gummifüße | Selbstklebend |
| PLA oder PETG | Weniger als 100 g |

### 2. Drucken

<p align="center">
<img src="bilder/aufbau.jpg" alt="Gerenderte Vorschau des Frontrahmens mit Pultständer, schräg von vorn und von der Seite (kein Foto)" width="880">
<br>
<sub>Gerenderte Vorschau, kein Foto</sub>
</p>

| Datei | Lage | Einstellungen |
|---|---|---|
| [`3d/1_frontrahmen.stl`](3d/1_frontrahmen.stl) | Vorderseite auf der Druckplatte | 0,2 mm, 3 Wände, 30 % Füllung, ohne Stützen |
| [`3d/2_pultstaender.stl`](3d/2_pultstaender.stl) | Bodenplatte unten | 0,2 mm, 3 Wände, 15 % Füllung, ohne Stützen |

Die Rückseite ist offen.

### 3. Zusammenbauen

1. Display ohne Klebeband von hinten in den Rahmen legen. Es soll ohne Druck passen. Klemmt es, im Slicer die X-Y-Lochkompensation auf +0,1 mm stellen.
2. Zeigen die USB-Buchsen nach unten, das Display um 180° drehen und in der Firmware `UM_180_GRAD = true` setzen.
3. Klebeband auf den Innenrand am Fenster kleben und das Display mit der Glasseite zum Fenster am Rand andrücken.
4. Unteren Rahmenrand in den Schlitz des Ständers stecken (klemmt er, leicht schleifen) und die Gummifüße aufkleben.

> [!CAUTION]
> Das Display hält nur durch das Klebeband. Nicht an den Kabeln ziehen.

## Firmware

1. In der Arduino IDE 2 im Boardverwalter **esp32 by Espressif Systems** (3.x) installieren. Wird es nicht angezeigt, diese Boardverwalter-URL eintragen: `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
2. Im Bibliotheksverwalter **GFX Library for Arduino** (ab 1.6.5) installieren.
3. [`firmware/streamdeck/streamdeck.ino`](firmware/streamdeck/streamdeck.ino) öffnen. Unter **Werkzeuge** einstellen:

   | Einstellung | Wert |
   |---|---|
   | Board | ESP32S3 Dev Module |
   | USB Mode | USB-OTG (TinyUSB) |
   | USB CDC On Boot | Disabled |
   | Upload Mode | UART0 / Hardware CDC |
   | PSRAM | OPI PSRAM |
   | Flash Size | 8MB |
   | Partition Scheme | Huge APP (3MB No OTA/1MB SPIFFS) |

4. Kabel in die Buchse **UART** stecken und hochladen. Ohne COM-Port den Treiber für den Chip **CH343** installieren.
5. Danach das Kabel in die Buchse **USB** umstecken.
6. `DIY-StreamDeck.exe` starten. Oben sollte „Deck verbunden“ stehen.

## Fehlersuche

<details>
<summary><b>Häufige Probleme und was du prüfen kannst</b></summary>

<br>

| Problem | Prüfen |
|---|---|
| Display bleibt schwarz | PSRAM auf „OPI PSRAM“? |
| Upload startet nicht | BOOT halten, kurz RESET drücken, BOOT loslassen, erneut hochladen |
| „Deck nicht verbunden“ | Kabel in der Buchse **USB**? Datenkabel? Arduino-Monitor geschlossen? Notfalls unten den Anschluss von Hand wählen |
| Aktion geht nicht | „Aktion testen“ anklicken und die Meldung lesen. Protokoll: `%APPDATA%\DIYStreamDeck\protokoll.log` |
| Tastenkombination wirkt in einem Programm nicht | Programme, die als Administrator laufen, nehmen sie nicht an |

Nichts davon hilft? Lege ein [Issue](../../issues/new/choose) an. Das Formular fragt die nötigen Angaben ab.

</details>

## Für Entwickler

<details>
<summary><b>Programm starten, testen und eine neue Version veröffentlichen</b></summary>

<br>

**Lokal starten und testen**

```
pip install -r pc/requirements.txt
python pc/starte.py
python -m unittest discover -s tests
```

**USB-Protokoll** (Textzeilen): Der PC sendet `HALLO` (Antwort `SDECK 1`), `K <nr> <symbol> <RRGGBB> <wiederholen> <Text>` und `SPEICHERN` (Antwort `OK`). Das Deck sendet `T <nr>`.

**Neue Version veröffentlichen**

1. Im Repository auf **Actions** gehen und links **EXE bauen** wählen.
2. **Run workflow** anklicken, eine Versionsnummer wie `v1.0.0` eintragen und starten.
3. Nach einem grünen Haken liegt die EXE unter **Releases**.

GitHub testet dabei den Code, baut die EXE unter Windows und startet sie kurz zur Prüfung. Für die nächste Version eine neue Nummer verwenden.

</details>

## Teststand

Stand: Version 1.0.0.

**Hier getestet:** automatische Tests der Programmlogik (auch unter Windows auf GitHub), Zusammenspiel von Programm, Oberfläche (Chromium) und Firmware in einem Simulator, 3D-Modelle rechnerisch, EXE-Bau auf GitHub mit Selbsttest der fertigen EXE (Lauf vom 13.12.2026).

**Noch nicht getestet:** Übersetzen der Firmware für den ESP32, echte Hardware, die Windows-Funktionen (Tasten, Mikrofon, Dateidialog, Autostart) und die Passform eines Drucks.

---

<sub>Ein unabhängiges Hobbyprojekt, ohne Verbindung zu Elgato oder anderen Herstellern. Namen wie YouTube, Spotify, Discord oder Steam gehören ihren jeweiligen Inhabern. Die Kachelsymbole sind eigene, einfache Zeichnungen und keine Logos. Die Bilder des Gehäuses sind Computergrafiken, keine Fotos.</sub>
