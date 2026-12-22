"""Musik für die Reels.

Im Ordner musik/ liegen Audiodateien. Verwendet werden nur Stücke, die in
musik/lizenzen.txt mit Quelle und Lizenz eingetragen sind. Eine Zeile dort:

    dateiname.mp3 | Titel – Künstler | Stimmung | Quelle (Link) | Lizenz

Zeilen mit # am Anfang sind Kommentare. wind.wav ist kein Musikstück, sondern
liegt leise unter jedem Video (Marswind, aufgenommen von Perseverance).
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path

MUSIK_ORDNER = Path(__file__).with_name("musik")
LIZENZ_DATEI = "lizenzen.txt"
WIND_DATEI = "wind.wav"
AUDIO_ENDUNGEN = (".mp3", ".m4a", ".aac", ".wav", ".ogg", ".flac", ".opus")
NICHT_WIEDERHOLEN = 5


@dataclass
class Stueck:
    datei: str
    titel: str
    stimmung: str
    quelle: str
    lizenz: str
    pfad: Path

    def nachweis(self) -> str:
        return f"Musik: {self.titel}, {self.lizenz}, {self.quelle}"


def lies_lizenzen(pfad: Path) -> dict[str, dict]:
    """Liest lizenzen.txt. Gibt nur vollständige Einträge zurück (Datei, Quelle, Lizenz)."""
    eintraege: dict[str, dict] = {}
    if not pfad.exists():
        return eintraege
    for zeile in pfad.read_text(encoding="utf-8").splitlines():
        zeile = zeile.strip()
        if not zeile or zeile.startswith("#"):
            continue
        teile = [t.strip() for t in zeile.split("|")]
        if len(teile) < 5:
            continue
        datei, titel, stimmung, quelle, lizenz = teile[:5]
        if not (datei and quelle and lizenz):
            continue
        eintraege[datei] = {"titel": titel or datei, "stimmung": stimmung, "quelle": quelle, "lizenz": lizenz}
    return eintraege


def verfuegbare_stuecke(ordner: Path = MUSIK_ORDNER) -> list[Stueck]:
    """Alle Audiodateien im Ordner, die einen vollständigen Lizenzeintrag haben."""
    if not ordner.is_dir():
        return []
    lizenzen = lies_lizenzen(ordner / LIZENZ_DATEI)
    stuecke = []
    for pfad in sorted(ordner.iterdir()):
        if pfad.name == WIND_DATEI or pfad.suffix.lower() not in AUDIO_ENDUNGEN:
            continue
        eintrag = lizenzen.get(pfad.name)
        if not eintrag:
            continue
        stuecke.append(Stueck(pfad.name, eintrag["titel"], eintrag["stimmung"],
                              eintrag["quelle"], eintrag["lizenz"], pfad))
    return stuecke


def erlaubte(stuecke: list[Stueck], letzte: list[str]) -> list[Stueck]:
    """Alle Stücke außer den zuletzt verwendeten (höchstens fünf)."""
    gesperrt = set(letzte[-NICHT_WIEDERHOLEN:])
    frei = [s for s in stuecke if s.datei not in gesperrt]
    return frei or list(stuecke)


def finde(stuecke: list[Stueck], datei: str) -> Stueck | None:
    for stueck in stuecke:
        if stueck.datei == datei:
            return stueck
    return None


def waehle_ersatz(stuecke: list[Stueck], letzte: list[str], zufall: random.Random | None = None) -> Stueck | None:
    """Ohne Claude: irgendein erlaubtes Stück."""
    if not stuecke:
        return None
    return (zufall or random.Random()).choice(erlaubte(stuecke, letzte))


def wind(ordner: Path = MUSIK_ORDNER) -> Path | None:
    pfad = ordner / WIND_DATEI
    return pfad if pfad.is_file() else None
