"""Schritt 1: Fotos von Curiosity holen.

Quelle ist der inoffizielle Rohbild-Feed der NASA (mars.nasa.gov). Geprüft am
22.12.2026: Jeder Eintrag in "items" hat u. a. id, imageid, sol, instrument,
https_url, is_thumbnail, date_taken, image_credit und extended.sample_type
("thumbnail", "subframe" oder "full"). Eine Seite hat 100 Einträge, sortiert
nach Marstag absteigend; Thumbnails machen oft die Mehrheit aus.

Nur Farbkameras: die beiden Mastcams und die Armkamera MAHLI. Die Mastcam-
Rohbilder kommen als Graustufen mit Bayer-Raster und werden in farbe.py zu
Farbbildern entwickelt; die Navigationskameras sind echt schwarz-weiß und bleiben weg.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field

import farbe
from jpeg import jpeg_kanaele, jpeg_masse

FEED_URL = "https://mars.nasa.gov/api/v1/raw_image_items/"

ERLAUBTE_KAMERAS = ("MAST_LEFT", "MAST_RIGHT", "MAHLI")
KAMERA_NAMEN = {
    "MAST_LEFT": "Mastcam links (Farbkamera am Mast, Weitwinkel)",
    "MAST_RIGHT": "Mastcam rechts (Farbkamera am Mast, Tele)",
    "MAHLI": "MAHLI (Farbkamera am Roboterarm, Nahaufnahmen)",
}

MIN_BREITE = 1100                   # Pixel; volle Mastcam-Bilder sind 1648×1200, Teilbilder ab 1152
MIN_HOEHE = 1000
MAX_BYTES = 8 * 1024 * 1024         # 8 MB
# Das Foto landet vollständig in einem 9:16-Video; die Ränder werden gefüllt.
# Darum sind alle gängigen Formate erlaubt, nur extreme Streifen nicht.
MIN_VERHAELTNIS = 1 / 2             # Hochformat bis 1:2
MAX_VERHAELTNIS = 2.2               # Querformat bis 2.2:1
MARSTAGE = 7                        # die letzten sieben Marstage (für eine große Vorauswahl)
MAX_KANDIDATEN = 24                 # Vorauswahl; die Benotung (texter.py) siebt daraus die besten
MAX_SEITEN = 40                     # höchstens 4000 Einträge je Lauf
MAX_DOWNLOADS = 80                  # höchstens so viele Bilder je Lauf herunterladen
MAX_JE_REIHE = 2                    # höchstens so viele Bilder aus derselben Aufnahmereihe (Mosaik)


@dataclass
class Foto:
    id: int
    imageid: str
    sol: int
    kamera: str
    url: str
    aufgenommen: str
    credit: str
    breite: int = 0
    hoehe: int = 0
    groesse: int = 0
    daten: bytes = field(default=b"", repr=False)
    entwickelt: bool = False        # Farbe aus dem Bayer-Raster des Rohbilds gerechnet (farbe.py)
    werte: dict = field(default_factory=dict)   # Messwerte aus farbe.bildwerte

    @property
    def kamera_name(self) -> str:
        return KAMERA_NAMEN.get(self.kamera, self.kamera)

    def kurz(self) -> str:
        zusatz = ", Farbe aus Rohdaten entwickelt" if self.entwickelt else ""
        return f"Marstag {self.sol}, {self.kamera_name}, {self.breite}×{self.hoehe} Pixel{zusatz}"


class KeineFotos(Exception):
    """Kein brauchbares Foto gefunden."""


# ------------------------------------------------------------------ Bilddatei
def pruefe_bild(daten: bytes, inhaltstyp: str = "") -> str | None:
    """Prüft die heruntergeladene Bilddatei. Gibt den Ablehnungsgrund zurück oder None."""
    if len(daten) > MAX_BYTES:
        return f"zu groß ({len(daten) / 1024 / 1024:.1f} MB)"
    masse = jpeg_masse(daten)
    if masse is None:
        return f"kein JPEG (Inhaltstyp {inhaltstyp or 'unbekannt'})"
    breite, hoehe = masse
    if breite < MIN_BREITE:
        return f"zu schmal ({breite} Pixel)"
    if hoehe < MIN_HOEHE:
        return f"zu niedrig ({hoehe} Pixel)"
    verhaeltnis = breite / hoehe
    if verhaeltnis < MIN_VERHAELTNIS or verhaeltnis > MAX_VERHAELTNIS:
        return f"Seitenverhältnis {verhaeltnis:.2f} passt nicht ({breite}×{hoehe})"
    return None


# --------------------------------------------------------------------- Feed
def feed_url(seite: int) -> str:
    return (f"{FEED_URL}?order=sol%20desc&per_page=100&page={seite}"
            f"&condition_1=msl:mission")


def ist_brauchbar(eintrag: dict, bekannte_ids: set) -> bool:
    if eintrag.get("is_thumbnail"):
        return False
    erweitert = eintrag.get("extended") or {}
    if erweitert.get("sample_type") == "thumbnail":
        return False
    if eintrag.get("instrument") not in ERLAUBTE_KAMERAS:
        return False
    url = eintrag.get("https_url") or ""
    if not url.lower().endswith((".jpg", ".jpeg")):
        return False
    if eintrag.get("id") in bekannte_ids or eintrag.get("imageid") in bekannte_ids:
        return False
    return True


def lies_eintraege(netz, bekannte_ids: set, max_seiten: int = MAX_SEITEN) -> list[dict]:
    """Lädt Feed-Seiten, bis die letzten drei Marstage vollständig gelesen sind."""
    gefunden: list[dict] = []
    neuester_sol = None
    for seite in range(max_seiten):
        daten = netz.get_json(feed_url(seite))
        eintraege = daten.get("items") or []
        if not eintraege:
            break
        if neuester_sol is None:
            neuester_sol = max(int(e.get("sol", 0)) for e in eintraege)
        grenze = neuester_sol - (MARSTAGE - 1)
        for eintrag in eintraege:
            if int(eintrag.get("sol", 0)) < grenze:
                continue
            if ist_brauchbar(eintrag, bekannte_ids):
                gefunden.append(eintrag)
        aeltester = min(int(e.get("sol", 0)) for e in eintraege)
        if aeltester < grenze or not daten.get("more"):
            break
    return gefunden


def aufnahmereihe(eintrag: dict) -> str:
    """Schlüssel der Aufnahmereihe: Marstag, Kamera und Sequenznummer, z. B. 5109MR110461.
    Ein Mosaik aus 20 Bildern hat dieselbe Reihe; davon sollen nicht alle in die Vorauswahl."""
    imageid = str(eintrag.get("imageid") or "")
    return imageid[:12] if len(imageid) >= 12 else imageid


def ordne_abwechselnd(eintraege: list[dict]) -> list[dict]:
    """Sortiert nach Marstag (neu zuerst), wechselt die Kameras ab und nimmt aus jeder
    Aufnahmereihe erst ein Bild, dann ein zweites, damit nicht 20 Mosaikteile zusammenkommen."""
    def schluessel(e):
        erweitert = e.get("extended") or {}
        return (-int(e.get("sol", 0)), erweitert.get("sample_type") != "full", e.get("date_taken") or "")

    gruppen = {k: [] for k in ERLAUBTE_KAMERAS}
    for e in eintraege:
        gruppen[e["instrument"]].append(e)
    for kamera, liste in gruppen.items():
        liste.sort(key=schluessel)
        reihen: dict[str, list[dict]] = {}
        for e in liste:
            reihen.setdefault(aufnahmereihe(e), []).append(e)
        runden: list[dict] = []
        for runde in range(MAX_JE_REIHE):
            for reihe in reihen.values():
                if len(reihe) > runde:
                    runden.append(reihe[runde])
        gruppen[kamera] = runden
    ergebnis: list[dict] = []
    while any(gruppen.values()):
        for kamera in ERLAUBTE_KAMERAS:
            if gruppen[kamera]:
                ergebnis.append(gruppen[kamera].pop(0))
    return ergebnis


def sammle_kandidaten(netz, bekannte_ids: set, max_kandidaten: int = MAX_KANDIDATEN,
                      max_downloads: int = MAX_DOWNLOADS, ausfuehren=None) -> tuple[list[Foto], list[str]]:
    """Gibt eine Vorauswahl geprüfter Farbfotos der letzten Marstage zurück und ein Protokoll.

    Mastcam-Rohbilder werden entwickelt, jedes Bild wird vermessen, dann bekommt es den Look (farbe.py)."""
    ausfuehren = ausfuehren or subprocess.run
    protokoll: list[str] = []
    eintraege = ordne_abwechselnd(lies_eintraege(netz, bekannte_ids))
    protokoll.append(f"{len(eintraege)} Einträge im Feed passen zu Kamera und Marstag (letzte {MARSTAGE} Marstage).")
    kandidaten: list[Foto] = []
    gesehen: set[str] = set()
    downloads = 0
    for e in eintraege:
        if len(kandidaten) >= max_kandidaten or downloads >= max_downloads:
            break
        if e["imageid"] in gesehen:
            continue
        gesehen.add(e["imageid"])
        downloads += 1
        try:
            daten, inhaltstyp = netz.get_bytes(e["https_url"])
        except Exception as fehler:          # ein einzelnes Bild darf scheitern
            protokoll.append(f"{e['imageid']}: Download fehlgeschlagen ({fehler})")
            continue
        grund = pruefe_bild(daten, inhaltstyp)
        if grund:
            protokoll.append(f"{e['imageid']}: abgelehnt, {grund}")
            continue
        breite, hoehe = jpeg_masse(daten)
        entwickelt = False
        if (jpeg_kanaele(daten) or 3) == 1:
            if not e["instrument"].startswith("MAST"):
                protokoll.append(f"{e['imageid']}: abgelehnt, Schwarz-Weiß-Hilfsbild")
                continue
            try:
                daten = farbe.entwickle(daten, breite, hoehe, ausfuehren)
                entwickelt = True
            except farbe.FarbFehler as fehler:
                protokoll.append(f"{e['imageid']}: Farbentwicklung fehlgeschlagen ({fehler})")
                continue
        try:
            werte = farbe.bildwerte(daten, ausfuehren)
            grund = farbe.pruefe_werte(werte)
            if not grund:
                daten = farbe.veredle(daten, ausfuehren, farbe.LOOK_STARK if entwickelt else farbe.LOOK_MILD)
        except farbe.FarbFehler as fehler:
            grund = f"Bild nicht messbar oder nicht veredelbar ({fehler})"
        if grund:
            protokoll.append(f"{e['imageid']}: abgelehnt, {grund}")
            continue
        kandidaten.append(Foto(
            id=e["id"], imageid=e["imageid"], sol=int(e["sol"]), kamera=e["instrument"],
            url=e["https_url"], aufgenommen=e.get("date_taken") or "",
            credit=e.get("image_credit") or "NASA/JPL-Caltech",
            breite=breite, hoehe=hoehe, groesse=len(daten), daten=daten, entwickelt=entwickelt, werte=werte,
        ))
    entwickelte = sum(1 for k in kandidaten if k.entwickelt)
    protokoll.append(f"{len(kandidaten)} Kandidaten nach Prüfung von {downloads} Bildern, "
                     f"davon {entwickelte} aus Rohdaten entwickelt.")
    return kandidaten, protokoll
