"""Schritt 3: Posten über die Instagram API with Instagram Login.

Host graph.instagram.com, Version v27.0 (Stand der Meta-Doku am 22.12.2026;
v27.0 erschien am 4.11.2026). Ablauf für ein Reel:
  1. GET  /me?fields=user_id,username
  2. POST /{user_id}/media        mit media_type=REELS, video_url, caption,
                                   share_to_feed=true            -> Container-ID
  3. GET  /{container_id}?fields=status_code  bis FINISHED (Video braucht oft 1-3 Minuten)
  4. POST /{user_id}/media_publish mit creation_id                -> Beitrags-ID
Reels-Vorgaben laut Meta: MP4, H.264, AAC bis 48 kHz, 23-60 fps, höchstens 1920
Spalten, 3 s bis 15 min, 300 MB; empfohlen 9:16.
"""
from __future__ import annotations

import time
from datetime import datetime

from netz import NetzFehler

HOST = "https://graph.instagram.com"
VERSION = "v27.0"


class TokenFehler(Exception):
    """Instagram akzeptiert den Token nicht (abgelaufen oder ungültig)."""


class BildNichtLadbar(Exception):
    """Instagram konnte das Video nicht laden oder verarbeiten -> nächsten Kandidaten nehmen."""


class Unklar(Exception):
    """Die Veröffentlichung ist abgebrochen; ob gepostet wurde, ist unklar."""


class Instagram:
    def __init__(self, netz, token: str, version: str = VERSION, schlaf=time.sleep):
        if not token:
            raise TokenFehler("Kein INSTAGRAM_TOKEN vorhanden")
        self.netz = netz
        self.token = token
        self.version = version
        self.schlaf = schlaf

    # ------------------------------------------------------------- intern
    def _url(self, pfad: str) -> str:
        return f"{HOST}/{self.version}/{pfad.lstrip('/')}"

    @staticmethod
    def _fehlercode(fehler: NetzFehler) -> tuple[int | None, str]:
        info = (fehler.antwort or {}).get("error") or {}
        return info.get("code"), str(info.get("message") or "")

    def _uebersetze(self, fehler: NetzFehler) -> Exception:
        code, meldung = self._fehlercode(fehler)
        if code == 190 or fehler.status == 401:
            return TokenFehler(f"Instagram lehnt den Token ab (Code {code}): {self.netz.verberge(meldung)}")
        return fehler

    def _get(self, pfad: str, **parameter) -> dict:
        parameter["access_token"] = self.token
        try:
            return self.netz.get_json(self._url(pfad), parameter)
        except NetzFehler as fehler:
            raise self._uebersetze(fehler) from None

    def _post(self, pfad: str, **daten) -> dict:
        daten["access_token"] = self.token
        try:
            return self.netz.post_form(self._url(pfad), daten)
        except NetzFehler as fehler:
            raise self._uebersetze(fehler) from None

    # --------------------------------------------------------- öffentlich
    def wer_bin_ich(self) -> tuple[str, str]:
        daten = self._get("me", fields="user_id,username")
        return str(daten["user_id"]), str(daten.get("username", ""))

    def letzte_beitraege(self, user_id: str, anzahl: int = 5) -> list[dict]:
        daten = self._get(f"{user_id}/media", fields="id,timestamp,permalink,caption", limit=anzahl)
        return list(daten.get("data") or [])

    def erstelle_reel(self, user_id: str, video_url: str, bildunterschrift: str,
                      im_feed: bool = True) -> str:
        """Legt den Reel-Container an. Instagram holt das Video selbst von video_url."""
        try:
            daten = self._post(f"{user_id}/media", media_type="REELS", video_url=video_url,
                               caption=bildunterschrift, share_to_feed="true" if im_feed else "false")
        except TokenFehler:
            raise
        except NetzFehler as fehler:
            code, meldung = self._fehlercode(fehler)
            raise BildNichtLadbar(f"Instagram nimmt das Video nicht an (Code {code}): {meldung or fehler}") from None
        if "id" not in daten:
            raise BildNichtLadbar(f"Keine Container-ID in der Antwort: {daten}")
        return str(daten["id"])

    def warte_auf_container(self, container_id: str, max_sekunden: int = 600, pause: int = 15) -> str:
        gewartet = 0
        while True:
            daten = self._get(container_id, fields="status_code,status")
            status = str(daten.get("status_code") or "")
            if status == "FINISHED":
                return status
            if status in ("ERROR", "EXPIRED"):
                raise BildNichtLadbar(f"Instagram meldet {status} für das Video: {daten.get('status', '')}")
            if gewartet >= max_sekunden:
                raise BildNichtLadbar(f"Instagram ist nach {max_sekunden} s noch nicht fertig ({status})")
            self.schlaf(pause)
            gewartet += pause

    def veroeffentliche(self, user_id: str, container_id: str) -> str:
        try:
            daten = self._post(f"{user_id}/media_publish", creation_id=container_id)
        except TokenFehler:
            raise
        except NetzFehler as fehler:
            if fehler.status is None:          # Verbindung weg: Ergebnis unbekannt
                raise Unklar(str(fehler)) from None
            raise
        if "id" not in daten:
            raise Unklar(f"Keine Beitrags-ID in der Antwort: {daten}")
        return str(daten["id"])

    def permalink(self, beitrag_id: str) -> str:
        daten = self._get(beitrag_id, fields="permalink")
        return str(daten.get("permalink") or "")

    def erneuere_token(self) -> tuple[str, int]:
        """Verlängert einen Langzeit-Token um 60 Tage. Gibt (neuer Token, Sekunden) zurück."""
        daten = self._get("refresh_access_token", grant_type="ig_refresh_token")
        if "access_token" not in daten:
            raise TokenFehler(f"Keine access_token-Antwort beim Erneuern: {self.netz.verberge(str(daten))}")
        return str(daten["access_token"]), int(daten.get("expires_in") or 60 * 24 * 3600)


def beitrag_von_heute(beitraege: list[dict], heute, zeitzone) -> dict | None:
    """Sucht in der Beitragsliste von Instagram einen Beitrag mit dem heutigen Datum (Berlin)."""
    for beitrag in beitraege:
        roh = beitrag.get("timestamp") or ""
        try:
            zeit = datetime.strptime(roh, "%Y-%m-%dT%H:%M:%S%z")
        except ValueError:
            continue
        if zeit.astimezone(zeitzone).date() == heute:
            return beitrag
    return None
