"""Lokale Oberflaeche. Nur 127.0.0.1 und nur mit geheimem Schluessel."""
import hmac
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SEITE = Path(__file__).parent / "web" / "index.html"
CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
       "img-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
       "frame-ancestors 'none'")


class Server(ThreadingHTTPServer):
    # Unter Windows duerften sonst zwei Programme denselben Port belegen
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, port, token, app):
        self.token = token
        self.app = app
        super().__init__(("127.0.0.1", port), Handler)


class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *args):
        pass

    def _antwort(self, code, inhalt, art="application/json; charset=utf-8"):
        if not isinstance(inhalt, bytes):
            inhalt = json.dumps(inhalt).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", art)
        self.send_header("Content-Length", str(len(inhalt)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        self.wfile.write(inhalt)

    def _host_ok(self):
        # Schutz gegen "DNS-Rebinding" durch fremde Webseiten
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _schluessel_ok(self):
        gesendet = self.headers.get("X-Token", "")
        return hmac.compare_digest(gesendet.encode("utf-8", "replace"),
                                   self.server.token.encode("ascii"))

    def do_GET(self):
        if not self._host_ok():
            return self._antwort(403, {"fehler": "Nicht erlaubt"})
        if self.path == "/":
            return self._antwort(200, SEITE.read_bytes(), "text/html; charset=utf-8")
        if not self._schluessel_ok():
            return self._antwort(403, {"fehler": "Nicht erlaubt"})
        if self.path == "/api/zustand":
            return self._antwort(200, self.server.app.zustand())
        return self._antwort(404, {"fehler": "Nicht gefunden"})

    def do_POST(self):
        if not (self._host_ok() and self._schluessel_ok()):
            return self._antwort(403, {"fehler": "Nicht erlaubt"})
        try:
            laenge = int(self.headers.get("Content-Length", "0"))
            if not 0 <= laenge <= 65536:
                raise ValueError("Anfrage ist zu gross")
            daten = json.loads(self.rfile.read(laenge) or b"{}")
            if not isinstance(daten, dict):
                raise ValueError("Ungueltige Anfrage")
            app = self.server.app
            wege = {"/api/speichern": app.speichern, "/api/testen": app.testen,
                    "/api/durchsuchen": app.durchsuchen, "/api/autostart": app.autostart,
                    "/api/beenden": app.beenden}
            if self.path not in wege:
                return self._antwort(404, {"fehler": "Nicht gefunden"})
            self._antwort(200, wege[self.path](daten))
            if self.path == "/api/beenden":
                threading.Thread(target=self.server.shutdown, daemon=True).start()
        except ValueError as fehler:
            self._antwort(400, {"fehler": str(fehler)})
        except Exception as fehler:       # Meldung in der Oberflaeche anzeigen
            logging.warning("Fehler in der Oberflaeche: %r", fehler)
            self._antwort(500, {"fehler": str(fehler)})
