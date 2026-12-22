"""Ablage des fertigen Reels an einer öffentlichen Adresse.

Instagram lädt Videos nur von einer öffentlichen Webadresse (ein direkter
Upload ist beim Instagram-Login nicht vorgesehen). Darum legt das Programm das
Video auf einen eigenen Zweig "videos" des Repositories; GitHub liefert die
Datei dann unter raw.githubusercontent.com aus. Das setzt ein öffentliches
Repository voraus. Der Zweig wird jeden Tag neu geschrieben (nur ein Commit),
damit das Repository nicht wächst; die letzten sieben Videos bleiben liegen.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

ZWEIG = "videos"
BEHALTEN = 7
BOT_NAME = "marstagebuch-bot"
BOT_MAIL = "marstagebuch-bot@users.noreply.github.com"


class AblageFehler(Exception):
    """Das Video konnte nicht abgelegt werden oder ist nicht erreichbar."""


def oeffentliche_url(repo: str, name: str, basis_url: str | None = None) -> str:
    if basis_url:
        return basis_url.rstrip("/") + "/" + name
    return f"https://raw.githubusercontent.com/{repo}/{ZWEIG}/{name}"


def lade_hoch(video: Path, name: str, repo: str, token: str, ausfuehren=subprocess.run,
              arbeitsordner: Path | None = None) -> None:
    """Legt das Video als einzigen Commit auf den Zweig ZWEIG (force-push)."""
    ordner = Path(arbeitsordner or tempfile.mkdtemp(prefix="marstagebuch-videos-"))
    fernadresse = f"https://x-access-token:{token}@github.com/{repo}.git"

    def git(*args, pflicht=True):
        try:
            ergebnis = ausfuehren(["git", "-C", str(ordner), *args], capture_output=True, text=True, timeout=300)
        except (OSError, subprocess.SubprocessError) as fehler:
            raise AblageFehler(f"git konnte nicht laufen: {fehler}") from None
        if ergebnis.returncode != 0 and pflicht:
            meldung = (ergebnis.stderr or ergebnis.stdout or "").replace(token, "***").strip()
            raise AblageFehler(f"git {args[0]} ist gescheitert: {meldung[-400:]}")
        return ergebnis.returncode == 0

    git("init", "-q")
    git("config", "user.name", BOT_NAME)
    git("config", "user.email", BOT_MAIL)
    git("remote", "add", "origin", fernadresse)
    if git("fetch", "-q", "--depth", "1", "origin", ZWEIG, pflicht=False):
        git("checkout", "-q", "FETCH_HEAD", "--", ".", pflicht=False)
    git("checkout", "-q", "--orphan", "neu", pflicht=False)
    shutil.copyfile(video, ordner / name)
    videos = sorted(p for p in ordner.glob("*.mp4"))
    for alt in videos[:-BEHALTEN]:
        alt.unlink()
    (ordner / "README.md").write_text(
        "Dieser Zweig enthält nur die letzten Reels des Marstagebuchs. "
        "Er wird vom Programm jeden Tag neu geschrieben.\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", f"Reel {name}")
    git("push", "-q", "--force", "origin", f"HEAD:{ZWEIG}")


def warte_bis_erreichbar(netz, url: str, groesse: int, max_sekunden: int = 300, pause: int = 10,
                         schlaf=None) -> None:
    """Fragt die Adresse an, bis sie die Datei in voller Größe liefert."""
    import time
    schlaf = schlaf or time.sleep
    gewartet = 0
    letzter = "noch nicht angefragt"
    while True:
        status, kopf = netz.head(url)
        laenge = kopf.get("content-length")
        if status == 200 and (laenge is None or int(laenge) == groesse):
            return
        letzter = f"HTTP {status}, Content-Length {laenge}"
        if gewartet >= max_sekunden:
            raise AblageFehler(f"Das Video ist nach {max_sekunden} s nicht unter {url} erreichbar ({letzter}). "
                               "Ist das Repository öffentlich?")
        schlaf(pause)
        gewartet += pause
