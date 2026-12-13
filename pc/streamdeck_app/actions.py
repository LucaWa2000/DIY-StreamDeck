"""Fuehrt die Aktion einer Kachel unter Windows aus."""
import os
import sys
import uuid

_TASTEN = {
    "ctrl": 0x11, "strg": 0x11, "shift": 0x10, "umschalt": 0x10, "alt": 0x12,
    "win": 0x5B, "enter": 0x0D, "eingabe": 0x0D, "esc": 0x1B, "tab": 0x09,
    "space": 0x20, "leertaste": 0x20, "backspace": 0x08, "delete": 0x2E, "entf": 0x2E,
    "insert": 0x2D, "einfg": 0x2D, "home": 0x24, "pos1": 0x24, "end": 0x23, "ende": 0x23,
    "pageup": 0x21, "bildauf": 0x21, "pagedown": 0x22, "bildab": 0x22,
    "left": 0x25, "links": 0x25, "up": 0x26, "hoch": 0x26,
    "right": 0x27, "rechts": 0x27, "down": 0x28, "runter": 0x28,
    "printscreen": 0x2C, "druck": 0x2C,
}
_TASTEN.update({c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"})
_TASTEN.update({f"f{n}": 0x6F + n for n in range(1, 25)})

_MEDIEN_VK = {"weiter": 0xB0, "vorher": 0xB1, "play_pause": 0xB3,
              "stumm": 0xAD, "leiser": 0xAE, "lauter": 0xAF}

# Tasten, die Windows als "erweiterte Taste" erwartet
_ERWEITERT = {0x5B, 0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x2C,
              *_MEDIEN_VK.values()}


def tasten_parsen(text):
    """'strg+shift+esc' -> [0x11, 0x10, 0x1B]"""
    namen = [t.strip().lower() for t in str(text).split("+")]
    codes = []
    for name in namen:
        if name not in _TASTEN:
            raise ValueError(f"Unbekannte Taste: „{name}“")
        codes.append(_TASTEN[name])
    if len(codes) > 5:
        raise ValueError("Höchstens 5 Tasten gleichzeitig")
    if codes == [0x5B, ord("L")]:
        raise ValueError("Win+L geht aus Programmen nicht. Nimm die Aktion „PC sperren“")
    return codes


def _druecken(system, codes):
    gedrueckt = []
    try:
        for code in codes:
            system.taste(code, True)
            gedrueckt.append(code)
    finally:
        for code in reversed(gedrueckt):   # nie eine Taste haengen lassen
            system.taste(code, False)


def ausfuehren(kachel, system):
    """Gibt einen kurzen Text fuer die Oberflaeche zurueck."""
    aktion, wert = kachel["aktion"], kachel["wert"]
    if aktion == "nichts":
        return "Keine Aktion belegt"
    if aktion in ("link", "programm"):
        ziel = wert.strip().strip('"')
        system.oeffnen(ziel)
        return f"Geöffnet: {ziel}"
    if aktion == "tasten":
        _druecken(system, tasten_parsen(wert))
        return f"Tasten gesendet: {wert}"
    if aktion == "medien":
        _druecken(system, [_MEDIEN_VK[wert]])
        return "Medientaste gesendet"
    if aktion == "sperren":
        system.sperren()
        return "PC gesperrt"
    if aktion == "mikro":
        return "Mikrofon AUS" if system.mikro_umschalten() else "Mikrofon AN"
    raise ValueError("Unbekannte Aktion")


class WindowsSystem:
    def _nur_windows(self):
        if sys.platform != "win32":
            raise OSError("Aktionen funktionieren nur unter Windows")

    def oeffnen(self, ziel):
        self._nur_windows()
        os.startfile(os.path.expandvars(ziel))

    def taste(self, code, runter):
        self._nur_windows()
        import ctypes
        user32 = ctypes.windll.user32
        flags = (1 if code in _ERWEITERT else 0) | (0 if runter else 2)
        user32.keybd_event(code, user32.MapVirtualKeyW(code, 0), flags, 0)

    def sperren(self):
        self._nur_windows()
        import ctypes
        if not ctypes.windll.user32.LockWorkStation():
            raise OSError("Windows hat das Sperren abgelehnt")

    def mikro_umschalten(self):
        """Schaltet das Standard-Mikrofon stumm bzw. an (Windows Core Audio)."""
        self._nur_windows()
        import ctypes
        from ctypes import POINTER, byref, c_int, c_void_p

        class GUID(ctypes.Structure):
            _fields_ = [("daten", ctypes.c_ubyte * 16)]

        def guid(text):
            return GUID.from_buffer_copy(uuid.UUID(text).bytes_le)

        def methode(objekt, index, *typen):
            tabelle = ctypes.cast(objekt, POINTER(POINTER(c_void_p))).contents
            funktion = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *typen)(tabelle[index])
            return lambda *werte: funktion(objekt, *werte)

        def freigeben(objekt):
            if objekt:
                tabelle = ctypes.cast(objekt, POINTER(POINTER(c_void_p))).contents
                ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(tabelle[2])(objekt)

        ole32 = ctypes.windll.ole32
        gestartet = ole32.CoInitialize(None) >= 0
        aufzaehler, geraet, regler = c_void_p(), c_void_p(), c_void_p()
        try:
            ctypes.oledll.ole32.CoCreateInstance(
                byref(guid("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 23,
                byref(guid("A95664D2-9614-4F35-A746-DE8DB63617E6")), byref(aufzaehler))
            # GetDefaultAudioEndpoint(Aufnahme, Konsole)
            methode(aufzaehler, 4, c_int, c_int, POINTER(c_void_p))(1, 0, byref(geraet))
            # IMMDevice.Activate(IAudioEndpointVolume)
            methode(geraet, 3, POINTER(GUID), ctypes.c_ulong, c_void_p, POINTER(c_void_p))(
                byref(guid("5CDF2C82-841E-4546-9722-0CF74078229A")), 23, None, byref(regler))
            stumm = c_int()
            methode(regler, 15, POINTER(c_int))(byref(stumm))      # GetMute
            neu = 0 if stumm.value else 1
            methode(regler, 14, c_int, c_void_p)(neu, None)        # SetMute
            return bool(neu)
        finally:
            for objekt in (regler, geraet, aufzaehler):
                freigeben(objekt)
            if gestartet:
                ole32.CoUninitialize()
