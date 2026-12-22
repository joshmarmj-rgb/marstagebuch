"""Marstagebuch: Curiosity postet jeden Tag ein Foto als Reel und einen Satz zum Tag.

Ablauf eines Laufs (siehe lauf()):
  1. Fotos der letzten drei Marstage holen und prüfen      (nasa.py)
  2. Bild wählen, Text schreiben, Musik wählen             (texter.py, musik.py)
  3. Aus dem Foto ein 12-Sekunden-Reel bauen               (video.py)
  4. Reel ablegen und posten, oder nur zeigen (MODUS)      (ablage.py, instagram.py)
  5. Verlauf speichern, Zusammenfassung und Issues         (github_meldung.py)

Aufruf lokal:  python marstagebuch.py --modus probe
In GitHub Actions kommen alle Einstellungen aus Umgebungsvariablen.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone, tzinfo
from pathlib import Path

import ablage
import farbe
import musik as musikmodul
import nasa
import texter
import tokenpflege
import video
from github_meldung import GitHub, fehler_markieren, zusammenfassung_schreiben
from instagram import BildNichtLadbar, Instagram, TokenFehler, Unklar, beitrag_von_heute
from netz import Netz, NetzFehler

VERLAUF_DATEI = "gepostet.json"
TOKEN_DATEI = "token.json"
AUSGABE_ORDNER = "ausgabe"
POST_STUNDEN = (18, 19)          # geplante Läufe posten nur, wenn es in Berlin 18 oder 19 Uhr ist
MAX_POSTVERSUCHE = 3


# ------------------------------------------------------------------ Zeit
def berlin_zeitzone():
    """Europe/Berlin über zoneinfo; auf Rechnern ohne Zeitzonendatenbank eine
    einfache Sommerzeit-Regel (letzter Sonntag im März bis letzter Sonntag im Oktober)."""
    try:
        from zoneinfo import ZoneInfo
        zone = ZoneInfo("Europe/Berlin")
        datetime.now(zone)          # löst den Fehler aus, falls die Daten fehlen
        return zone
    except Exception:
        return _EinfachesBerlin()


class _EinfachesBerlin(tzinfo):
    """Nur als Notnagel ohne Zeitzonendatenbank (z. B. Windows ohne tzdata)."""

    @staticmethod
    def _letzter_sonntag(jahr: int, monat: int) -> date:
        tag = date(jahr, monat, 31)
        return tag - timedelta(days=(tag.weekday() + 1) % 7)

    def _sommerzeit(self, zeit: datetime | None) -> bool:
        if zeit is None:
            return False
        jahr = zeit.year
        start = datetime(jahr, 3, self._letzter_sonntag(jahr, 3).day, 1, tzinfo=timezone.utc)
        ende = datetime(jahr, 10, self._letzter_sonntag(jahr, 10).day, 1, tzinfo=timezone.utc)
        ungefaehr_utc = zeit.replace(tzinfo=timezone.utc) - timedelta(hours=1)
        return start <= ungefaehr_utc < ende

    def utcoffset(self, zeit):
        return timedelta(hours=2 if self._sommerzeit(zeit) else 1)

    def dst(self, zeit):
        return timedelta(hours=1 if self._sommerzeit(zeit) else 0)

    def tzname(self, zeit):
        return "CEST" if self._sommerzeit(zeit) else "CET"


# -------------------------------------------------------------- Einstellungen
@dataclass
class Einstellungen:
    modus: str = "probe"
    ordner: Path = field(default_factory=lambda: Path(__file__).resolve().parent)
    instagram_token: str | None = None
    anthropic_key: str | None = None
    gh_pat: str | None = None
    github_token: str | None = None
    repo: str | None = None
    ereignis: str = ""               # "schedule" oder "workflow_dispatch" oder leer (lokal)
    erzwingen: bool = False          # Uhrzeit-Prüfung übergehen
    jetzt: datetime | None = None    # Berliner Zeit; None = jetzt
    video_basis_url: str | None = None   # optional: eigene öffentliche Adresse (z. B. GitHub Pages)
    musik_ordner: Path | None = None     # None = Ordner musik/ neben dem Programm
    mindestnote: int = texter.MINDESTNOTE   # Variable MINDESTNOTE: ab dieser Note wird gepostet

    @classmethod
    def aus_umgebung(cls, argumente) -> "Einstellungen":
        return cls(
            modus=(argumente.modus or os.environ.get("MODUS") or "probe").strip().lower(),
            instagram_token=os.environ.get("INSTAGRAM_TOKEN") or None,
            anthropic_key=os.environ.get("ANTHROPIC_API_KEY") or None,
            gh_pat=os.environ.get("GH_PAT") or None,
            github_token=os.environ.get("GITHUB_TOKEN") or None,
            repo=os.environ.get("GITHUB_REPOSITORY") or None,
            ereignis=os.environ.get("GITHUB_EVENT_NAME") or "",
            erzwingen=argumente.erzwingen,
            video_basis_url=os.environ.get("VIDEO_BASIS_URL") or None,
            mindestnote=_ganzzahl(os.environ.get("MINDESTNOTE"), texter.MINDESTNOTE, 1, 10),
        )


def _ganzzahl(text: str | None, standard: int, kleinste: int, groesste: int) -> int:
    try:
        wert = int(str(text).strip())
    except (TypeError, ValueError):
        return standard
    return max(kleinste, min(groesste, wert))


@dataclass
class Dienste:
    """Alles, was nach außen spricht; in Tests durch Attrappen ersetzt."""
    netz: object
    claude_client: object = None
    instagram_klasse: type = Instagram
    schlaf: object = None
    ausfuehren: object = None


class Abbruch(Exception):
    """Ein erwarteter Fehler mit einer Erklärung für Menschen."""


# ----------------------------------------------------------------- Verlauf
def lies_verlauf(pfad: Path) -> dict:
    if not pfad.exists():
        return {"beitraege": []}
    with open(pfad, encoding="utf-8") as datei:
        daten = json.load(datei)
    daten.setdefault("beitraege", [])
    return daten


def schreibe_verlauf(pfad: Path, verlauf: dict) -> None:
    with open(pfad, "w", encoding="utf-8", newline="\n") as datei:
        json.dump(verlauf, datei, ensure_ascii=False, indent=2)
        datei.write("\n")


def bekannte_ids(verlauf: dict) -> set:
    ids = set()
    for beitrag in verlauf["beitraege"]:
        ids.add(beitrag.get("bild_id"))
        ids.add(beitrag.get("imageid"))
    ids.discard(None)
    return ids


# -------------------------------------------------------------- Zusammenfassung
def _kandidatenliste(kandidaten: list[nasa.Foto], gewaehlt: nasa.Foto | None,
                     noten: list[texter.Note] | None = None) -> str:
    """Alle Kandidaten; mit Noten sortiert nach Note (beste zuerst)."""
    eintraege = list(enumerate(kandidaten, start=1))
    if noten and len(noten) == len(kandidaten):
        eintraege.sort(key=lambda e: -noten[e[0] - 1].note)
    zeilen = []
    for nummer, foto in eintraege:
        stern = " **(gewählt)**" if gewaehlt is foto else ""
        note = ""
        if noten and len(noten) == len(kandidaten) and noten[nummer - 1].note:
            n = noten[nummer - 1]
            note = f"**Note {n.note}** – " + (f"{n.grund} – " if n.grund else "")
        zeilen.append(f"{nummer}. {note}[{foto.kurz()}]({foto.url}){stern}")
    return "\n".join(zeilen)


def zusammenfassung(titel: str, auswahl: texter.Auswahl | None, bildunterschrift: str | None,
                    kandidaten: list[nasa.Foto], meldungen: list[str], link: str = "",
                    reel: Path | None = None, noten: list[texter.Note] | None = None) -> str:
    teile = [f"## {titel}"]
    if auswahl:
        teile.append(f"**Bild:** {auswahl.foto.kurz()}  \n![Foto von Curiosity]({auswahl.foto.url})")
        teile.append(f"**Textquelle:** {auswahl.quelle}" + (f"  \n**Begründung:** {auswahl.begruendung}" if auswahl.begruendung else ""))
        teile.append(f"**Text:**\n\n> {auswahl.text}")
        musiktext = f"{auswahl.musik.datei} ({auswahl.musik.titel})" if auswahl.musik else "keine"
        teile.append(f"**Musik:** {musiktext} – {auswahl.musik_quelle}")
    if reel:
        teile.append(f"**Reel:** `{reel.name}` ({reel.stat().st_size / 1024 / 1024:.1f} MB, 1080×1920, {video.DAUER} s). "
                     "Im Probelauf liegt es unten auf dieser Seite unter „Artifacts“ zum Herunterladen.")
    if bildunterschrift:
        teile.append("**Vollständige Bildunterschrift:**\n\n```\n" + bildunterschrift + "\n```")
    if link:
        teile.append(f"**Beitrag:** {link}")
    if kandidaten:
        teile.append("**Kandidaten:**\n\n" + _kandidatenliste(kandidaten, auswahl.foto if auswahl else None, noten))
    if meldungen:
        teile.append("**Protokoll:**\n\n" + "\n".join(f"- {m}" for m in meldungen))
    return "\n\n".join(teile)


# ------------------------------------------------------------------- Lauf
def lauf(einst: Einstellungen, dienste: Dienste) -> int:
    zone = berlin_zeitzone()
    jetzt = einst.jetzt or datetime.now(zone)
    heute = jetzt.date()
    meldungen: list[str] = [f"Modus: {einst.modus}", f"Zeit in Berlin: {jetzt.strftime('%d.%m.%Y %H:%M')}"]

    if einst.modus not in ("probe", "live"):
        raise Abbruch(f"MODUS muss „probe“ oder „live“ sein, nicht „{einst.modus}“.")

    if einst.ereignis == "schedule" and not einst.erzwingen and jetzt.hour not in POST_STUNDEN:
        zusammenfassung_schreiben(zusammenfassung(
            "Marstagebuch: übersprungen", None, None, [], meldungen + [
                f"Geplanter Lauf, aber in Berlin ist es {jetzt.hour} Uhr. Gepostet wird um 18 Uhr; "
                "der zweite Zeitplan deckt die Sommer-/Winterzeit ab."]))
        return 0

    verlauf_pfad = einst.ordner / VERLAUF_DATEI
    verlauf = lies_verlauf(verlauf_pfad)
    heute_text = heute.isoformat()
    for beitrag in verlauf["beitraege"]:
        if beitrag.get("datum") == heute_text:
            zusammenfassung_schreiben(zusammenfassung(
                "Marstagebuch: heute schon gepostet", None, None, [], meldungen + [
                    f"Laut gepostet.json gab es heute schon einen Beitrag: {beitrag.get('link') or beitrag.get('bild_id')}"]))
            return 0

    github = GitHub(dienste.netz, einst.github_token, einst.repo)

    # --- Instagram-Konto und Token
    instagram = None
    user_id = benutzername = ""
    if einst.instagram_token:
        instagram = dienste.instagram_klasse(dienste.netz, einst.instagram_token,
                                             schlaf=dienste.schlaf or time.sleep)
        user_id, benutzername = instagram.wer_bin_ich()
        meldungen.append(f"Instagram-Konto: @{benutzername} (ID {user_id})")
        meldungen += tokenpflege.pflege(instagram, github, einst.ordner / TOKEN_DATEI, heute,
                                        einst.gh_pat, einst.repo,
                                        ausfuehren=dienste.ausfuehren or subprocess.run)
        if einst.modus == "live":
            vorhanden = beitrag_von_heute(instagram.letzte_beitraege(user_id), heute, zone)
            if vorhanden:
                verlauf["beitraege"].append({
                    "bild_id": None, "imageid": None, "sol": None, "datum": heute_text,
                    "text": (vorhanden.get("caption") or "").split("\n")[0],
                    "link": vorhanden.get("permalink") or "", "modus": "live",
                    "hinweis": "Nachgetragen: Beitrag stand schon auf Instagram.",
                })
                schreibe_verlauf(verlauf_pfad, verlauf)
                zusammenfassung_schreiben(zusammenfassung(
                    "Marstagebuch: heute schon gepostet", None, None, [], meldungen + [
                        f"Instagram zeigt bereits einen Beitrag von heute: {vorhanden.get('permalink')}. "
                        "Nichts Neues gepostet, Verlauf nachgetragen."]))
                return 0
    elif einst.modus == "live":
        raise Abbruch("MODUS ist „live“, aber das Secret INSTAGRAM_TOKEN fehlt.")

    # --- Schritt 1: Fotos
    if not video.ffmpeg_vorhanden():
        raise Abbruch("ffmpeg fehlt. Der GitHub-Workflow installiert es selbst; lokal bitte ffmpeg installieren.")
    kandidaten, protokoll = nasa.sammle_kandidaten(dienste.netz, bekannte_ids(verlauf),
                                                   ausfuehren=dienste.ausfuehren or subprocess.run)
    meldungen += protokoll
    if not kandidaten:
        raise Abbruch(f"Die NASA hat in den letzten {nasa.MARSTAGE} Marstagen kein brauchbares Foto geliefert. "
                      "Das kommt vor; morgen klappt es meist wieder.")

    # --- Schritt 2: Benotung, dann Bild, Text, Musik
    vorschauen = None
    if dienste.claude_client is not None:
        vorschauen = [farbe.vorschau(k.daten, dienste.ausfuehren or subprocess.run) for k in kandidaten]
    bewertung = texter.bewerte(kandidaten, vorschauen, dienste.claude_client, einst.mindestnote)
    meldungen.append(f"Benotung: {bewertung.quelle}.")
    if bewertung.noten and bewertung.beste:
        meldungen.append(f"Beste Note {bewertung.beste}, {len(bewertung.top)} Bilder ab Note {einst.mindestnote}.")
    if not bewertung.top:
        zusammenfassung_schreiben(zusammenfassung(
            f"Marstagebuch: heute kein Bild gut genug (nichts gepostet)", None, None, kandidaten,
            meldungen + [f"Kein Bild hat die Mindestnote {einst.mindestnote} erreicht. Lieber kein Beitrag als ein schwacher. "
                         "Die Mindestnote lässt sich mit der Variable MINDESTNOTE ändern."],
            noten=bewertung.noten))
        return 0

    letzte_texte = [b["text"] for b in verlauf["beitraege"] if b.get("text")][-texter.LETZTE_TEXTE:]
    letzte_musik = [b["musik"] for b in verlauf["beitraege"] if b.get("musik")][-musikmodul.NICHT_WIEDERHOLEN:]
    musik_ordner = einst.musik_ordner or musikmodul.MUSIK_ORDNER
    stuecke = musikmodul.verfuegbare_stuecke(musik_ordner)
    wind = musikmodul.wind(musik_ordner)
    meldungen.append(f"{len(stuecke)} lizenzierte Musikstücke, Marswind {'vorhanden' if wind else 'fehlt'}.")

    ausgabe_ordner = einst.ordner / AUSGABE_ORDNER
    verbleibend = list(bewertung.top)
    for versuch in range(1, MAX_POSTVERSUCHE + 1):
        if not verbleibend:
            break
        auswahl = texter.waehle_und_schreibe(verbleibend, letzte_texte, dienste.claude_client,
                                             stuecke=stuecke, letzte_musik=letzte_musik)
        bildunterschrift = texter.bildunterschrift(auswahl.text, auswahl.foto, auswahl.musik, wind is not None)

        # --- Schritt 3: Reel bauen
        name = f"marstag-{auswahl.foto.sol}-{heute_text}-{auswahl.foto.id}.mp4"
        reel = video.erzeuge_reel(auswahl.foto.daten, auswahl.foto.breite, auswahl.foto.hoehe,
                                  ausgabe_ordner / name, auswahl.musik.pfad if auswahl.musik else None,
                                  wind, ausfuehren=dienste.ausfuehren or subprocess.run)
        meldungen.append(f"Reel gebaut: {name} ({reel.stat().st_size / 1024 / 1024:.1f} MB)")

        if einst.modus == "probe":
            zusammenfassung_schreiben(zusammenfassung(
                f"Marstagebuch: Probelauf {jetzt.strftime('%d.%m.%Y')} (nichts gepostet)",
                auswahl, bildunterschrift, kandidaten, meldungen, reel=reel, noten=bewertung.noten))
            return 0

        # --- Schritt 4: ablegen und posten
        if not einst.repo or not einst.github_token:
            raise Abbruch("Zum Ablegen des Videos fehlen GITHUB_REPOSITORY oder GITHUB_TOKEN "
                          "(außerhalb von GitHub Actions bitte beide setzen).")
        ablage.lade_hoch(reel, name, einst.repo, einst.github_token,
                         ausfuehren=dienste.ausfuehren or subprocess.run)
        video_url = ablage.oeffentliche_url(einst.repo, name, einst.video_basis_url)
        ablage.warte_bis_erreichbar(dienste.netz, video_url, reel.stat().st_size,
                                    schlaf=dienste.schlaf or time.sleep)
        meldungen.append(f"Video liegt unter {video_url}")

        try:
            container = instagram.erstelle_reel(user_id, video_url, bildunterschrift)
            instagram.warte_auf_container(container)
        except BildNichtLadbar as fehler:
            meldungen.append(f"Versuch {versuch}: {auswahl.foto.imageid} – {fehler}")
            verbleibend.remove(auswahl.foto)
            continue

        try:
            beitrag_id = instagram.veroeffentliche(user_id, container)
        except Unklar as fehler:
            meldungen.append(f"Veröffentlichung unklar ({fehler}); prüfe Instagram.")
            vorhanden = beitrag_von_heute(instagram.letzte_beitraege(user_id), heute, zone)
            if not vorhanden:
                raise Abbruch("Die Veröffentlichung bei Instagram ist abgebrochen, und Instagram zeigt "
                              "keinen Beitrag von heute. Nichts wurde doppelt gepostet. Bitte Lauf später "
                              "von Hand starten.") from None
            beitrag_id = str(vorhanden.get("id"))

        link = ""
        try:
            link = instagram.permalink(beitrag_id)
        except Exception as fehler:          # der Beitrag steht; der Link ist Beiwerk
            meldungen.append(f"Link konnte nicht geholt werden: {fehler}")

        verlauf["beitraege"].append({
            "bild_id": auswahl.foto.id, "imageid": auswahl.foto.imageid, "sol": auswahl.foto.sol,
            "kamera": auswahl.foto.kamera, "bild_url": auswahl.foto.url,
            "datum": heute_text, "text": auswahl.text, "quelle": auswahl.quelle,
            "musik": auswahl.musik.datei if auswahl.musik else "",
            "video_url": video_url, "link": link, "beitrag_id": beitrag_id, "modus": "live",
        })
        schreibe_verlauf(verlauf_pfad, verlauf)
        zusammenfassung_schreiben(zusammenfassung(
            f"Marstagebuch: veröffentlicht am {jetzt.strftime('%d.%m.%Y')}",
            auswahl, bildunterschrift, kandidaten, meldungen, link, reel=reel, noten=bewertung.noten))
        return 0

    raise Abbruch("Instagram konnte keines der erzeugten Videos übernehmen. Nichts wurde gepostet. "
                  "Bitte das Protokoll ansehen; wenn das Video nicht erreichbar war, muss das Repository "
                  "öffentlich sein (siehe ANLEITUNG.md).")


# ----------------------------------------------------------------- Fehler
def erklaere(fehler: Exception) -> tuple[str, str]:
    """Macht aus einer Ausnahme Titel und einfache Erklärung für ein Issue."""
    if isinstance(fehler, TokenFehler):
        return ("Instagram akzeptiert den Token nicht",
                "Instagram hat den Zugangs-Token abgelehnt. Meist ist er abgelaufen (er gilt 60 Tage) "
                "oder wurde zurückgezogen.\n\nSo geht es weiter: Erzeuge in der Meta-App einen neuen Token "
                "und trage ihn als Secret INSTAGRAM_TOKEN ein (ANLEITUNG.md, Abschnitt „Token erneuern“). "
                "Lösche danach token.json im Repository.\n\n"
                f"Technische Meldung:\n```\n{fehler}\n```")
    if isinstance(fehler, Abbruch):
        return ("Marstagebuch: Lauf abgebrochen", f"{fehler}\n\nEs wurde nichts gepostet.")
    if isinstance(fehler, video.VideoFehler):
        return ("Marstagebuch: Video konnte nicht erzeugt werden",
                "Beim Bauen des Reels mit ffmpeg ging etwas schief. Es wurde nichts gepostet.\n\n"
                f"Technische Meldung:\n```\n{fehler}\n```")
    if isinstance(fehler, ablage.AblageFehler):
        return ("Marstagebuch: Video konnte nicht abgelegt werden",
                "Das Reel konnte nicht auf den Zweig „videos“ gelegt werden oder ist dort nicht öffentlich "
                "erreichbar. Instagram braucht eine öffentliche Adresse, darum muss das Repository öffentlich "
                "sein (ANLEITUNG.md, Abschnitt „Warum öffentlich“). Es wurde nichts gepostet.\n\n"
                f"Technische Meldung:\n```\n{fehler}\n```")
    if isinstance(fehler, NetzFehler):
        return ("Marstagebuch: eine Webseite hat nicht geantwortet",
                "Beim Abrufen von NASA, Instagram oder GitHub kam ein Fehler. Oft ist das eine kurze Störung; "
                "der nächste Lauf klappt dann wieder. Du kannst den Lauf auch von Hand neu starten "
                "(Actions → Marstagebuch → Run workflow).\n\n"
                f"Technische Meldung:\n```\n{fehler}\n```")
    return ("Marstagebuch: unerwarteter Fehler",
            "Das Programm ist mit einem unerwarteten Fehler stehen geblieben. Es wurde nichts gepostet.\n\n"
            f"Technische Meldung:\n```\n{type(fehler).__name__}: {fehler}\n```")


def claude_client_erzeugen(api_key: str | None):
    if not api_key:
        return None
    import anthropic
    return anthropic.Anthropic()        # liest ANTHROPIC_API_KEY aus der Umgebung


def fuehre_aus(einst: Einstellungen, dienste: Dienste) -> int:
    """Führt den Lauf aus; jeder Fehler endet ohne Beitrag, mit Issue und rotem Lauf."""
    netz = dienste.netz
    try:
        return lauf(einst, dienste)
    except Exception as fehler:
        titel, text = erklaere(fehler)
        text = netz.verberge(text)
        print(f"FEHLER: {titel}\n{text}", file=sys.stderr)
        if not isinstance(fehler, (Abbruch, TokenFehler, NetzFehler, video.VideoFehler, ablage.AblageFehler)):
            print(netz.verberge(traceback.format_exc()), file=sys.stderr)
        github = GitHub(netz, einst.github_token, einst.repo)
        link = github.issue_erstellen(titel, text) if github.bereit else ""
        if link:
            fehler_markieren(einst.ordner)
        zusammenfassung_schreiben(f"## {titel}\n\n{text}" + (f"\n\nIssue: {link}" if link else ""))
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Marstagebuch: Curiosity postet auf Instagram.")
    parser.add_argument("--modus", choices=["probe", "live"], default=None,
                        help="probe zeigt nur, live veröffentlicht (Standard: Umgebungsvariable MODUS oder probe)")
    parser.add_argument("--erzwingen", action="store_true", help="Uhrzeit-Prüfung übergehen")
    argumente = parser.parse_args(argv)

    einst = Einstellungen.aus_umgebung(argumente)
    netz = Netz(geheimnisse=(einst.instagram_token or "", einst.anthropic_key or "",
                             einst.gh_pat or "", einst.github_token or ""))
    dienste = Dienste(netz=netz, claude_client=claude_client_erzeugen(einst.anthropic_key))
    return fuehre_aus(einst, dienste)


if __name__ == "__main__":
    sys.exit(main())
