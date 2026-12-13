"""Textprotokoll zwischen PC und Display (eine Nachricht je Zeile)."""
from .config import ANZAHL, SYMBOLE, geraete_text

HALLO = "HALLO\n"
SPEICHERN = "SPEICHERN\n"
ANTWORT_HALLO = "SDECK 1"


def wiederholt(kachel):
    return kachel["aktion"] == "medien" and kachel["wert"] in ("lauter", "leiser")


def kachel_zeile(nummer, kachel):
    return "K {} {} {} {} {}\n".format(
        nummer, SYMBOLE.index(kachel["symbol"]), kachel["farbe"][1:],
        int(wiederholt(kachel)), geraete_text(kachel["text"]))


def taste_aus_zeile(zeile):
    """'T 3' -> 3, sonst None."""
    teile = zeile.split()
    if len(teile) == 2 and teile[0] == "T" and teile[1].isdigit():
        nummer = int(teile[1])
        if nummer < ANZAHL:
            return nummer
    return None
