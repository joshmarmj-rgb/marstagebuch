import unittest

import nasa
from tests.fakes import FakeNetz, baue_jpeg, feed_eintrag, feed_seite


class JpegTest(unittest.TestCase):
    def test_masse_aus_bildkopf(self):
        self.assertEqual(nasa.jpeg_masse(baue_jpeg(1648, 1200)), (1648, 1200))
        self.assertEqual(nasa.jpeg_masse(baue_jpeg(1024, 512, auffuellen=5000)), (1024, 512))

    def test_kein_jpeg(self):
        self.assertIsNone(nasa.jpeg_masse(b"\x89PNG\r\n\x1a\n" + b"\x00" * 50))
        self.assertIsNone(nasa.jpeg_masse(b""))
        self.assertIsNone(nasa.jpeg_masse(b"\xff\xd8\xff\xd9"))


class PruefeBildTest(unittest.TestCase):
    def test_gute_bilder(self):
        self.assertIsNone(nasa.pruefe_bild(baue_jpeg(1648, 1200)))
        self.assertIsNone(nasa.pruefe_bild(baue_jpeg(1080, 1350)))    # 4:5
        self.assertIsNone(nasa.pruefe_bild(baue_jpeg(1910, 1000)))    # 1.91:1
        self.assertIsNone(nasa.pruefe_bild(baue_jpeg(1024, 512)))     # 2:1 Navcam-Teilbild
        self.assertIsNone(nasa.pruefe_bild(baue_jpeg(1000, 1500)))    # 2:3
        self.assertIsNone(nasa.pruefe_bild(baue_jpeg(800, 800)))

    def test_zu_schmal(self):
        self.assertIn("zu schmal", nasa.pruefe_bild(baue_jpeg(640, 480)))

    def test_seitenverhaeltnis(self):
        self.assertIn("Seitenverhältnis", nasa.pruefe_bild(baue_jpeg(2400, 1000)))  # 2.4:1 Streifen
        self.assertIn("Seitenverhältnis", nasa.pruefe_bild(baue_jpeg(800, 1700)))   # schmaler als 1:2

    def test_kein_jpeg(self):
        self.assertIn("kein JPEG", nasa.pruefe_bild(b"<html>Fehler</html>", "text/html"))

    def test_zu_gross(self):
        self.assertIn("zu groß", nasa.pruefe_bild(baue_jpeg(1600, 1200, auffuellen=nasa.MAX_BYTES)))


class FeedFilterTest(unittest.TestCase):
    def test_brauchbar(self):
        self.assertTrue(nasa.ist_brauchbar(feed_eintrag(1, 5110), set()))

    def test_thumbnail_raus(self):
        self.assertFalse(nasa.ist_brauchbar(feed_eintrag(1, 5110, thumb=True), set()))
        e = feed_eintrag(2, 5110)
        e["extended"]["sample_type"] = "thumbnail"
        self.assertFalse(nasa.ist_brauchbar(e, set()))

    def test_falsche_kamera_raus(self):
        for kamera in ("CHEMCAM_RMI", "FHAZ_LEFT_B", "MARDI", "RHAZ_RIGHT_B"):
            self.assertFalse(nasa.ist_brauchbar(feed_eintrag(1, 5110, kamera=kamera), set()))
        for kamera in nasa.ERLAUBTE_KAMERAS:
            self.assertTrue(nasa.ist_brauchbar(feed_eintrag(1, 5110, kamera=kamera), set()))

    def test_bekannte_bilder_raus(self):
        e = feed_eintrag(7, 5110)
        self.assertFalse(nasa.ist_brauchbar(e, {7}))
        self.assertFalse(nasa.ist_brauchbar(e, {"BILD0007"}))

    def test_kein_jpg_link_raus(self):
        self.assertFalse(nasa.ist_brauchbar(feed_eintrag(1, 5110, endung=".png"), set()))


class LiesEintraegeTest(unittest.TestCase):
    def test_haelt_nach_drei_marstagen_an(self):
        netz = FakeNetz()
        netz.bei_get("page=0&", feed_seite([feed_eintrag(1, 5110), feed_eintrag(2, 5109)], True, 0))
        netz.bei_get("page=1&", feed_seite([feed_eintrag(3, 5109), feed_eintrag(4, 5108)], True, 1))
        netz.bei_get("page=2&", feed_seite([feed_eintrag(5, 5108), feed_eintrag(6, 5107)], True, 2))
        netz.bei_get("page=3&", feed_seite([feed_eintrag(7, 5107)], True, 3))
        gefunden = nasa.lies_eintraege(netz, set())
        self.assertEqual(sorted(e["id"] for e in gefunden), [1, 2, 3, 4, 5])
        self.assertEqual(len([g for g in netz.gets if "page=" in g]), 3)   # Seite 3 nie geladen

    def test_haelt_ohne_weitere_seiten_an(self):
        netz = FakeNetz()
        netz.bei_get("page=0&", feed_seite([feed_eintrag(1, 5110)], False, 0))
        self.assertEqual(len(nasa.lies_eintraege(netz, set())), 1)
        self.assertEqual(len(netz.gets), 1)

    def test_leere_seite(self):
        netz = FakeNetz()
        netz.bei_get("page=0&", feed_seite([], True, 0))
        self.assertEqual(nasa.lies_eintraege(netz, set()), [])


class OrdnungTest(unittest.TestCase):
    def test_kameras_wechseln_ab(self):
        eintraege = [feed_eintrag(i, 5110, "NAV_RIGHT_B") for i in range(1, 6)]
        eintraege += [feed_eintrag(10, 5110, "MAST_LEFT"), feed_eintrag(11, 5109, "MAHLI")]
        geordnet = nasa.ordne_abwechselnd(eintraege)
        self.assertEqual([e["instrument"] for e in geordnet[:3]], ["MAST_LEFT", "NAV_RIGHT_B", "MAHLI"])
        self.assertEqual(len(geordnet), 7)

    def test_neuer_marstag_zuerst(self):
        geordnet = nasa.ordne_abwechselnd([feed_eintrag(1, 5108, "MAST_LEFT"), feed_eintrag(2, 5110, "MAST_LEFT")])
        self.assertEqual(geordnet[0]["sol"], 5110)


class SammleKandidatenTest(unittest.TestCase):
    def test_hoechstens_acht_geprueft_und_ohne_doppelte(self):
        netz = FakeNetz()
        eintraege = []
        for i in range(1, 15):
            kamera = ["MAST_LEFT", "NAV_RIGHT_B", "MAHLI"][i % 3]
            e = feed_eintrag(i, 5110, kamera)
            eintraege.append(e)
            if i == 4:
                netz.bilder[e["https_url"]] = baue_jpeg(2400, 1000)       # falsches Verhältnis
            elif i == 5:
                netz.bilder[e["https_url"]] = (b"<html>", "text/html")    # kein Bild
            elif i == 6:
                pass                                                     # 404
            else:
                netz.bilder[e["https_url"]] = baue_jpeg(1648, 1200)
        eintraege.append(dict(eintraege[0]))                              # Dublette
        netz.bei_get("page=0&", feed_seite(eintraege, False, 0))

        kandidaten, protokoll = nasa.sammle_kandidaten(netz, set())
        self.assertEqual(len(kandidaten), 8)
        self.assertEqual(len({k.imageid for k in kandidaten}), 8)
        self.assertNotIn("BILD0004", [k.imageid for k in kandidaten])
        self.assertTrue(any("abgelehnt" in z for z in protokoll))
        self.assertTrue(any("fehlgeschlagen" in z for z in protokoll))
        foto = kandidaten[0]
        self.assertEqual((foto.breite, foto.hoehe), (1648, 1200))
        self.assertTrue(foto.daten.startswith(b"\xff\xd8"))
        self.assertIn("Marstag 5110", foto.kurz())

    def test_bekannte_werden_uebersprungen(self):
        netz = FakeNetz()
        e1, e2 = feed_eintrag(1, 5110), feed_eintrag(2, 5110)
        netz.bilder[e1["https_url"]] = baue_jpeg(1648, 1200)
        netz.bilder[e2["https_url"]] = baue_jpeg(1648, 1200)
        netz.bei_get("page=0&", feed_seite([e1, e2], False, 0))
        kandidaten, _ = nasa.sammle_kandidaten(netz, {1})
        self.assertEqual([k.id for k in kandidaten], [2])


if __name__ == "__main__":
    unittest.main()
