"""Programmstart, gemeinsame Logik, Autostart."""
import argparse
import json
import logging
import os
import queue
import secrets
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

from . import VERSION, actions, config, device
from .server import SEITE, Server

PORT = 47615
AUTOSTART_NAME = "DIYStreamDeck"
AUTOSTART_PFAD = r"Software\Microsoft\Windows\CurrentVersion\Run"


class App:
    def __init__(self, ordner, system=None, link_klasse=device.DeviceLink):
        self.datei = ordner / "belegung.json"
        self.einstellungen, hinweis = config.laden(self.datei)
        self.system = system or actions.WindowsSystem()
        self.meldung = {"text": hinweis, "zeit": time.time() if hinweis else 0}
        self._sperre = threading.Lock()
        self._warteschlange = queue.Queue(maxsize=50)
        self.link = link_klasse(lambda: self.einstellungen, self.taste)
        threading.Thread(target=self._arbeiten, daemon=True).start()

    # ---- Tastendruecke vom Display ----
    def taste(self, nummer):
        try:
            self._warteschlange.put_nowait(self.einstellungen["kacheln"][nummer])
        except queue.Full:
            pass

    def _arbeiten(self):
        while True:
            self._ausfuehren(self._warteschlange.get())

    def _ausfuehren(self, kachel):
        try:
            ok, text = True, actions.ausfuehren(kachel, self.system)
        except Exception as fehler:
            ok, text = False, f"{kachel['text'] or 'Kachel'}: {fehler}"
            logging.warning(text)
        self.meldung = {"text": text, "zeit": time.time()}
        return {"ok": ok, "meldung": text}

    # ---- Funktionen fuer die Oberflaeche ----
    def zustand(self):
        try:
            ports = [{"name": n, "info": i} for n, i, _ in device.alle_ports()]
        except Exception:
            ports = []
        return {"version": VERSION, "einstellungen": self.einstellungen,
                "geraet": self.link.status(), "ports": ports, "meldung": self.meldung,
                "autostart": autostart_status(), "windows": sys.platform == "win32"}

    def speichern(self, daten):
        neu = config.pruefen(daten.get("einstellungen"))
        with self._sperre:
            config.speichern(self.datei, neu)
            self.einstellungen = neu
        self.link.sync()
        return {"ok": True, "einstellungen": neu}

    def testen(self, daten):
        return self._ausfuehren(config.kachel_pruefen(daten.get("kachel")))

    def durchsuchen(self, daten):
        return {"pfad": datei_waehlen()}

    def autostart(self, daten):
        autostart_setzen(bool(daten.get("aktiv")))
        return autostart_status()

    def beenden(self, daten):
        return {"ok": True}


def datei_waehlen():
    """Windows-Dateidialog ueber PowerShell."""
    if sys.platform != "win32":
        raise ValueError("Durchsuchen geht nur unter Windows")
    skript = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
        "Add-Type -AssemblyName System.Windows.Forms;"
        "$f=New-Object System.Windows.Forms.Form -Property @{TopMost=$true};"
        "$d=New-Object System.Windows.Forms.OpenFileDialog;"
        "$d.DereferenceLinks=$false;"
        "if($d.ShowDialog($f) -eq 'OK'){$d.FileName}")
    try:
        ergebnis = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", skript],
            capture_output=True, timeout=300, stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        return ""
    return ergebnis.stdout.decode("utf-8-sig", "replace").strip()


def autostart_status():
    moeglich = sys.platform == "win32" and getattr(sys, "frozen", False)
    aktiv = False
    if moeglich:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_PFAD) as schluessel:
                wert, _ = winreg.QueryValueEx(schluessel, AUTOSTART_NAME)
                aktiv = sys.executable.lower() in wert.lower()
        except OSError:
            pass
    return {"moeglich": bool(moeglich), "aktiv": aktiv}


def autostart_setzen(an):
    if not autostart_status()["moeglich"]:
        raise ValueError("Autostart geht nur mit der Windows-EXE")
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, AUTOSTART_PFAD) as schluessel:
        if an:
            winreg.SetValueEx(schluessel, AUTOSTART_NAME, 0, winreg.REG_SZ,
                              f'"{sys.executable}" --hintergrund')
        else:
            try:
                winreg.DeleteValue(schluessel, AUTOSTART_NAME)
            except FileNotFoundError:
                pass


def oberflaeche_oeffnen(url):
    """Am liebsten als eigenes Fenster mit Edge, sonst im Standardbrowser."""
    if sys.platform == "win32":
        for variable in ("ProgramFiles(x86)", "ProgramFiles"):
            edge = os.path.join(os.environ.get(variable, ""),
                                "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.isfile(edge):
                subprocess.Popen([edge, f"--app={url}"])
                return
    webbrowser.open(url)


def _anfrage(port, token, pfad, host="127.0.0.1"):
    anfrage = urllib.request.Request(f"http://{host}:{port}{pfad}",
                                     headers={"X-Token": token})
    direkt = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with direkt.open(anfrage, timeout=5) as antwort:
        return antwort.read()


def laufende_instanz(info_datei):
    try:
        info = json.loads(info_datei.read_text(encoding="utf-8"))
        _anfrage(info["port"], info["token"], "/api/zustand")
        return f"http://127.0.0.1:{info['port']}/#{info['token']}"
    except Exception:
        return None


def selbsttest():
    """Wird beim EXE-Bau auf GitHub ausgefuehrt."""
    import tempfile
    from pathlib import Path
    from serial.tools import list_ports   # ist pyserial in der EXE enthalten?
    list_ports.comports()
    with tempfile.TemporaryDirectory() as ordner:
        app = App(Path(ordner))
        server = Server(0, "selbsttest", app)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            port = server.server_address[1]
            assert b"DIY Stream Deck" in _anfrage(port, "", "/")
            zustand = json.loads(_anfrage(port, "selbsttest", "/api/zustand"))
            assert len(zustand["einstellungen"]["kacheln"]) == 15
            assert SEITE.is_file()
        finally:
            server.shutdown()
            server.server_close()
    return 0


def main(argumente=None):
    parser = argparse.ArgumentParser(description="DIY Stream Deck")
    parser.add_argument("--hintergrund", action="store_true", help="ohne Fenster starten")
    parser.add_argument("--kein-browser", action="store_true", help="nur die Adresse ausgeben")
    parser.add_argument("--selbsttest", action="store_true")
    optionen = parser.parse_args(argumente)

    if optionen.selbsttest:
        try:
            return selbsttest()
        except Exception as fehler:
            if sys.stderr:
                print(f"Selbsttest fehlgeschlagen: {fehler!r}", file=sys.stderr)
            return 1

    ordner = config.datenordner()
    logging.basicConfig(filename=ordner / "protokoll.log", level=logging.WARNING,
                        format="%(asctime)s %(message)s")
    info_datei = ordner / "laeuft.json"
    token = secrets.token_urlsafe(24)

    url = laufende_instanz(info_datei)
    if url:                                   # laeuft schon: nur Fenster zeigen
        if not optionen.hintergrund:
            oberflaeche_oeffnen(url)
        return 0

    app = App(ordner)
    try:
        server = Server(PORT, token, app)
    except OSError:
        server = Server(0, token, app)        # Port von anderem Programm belegt
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/#{token}"
    info_datei.write_text(json.dumps({"port": port, "token": token}), encoding="utf-8")
    app.link.start()
    if optionen.kein_browser:
        print(url, flush=True)
    elif not optionen.hintergrund:
        oberflaeche_oeffnen(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.link.stop()
        server.server_close()
        info_datei.unlink(missing_ok=True)
    return 0
