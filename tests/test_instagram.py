import io
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta, timezone

import instagram
from netz import Netz, NetzFehler
from tests.fakes import FakeNetz, instagram_fehler

BERLIN = timezone(timedelta(hours=1))


class InstagramAblaufTest(unittest.TestCase):
    def setUp(self):
        self.netz = FakeNetz()
        self.netz.bei_get("/me?", {"user_id": "1789", "username": "marstagebuch"})
        self.netz.bei_post("/1789/media_publish", {"id": "m1"})
        self.netz.bei_post("/1789/media", {"id": "c1"})
        self.ig = instagram.Instagram(self.netz, "TOKEN123", schlaf=lambda s: None)

    def test_wer_bin_ich(self):
        self.assertEqual(self.ig.wer_bin_ich(), ("1789", "marstagebuch"))
        self.assertTrue(self.netz.gets[0].startswith("https://graph.instagram.com/v27.0/me?"))
        self.assertIn("access_token=TOKEN123", self.netz.gets[0])

    def test_container_warten_veroeffentlichen(self):
        zustaende = iter(["IN_PROGRESS", "IN_PROGRESS", "FINISHED"])
        self.netz.bei_get("/c1?", lambda url, p: {"status_code": next(zustaende), "id": "c1"})
        self.netz.bei_get("/m1?", {"permalink": "https://www.instagram.com/p/abc/"})

        container = self.ig.erstelle_reel("1789", "https://raw.githubusercontent.com/a/b/videos/r.mp4", "Hallo\n\n#Mars")
        self.assertEqual(container, "c1")
        url, daten = self.netz.posts[0]
        self.assertEqual(url, "https://graph.instagram.com/v27.0/1789/media")
        self.assertEqual(daten["media_type"], "REELS")
        self.assertEqual(daten["video_url"], "https://raw.githubusercontent.com/a/b/videos/r.mp4")
        self.assertEqual(daten["share_to_feed"], "true")
        self.assertEqual(daten["caption"], "Hallo\n\n#Mars")
        self.assertEqual(daten["access_token"], "TOKEN123")
        self.assertNotIn("image_url", daten)

        self.assertEqual(self.ig.warte_auf_container("c1", max_sekunden=60, pause=10), "FINISHED")
        self.assertEqual(self.ig.veroeffentliche("1789", "c1"), "m1")
        self.assertEqual(self.netz.posts[1][1]["creation_id"], "c1")
        self.assertEqual(self.ig.permalink("m1"), "https://www.instagram.com/p/abc/")

    def test_status_error_heisst_naechstes_bild(self):
        self.netz.bei_get("/c1?", {"status_code": "ERROR", "status": "Media download failed"})
        with self.assertRaises(instagram.BildNichtLadbar):
            self.ig.warte_auf_container("c1")

    def test_zu_lange_in_arbeit(self):
        self.netz.bei_get("/c1?", {"status_code": "IN_PROGRESS"})
        with self.assertRaises(instagram.BildNichtLadbar):
            self.ig.warte_auf_container("c1", max_sekunden=30, pause=10)

    def test_nicht_im_feed(self):
        self.ig.erstelle_reel("1789", "https://x/y.mp4", "c", im_feed=False)
        self.assertEqual(self.netz.posts[0][1]["share_to_feed"], "false")

    def test_container_fehler_heisst_naechstes_bild(self):
        netz = FakeNetz()
        netz.bei_post("/1789/media", instagram_fehler(9004, "Media could not be fetched"))
        ig = instagram.Instagram(netz, "T")
        with self.assertRaises(instagram.BildNichtLadbar):
            ig.erstelle_reel("1789", "https://x/y.mp4", "c")

    def test_token_fehler_ist_kein_bildfehler(self):
        netz = FakeNetz()
        netz.bei_post("/1789/media", instagram_fehler(190, "Invalid OAuth access token", status=401))
        ig = instagram.Instagram(netz, "T")
        with self.assertRaises(instagram.TokenFehler):
            ig.erstelle_reel("1789", "https://x/y.mp4", "c")
        netz.bei_get("/me?", instagram_fehler(190, "Error validating access token"))
        with self.assertRaises(instagram.TokenFehler):
            ig.wer_bin_ich()

    def test_verbindungsabbruch_beim_veroeffentlichen_ist_unklar(self):
        netz = FakeNetz()
        netz.bei_post("/1789/media_publish", NetzFehler("Keine Verbindung"))
        ig = instagram.Instagram(netz, "T")
        with self.assertRaises(instagram.Unklar):
            ig.veroeffentliche("1789", "c1")

    def test_letzte_beitraege(self):
        self.netz.bei_get("/1789/media?", {"data": [{"id": "m0", "timestamp": "2026-12-22T17:05:00+0000"}]})
        beitraege = self.ig.letzte_beitraege("1789")
        self.assertEqual(beitraege[0]["id"], "m0")
        self.assertIn("fields=id%2Ctimestamp%2Cpermalink%2Ccaption", self.netz.gets[-1])

    def test_token_erneuern(self):
        self.netz.bei_get("/refresh_access_token?", {"access_token": "NEU", "token_type": "bearer", "expires_in": 5183944})
        self.assertEqual(self.ig.erneuere_token(), ("NEU", 5183944))
        self.assertIn("grant_type=ig_refresh_token", self.netz.gets[-1])

    def test_ohne_token_geht_nichts(self):
        with self.assertRaises(instagram.TokenFehler):
            instagram.Instagram(self.netz, "")


class BeitragVonHeuteTest(unittest.TestCase):
    def test_findet_heutigen(self):
        heute = date(2026, 12, 22)
        beitraege = [{"id": "alt", "timestamp": "2026-12-21T17:05:00+0000"},
                     {"id": "neu", "timestamp": "2026-12-22T17:05:00+0000"}]
        self.assertEqual(instagram.beitrag_von_heute(beitraege, heute, BERLIN)["id"], "neu")

    def test_datumsgrenze_in_berlin(self):
        # 23:30 UTC am 21.12. ist in Berlin schon der 22.12.
        beitraege = [{"id": "x", "timestamp": "2026-12-21T23:30:00+0000"}]
        self.assertIsNotNone(instagram.beitrag_von_heute(beitraege, date(2026, 12, 22), BERLIN))
        self.assertIsNone(instagram.beitrag_von_heute(beitraege, date(2026, 12, 21), BERLIN))

    def test_kaputte_zeit(self):
        self.assertIsNone(instagram.beitrag_von_heute([{"timestamp": "gestern"}], date(2026, 12, 22), BERLIN))


class GeheimnisTest(unittest.TestCase):
    def test_token_verschwindet_aus_fehlermeldungen(self):
        netz = Netz(geheimnisse=("GEHEIM123",))
        self.assertEqual(netz.verberge("a GEHEIM123 b"), "a *** b")

        def kaputt(anfrage, timeout=None):
            raise urllib.error.HTTPError(anfrage.full_url, 400, "Bad Request", {}, io.BytesIO(b'{"error":{"code":190}}'))

        original = urllib.request.urlopen
        urllib.request.urlopen = kaputt
        try:
            with self.assertRaises(NetzFehler) as kontext:
                netz.get_json("https://graph.instagram.com/v27.0/me", {"access_token": "GEHEIM123"})
        finally:
            urllib.request.urlopen = original
        self.assertNotIn("GEHEIM123", str(kontext.exception))
        self.assertEqual(kontext.exception.status, 400)
        self.assertEqual(kontext.exception.antwort["error"]["code"], 190)


if __name__ == "__main__":
    unittest.main()
