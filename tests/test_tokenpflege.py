import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import tokenpflege
from tests.fakes import FakeAusfuehren, FakeGitHub


class FakeInstagram:
    def __init__(self):
        self.erneuert = 0

    def erneuere_token(self):
        self.erneuert += 1
        return "NEUERTOKEN", 60 * 24 * 3600


class TokenpflegeTest(unittest.TestCase):
    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp())
        self.pfad = self.ordner / "token.json"
        self.heute = date(2026, 12, 22)
        self.ig = FakeInstagram()
        self.gh = FakeGitHub()

    def schreibe(self, erneuert_vor_tagen: int, laeuft_ab_in_tagen: int):
        tokenpflege.speichere(self.pfad, {
            "erneuert_am": (self.heute - timedelta(days=erneuert_vor_tagen)).isoformat(),
            "laeuft_ab_am": (self.heute + timedelta(days=laeuft_ab_in_tagen)).isoformat(),
        })

    def test_erster_lauf_legt_datei_an(self):
        meldungen = tokenpflege.pflege(self.ig, self.gh, self.pfad, self.heute, None, "a/b")
        daten = json.loads(self.pfad.read_text(encoding="utf-8"))
        self.assertEqual(daten["erneuert_am"], "2026-12-22")
        self.assertEqual(daten["laeuft_ab_am"], "2027-02-20")
        self.assertNotIn("TOKEN", json.dumps(daten))
        self.assertTrue(any("angelegt" in m for m in meldungen))
        self.assertEqual(self.gh.issues, [])

    def test_mit_pat_wird_nach_30_tagen_erneuert(self):
        self.schreibe(erneuert_vor_tagen=31, laeuft_ab_in_tagen=29)
        ausfuehren = FakeAusfuehren(returncode=0)
        meldungen = tokenpflege.pflege(self.ig, self.gh, self.pfad, self.heute, "PAT", "a/b", ausfuehren)
        self.assertEqual(self.ig.erneuert, 1)
        aufruf = ausfuehren.aufrufe[0]
        self.assertEqual(aufruf["befehl"], ["gh", "secret", "set", "INSTAGRAM_TOKEN", "--repo", "a/b"])
        self.assertEqual(aufruf["input"], "NEUERTOKEN")
        self.assertEqual(aufruf["env"]["GH_TOKEN"], "PAT")
        self.assertTrue(aufruf["capture_output"])
        daten = json.loads(self.pfad.read_text(encoding="utf-8"))
        self.assertEqual(daten["erneuert_am"], "2026-12-22")
        self.assertEqual(daten["laeuft_ab_am"], "2027-02-20")
        self.assertTrue(any("erneuert" in m for m in meldungen))
        self.assertEqual(self.gh.issues, [])

    def test_mit_pat_aber_juenger_als_30_tage_passiert_nichts(self):
        self.schreibe(erneuert_vor_tagen=10, laeuft_ab_in_tagen=50)
        tokenpflege.pflege(self.ig, self.gh, self.pfad, self.heute, "PAT", "a/b", FakeAusfuehren())
        self.assertEqual(self.ig.erneuert, 0)
        self.assertEqual(self.gh.issues, [])

    def test_speichern_schlaegt_fehl(self):
        self.schreibe(erneuert_vor_tagen=35, laeuft_ab_in_tagen=25)
        ausfuehren = FakeAusfuehren(returncode=1, stderr="HTTP 403: Resource not accessible NEUERTOKEN")
        tokenpflege.pflege(self.ig, self.gh, self.pfad, self.heute, "PAT", "a/b", ausfuehren)
        self.assertEqual(len(self.gh.issues), 1)
        titel, text = self.gh.issues[0]
        self.assertIn("nicht gespeichert", titel)
        self.assertNotIn("NEUERTOKEN", text)
        daten = json.loads(self.pfad.read_text(encoding="utf-8"))
        self.assertEqual(daten["erneuert_am"], (self.heute - timedelta(days=35)).isoformat())

    def test_ohne_pat_warnung_zehn_tage_vorher(self):
        self.schreibe(erneuert_vor_tagen=50, laeuft_ab_in_tagen=10)
        tokenpflege.pflege(self.ig, self.gh, self.pfad, self.heute, None, "a/b")
        self.assertEqual(self.ig.erneuert, 0)
        self.assertEqual(len(self.gh.issues), 1)
        self.assertIn("2027-01-01", self.gh.issues[0][0])

    def test_ohne_pat_keine_warnung_vorher(self):
        self.schreibe(erneuert_vor_tagen=49, laeuft_ab_in_tagen=11)
        meldungen = tokenpflege.pflege(self.ig, self.gh, self.pfad, self.heute, None, "a/b")
        self.assertEqual(self.gh.issues, [])
        self.assertTrue(any("gilt noch 11 Tage" in m for m in meldungen))


if __name__ == "__main__":
    unittest.main()
