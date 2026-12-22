"""Liest Breite, Höhe und Farbkanäle direkt aus dem Kopf einer JPEG-Datei, ohne Zusatzpaket."""
from __future__ import annotations

import struct

_SOF_MARKER = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def jpeg_kopf(daten: bytes) -> tuple[int, int, int] | None:
    """(Breite, Höhe, Kanäle) oder None, wenn die Datei kein JPEG ist oder kein Bildkopf gefunden wird.

    Kanäle: 1 = Graustufen, 3 = Farbe."""
    if len(daten) < 4 or daten[:2] != b"\xff\xd8":
        return None
    pos = 2
    while pos + 4 <= len(daten):
        if daten[pos] != 0xFF:
            return None
        marker = daten[pos + 1]
        if marker == 0xFF:              # Füllbyte
            pos += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:   # Marker ohne Länge
            pos += 2
            continue
        if marker in (0xD9, 0xDA):                             # Ende bzw. Bilddaten
            return None
        laenge = struct.unpack(">H", daten[pos + 2:pos + 4])[0]
        if marker in _SOF_MARKER:
            if pos + 10 > len(daten):
                return None
            hoehe, breite = struct.unpack(">HH", daten[pos + 5:pos + 9])
            return breite, hoehe, daten[pos + 9]
        pos += 2 + laenge
    return None


def jpeg_masse(daten: bytes) -> tuple[int, int] | None:
    kopf = jpeg_kopf(daten)
    return (kopf[0], kopf[1]) if kopf else None


def jpeg_kanaele(daten: bytes) -> int | None:
    kopf = jpeg_kopf(daten)
    return kopf[2] if kopf else None
