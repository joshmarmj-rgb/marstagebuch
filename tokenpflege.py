"""Pflege des Instagram-Tokens.

Ein Langzeit-Token gilt 60 Tage. Alle 30 Tage wird er erneuert und mit
"gh secret set" als GitHub Secret gespeichert. Dafür braucht der Lauf ein
persönliches GitHub-Token (Secret GH_PAT), denn das normale GITHUB_TOKEN eines
Workflows darf keine Secrets schreiben. Fehlt GH_PAT, entsteht 10 Tage vor
Ablauf ein Issue mit der Bitte, den Token von Hand zu erneuern.

token.json merkt sich nur Datumsangaben, nie den Token selbst.
"""
from __future__ import annotations

import json
import os
import subprocess
from datetime import date, timedelta
from pathlib import Path

GUELTIG_TAGE = 60
ERNEUERN_NACH_TAGEN = 30
WARNUNG_TAGE = 10
SECRET_NAME = "INSTAGRAM_TOKEN"


def lade(pfad: Path) -> dict | None:
    if not pfad.exists():
        return None
    with open(pfad, encoding="utf-8") as datei:
        return json.load(datei)


def speichere(pfad: Path, daten: dict) -> None:
    with open(pfad, "w", encoding="utf-8", newline="\n") as datei:
        json.dump(daten, datei, ensure_ascii=False, indent=2)
        datei.write("\n")


def _gh_secret_setzen(token: str, repo: str, pat: str, ausfuehren=subprocess.run) -> tuple[bool, str]:
    """Speichert den Token als GitHub Secret. Der Token wird nur über stdin übergeben."""
    umgebung = dict(os.environ)
    umgebung["GH_TOKEN"] = pat
    try:
        ergebnis = ausfuehren(
            ["gh", "secret", "set", SECRET_NAME, "--repo", repo],
            input=token, text=True, capture_output=True, env=umgebung, timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as fehler:
        return False, f"gh konnte nicht gestartet werden: {fehler}"
    if ergebnis.returncode != 0:
        meldung = (ergebnis.stderr or ergebnis.stdout or "").strip().replace(token, "***")
        return False, meldung[:300] or f"gh endete mit Code {ergebnis.returncode}"
    return True, ""


def pflege(instagram, github, pfad: Path, heute: date, pat: str | None, repo: str | None,
           ausfuehren=subprocess.run) -> list[str]:
    """Führt die Token-Pflege aus und gibt Meldungen für die Zusammenfassung zurück."""
    meldungen: list[str] = []
    daten = lade(pfad)
    if daten is None:
        daten = {
            "erneuert_am": heute.isoformat(),
            "laeuft_ab_am": (heute + timedelta(days=GUELTIG_TAGE)).isoformat(),
            "hinweis": "Ablaufdatum geschätzt: 60 Tage ab dem ersten Lauf mit Token.",
        }
        speichere(pfad, daten)
        meldungen.append(f"token.json angelegt, Ablauf geschätzt am {daten['laeuft_ab_am']}.")

    erneuert_am = date.fromisoformat(daten["erneuert_am"])
    laeuft_ab_am = date.fromisoformat(daten["laeuft_ab_am"])
    resttage = (laeuft_ab_am - heute).days
    alter = (heute - erneuert_am).days

    if pat and repo and alter >= ERNEUERN_NACH_TAGEN:
        neuer_token, sekunden = instagram.erneuere_token()
        ok, grund = _gh_secret_setzen(neuer_token, repo, pat, ausfuehren)
        if ok:
            daten = {
                "erneuert_am": heute.isoformat(),
                "laeuft_ab_am": (heute + timedelta(seconds=sekunden)).isoformat(),
                "hinweis": "Automatisch erneuert und als Secret gespeichert.",
            }
            speichere(pfad, daten)
            meldungen.append(f"Token erneuert, gilt bis {daten['laeuft_ab_am']}.")
        else:
            github.issue_erstellen(
                "Instagram-Token konnte nicht gespeichert werden",
                "Der Token wurde bei Instagram erneuert, aber `gh secret set` ist fehlgeschlagen:\n\n"
                f"```\n{grund}\n```\n\n"
                "Der bisherige Token gilt weiter bis zu seinem Ablaufdatum. Bitte prüfe das Secret GH_PAT "
                "(Berechtigung „Secrets: Read and write“ auf dieses Repository) oder erneuere den Token von Hand, "
                "siehe ANLEITUNG.md, Abschnitt „Token erneuern“.",
            )
            meldungen.append("Token erneuert, aber Speichern fehlgeschlagen; Issue angelegt.")
        return meldungen

    if resttage <= WARNUNG_TAGE:
        github.issue_erstellen(
            f"Instagram-Token läuft am {laeuft_ab_am.isoformat()} ab",
            f"Der Instagram-Token läuft voraussichtlich in {max(resttage, 0)} Tagen ab "
            f"(am {laeuft_ab_am.isoformat()}).\n\n"
            "Bitte erneuere ihn von Hand und trage ihn als Secret INSTAGRAM_TOKEN ein. "
            "Danach lösche token.json im Repository, damit das Datum neu gesetzt wird. "
            "Die Schritte stehen in ANLEITUNG.md, Abschnitt „Token erneuern“.\n\n"
            "Tipp: Mit einem Secret GH_PAT erneuert das Programm den Token künftig selbst.",
        )
        meldungen.append(f"Token läuft in {resttage} Tagen ab; Issue angelegt.")
    else:
        meldungen.append(f"Token gilt noch {resttage} Tage (bis {laeuft_ab_am.isoformat()}).")
    return meldungen
