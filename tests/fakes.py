"""Attrappen für Tests ohne Internet: Netz, Claude, Instagram-Antworten, Bilder."""
from __future__ import annotations

import json
import urllib.parse

from netz import NetzFehler


def baue_jpeg(breite: int, hoehe: int, auffuellen: int = 0, kanaele: int = 3) -> bytes:
    """Baut eine minimale JPEG-Datei mit echtem Bildkopf (SOF0), ohne Bilddaten.

    kanaele 3 = Farbe, 1 = Graustufen (wie die Mastcam-Rohbilder)."""
    app0 = b"\xff\xe0" + (16).to_bytes(2, "big") + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    if kanaele == 3:
        komponenten = b"\x03" + b"\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    else:
        komponenten = b"\x01" + b"\x01\x11\x00"
    sof0 = (b"\xff\xc0" + (8 + len(komponenten)).to_bytes(2, "big") + b"\x08" + hoehe.to_bytes(2, "big")
            + breite.to_bytes(2, "big") + komponenten)
    return b"\xff\xd8" + app0 + sof0 + b"\x00" * auffuellen + b"\xff\xd9"


def feed_eintrag(nr: int, sol: int, kamera: str = "MAST_LEFT", thumb: bool = False,
                 sample: str = "subframe", endung: str = ".JPG") -> dict:
    imageid = f"BILD{nr:04d}"
    return {
        "id": nr, "imageid": imageid, "sol": sol, "instrument": kamera,
        "https_url": f"https://mars.nasa.gov/msl-raw-images/{sol}/{imageid}{endung}",
        "is_thumbnail": thumb, "date_taken": f"2026-12-{20 + (nr % 3):02d}T12:00:{nr % 60:02d}.000Z",
        "image_credit": "NASA/JPL-Caltech/MSSS" if kamera.startswith("MAST") or kamera == "MAHLI" else "NASA/JPL-Caltech",
        "extended": {"sample_type": "thumbnail" if thumb else sample},
    }


def feed_seite(eintraege: list[dict], mehr: bool, seite: int) -> dict:
    return {"items": eintraege, "more": mehr, "total": 999999, "page": seite, "per_page": 100}


class FakeNetz:
    """Antworten werden über Teilstrings der URL zugeordnet, in Reihenfolge der Eintragung."""

    def __init__(self):
        self.json_antworten: list[tuple[str, object]] = []
        self.post_antworten: list[tuple[str, object]] = []
        self.bilder: dict[str, object] = {}
        self.head_antworten: list[tuple[str, object]] = []
        self.gets: list[str] = []
        self.heads: list[str] = []
        self.posts: list[tuple[str, dict]] = []
        self.geheimnisse: list[str] = []

    def verberge(self, text: str) -> str:
        for g in self.geheimnisse:
            text = text.replace(g, "***")
        return text

    def bei_get(self, teil: str, antwort) -> None:
        self.json_antworten.append((teil, antwort))

    def bei_post(self, teil: str, antwort) -> None:
        self.post_antworten.append((teil, antwort))

    def bei_head(self, teil: str, antwort) -> None:
        """antwort: (status, kopfzeilen) oder eine Funktion url -> (status, kopfzeilen)."""
        self.head_antworten.append((teil, antwort))

    def head(self, url):
        self.heads.append(url)
        return self._finde(self.head_antworten, url)

    @staticmethod
    def _finde(liste, voll, *args):
        """Der längste passende Teilstring gewinnt (so trennt sich /media von /media_publish)."""
        treffer = [(teil, antwort) for teil, antwort in liste if teil in voll]
        if not treffer:
            raise NetzFehler(f"Testattrappe: unerwartete Anfrage {voll}")
        teil, antwort = max(treffer, key=lambda t: len(t[0]))
        ergebnis = antwort(voll, *args) if callable(antwort) else antwort
        if isinstance(ergebnis, Exception):
            raise ergebnis
        return ergebnis

    def get_json(self, url, parameter=None, kopf=None):
        voll = url + ("?" + urllib.parse.urlencode(parameter) if parameter else "")
        self.gets.append(voll)
        return self._finde(self.json_antworten, voll, parameter or {})

    def get_bytes(self, url):
        self.gets.append(url)
        if url not in self.bilder:
            raise NetzFehler(f"Testattrappe: kein Bild für {url}", status=404)
        inhalt = self.bilder[url]
        if isinstance(inhalt, Exception):
            raise inhalt
        if isinstance(inhalt, tuple):
            return inhalt
        return inhalt, "image/jpeg"

    def post_form(self, url, daten):
        self.posts.append((url, dict(daten)))
        return self._finde(self.post_antworten, url, dict(daten))

    def post_json(self, url, daten, kopf=None):
        self.posts.append((url, dict(daten)))
        return self._finde(self.post_antworten, url, dict(daten))


class _Block:
    def __init__(self, text):
        self.type = "text"
        self.text = text


class _Antwort:
    def __init__(self, inhalt, stop_reason="end_turn"):
        self.content = inhalt
        self.stop_reason = stop_reason


class FakeClaude:
    """Attrappe für anthropic.Anthropic(): gibt eine feste JSON-Antwort zurück."""

    def __init__(self, antwort: dict | None = None, fehler: Exception | None = None,
                 stop_reason: str = "end_turn", roh: str | None = None, antworten: list | None = None):
        """antworten: Liste von Antworten (dict oder Exception), die der Reihe nach verbraucht werden;
        danach gilt wieder antwort."""
        self.antwort = antwort
        self.fehler = fehler
        self.stop_reason = stop_reason
        self.roh = roh
        self.antworten = list(antworten or [])
        self.aufrufe: list[dict] = []
        self.messages = self

    def create(self, **kwargs):
        self.aufrufe.append(kwargs)
        if self.antworten:
            naechste = self.antworten.pop(0)
            if isinstance(naechste, Exception):
                raise naechste
            return _Antwort([_Block(json.dumps(naechste, ensure_ascii=False))], self.stop_reason)
        if self.fehler:
            raise self.fehler
        text = self.roh if self.roh is not None else json.dumps(self.antwort, ensure_ascii=False)
        return _Antwort([_Block(text)], self.stop_reason)


class FakeGitHub:
    def __init__(self):
        self.issues: list[tuple[str, str]] = []
        self.bereit = True

    def issue_erstellen(self, titel, text):
        self.issues.append((titel, text))
        return f"https://github.com/test/test/issues/{len(self.issues)}"


class Ergebnis:
    def __init__(self, returncode=0, stderr="", stdout=""):
        self.returncode = returncode
        self.stderr = stderr
        self.stdout = stdout


class FakeAusfuehren:
    """Ersatz für subprocess.run; merkt sich jeden Aufruf. Ein optionaler handler(befehl, kwargs)
    darf ein Ergebnis zurückgeben (oder None für das Standardergebnis)."""

    def __init__(self, returncode: int = 0, stderr: str = "", stdout: str = "", handler=None):
        self.returncode = returncode
        self.stderr = stderr
        self.stdout = stdout
        self.handler = handler
        self.aufrufe: list[dict] = []

    def __call__(self, befehl, **kwargs):
        self.aufrufe.append({"befehl": list(befehl), **kwargs})
        if self.handler:
            ergebnis = self.handler(list(befehl), kwargs)
            if ergebnis is not None:
                return ergebnis
        return Ergebnis(self.returncode, self.stderr, self.stdout)

    def befehle(self, programm: str) -> list[list[str]]:
        return [a["befehl"] for a in self.aufrufe if a["befehl"] and a["befehl"][0] == programm]


GUTE_BILDWERTE = {"SATAVG": 20.0, "YAVG": 130.0, "YLOW": 110.0, "YHIGH": 160.0}


def werkzeug_attrappe(audio_dauer: float = 20.0, ffmpeg_code: int = 0, git_fehler_bei: str | None = None,
                      bildwerte=None, ffmpeg_fehler_bei: str | None = None) -> FakeAusfuehren:
    """Tut so, als gäbe es ffmpeg, ffprobe, git und gh: ffmpeg schreibt die Ausgabedatei
    (Video, Bayer-Raster oder entwickeltes Farbbild) oder liefert Bildwerte (signalstats),
    ffprobe meldet eine Dauer, git und gh gelingen (außer git_fehler_bei nennt einen Unterbefehl).
    bildwerte: dict oder Funktion(eingabedatei) -> dict mit SATAVG/YAVG/YHIGH; Standard: gutes Bild.
    ffmpeg_fehler_bei: Text im Befehl (z. B. ".mp4"); nur dann greift ffmpeg_code."""
    def handler(befehl, kwargs):
        if befehl[0] == "ffprobe":
            return Ergebnis(0, "", json.dumps({"format": {"duration": str(audio_dauer)}}))
        if befehl[0] == "ffmpeg":
            text = " ".join(befehl)
            if "signalstats" in text:
                eingabe = befehl[befehl.index("-i") + 1]
                extra = bildwerte(eingabe) if callable(bildwerte) else (bildwerte or {})
                werte = {**GUTE_BILDWERTE, **extra}
                return Ergebnis(0, "", "frame:0    pts:0       pts_time:0\n"
                                + "".join(f"lavfi.signalstats.{k}={v}\n" for k, v in werte.items()))
            if ffmpeg_code and (ffmpeg_fehler_bei is None or ffmpeg_fehler_bei in text):
                return Ergebnis(ffmpeg_code, "ffmpeg: Testfehler")
            ausgabe = befehl[-1]
            if "-pix_fmt gray" in text:
                inhalt = b"\x80" * 64                                  # Bayer-Raster
            elif "bayer_rggb8" in text:
                breite, hoehe = befehl[befehl.index("-s") + 1].split("x")
                inhalt = baue_jpeg(int(breite), int(hoehe))           # entwickeltes Farbbild
            elif ausgabe.endswith(".jpg"):
                eingabe = befehl[befehl.index("-i") + 1]              # Look oder Vorschau: Bild durchreichen
                with open(eingabe, "rb") as datei:
                    inhalt = datei.read()
            else:
                inhalt = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 2000   # Video
            with open(ausgabe, "wb") as datei:
                datei.write(inhalt)
            return Ergebnis(0)
        if befehl[0] == "git":
            unter = befehl[3] if len(befehl) > 3 and befehl[1] == "-C" else befehl[1]
            if git_fehler_bei and unter == git_fehler_bei:
                return Ergebnis(1, f"fatal: {unter} fehlgeschlagen")
            return Ergebnis(0)
        return None
    return FakeAusfuehren(handler=handler)


def instagram_fehler(code: int, meldung: str, status: int = 400) -> NetzFehler:
    return NetzFehler(f"HTTP {status}: {meldung}", status=status,
                      antwort={"error": {"message": meldung, "type": "OAuthException", "code": code}})
