"""Sucht das Display am USB, haelt die Verbindung und meldet Tastendruecke."""
import threading
import time

from . import protocol

ESPRESSIF_VID = 0x303A


def alle_ports():
    """Liste aus (name, beschreibung, vid)."""
    from serial.tools import list_ports
    return [(p.device, p.description or "", p.vid) for p in list_ports.comports()]


class SerialPort:
    def __init__(self, name):
        import serial
        self._s = serial.Serial(name, 115200, timeout=0.1, write_timeout=2)

    def read(self):
        return self._s.read(self._s.in_waiting or 1)

    def write(self, daten):
        self._s.write(daten)

    def close(self):
        self._s.close()


class DeviceLink(threading.Thread):
    PING_ALLE = 2.0
    STILLE_MAX = 7.0
    HALLO_WARTEN = 2.5

    def __init__(self, einstellungen, bei_taste, ports=alle_ports, oeffnen=SerialPort):
        super().__init__(daemon=True)
        self._einstellungen = einstellungen   # Funktion -> aktuelle Einstellungen
        self._bei_taste = bei_taste
        self._ports = ports
        self._oeffnen = oeffnen
        self._ende = threading.Event()
        self._neu_senden = threading.Event()
        self.verbunden = False
        self.port = ""
        self.fehler = ""

    def status(self):
        return {"verbunden": self.verbunden, "port": self.port, "fehler": self.fehler}

    def sync(self):
        self._neu_senden.set()

    def stop(self):
        self._ende.set()

    def _kandidaten(self):
        wunsch = self._einstellungen()["port"]
        if wunsch:
            return [wunsch]
        return [name for name, _, vid in self._ports() if vid == ESPRESSIF_VID]

    def run(self):
        while not self._ende.is_set():
            try:
                kandidaten = self._kandidaten()
            except Exception as fehler:          # Programm soll weiterlaufen
                self.fehler = f"Ports konnten nicht gelesen werden: {fehler}"
                kandidaten = []
            for name in kandidaten:
                if self._ende.is_set():
                    break
                try:
                    self._sitzung(name)
                except Exception as fehler:      # z. B. Kabel gezogen, Port belegt
                    self.fehler = f"{name}: {fehler}"
                finally:
                    self.verbunden = False
                    self.port = ""
            self._ende.wait(1.0)

    def _sitzung(self, name):
        wunsch = self._einstellungen()["port"]
        verbindung = self._oeffnen(name)
        puffer = b""
        start = time.monotonic()
        letzte_antwort = start
        letzter_ping = 0.0
        try:
            while not self._ende.is_set():
                if self._einstellungen()["port"] != wunsch:
                    return
                jetzt = time.monotonic()
                abstand = self.PING_ALLE if self.verbunden else 0.3
                if jetzt - letzter_ping >= abstand:
                    verbindung.write(protocol.HALLO.encode("ascii"))
                    letzter_ping = jetzt
                if self.verbunden and self._neu_senden.is_set():
                    self._neu_senden.clear()
                    self._sende_belegung(verbindung)

                puffer += verbindung.read()
                while b"\n" in puffer:
                    roh, puffer = puffer.split(b"\n", 1)
                    zeile = roh.decode("ascii", "replace").strip()
                    if zeile == protocol.ANTWORT_HALLO:
                        letzte_antwort = time.monotonic()
                        if not self.verbunden:
                            self.verbunden, self.port, self.fehler = True, name, ""
                            self._neu_senden.set()
                    elif self.verbunden:
                        nummer = protocol.taste_aus_zeile(zeile)
                        if nummer is not None:
                            self._bei_taste(nummer)
                if len(puffer) > 4096:
                    puffer = b""

                jetzt = time.monotonic()
                if not self.verbunden and jetzt - start > self.HALLO_WARTEN:
                    self.fehler = f"{name}: keine Antwort vom Stream Deck"
                    return
                if self.verbunden and jetzt - letzte_antwort > self.STILLE_MAX:
                    self.fehler = f"{name}: Verbindung verloren"
                    return
        finally:
            verbindung.close()

    def _sende_belegung(self, verbindung):
        for nummer, kachel in enumerate(self._einstellungen()["kacheln"]):
            verbindung.write(protocol.kachel_zeile(nummer, kachel).encode("ascii"))
        verbindung.write(protocol.SPEICHERN.encode("ascii"))
