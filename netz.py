"""Kleine Netz-Hülle für das Marstagebuch.

Holt JSON und Bilddateien, schickt Formulare und JSON. Alles läuft über die
Python-Standardbibliothek (urllib), damit keine Zusatzpakete nötig sind.

Geheimnisse (der Instagram-Token) werden aus jeder Fehlermeldung entfernt,
damit sie nie in einem Protokoll landen.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

NUTZER_AGENT = "Marstagebuch/1.0 (inoffizielles Fanprojekt)"


class NetzFehler(Exception):
    """Eine Webadresse hat nicht oder mit einem Fehler geantwortet."""

    def __init__(self, meldung: str, status: int | None = None, antwort: dict | None = None):
        super().__init__(meldung)
        self.status = status          # HTTP-Statuscode, falls vorhanden
        self.antwort = antwort        # geparstes JSON der Fehlerantwort, falls vorhanden


class Netz:
    def __init__(self, zeitlimit: float = 60, geheimnisse: tuple[str, ...] = ()):
        self.zeitlimit = zeitlimit
        self.geheimnisse = [g for g in geheimnisse if g]

    def verberge(self, text: str) -> str:
        """Ersetzt jedes bekannte Geheimnis im Text durch Sternchen."""
        for geheimnis in self.geheimnisse:
            text = text.replace(geheimnis, "***")
        return text

    # ------------------------------------------------------------------ intern
    def _anfrage(self, url: str, koerper: bytes | None = None, kopf: dict | None = None):
        kopfzeilen = {"User-Agent": NUTZER_AGENT}
        kopfzeilen.update(kopf or {})
        anfrage = urllib.request.Request(url, data=koerper, headers=kopfzeilen)
        try:
            with urllib.request.urlopen(anfrage, timeout=self.zeitlimit) as antwort:
                return antwort.read(), antwort.headers.get("Content-Type", "")
        except urllib.error.HTTPError as fehler:
            inhalt = fehler.read()
            geparst = None
            try:
                geparst = json.loads(inhalt)
            except Exception:
                pass
            text = inhalt[:400].decode("utf-8", errors="replace")
            raise NetzFehler(
                self.verberge(f"HTTP {fehler.code} bei {url}: {text}"),
                status=fehler.code,
                antwort=geparst if isinstance(geparst, dict) else None,
            ) from None
        except urllib.error.URLError as fehler:
            raise NetzFehler(self.verberge(f"Keine Verbindung zu {url}: {fehler.reason}")) from None
        except (TimeoutError, OSError) as fehler:
            raise NetzFehler(self.verberge(f"Verbindung zu {url} abgebrochen: {fehler}")) from None

    @staticmethod
    def _mit_parametern(url: str, parameter: dict | None) -> str:
        if not parameter:
            return url
        trenner = "&" if "?" in url else "?"
        return url + trenner + urllib.parse.urlencode(parameter)

    # ----------------------------------------------------------------- öffentlich
    def get_json(self, url: str, parameter: dict | None = None, kopf: dict | None = None) -> dict:
        inhalt, _ = self._anfrage(self._mit_parametern(url, parameter), kopf=kopf)
        try:
            return json.loads(inhalt)
        except json.JSONDecodeError:
            raise NetzFehler(self.verberge(f"Antwort von {url} ist kein JSON")) from None

    def get_bytes(self, url: str) -> tuple[bytes, str]:
        """Lädt eine Datei (z. B. ein Bild). Gibt Inhalt und Inhaltstyp zurück."""
        return self._anfrage(url)

    def post_form(self, url: str, daten: dict) -> dict:
        koerper = urllib.parse.urlencode(daten).encode("utf-8")
        inhalt, _ = self._anfrage(url, koerper, {"Content-Type": "application/x-www-form-urlencoded"})
        try:
            return json.loads(inhalt)
        except json.JSONDecodeError:
            raise NetzFehler(self.verberge(f"Antwort von {url} ist kein JSON")) from None

    def head(self, url: str) -> tuple[int, dict]:
        """Fragt nur die Kopfzeilen ab. Gibt (Status, Kopfzeilen in Kleinbuchstaben) zurück,
        auch bei 404 und anderen Fehlern (dann ohne Ausnahme)."""
        anfrage = urllib.request.Request(url, method="HEAD", headers={"User-Agent": NUTZER_AGENT})
        try:
            with urllib.request.urlopen(anfrage, timeout=self.zeitlimit) as antwort:
                return antwort.status, {k.lower(): v for k, v in antwort.headers.items()}
        except urllib.error.HTTPError as fehler:
            return fehler.code, {k.lower(): v for k, v in fehler.headers.items()}
        except (urllib.error.URLError, TimeoutError, OSError) as fehler:
            raise NetzFehler(self.verberge(f"Keine Verbindung zu {url}: {fehler}")) from None

    def post_json(self, url: str, daten: dict, kopf: dict | None = None) -> dict:
        koerper = json.dumps(daten).encode("utf-8")
        kopfzeilen = {"Content-Type": "application/json"}
        kopfzeilen.update(kopf or {})
        inhalt, _ = self._anfrage(url, koerper, kopfzeilen)
        try:
            return json.loads(inhalt)
        except json.JSONDecodeError:
            raise NetzFehler(self.verberge(f"Antwort von {url} ist kein JSON")) from None
