"""Farbe: Mastcam-Rohbilder entwickeln und Bilder vermessen. Beides mit ffmpeg.

Geprüft am 22.12.2026: Der NASA-Feed liefert von den beiden Mastcam-Kameras seit
Jahren fast nur Rohbilder (Kennung ...C00_DXXX). Das sind Graustufen-JPEGs, in
denen noch das Bayer-Raster des Farbsensors steckt: Jeder Bildpunkt kennt nur
Rot, Grün oder Blau. ffmpeg kann so ein Raster als "bayer_rggb8" lesen und
daraus das Farbbild rechnen ("Demosaicing"). Mit diesem Muster stimmt die
Farbe: Mars kommt orange-braun, der Himmel hell beige; mit den drei anderen
Mustern würde er violett oder blau. Die feinen Rasterfarben, die die
JPEG-Kompression hinterlässt, glättet der Filter chromanr.

Die Armkamera MAHLI liefert fertige Farbbilder (3 Kanäle). Ihre
Schwarz-Weiß-Bilder (Kennung ...S00) sind Hilfsbilder und werden verworfen.

Außerdem misst dieses Modul jedes Bild (Helligkeit, Farbsättigung, beide
Bildhälften), damit graue Kalibrierbilder, Himmelsflächen und Vignetten gar
nicht erst zu Claude gelangen. Die Schwellen stammen aus Messungen an echten
Bildern vom 22.12.2026.
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

FFMPEG = "ffmpeg"
BAYER_MUSTER = "bayer_rggb8"
GLAETTUNG = "chromanr=thres=40:sizew=5:sizeh=5"
JPEG_QUALITAET = "2"                 # 1 = beste, 31 = schlechteste

MIN_HELLIGKEIT = 30.0    # YAVG (0-255); echte Fotos liegen bei 110-150
MIN_SAETTIGUNG = 8.0     # SATAVG; graue Kalibrier- und Himmelsbilder bei 0-5, echte Fotos bei 18-28
MIN_HAELFTE = 40.0       # YHIGH je Bildhälfte; bei Vignetten ist eine Hälfte fast schwarz (etwa 20)


class FarbFehler(Exception):
    """ffmpeg konnte das Bild nicht entwickeln oder nicht messen."""


def _lauf(befehl: list[str], ausfuehren):
    ergebnis = ausfuehren(befehl, capture_output=True, text=True)
    if ergebnis.returncode != 0:
        raise FarbFehler(f"ffmpeg: {(ergebnis.stderr or '').strip()[-300:] or 'unbekannter Fehler'}")
    return ergebnis


def entwickle(daten: bytes, breite: int, hoehe: int, ausfuehren=subprocess.run) -> bytes:
    """Macht aus einem Mastcam-Rohbild (Graustufen mit Bayer-Raster) ein Farb-JPEG."""
    with tempfile.TemporaryDirectory(prefix="marstagebuch-farbe-") as ordner:
        roh, raster, farbe = Path(ordner) / "roh.jpg", Path(ordner) / "roh.raw", Path(ordner) / "farbe.jpg"
        roh.write_bytes(daten)
        _lauf([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(roh),
               "-f", "rawvideo", "-pix_fmt", "gray", str(raster)], ausfuehren)
        if not raster.is_file() or raster.stat().st_size == 0:
            raise FarbFehler("ffmpeg hat kein Raster geschrieben")
        _lauf([FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", BAYER_MUSTER, "-s", f"{breite}x{hoehe}", "-i", str(raster),
               "-frames:v", "1", "-vf", GLAETTUNG, "-q:v", JPEG_QUALITAET, str(farbe)], ausfuehren)
        if not farbe.is_file() or farbe.stat().st_size == 0:
            raise FarbFehler("ffmpeg hat kein Farbbild geschrieben")
        return farbe.read_bytes()


def _werte(pfad: Path, ausschnitt: str, ausfuehren) -> dict[str, float]:
    filter_text = (ausschnitt + "," if ausschnitt else "") + "signalstats,metadata=print:file=-"
    ergebnis = _lauf([FFMPEG, "-hide_banner", "-loglevel", "error", "-i", str(pfad),
                      "-vf", filter_text, "-f", "null", "-"], ausfuehren)
    werte: dict[str, float] = {}
    for zeile in (ergebnis.stdout or "").splitlines():
        if zeile.startswith("lavfi.signalstats.") and "=" in zeile:
            name, wert = zeile[len("lavfi.signalstats."):].split("=", 1)
            try:
                werte[name.strip()] = float(wert)
            except ValueError:
                pass
    if "YAVG" not in werte:
        raise FarbFehler("ffmpeg hat keine Bildwerte geliefert")
    return werte


def bildwerte(daten: bytes, ausfuehren=subprocess.run) -> dict[str, float]:
    """Helligkeit und Farbsättigung des ganzen Bildes, Helligkeit der hellsten Stellen je Hälfte."""
    with tempfile.TemporaryDirectory(prefix="marstagebuch-mess-") as ordner:
        pfad = Path(ordner) / "bild.jpg"
        pfad.write_bytes(daten)
        ganz = _werte(pfad, "", ausfuehren)
        links = _werte(pfad, "crop=iw/2:ih:0:0", ausfuehren)
        rechts = _werte(pfad, "crop=iw/2:ih:iw/2:0", ausfuehren)
    return {
        "helligkeit": ganz["YAVG"],
        "saettigung": ganz.get("SATAVG", 0.0),
        "links_hell": links.get("YHIGH", 0.0),
        "rechts_hell": rechts.get("YHIGH", 0.0),
    }


def pruefe_werte(werte: dict[str, float]) -> str | None:
    """Gibt den Ablehnungsgrund zurück oder None."""
    if werte["helligkeit"] < MIN_HELLIGKEIT:
        return f"zu dunkel (Helligkeit {werte['helligkeit']:.0f})"
    if werte["saettigung"] < MIN_SAETTIGUNG:
        return f"fast farblos (Sättigung {werte['saettigung']:.1f}), wohl Kalibrier- oder Himmelsbild"
    if min(werte["links_hell"], werte["rechts_hell"]) < MIN_HAELFTE:
        return "eine Bildhälfte fast schwarz (Vignette)"
    return None
