import tempfile
import unittest
from pathlib import Path

import ablage
from tests.fakes import FakeNetz, werkzeug_attrappe


class UrlTest(unittest.TestCase):
    def test_raw_adresse(self):
        self.assertEqual(ablage.oeffentliche_url("a/b", "r.mp4"), "https://raw.githubusercontent.com/a/b/videos/r.mp4")

    def test_eigene_basis(self):
        self.assertEqual(ablage.oeffentliche_url("a/b", "r.mp4", "https://a.github.io/b/"), "https://a.github.io/b/r.mp4")


class HochladenTest(unittest.TestCase):
    def setUp(self):
        self.arbeit = Path(tempfile.mkdtemp())
        self.video = self.arbeit.parent / "quelle.mp4"
        self.video.write_bytes(b"VIDEO")

    def test_git_ablauf(self):
        werkzeug = werkzeug_attrappe()
        ablage.lade_hoch(self.video, "marstag-1.mp4", "a/b", "TOKEN", ausfuehren=werkzeug, arbeitsordner=self.arbeit)
        befehle = [b[3:] for b in werkzeug.befehle("git")]
        unter = [b[0] for b in befehle]
        self.assertEqual(unter, ["init", "config", "config", "remote", "fetch", "checkout", "checkout", "add", "commit", "push"])
        self.assertEqual(befehle[3], ["remote", "add", "origin", "https://x-access-token:TOKEN@github.com/a/b.git"])
        self.assertEqual(befehle[-1], ["push", "-q", "--force", "origin", "HEAD:videos"])
        self.assertEqual((self.arbeit / "marstag-1.mp4").read_bytes(), b"VIDEO")
        self.assertTrue((self.arbeit / "README.md").exists())

    def test_alte_videos_werden_entfernt(self):
        for i in range(9):
            (self.arbeit / f"marstag-{i}.mp4").write_bytes(b"alt")
        ablage.lade_hoch(self.video, "marstag-9.mp4", "a/b", "T", ausfuehren=werkzeug_attrappe(), arbeitsordner=self.arbeit)
        uebrig = sorted(p.name for p in self.arbeit.glob("*.mp4"))
        self.assertEqual(len(uebrig), ablage.BEHALTEN)
        self.assertIn("marstag-9.mp4", uebrig)
        self.assertNotIn("marstag-0.mp4", uebrig)

    def test_push_scheitert_ohne_token_in_der_meldung(self):
        werkzeug = werkzeug_attrappe(git_fehler_bei="push")
        with self.assertRaises(ablage.AblageFehler) as k:
            ablage.lade_hoch(self.video, "r.mp4", "a/b", "GEHEIM", ausfuehren=werkzeug, arbeitsordner=self.arbeit)
        self.assertIn("push", str(k.exception))
        self.assertNotIn("GEHEIM", str(k.exception))

    def test_fetch_darf_scheitern(self):
        werkzeug = werkzeug_attrappe(git_fehler_bei="fetch")       # Zweig gibt es beim ersten Mal nicht
        ablage.lade_hoch(self.video, "r.mp4", "a/b", "T", ausfuehren=werkzeug, arbeitsordner=self.arbeit)
        self.assertEqual(werkzeug.befehle("git")[-1][3], "push")


class ErreichbarTest(unittest.TestCase):
    def test_wartet_bis_200_mit_richtiger_groesse(self):
        netz = FakeNetz()
        antworten = iter([(404, {}), (200, {"content-length": "3"}), (200, {"content-length": "5"})])
        netz.bei_head("raw.githubusercontent.com", lambda url: next(antworten))
        pausen = []
        ablage.warte_bis_erreichbar(netz, "https://raw.githubusercontent.com/a/b/videos/r.mp4", 5,
                                    max_sekunden=60, pause=10, schlaf=pausen.append)
        self.assertEqual(len(netz.heads), 3)
        self.assertEqual(pausen, [10, 10])

    def test_gibt_auf(self):
        netz = FakeNetz()
        netz.bei_head("raw", (404, {}))
        with self.assertRaises(ablage.AblageFehler) as k:
            ablage.warte_bis_erreichbar(netz, "https://raw/x.mp4", 5, max_sekunden=20, pause=10, schlaf=lambda s: None)
        self.assertIn("öffentlich", str(k.exception))
        self.assertIn("HTTP 404", str(k.exception))


if __name__ == "__main__":
    unittest.main()
