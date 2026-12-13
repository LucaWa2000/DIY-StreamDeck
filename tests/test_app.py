"""Tests ohne Hardware: python -m unittest discover -s tests"""
import json
import re
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "pc"))

from streamdeck_app import actions, config, device, protocol  # noqa: E402
from streamdeck_app.main import App, selbsttest               # noqa: E402
from streamdeck_app.server import Server                      # noqa: E402


class FalschesSystem:
    def __init__(self, fehler_bei=None):
        self.log, self.fehler_bei = [], fehler_bei

    def oeffnen(self, ziel):
        self.log.append(("oeffnen", ziel))

    def taste(self, code, runter):
        if runter and code == self.fehler_bei:
            raise OSError("kaputt")
        self.log.append((code, runter))

    def sperren(self):
        self.log.append("sperren")

    def mikro_umschalten(self):
        return True


class FalschesDeck:
    """Antwortet wie die Firmware."""
    def __init__(self, antwortet=True):
        self.antwortet, self.zeilen, self.ausgang, self.zu = antwortet, [], b"", False

    def write(self, daten):
        for zeile in daten.decode("ascii").splitlines():
            self.zeilen.append(zeile)
            if zeile == "HALLO" and self.antwortet:
                self.ausgang += b"SDECK 1\r\n"

    def read(self):
        time.sleep(0.005)
        stueck, self.ausgang = self.ausgang[:3], self.ausgang[3:]   # haeppchenweise
        return stueck

    def close(self):
        self.zu = True


def warte(bedingung, sekunden=3):
    ende = time.time() + sekunden
    while time.time() < ende:
        if bedingung():
            return True
        time.sleep(0.01)
    return False


class Einstellungen(unittest.TestCase):
    def test_standard_ist_gueltig(self):
        self.assertEqual(config.pruefen(config.standard()), config.standard())

    def test_text_fuers_display(self):
        self.assertEqual(config.geraete_text("Zurück"), "Zurueck")
        self.assertEqual(config.geraete_text("a\nb 😀"), "ab")
        self.assertEqual(len(config.geraete_text("x" * 40)), 12)

    def test_ungueltige_werte(self):
        for aktion, wert in [("link", "www.ohne-schema.de"), ("link", "file:///c:/x"),
                             ("link", "javascript:alert(1)"), ("programm", ""),
                             ("tasten", "strg+quatsch"), ("tasten", "win+l"),
                             ("medien", "abc")]:
            kachel = dict(config.standard()["kacheln"][0], aktion=aktion, wert=wert)
            with self.subTest(aktion=aktion, wert=wert), self.assertRaises(ValueError):
                config.kachel_pruefen(kachel)

    def test_kaputte_datei_wird_gesichert(self):
        with tempfile.TemporaryDirectory() as ordner:
            datei = Path(ordner) / "belegung.json"
            datei.write_text("{kaputt", encoding="utf-8")
            werte, hinweis = config.laden(datei)
            self.assertEqual(werte, config.standard())
            self.assertTrue(hinweis and datei.with_suffix(".defekt").exists())

    def test_symbole_passen_zur_firmware(self):
        code = (WURZEL / "firmware/streamdeck/streamdeck.ino").read_text(encoding="utf-8")
        liste = re.search(r"enum Symbol : uint8_t \{(.*?)\};", code, re.S).group(1)
        namen = [n.strip()[2:].lower() for n in liste.split(",") if n.strip() != "S_ANZAHL"]
        self.assertEqual(namen, config.SYMBOLE)

    def test_zeilen_passen_in_den_puffer(self):
        kachel = config.kachel_pruefen(dict(config.standard()["kacheln"][14], text="W" * 12))
        zeile = protocol.kachel_zeile(14, kachel)
        self.assertEqual(zeile, "K 14 14 373c4b 1 WWWWWWWWWWWW\n")
        self.assertLess(len(zeile), 63)

    def test_taste_aus_zeile(self):
        self.assertEqual(protocol.taste_aus_zeile("T 14"), 14)
        for muell in ["T 15", "T -1", "T", "X 1", "T a", ""]:
            self.assertIsNone(protocol.taste_aus_zeile(muell))


class Aktionen(unittest.TestCase):
    def test_reihenfolge_der_tasten(self):
        system = FalschesSystem()
        actions.ausfuehren({"aktion": "tasten", "wert": "Strg+Shift+Esc"}, system)
        self.assertEqual(system.log, [(17, True), (16, True), (27, True),
                                      (27, False), (16, False), (17, False)])

    def test_keine_haengende_taste_bei_fehler(self):
        system = FalschesSystem(fehler_bei=ord("S"))
        with self.assertRaises(OSError):
            actions.ausfuehren({"aktion": "tasten", "wert": "win+shift+s"}, system)
        self.assertEqual(system.log[-2:], [(16, False), (0x5B, False)])

    def test_alle_standardaktionen(self):
        system = FalschesSystem()
        for kachel in config.standard()["kacheln"]:
            self.assertTrue(actions.ausfuehren(kachel, system))


class Verbindung(unittest.TestCase):
    def test_verbinden_senden_druecken(self):
        deck, gedrueckt = FalschesDeck(), []
        werte = config.standard()
        link = device.DeviceLink(lambda: werte, gedrueckt.append,
                                 ports=lambda: [("COM9", "Test", 0x303A)],
                                 oeffnen=lambda name: deck)
        link.start()
        try:
            self.assertTrue(warte(lambda: "SPEICHERN" in deck.zeilen))
            self.assertTrue(link.status()["verbunden"])
            self.assertEqual(sum(z.startswith("K ") for z in deck.zeilen), 15)
            deck.ausgang += b"T 3\nquatsch\nT 99\n"
            self.assertTrue(warte(lambda: gedrueckt == [3]))
        finally:
            link.stop()
            link.join(3)
        self.assertTrue(deck.zu)

    def test_fremde_ports_werden_nicht_geoeffnet(self):
        link = device.DeviceLink(config.standard, print,
                                 ports=lambda: [("COM1", "", None), ("COM3", "CH343", 0x1A86)])
        self.assertEqual(link._kandidaten(), [])


class StummerLink:
    def __init__(self, *args):
        self.syncs = 0

    def status(self):
        return {"verbunden": False, "port": "", "fehler": ""}

    def sync(self):
        self.syncs += 1


class Oberflaeche(unittest.TestCase):
    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.system = FalschesSystem()
        self.app = App(Path(self.ordner.name), self.system, StummerLink)
        self.server = Server(0, "geheim", self.app)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.ordner.cleanup()

    def anfrage(self, pfad, daten=None, token="geheim", host=None):
        kopf = {"X-Token": token}
        if host:
            kopf["Host"] = host
        rumpf = None if daten is None else json.dumps(daten).encode()
        a = urllib.request.Request(f"http://127.0.0.1:{self.port}{pfad}", rumpf, kopf)
        direkt = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with direkt.open(a, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as fehler:
            return fehler.code, fehler.read()

    def test_ohne_schluessel_verboten(self):
        kachel = config.standard()["kacheln"][0]
        self.assertEqual(self.anfrage("/api/zustand", token="")[0], 403)
        self.assertEqual(self.anfrage("/api/testen", {"kachel": kachel}, token="falsch")[0], 403)
        self.assertEqual(self.system.log, [])

    def test_fremder_host_verboten(self):
        self.assertEqual(self.anfrage("/api/zustand", host="boese.example")[0], 403)
        self.assertEqual(self.anfrage("/", host="boese.example")[0], 403)

    def test_speichern(self):
        werte = config.standard()
        werte["kacheln"][0]["text"] = "Müsli"
        code, _ = self.anfrage("/api/speichern", {"einstellungen": werte})
        self.assertEqual(code, 200)
        self.assertEqual(config.laden(self.app.datei)[0]["kacheln"][0]["text"], "Muesli")
        self.assertEqual(self.app.link.syncs, 1)

    def test_falsche_eingabe_wird_abgelehnt(self):
        werte = config.standard()
        werte["kacheln"][2]["farbe"] = "rot"
        code, inhalt = self.anfrage("/api/speichern", {"einstellungen": werte})
        self.assertEqual(code, 400)
        self.assertIn("Kachel 3", json.loads(inhalt)["fehler"])
        self.assertFalse(self.app.datei.exists())

    def test_testen_fuehrt_aktion_aus(self):
        code, _ = self.anfrage("/api/testen", {"kachel": config.standard()["kacheln"][0]})
        self.assertEqual(code, 200)
        self.assertEqual(self.system.log, [("oeffnen", "https://www.google.com")])


class Selbsttest(unittest.TestCase):
    def test_selbsttest(self):
        try:
            import serial  # noqa: F401
        except ImportError:
            self.skipTest("pyserial ist nicht installiert")
        self.assertEqual(selbsttest(), 0)


if __name__ == "__main__":
    unittest.main()
