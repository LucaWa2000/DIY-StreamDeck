"""Belegung der 15 Kacheln: Standardwerte, Pruefen, Laden, Speichern."""
import json
import os
import re
from pathlib import Path

ANZAHL = 15
MAX_TEXT = 12

# Reihenfolge muss zum enum "Symbol" in der Firmware passen
SYMBOLE = ["globus", "video", "musik", "chat", "spiel", "ordner", "foto", "mikro",
           "tonaus", "schloss", "vorher", "play", "weiter", "leiser", "lauter",
           "stern", "keins"]
AKTIONEN = ["nichts", "link", "programm", "tasten", "medien", "sperren", "mikro"]
MEDIEN = ["play_pause", "weiter", "vorher", "lauter", "leiser", "stumm"]

_UMLAUTE = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe",
                          "Ü": "Ue", "ß": "ss"})


def geraete_text(text):
    """Das Display kennt nur ASCII und hat Platz fuer 12 Zeichen."""
    text = str(text).translate(_UMLAUTE)
    return "".join(c for c in text if 32 <= ord(c) < 127).strip()[:MAX_TEXT].strip()


def _k(text, symbol, farbe, aktion, wert=""):
    return {"text": text, "symbol": symbol, "farbe": farbe, "aktion": aktion, "wert": wert}


def standard():
    grau = "#373c4b"
    return {"port": "", "kacheln": [
        _k("Browser", "globus", "#2563eb", "link", "https://www.google.com"),
        _k("YouTube", "video", "#be2828", "link", "https://www.youtube.com"),
        _k("Spotify", "musik", "#168246", "link", "spotify:"),
        _k("Discord", "chat", "#5a50c8", "link", "discord://"),
        _k("Steam", "spiel", "#23466e", "link", "steam://open/main"),
        _k("Explorer", "ordner", "#b47d14", "tasten", "win+e"),
        _k("Screenshot", "foto", "#0f7d82", "tasten", "win+shift+s"),
        _k("Mikro", "mikro", "#aa2d6e", "mikro"),
        _k("Ton aus", "tonaus", "#783232", "medien", "stumm"),
        _k("Sperren", "schloss", "#50555f", "sperren"),
        _k("Vorher", "vorher", grau, "medien", "vorher"),
        _k("Play/Pause", "play", grau, "medien", "play_pause"),
        _k("Weiter", "weiter", grau, "medien", "weiter"),
        _k("Leiser", "leiser", grau, "medien", "leiser"),
        _k("Lauter", "lauter", grau, "medien", "lauter"),
    ]}


def kachel_pruefen(daten):
    if not isinstance(daten, dict):
        raise ValueError("Kachel ist ungueltig")
    symbol = daten.get("symbol")
    farbe = str(daten.get("farbe", "")).lower()
    aktion = daten.get("aktion")
    wert = str(daten.get("wert", "")).strip()
    if symbol not in SYMBOLE:
        raise ValueError("Unbekanntes Symbol")
    if not re.fullmatch(r"#[0-9a-f]{6}", farbe):
        raise ValueError("Farbe muss wie #2563eb aussehen")
    if aktion not in AKTIONEN:
        raise ValueError("Unbekannte Aktion")
    if len(wert) > 1000:
        raise ValueError("Der Wert ist zu lang")
    if aktion == "medien" and wert not in MEDIEN:
        raise ValueError("Bitte eine Medientaste auswählen")
    if aktion == "link" and not re.match(r"^[A-Za-z][A-Za-z0-9+.\-]+:", wert):
        raise ValueError("Ein Link beginnt z. B. mit https:// oder spotify:")
    if aktion == "link" and wert.lower().startswith(("file:", "javascript:")):
        raise ValueError("Für Dateien bitte die Aktion „Programm oder Datei“ nehmen")
    if aktion in ("programm", "tasten") and not wert:
        raise ValueError("Bitte einen Wert eintragen")
    if aktion == "tasten":
        from .actions import tasten_parsen
        tasten_parsen(wert)
    if aktion in ("nichts", "sperren", "mikro"):
        wert = ""
    return _k(geraete_text(daten.get("text", "")), symbol, farbe, aktion, wert)


def pruefen(daten):
    if not isinstance(daten, dict):
        raise ValueError("Einstellungen sind ungueltig")
    kacheln = daten.get("kacheln")
    if not isinstance(kacheln, list) or len(kacheln) != ANZAHL:
        raise ValueError("Es muessen genau 15 Kacheln sein")
    ergebnis = []
    for nummer, kachel in enumerate(kacheln, 1):
        try:
            ergebnis.append(kachel_pruefen(kachel))
        except ValueError as fehler:
            raise ValueError(f"Kachel {nummer}: {fehler}") from None
    port = str(daten.get("port", "")).strip()
    if len(port) > 100:
        raise ValueError("Port ist ungueltig")
    return {"port": port, "kacheln": ergebnis}


def datenordner():
    eigener = os.environ.get("STREAMDECK_DATEN")
    if eigener:
        ordner = Path(eigener)
    else:
        basis = os.environ.get("APPDATA") or str(Path.home() / ".config")
        ordner = Path(basis) / "DIYStreamDeck"
    ordner.mkdir(parents=True, exist_ok=True)
    return ordner


def laden(pfad):
    """Gibt (einstellungen, hinweis) zurueck. Eine kaputte Datei wird aufgehoben."""
    pfad = Path(pfad)
    if not pfad.exists():
        return standard(), ""
    try:
        return pruefen(json.loads(pfad.read_text(encoding="utf-8"))), ""
    except (OSError, ValueError):
        sicherung = pfad.with_suffix(".defekt")
        try:
            os.replace(pfad, sicherung)
        except OSError:
            pass
        return standard(), f"Einstellungen waren beschädigt. Sicherung: {sicherung}"


def speichern(pfad, einstellungen):
    pfad = Path(pfad)
    neu = pfad.with_suffix(".neu")
    neu.write_text(json.dumps(einstellungen, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(neu, pfad)
