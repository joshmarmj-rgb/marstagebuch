"""Schritt 2: Bild wählen und Text schreiben.

Claude (Modell claude-haiku-5-5) bekommt alle Kandidatenbilder, die letzten
Einträge und die Regeln, und antwortet als JSON: gewähltes Bild und Text.
Ohne API-Schlüssel oder bei jedem Fehler kommt ein Ersatztext aus texte.json.
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass
from pathlib import Path

import musik as musikmodul
from nasa import Foto

MODELL = "claude-haiku-5-5"
MIN_WOERTER = 25
MAX_WOERTER = 60
LETZTE_TEXTE = 14
ENDE = "Gute Nacht, Erde."
TEXTE_DATEI = Path(__file__).with_name("texte.json")

ERLAUBTE_FAKTEN = [
    "Landung auf dem Mars im August 2012",
    "17 Kameras",
    "6 Räder",
    "Strom aus Plutonium (einer Radionuklidbatterie)",
    "Höchstgeschwindigkeit etwa 4 Zentimeter pro Sekunde",
    "ein Marstag ist 39 Minuten länger als ein Erdentag",
    "ein Funksignal zur Erde braucht 3 bis 22 Minuten",
    "die beiden Monde heißen Phobos und Deimos",
    "Sonnenuntergänge auf dem Mars sind bläulich",
]

SYSTEM = f"""Du bist Curiosity, der Mars-Rover der NASA. Du schreibst jeden Abend einen kurzen Tagebucheintrag auf Deutsch für Instagram, in Ich-Form.

Ton: einsam, trocken-humorvoll, warm. Kurze Sätze. Keine Emojis, keine Hashtags, keine Anführungszeichen um den Text.
Beispiel für den Ton: Meine Räder haben Löcher. Sechs Stück, alle voller Löcher. Der nächste Reifendienst ist sehr weit weg.

Länge: insgesamt {MIN_WOERTER} bis {MAX_WOERTER} Wörter.
Der Text beginnt mit "Marstag <Nummer>." (die Marstag-Nummer des gewählten Bildes) und endet mit "{ENDE}"

Wahrheit: Beschreibe nur, was auf dem gewählten Bild wirklich zu sehen ist. Erfinde keine Entdeckungen, Messwerte, Funde, Namen oder Ereignisse.
Erlaubte Fakten über dich, nur diese und nur wenn sie passen:
- {chr(10).join('- ' + f for f in ERLAUBTE_FAKTEN).lstrip('- ')}

Bildwahl: Alle Bilder sind Farbfotos deiner Mastcam-Kameras oder deiner Armkamera MAHLI. Bevorzuge Landschaft, Himmel, Horizont, Felsformationen, deine Räder und deinen eigenen Schatten. Nimm keine Kalibrier- oder Testtafeln, keine unscharfen, flauen oder fast einfarbigen Bilder und keine Bilder mit großen schwarzen Flächen.

Wiederholung: Du bekommst deine letzten Einträge. Erzähle etwas Neues; wiederhole keine Pointen, Bilder oder Fakten daraus.

Musik: Wenn dir Musikstücke angeboten werden, wähle das Stück, das zur Stimmung deines Textes passt, und gib seinen Dateinamen in "musik" an. Werden keine angeboten, lass "musik" leer.

Antworte nur als JSON mit den Feldern "bild" (Nummer des gewählten Bildes), "begruendung" (ein kurzer Satz zur Bildwahl), "text" und "musik" (Dateiname oder leer)."""

SCHEMA = {
    "type": "object",
    "properties": {
        "bild": {"type": "integer", "description": "Nummer des gewählten Bildes, beginnend bei 1"},
        "begruendung": {"type": "string", "description": "Ein kurzer Satz, warum dieses Bild"},
        "text": {"type": "string", "description": "Der Tagebucheintrag"},
        "musik": {"type": "string", "description": "Dateiname des gewählten Musikstücks oder leer"},
    },
    "required": ["bild", "begruendung", "text", "musik"],
    "additionalProperties": False,
}


class TextUnbrauchbar(Exception):
    """Claudes Antwort hält die Regeln nicht ein."""


# ----------------------------------------------------------------- Benotung
MINDESTNOTE = 7          # Standard; Variable MINDESTNOTE im Repository überschreibt sie
TOP_ANZAHL = 4           # so viele der besten Bilder bekommt Claude zum Schreiben in voller Größe

NOTEN_SYSTEM = """Du bist Bildredakteur eines Instagram-Kanals, auf dem der Mars-Rover Curiosity täglich ein Reel mit einem echten Foto postet. Der Anspruch: nur Top-Bilder. Lieber kein Beitrag als ein schwacher.

Benote jedes Bild mit einer Note von 1 bis 10:
- 9-10: spektakulär. Weite Landschaft mit Horizont oder Himmel, markante Klippen, Schichtfelsen oder Dünen, dramatisches Licht, Tiefe, scharf. Würdest du sofort posten.
- 7-8: sehr gut. Klares Motiv mit Struktur und Tiefe (Felsformation, Hang, Dünenfeld, Räder oder Arm vor Landschaft), gutes Licht, scharf.
- 5-6: brauchbar, aber nicht besonders. Gestein ohne klaren Blickfang, flacher Boden mit einzelnen Steinen, Nahaufnahme mit wenig Struktur.
- 1-4: unbrauchbar. Unscharf, flau, grau, dunkel, nur Sand oder Boden ohne Motiv, Kalibrierziele, Instrumententeile ohne Landschaft, Bildfehler, schwarze Flächen.

Bewerte streng. Eine 8 oder mehr nur, wenn das Bild auch Menschen beeindruckt, die sich nicht für Geologie interessieren. Nahaufnahmen von Gestein (Armkamera MAHLI) sind selten besser als 6, außer die Struktur ist außergewöhnlich schön.

Antworte nur als JSON: {"noten": [{"bild": Nummer, "note": 1-10, "grund": "kurze Begründung"}, ...]} mit genau einem Eintrag je Bild."""

NOTEN_SCHEMA = {
    "type": "object",
    "properties": {
        "noten": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "bild": {"type": "integer", "description": "Nummer des Bildes, beginnend bei 1"},
                    "note": {"type": "integer", "description": "1 (unbrauchbar) bis 10 (spektakulär)"},
                    "grund": {"type": "string", "description": "Kurze Begründung"},
                },
                "required": ["bild", "note", "grund"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["noten"],
    "additionalProperties": False,
}


@dataclass
class Note:
    bild: int               # Nummer des Bildes (ab 1)
    note: int               # 0 = nicht bewertet
    grund: str = ""


@dataclass
class Bewertung:
    top: list                # die besten Fotos, höchstens TOP_ANZAHL, in Reihenfolge der Note
    noten: list              # eine Note je Kandidat (gleiche Reihenfolge wie die Kandidaten)
    quelle: str              # "Claude (...)" oder "ohne Benotung (...)"
    mindestnote: int = MINDESTNOTE

    @property
    def beste(self) -> int:
        return max((n.note for n in self.noten), default=0)


def _antwort_json(antwort) -> dict:
    if antwort.stop_reason != "end_turn":
        raise TextUnbrauchbar(f"Claude hat nicht normal geendet ({antwort.stop_reason})")
    roh = next((b.text for b in reversed(antwort.content) if getattr(b, "type", "") == "text"), None)
    if roh is None:
        raise TextUnbrauchbar("Claude hat keinen Text geliefert")
    try:
        return json.loads(roh)
    except json.JSONDecodeError:
        raise TextUnbrauchbar("Claudes Antwort ist kein JSON") from None


def baue_notenanfrage(kandidaten: list[Foto], vorschauen: list[bytes]) -> list[dict]:
    import base64
    inhalt: list[dict] = []
    for nummer, (foto, bild) in enumerate(zip(kandidaten, vorschauen), start=1):
        inhalt.append({"type": "text", "text": f"Bild {nummer}: {foto.kurz()}"})
        inhalt.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                   "data": base64.b64encode(bild).decode("ascii")}})
    inhalt.append({"type": "text", "text": f"Benote alle {len(kandidaten)} Bilder. Antworte als JSON mit \"noten\"."})
    return inhalt


def benote(client, kandidaten: list[Foto], vorschauen: list[bytes]) -> list[Note]:
    """Lässt Claude alle Kandidaten benoten. Gibt je Kandidat eine Note zurück (0 = fehlt)."""
    antwort = client.messages.create(
        model=MODELL,
        max_tokens=4000,
        system=NOTEN_SYSTEM,
        messages=[{"role": "user", "content": baue_notenanfrage(kandidaten, vorschauen)}],
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": NOTEN_SCHEMA}},
    )
    daten = _antwort_json(antwort)
    noten = [Note(i, 0, "nicht bewertet") for i in range(1, len(kandidaten) + 1)]
    for eintrag in daten.get("noten") or []:
        nummer, note = eintrag.get("bild"), eintrag.get("note")
        if isinstance(nummer, int) and 1 <= nummer <= len(kandidaten) and isinstance(note, int):
            noten[nummer - 1] = Note(nummer, max(0, min(10, note)), str(eintrag.get("grund", "")).strip())
    if all(n.note == 0 for n in noten):
        raise TextUnbrauchbar("Claude hat kein Bild benotet")
    return noten


def vorauswahl(kandidaten: list[Foto], noten: list[Note], mindestnote: int, anzahl: int = TOP_ANZAHL) -> list[Foto]:
    """Die besten Bilder ab der Mindestnote, beste zuerst; bei gleicher Note das neuere."""
    paare = [(n, f) for n, f in zip(noten, kandidaten) if n.note >= mindestnote]
    paare.sort(key=lambda p: (-p[0].note, -p[1].sol))
    return [f for _, f in paare[:anzahl]]


def bewerte(kandidaten: list[Foto], vorschauen: list[bytes] | None, client=None,
            mindestnote: int = MINDESTNOTE, anzahl: int = TOP_ANZAHL) -> Bewertung:
    """Benotung durch Claude; ohne Claude (oder bei Fehlern) Mastcam vor MAHLI, dann die kontrastreichsten, ohne Note."""
    if not kandidaten:
        return Bewertung([], [], "keine Kandidaten", mindestnote)
    if client is not None and vorschauen is not None:
        try:
            noten = benote(client, kandidaten, vorschauen)
            return Bewertung(vorauswahl(kandidaten, noten, mindestnote, anzahl), noten,
                             f"Claude ({MODELL}), Mindestnote {mindestnote}", mindestnote)
        except Exception as fehler:           # absichtlich breit: Benotung darf nie den Lauf stoppen
            grund = str(fehler).splitlines()[0][:200] if str(fehler) else type(fehler).__name__
            quelle = f"ohne Benotung ({grund}); Reihenfolge nach Kontrast"
    else:
        quelle = "ohne Benotung (kein ANTHROPIC_API_KEY gesetzt); Reihenfolge nach Kontrast"
    # Ohne Noten: Landschaft (Mastcam) vor Nahaufnahme (MAHLI), dann der höhere Kontrast
    geordnet = sorted(kandidaten, key=lambda f: (f.kamera == "MAHLI", -float(f.werte.get("kontrast", 0))))
    noten = [Note(i, 0, "") for i in range(1, len(kandidaten) + 1)]
    return Bewertung(geordnet[:anzahl], noten, quelle, mindestnote)


@dataclass
class Auswahl:
    foto: Foto
    text: str
    quelle: str              # "Claude (claude-haiku-5-5)" oder "Ersatztext (...)"
    begruendung: str = ""
    musik: musikmodul.Stueck | None = None
    musik_quelle: str = ""   # "Claude", "Ersatzwahl" oder "keine Musik (...)"


# ----------------------------------------------------------------- Prüfung
_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF\U0000FE0F\U0001F900-\U0001F9FF]"
)


def anfang(sol: int) -> str:
    return f"Marstag {sol}."


def woerter(text: str) -> int:
    return len(text.split())


def normalisiere(text: str, sol: int) -> str:
    """Setzt Anfang und Ende so, wie die Regeln es verlangen, und glättet Leerraum."""
    t = " ".join(text.replace("\u201e", "").replace("\u201c", "").replace('"', "").split())
    t = re.sub(r"^\s*Marstag\s+\d+\s*[.:!]?\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*Gute\s+Nacht,?\s+Erde\s*[.!]*\s*$", "", t, flags=re.IGNORECASE).rstrip()
    if t and t[-1] not in ".!?":
        t += "."
    return f"{anfang(sol)} {t} {ENDE}".replace("  ", " ")


def pruefe_text(text: str, sol: int) -> str | None:
    """Gibt den Grund zurück, warum der Text nicht taugt, oder None."""
    if not text.startswith(anfang(sol)):
        return f"beginnt nicht mit „{anfang(sol)}“"
    if not text.endswith(ENDE):
        return f"endet nicht mit „{ENDE}“"
    anzahl = woerter(text)
    if anzahl < MIN_WOERTER:
        return f"zu kurz ({anzahl} Wörter)"
    if anzahl > MAX_WOERTER:
        return f"zu lang ({anzahl} Wörter)"
    if _EMOJI.search(text):
        return "enthält Emojis"
    if "#" in text or "http" in text.lower():
        return "enthält Hashtags oder Links"
    return None


# ------------------------------------------------------------ Ersatztexte
def lade_texte(pfad: Path = TEXTE_DATEI) -> list[str]:
    with open(pfad, encoding="utf-8") as datei:
        return json.load(datei)["texte"]


def ersatztext(sol: int, letzte_texte: list[str], texte: list[str] | None = None,
               zufall: random.Random | None = None) -> str:
    """Wählt einen Ersatztext, der in den letzten Einträgen noch nicht vorkam."""
    texte = texte if texte is not None else lade_texte()
    zufall = zufall or random.Random()
    benutzt = {_kern(t) for t in letzte_texte}
    frei = [t for t in texte if _kern(t.replace("{sol}", str(sol))) not in benutzt]
    vorlage = zufall.choice(frei or texte)
    return vorlage.replace("{sol}", str(sol))


def _kern(text: str) -> str:
    """Text ohne die erste Satz (Marstag-Nummer), um Wiederholungen zu erkennen."""
    return re.sub(r"^\s*Marstag\s+\S+\s*", "", text).strip()


# ---------------------------------------------------------------- Claude
def baue_nachricht(kandidaten: list[Foto], letzte_texte: list[str],
                   stuecke: list[musikmodul.Stueck] | None = None) -> list[dict]:
    """Baut die Nutzer-Nachricht: erst alle Bilder mit Beschriftung, dann Einträge, Musik, Auftrag."""
    import base64

    inhalt: list[dict] = []
    for nummer, foto in enumerate(kandidaten, start=1):
        inhalt.append({"type": "text", "text": f"Bild {nummer}: {foto.kurz()}"})
        inhalt.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/jpeg",
                "data": base64.standard_b64encode(foto.daten).decode("ascii"),
            },
        })
    if letzte_texte:
        fruehere = "\n".join(f"- {t}" for t in letzte_texte[-LETZTE_TEXTE:])
        inhalt.append({"type": "text", "text": f"Deine letzten Einträge:\n{fruehere}"})
    else:
        inhalt.append({"type": "text", "text": "Dies ist dein erster Eintrag."})
    if stuecke:
        angebot = "\n".join(f"- {s.datei}: {s.titel}" + (f" (Stimmung: {s.stimmung})" if s.stimmung else "")
                            for s in stuecke)
        inhalt.append({"type": "text", "text": f"Musik zur Auswahl (Dateiname: Titel):\n{angebot}"})
    else:
        inhalt.append({"type": "text", "text": "Heute gibt es keine Musik zur Auswahl; lass \"musik\" leer."})
    inhalt.append({"type": "text", "text": (
        f"Wähle eines der {len(kandidaten)} Bilder und schreibe den heutigen Eintrag dazu. "
        "Antworte als JSON mit bild, begruendung, text und musik."
    )})
    return inhalt


def frage_claude(client, kandidaten: list[Foto], letzte_texte: list[str],
                 stuecke: list[musikmodul.Stueck] | None = None) -> tuple[Foto, str, str, str]:
    """Lässt Claude wählen und schreiben. Gibt (Foto, Text, Begründung, Musikdatei) zurück."""
    antwort = client.messages.create(
        model=MODELL,
        max_tokens=8000,
        system=SYSTEM,
        messages=[{"role": "user", "content": baue_nachricht(kandidaten, letzte_texte, stuecke)}],
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
    )
    daten = _antwort_json(antwort)
    nummer = daten.get("bild")
    if not isinstance(nummer, int) or not 1 <= nummer <= len(kandidaten):
        raise TextUnbrauchbar(f"ungültige Bildnummer {nummer!r}")
    foto = kandidaten[nummer - 1]
    text = normalisiere(str(daten.get("text", "")), foto.sol)
    grund = pruefe_text(text, foto.sol)
    if grund:
        raise TextUnbrauchbar(f"Text {grund}")
    return foto, text, str(daten.get("begruendung", "")).strip(), str(daten.get("musik", "") or "").strip()


def _musikwahl(auswahl: Auswahl, gewuenscht: str, stuecke: list[musikmodul.Stueck],
               letzte_musik: list[str]) -> None:
    """Trägt das Musikstück ein: Claudes Wunsch, wenn erlaubt, sonst eine Ersatzwahl."""
    if not stuecke:
        auswahl.musik_quelle = "keine Musik (kein lizenziertes Stück in musik/)"
        return
    erlaubt = musikmodul.erlaubte(stuecke, letzte_musik)
    gewaehlt = musikmodul.finde(erlaubt, gewuenscht) if gewuenscht else None
    if gewaehlt:
        auswahl.musik, auswahl.musik_quelle = gewaehlt, "Claude"
        return
    auswahl.musik = musikmodul.waehle_ersatz(stuecke, letzte_musik)
    grund = f"„{gewuenscht}“ nicht erlaubt" if gewuenscht else "keine Wahl von Claude"
    auswahl.musik_quelle = f"Ersatzwahl ({grund})"


def waehle_und_schreibe(kandidaten: list[Foto], letzte_texte: list[str], client=None,
                        texte: list[str] | None = None, stuecke: list[musikmodul.Stueck] | None = None,
                        letzte_musik: list[str] | None = None) -> Auswahl:
    """Kernstück von Schritt 2. Fällt bei jedem Problem auf den Ersatztext zurück."""
    if not kandidaten:
        raise ValueError("keine Kandidaten")
    stuecke = stuecke or []
    letzte_musik = letzte_musik or []
    if client is None:
        foto = kandidaten[0]
        auswahl = Auswahl(foto, ersatztext(foto.sol, letzte_texte, texte),
                          "Ersatztext (kein ANTHROPIC_API_KEY gesetzt)")
        _musikwahl(auswahl, "", stuecke, letzte_musik)
        return auswahl
    try:
        foto, text, begruendung, musikdatei = frage_claude(client, kandidaten, letzte_texte, stuecke)
        auswahl = Auswahl(foto, text, f"Claude ({MODELL})", begruendung)
        _musikwahl(auswahl, musikdatei, stuecke, letzte_musik)
        return auswahl
    except Exception as fehler:       # absichtlich breit: jeder Fehler -> Ersatztext
        foto = kandidaten[0]
        grund = str(fehler).splitlines()[0][:200] if str(fehler) else type(fehler).__name__
        auswahl = Auswahl(foto, ersatztext(foto.sol, letzte_texte, texte), f"Ersatztext ({grund})")
        _musikwahl(auswahl, "", stuecke, letzte_musik)
        return auswahl


# ------------------------------------------------------- Bildunterschrift
HASHTAGS = "#Mars #Curiosity #Weltraum #Marstagebuch"


def bildnachweis(foto: Foto) -> str:
    zusatz = "/MSSS" if foto.kamera.startswith("MAST") or foto.kamera == "MAHLI" else ""
    entwicklung = ", Farbe aus Rohdaten entwickelt" if foto.entwickelt else ""
    return f"Bild: Courtesy NASA/JPL-Caltech{zusatz}{entwicklung}"


WINDNACHWEIS = "Wind: Perseverance, NASA/JPL-Caltech"


def bildunterschrift(text: str, foto: Foto, musik: musikmodul.Stueck | None = None,
                     mit_wind: bool = False) -> str:
    zeilen = [bildnachweis(foto)]
    if musik is not None:
        zeilen.append(musik.nachweis())
    if mit_wind:
        zeilen.append(WINDNACHWEIS)
    zeilen.append("Text: KI. Inoffizielles Fanprojekt.")
    return f"{text}\n\n" + "\n".join(zeilen) + f"\n\n{HASHTAGS}"
