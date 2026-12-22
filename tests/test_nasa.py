import unittest

import nasa
from jpeg import jpeg_kanaele, jpeg_kopf
from tests.fakes import FakeNetz, baue_jpeg, feed_eintrag, feed_seite, werkzeug_attrappe


class JpegTest(unittest.TestCase):
    def test_masse_aus_bildkopf(self):
        self.assertEqual(nasa.jpeg_masse(baue_jpeg(1648, 1200)), (1648, 1200))
        self.assertEqual(nasa.jpeg_masse(baue_jpeg(1024, 512, auffuellen=5000)), (1024, 512))

    def test_kanaele(self):
        self.assertEqual(jpeg_kanaele(baue_jpeg(1648, 1200)), 3)
        self.assertEqual(jpeg_kanaele(baue_jpeg(1648, 1200, kanaele=1)), 1)
        self.assertEqual(jpeg_kopf(baue_jpeg(1328, 1184, kanaele=1)), (1328, 1184, 1))

    def test_kein_jpeg(self):
        self.assertIsNone(nasa.jpeg_masse(b"\x89PNG\r\n\x1a\n" + b"\x00" * 50))
        self.assertIsNone(nasa.jpeg_masse(b""))
        self.assertIsNone(nasa.jpeg_masse(b"\xff\xd8\xff\xd9"))
        self.assertIsNone(jpeg_kanaele(b"nix"))


class PruefeBildTest(unittest.TestCase):
    def test_gute_bilder(self):
        self.assertIsNone(nasa.pruefe_bild(baue_jpeg(1648, 1200)))    # volles Mastcam-Bild
        self.assertIsNone(nasa.pruefe_bild(baue_jpeg(1328, 1184)))    # Mastcam-Teilbild
        self.assertIsNone(nasa.pruefe_bild(baue_jpeg(1152, 1152)))    # kleinstes erlaubtes Teilbild
        self.assertIsNone(nasa.pruefe_bild(baue_jpeg(1632, 1200)))    # MAHLI
        self.assertIsNone(nasa.pruefe_bild(baue_jpeg(1100, 2000)))    # Hochformat 1:1,8

    def test_zu_klein(self):
        self.assertIn("zu schmal", nasa.pruefe_bild(baue_jpeg(848, 848)))      # kleine Farb-Teilbilder
        self.assertIn("zu schmal", nasa.pruefe_bild(baue_jpeg(1024, 1024)))    # Navcam-Größe
        self.assertIn("zu niedrig", nasa.pruefe_bild(baue_jpeg(1648, 600)))

    def test_seitenverhaeltnis(self):
        self.assertIn("Seitenverhältnis", nasa.pruefe_bild(baue_jpeg(2640, 1000)))  # 2.64:1 Streifen
        self.assertIn("Seitenverhältnis", nasa.pruefe_bild(baue_jpeg(1100, 2300)))  # schmaler als 1:2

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

    def test_nur_farbkameras(self):
        for kamera in ("NAV_LEFT_B", "NAV_RIGHT_B", "CHEMCAM_RMI", "FHAZ_LEFT_B", "MARDI", "RHAZ_RIGHT_B"):
            self.assertFalse(nasa.ist_brauchbar(feed_eintrag(1, 5110, kamera=kamera), set()), kamera)
        self.assertEqual(nasa.ERLAUBTE_KAMERAS, ("MAST_LEFT", "MAST_RIGHT", "MAHLI"))
        for kamera in nasa.ERLAUBTE_KAMERAS:
            self.assertTrue(nasa.ist_brauchbar(feed_eintrag(1, 5110, kamera=kamera), set()))

    def test_bekannte_bilder_raus(self):
        e = feed_eintrag(7, 5110)
        self.assertFalse(nasa.ist_brauchbar(e, {7}))
        self.assertFalse(nasa.ist_brauchbar(e, {"BILD0007"}))

    def test_kein_jpg_link_raus(self):
        self.assertFalse(nasa.ist_brauchbar(feed_eintrag(1, 5110, endung=".png"), set()))


class LiesEintraegeTest(unittest.TestCase):
    def test_haelt_nach_sieben_marstagen_an(self):
        self.assertEqual(nasa.MARSTAGE, 7)
        netz = FakeNetz()
        netz.bei_get("page=0&", feed_seite([feed_eintrag(1, 5110), feed_eintrag(2, 5109)], True, 0))
        netz.bei_get("page=1&", feed_seite([feed_eintrag(3, 5106), feed_eintrag(4, 5104)], True, 1))
        netz.bei_get("page=2&", feed_seite([feed_eintrag(5, 5104), feed_eintrag(6, 5103)], True, 2))
        netz.bei_get("page=3&", feed_seite([feed_eintrag(7, 5103)], True, 3))
        gefunden = nasa.lies_eintraege(netz, set())
        self.assertEqual(sorted(e["id"] for e in gefunden), [1, 2, 3, 4, 5])      # 5104 ist noch drin, 5103 nicht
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
        eintraege = [feed_eintrag(i, 5110, "MAST_RIGHT") for i in range(1, 6)]
        eintraege += [feed_eintrag(10, 5110, "MAST_LEFT"), feed_eintrag(11, 5109, "MAHLI")]
        geordnet = nasa.ordne_abwechselnd(eintraege)
        self.assertEqual([e["instrument"] for e in geordnet[:3]], ["MAST_LEFT", "MAST_RIGHT", "MAHLI"])
        self.assertEqual(len(geordnet), 7)

    def test_neuer_marstag_zuerst(self):
        geordnet = nasa.ordne_abwechselnd([feed_eintrag(1, 5108, "MAST_LEFT"), feed_eintrag(2, 5110, "MAST_LEFT")])
        self.assertEqual(geordnet[0]["sol"], 5110)

    def test_aufnahmereihe(self):
        e = feed_eintrag(1, 5109, "MAST_RIGHT")
        e["imageid"] = "5109MR1104610012603269C00_DXXX"
        self.assertEqual(nasa.aufnahmereihe(e), "5109MR110461")
        self.assertEqual(nasa.aufnahmereihe({"imageid": "kurz"}), "kurz")

    def test_mosaik_wird_nicht_komplett_genommen(self):
        # 20 Teile eines Mosaiks (Reihe A), dazu zwei Einzelbilder (Reihen B und C), alle MAST_RIGHT
        eintraege = []
        for i in range(20):
            e = feed_eintrag(i + 1, 5110, "MAST_RIGHT"); e["imageid"] = f"5110MR110461{i:03d}2603{i:03d}C00_DXXX"; eintraege.append(e)
        for i, reihe in enumerate(("110470", "110480")):
            e = feed_eintrag(30 + i, 5110, "MAST_RIGHT"); e["imageid"] = f"5110MR{reihe}0012603999C00_DXXX"; eintraege.append(e)
        geordnet = nasa.ordne_abwechselnd(eintraege)
        self.assertEqual(len(geordnet), 2 + nasa.MAX_JE_REIHE)            # je Reihe höchstens MAX_JE_REIHE
        reihen = [nasa.aufnahmereihe(e) for e in geordnet[:3]]
        self.assertEqual(len(set(reihen)), 3)                              # erst aus jeder Reihe eins


class SammleKandidatenTest(unittest.TestCase):
    def test_alle_geprueft_und_ohne_doppelte(self):
        netz = FakeNetz()
        eintraege = []
        for i in range(1, 15):
            kamera = ["MAST_LEFT", "MAST_RIGHT", "MAHLI"][i % 3]
            e = feed_eintrag(i, 5110, kamera)
            eintraege.append(e)
            if i == 4:
                netz.bilder[e["https_url"]] = baue_jpeg(2640, 1000)       # falsches Verhältnis
            elif i == 5:
                netz.bilder[e["https_url"]] = (b"<html>", "text/html")    # kein Bild
            elif i == 6:
                pass                                                     # 404
            else:
                netz.bilder[e["https_url"]] = baue_jpeg(1648, 1200)
        eintraege.append(dict(eintraege[0]))                              # Dublette
        netz.bei_get("page=0&", feed_seite(eintraege, False, 0))

        kandidaten, protokoll = nasa.sammle_kandidaten(netz, set(), ausfuehren=werkzeug_attrappe())
        self.assertEqual(len(kandidaten), 11)                               # 14 − 3 schlechte, Dublette nur einmal
        self.assertEqual(len({k.imageid for k in kandidaten}), 11)
        self.assertNotIn("BILD0004", [k.imageid for k in kandidaten])
        self.assertTrue(any("abgelehnt" in z for z in protokoll))
        self.assertTrue(any("fehlgeschlagen" in z for z in protokoll))
        foto = kandidaten[0]
        self.assertEqual((foto.breite, foto.hoehe), (1648, 1200))
        self.assertTrue(foto.daten.startswith(b"\xff\xd8"))
        self.assertFalse(foto.entwickelt)
        self.assertIn("Marstag 5110", foto.kurz())
        self.assertEqual(foto.werte["kontrast"], 50.0)
        self.assertIn("davon 0 aus Rohdaten entwickelt", protokoll[-1])

    def test_hoechstens_vorauswahl(self):
        netz = FakeNetz()
        eintraege = []
        for i in range(1, 31):
            e = feed_eintrag(i, 5110, ["MAST_LEFT", "MAST_RIGHT", "MAHLI"][i % 3])
            e["imageid"] = f"5110M{i:07d}C00_DXXX"                             # jede eine eigene Reihe
            eintraege.append(e)
            netz.bilder[e["https_url"]] = baue_jpeg(1648, 1200)
        netz.bei_get("page=0&", feed_seite(eintraege, False, 0))
        kandidaten, _ = nasa.sammle_kandidaten(netz, set(), ausfuehren=werkzeug_attrappe())
        self.assertEqual(len(kandidaten), nasa.MAX_KANDIDATEN)
        self.assertEqual(nasa.MAX_KANDIDATEN, 24)

    def test_rohbild_wird_entwickelt_und_hilfsbild_verworfen(self):
        netz = FakeNetz()
        roh = feed_eintrag(1, 5110, "MAST_RIGHT")
        grau = feed_eintrag(2, 5110, "MAHLI")
        netz.bilder[roh["https_url"]] = baue_jpeg(1328, 1184, kanaele=1)    # Bayer-Raster
        netz.bilder[grau["https_url"]] = baue_jpeg(1584, 1184, kanaele=1)   # MAHLI schwarz-weiß
        netz.bei_get("page=0&", feed_seite([roh, grau], False, 0))
        werkzeug = werkzeug_attrappe()
        kandidaten, protokoll = nasa.sammle_kandidaten(netz, set(), ausfuehren=werkzeug)
        self.assertEqual([k.imageid for k in kandidaten], ["BILD0001"])
        self.assertTrue(kandidaten[0].entwickelt)
        self.assertEqual(jpeg_kanaele(kandidaten[0].daten), 3)
        self.assertEqual((kandidaten[0].breite, kandidaten[0].hoehe), (1328, 1184))
        self.assertIn("Farbe aus Rohdaten entwickelt", kandidaten[0].kurz())
        self.assertTrue(any("BILD0002: abgelehnt, Schwarz-Weiß-Hilfsbild" in z for z in protokoll))
        self.assertIn("davon 1 aus Rohdaten entwickelt", protokoll[-1])
        laeufe = [" ".join(b) for b in werkzeug.befehle("ffmpeg")]
        self.assertIn("-s 1328x1184", laeufe[1])
        self.assertTrue(any("normalize=independence=0" in l for l in laeufe))     # starker Look fürs Rohbild
        self.assertFalse(any("saturation=1.1," in l for l in laeufe))

    def test_flaue_bilder_werden_abgelehnt(self):
        import os
        netz = FakeNetz()
        gut, flau, dunkel = feed_eintrag(1, 5110), feed_eintrag(2, 5110), feed_eintrag(3, 5110)
        netz.bilder[gut["https_url"]] = baue_jpeg(1648, 1200)
        netz.bilder[flau["https_url"]] = baue_jpeg(1648, 1200, auffuellen=30000)    # Größe markiert das flaue Bild
        netz.bilder[dunkel["https_url"]] = baue_jpeg(1648, 1200, auffuellen=60000)
        netz.bei_get("page=0&", feed_seite([gut, flau, dunkel], False, 0))

        def werte(pfad):
            groesse = os.path.getsize(pfad)
            if groesse > 50000:
                return {"YAVG": 10.0}
            if groesse > 20000:
                return {"SATAVG": 4.9}
            return {}
        werkzeug = werkzeug_attrappe(bildwerte=werte)
        kandidaten, protokoll = nasa.sammle_kandidaten(netz, set(), ausfuehren=werkzeug)
        self.assertEqual([k.imageid for k in kandidaten], ["BILD0001"])
        laeufe = [" ".join(b) for b in werkzeug.befehle("ffmpeg")]
        self.assertEqual(sum("saturation=1.1," in l for l in laeufe), 1)          # milder Look nur fürs gute Bild
        self.assertTrue(any("BILD0002: abgelehnt, fast farblos" in z for z in protokoll))
        self.assertTrue(any("BILD0003: abgelehnt, zu dunkel" in z for z in protokoll))

    def test_entwicklung_scheitert_bild_wird_uebersprungen(self):
        netz = FakeNetz()
        roh = feed_eintrag(1, 5110, "MAST_LEFT")
        netz.bilder[roh["https_url"]] = baue_jpeg(1648, 1200, kanaele=1)
        netz.bei_get("page=0&", feed_seite([roh], False, 0))
        kandidaten, protokoll = nasa.sammle_kandidaten(netz, set(), ausfuehren=werkzeug_attrappe(ffmpeg_code=1))
        self.assertEqual(kandidaten, [])
        self.assertTrue(any("Farbentwicklung fehlgeschlagen" in z for z in protokoll))

    def test_bekannte_werden_uebersprungen(self):
        netz = FakeNetz()
        e1, e2 = feed_eintrag(1, 5110), feed_eintrag(2, 5110)
        netz.bilder[e1["https_url"]] = baue_jpeg(1648, 1200)
        netz.bilder[e2["https_url"]] = baue_jpeg(1648, 1200)
        netz.bei_get("page=0&", feed_seite([e1, e2], False, 0))
        kandidaten, _ = nasa.sammle_kandidaten(netz, {1}, ausfuehren=werkzeug_attrappe())
        self.assertEqual([k.id for k in kandidaten], [2])


if __name__ == "__main__":
    unittest.main()
