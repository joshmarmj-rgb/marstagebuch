"""Meldungen an GitHub: die Zusammenfassung eines Laufs und Issues bei Fehlern."""
from __future__ import annotations

import os
from pathlib import Path

from netz import NetzFehler

API = "https://api.github.com"
KENNZEICHEN = "marstagebuch"


def zusammenfassung_schreiben(markdown: str, pfad: str | None = None) -> None:
    """Hängt Markdown an die GitHub-Zusammenfassung an (oder druckt es lokal)."""
    ziel = pfad or os.environ.get("GITHUB_STEP_SUMMARY")
    if ziel:
        with open(ziel, "a", encoding="utf-8") as datei:
            datei.write(markdown.rstrip() + "\n\n")
    else:
        print(markdown)


class GitHub:
    def __init__(self, netz, token: str | None, repo: str | None):
        self.netz = netz
        self.token = token
        self.repo = repo

    @property
    def bereit(self) -> bool:
        return bool(self.token and self.repo)

    def _kopf(self) -> dict:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def offene_issues(self) -> list[dict]:
        daten = self.netz.get_json(f"{API}/repos/{self.repo}/issues",
                                   {"state": "open", "labels": KENNZEICHEN, "per_page": 50}, self._kopf())
        return list(daten) if isinstance(daten, list) else []

    def issue_erstellen(self, titel: str, text: str) -> str:
        """Legt ein Issue an, außer es gibt schon ein offenes mit demselben Titel."""
        if not self.bereit:
            return ""
        try:
            for issue in self.offene_issues():
                if issue.get("title") == titel:
                    return issue.get("html_url") or ""
        except NetzFehler:
            pass   # dann eben ohne Doppelt-Prüfung
        try:
            antwort = self.netz.post_json(f"{API}/repos/{self.repo}/issues",
                                          {"title": titel, "body": text, "labels": [KENNZEICHEN]},
                                          self._kopf())
        except NetzFehler as fehler:
            print(f"Issue konnte nicht angelegt werden: {fehler}")
            return ""
        return antwort.get("html_url") or ""


def fehler_markieren(ordner: Path) -> None:
    """Merkt sich, dass ein Issue angelegt wurde, damit der Workflow kein zweites anlegt."""
    (ordner / ".fehler_gemeldet").write_text("1", encoding="utf-8")
