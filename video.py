"""Aus dem Foto wird ein Reel: 1080x1920, 12 Sekunden, langsamer Zoom, H.264/AAC.

Das Foto bleibt vollständig sichtbar (nichts wird abgeschnitten); die Ränder
oben und unten füllt eine unscharfe, abgedunkelte Kopie des Fotos. Musik wird
sanft ein- und ausgeblendet, darunter liegt leise der Marswind. Alles mit ffmpeg.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path

BREITE, HOEHE = 1080, 1920
DAUER = 12                 # Sekunden
FPS = 25
ZOOM = 0.08                # 8 % Vergrößerung über die ganze Dauer
RAND = 0.92                # das Foto nutzt höchstens 92 % der Fläche, damit der Zoom nichts abschneidet
UNSCHAERFE = 40
BLENDE = 2.0               # Sekunden Ein-/Ausblenden
UEBERGANG = 1.0            # Sekunden Überblendung beim Schleifen
MUSIK_LAUTSTAERKE = 0.8
WIND_LAUTSTAERKE = 0.2
FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"


class VideoFehler(Exception):
    """ffmpeg fehlt oder ist gescheitert."""


def ffmpeg_vorhanden() -> bool:
    return shutil.which(FFMPEG) is not None


def audio_dauer(pfad: Path, ausfuehren=subprocess.run) -> float | None:
    """Länge einer Audiodatei in Sekunden über ffprobe; None, wenn unbekannt."""
    try:
        ergebnis = ausfuehren([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                               "-of", "json", str(pfad)], capture_output=True, text=True, timeout=60)
        return float(json.loads(ergebnis.stdout)["format"]["duration"])
    except Exception:
        return None


def schleife(eingang: str, dauer: float | None, ausgang: str) -> str:
    """Filter, der eine kurze Aufnahme mit weichen Überblendungen so oft wiederholt,
    dass sie das Video füllt. Lange Aufnahmen werden nur durchgereicht."""
    if dauer is None or dauer >= DAUER + UEBERGANG:
        return f"[{eingang}]anull[{ausgang}]"
    ueberlappung = min(UEBERGANG, max(dauer / 3, 0.1))
    kopien = min(40, math.ceil((DAUER + ueberlappung) / max(dauer - ueberlappung, 0.1)) + 1)
    teile = "".join(f"[{eingang}k{i}]" for i in range(kopien))
    filter_text = f"[{eingang}]asplit={kopien}{teile}"
    vorher = f"{eingang}k0"
    for i in range(1, kopien):
        ziel = ausgang if i == kopien - 1 else f"{eingang}x{i}"
        filter_text += f";[{vorher}][{eingang}k{i}]acrossfade=d={ueberlappung:.2f}:c1=tri:c2=tri[{ziel}]"
        vorher = ziel
    return filter_text


def _tonspur(index: int, name: str, dauer: float | None, lautstaerke: float) -> str:
    """Audio-Eingang Nr. index: auf 48 kHz Stereo bringen, schleifen, zuschneiden, blenden."""
    return (f"[{index}:a]aformat=sample_rates=48000:channel_layouts=stereo[{name}0];"
            f"{schleife(name + '0', dauer, name + '1')};"
            f"[{name}1]atrim=0:{DAUER},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={BLENDE},afade=t=out:st={DAUER - BLENDE}:d={BLENDE},"
            f"volume={lautstaerke}[{name}]")


def baue_befehl(foto: Path, breite: int, hoehe: int, ausgabe: Path,
                musik: Path | None = None, musik_dauer: float | None = None,
                wind: Path | None = None, wind_dauer: float | None = None) -> list[str]:
    """Stellt den ffmpeg-Aufruf zusammen (ohne ihn auszuführen)."""
    innen_b, innen_h = int(BREITE * RAND), int(HOEHE * RAND)
    befehl = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(foto)]
    eingaenge = 1
    filter_teile = [
        "[0:v]split=2[hg][vg]",
        f"[hg]scale={BREITE}:{HOEHE}:force_original_aspect_ratio=increase,crop={BREITE}:{HOEHE},"
        f"gblur=sigma={UNSCHAERFE},eq=brightness=-0.08[hgb]",
        f"[vg]scale={innen_b}:{innen_h}:force_original_aspect_ratio=decrease[vgs]",
        "[hgb][vgs]overlay=(W-w)/2:(H-h)/2[komp]",
        f"[komp]scale={BREITE * 2}:{HOEHE * 2},"
        f"zoompan=z='1+{ZOOM}*on/{DAUER * FPS - 1}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d={DAUER * FPS}:s={BREITE}x{HOEHE}:fps={FPS},format=yuv420p[v]",
    ]
    tonspuren = []
    if musik is not None:
        befehl += ["-i", str(musik)]
        filter_teile.append(_tonspur(eingaenge, "m", musik_dauer, MUSIK_LAUTSTAERKE))
        tonspuren.append("m")
        eingaenge += 1
    if wind is not None:
        befehl += ["-i", str(wind)]
        filter_teile.append(_tonspur(eingaenge, "w", wind_dauer, WIND_LAUTSTAERKE))
        tonspuren.append("w")
        eingaenge += 1
    if len(tonspuren) == 2:
        filter_teile.append("[m][w]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[a]")
        ton = "[a]"
    elif len(tonspuren) == 1:
        ton = f"[{tonspuren[0]}]"
    else:
        befehl += ["-f", "lavfi", "-t", str(DAUER), "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        ton = f"{eingaenge}:a"
    befehl += [
        "-filter_complex", ";".join(filter_teile),
        "-map", "[v]", "-map", ton,
        "-t", str(DAUER), "-r", str(FPS),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-profile:v", "high", "-level", "4.1",
        "-pix_fmt", "yuv420p", "-g", str(FPS * 2), "-keyint_min", str(FPS * 2), "-sc_threshold", "0",
        "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart", str(ausgabe),
    ]
    return befehl


def erzeuge_reel(foto_daten: bytes, breite: int, hoehe: int, ausgabe: Path,
                 musik: Path | None = None, wind: Path | None = None,
                 ausfuehren=subprocess.run, arbeitsordner: Path | None = None) -> Path:
    """Schreibt das Foto auf die Platte, ruft ffmpeg und gibt den Pfad des Reels zurück."""
    if not ffmpeg_vorhanden():
        raise VideoFehler("ffmpeg ist nicht installiert. Der GitHub-Workflow installiert es selbst; lokal bitte ffmpeg installieren.")
    ausgabe.parent.mkdir(parents=True, exist_ok=True)
    ordner = arbeitsordner or ausgabe.parent
    foto = ordner / (ausgabe.stem + ".jpg")
    foto.write_bytes(foto_daten)
    befehl = baue_befehl(foto, breite, hoehe, ausgabe,
                         musik, audio_dauer(musik, ausfuehren) if musik else None,
                         wind, audio_dauer(wind, ausfuehren) if wind else None)
    try:
        ergebnis = ausfuehren(befehl, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as fehler:
        raise VideoFehler(f"ffmpeg konnte nicht laufen: {fehler}") from None
    if ergebnis.returncode != 0:
        raise VideoFehler(f"ffmpeg ist gescheitert: {(ergebnis.stderr or '').strip()[-600:]}")
    if not ausgabe.is_file() or ausgabe.stat().st_size == 0:
        raise VideoFehler("ffmpeg hat keine Videodatei erzeugt")
    return ausgabe
