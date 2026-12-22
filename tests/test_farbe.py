import unittest

import farbe
from tests.fakes import FakeAusfuehren, baue_jpeg, werkzeug_attrappe


class EntwickelnTest(unittest.TestCase):
    def test_zwei_ffmpeg_laeufe_und_farbbild(self):
        werkzeug = werkzeug_attrappe()
        ergebnis = farbe.entwickle(baue_jpeg(1648, 1200, kanaele=1), 1648, 1200, werkzeug)
        befehle = werkzeug.befehle("ffmpeg")
        self.assertEqual(len(befehle), 2)
        self.assertIn("-pix_fmt gray", " ".join(befehle[0]))
        self.assertIn("-pix_fmt bayer_rggb8 -s 1648x1200", " ".join(befehle[1]))
        self.assertIn("chromanr", " ".join(befehle[1]))
        self.assertTrue(ergebnis.startswith(b"\xff\xd8"))
        from jpeg import jpeg_kanaele
        self.assertEqual(jpeg_kanaele(ergebnis), 3)

    def test_ffmpeg_scheitert(self):
        with self.assertRaises(farbe.FarbFehler) as k:
            farbe.entwickle(b"x", 10, 10, werkzeug_attrappe(ffmpeg_code=1))
        self.assertIn("Testfehler", str(k.exception))

    def test_keine_ausgabe(self):
        with self.assertRaises(farbe.FarbFehler):
            farbe.entwickle(b"x", 10, 10, FakeAusfuehren(returncode=0))


class LookTest(unittest.TestCase):
    def test_veredeln_und_vorschau(self):
        werkzeug = werkzeug_attrappe()
        bild = baue_jpeg(1648, 1200)
        self.assertEqual(farbe.veredle(bild, werkzeug), bild)
        self.assertEqual(farbe.veredle(bild, werkzeug, farbe.LOOK_MILD), bild)
        self.assertEqual(farbe.vorschau(bild, werkzeug), bild)
        filter_texte = [b[b.index("-vf") + 1] for b in werkzeug.befehle("ffmpeg")]
        self.assertEqual(filter_texte[0], farbe.LOOK_STARK)
        self.assertEqual(filter_texte[1], farbe.LOOK_MILD)
        self.assertEqual(filter_texte[2], "scale=640:-2")
        self.assertIn("-q:v 5", " ".join(werkzeug.befehle("ffmpeg")[2]))

    def test_look_behaelt_marsfarbe(self):
        self.assertIn("independence=0", farbe.LOOK_STARK)      # kein Weißabgleich je Kanal

    def test_fehler(self):
        with self.assertRaises(farbe.FarbFehler):
            farbe.veredle(b"x", werkzeug_attrappe(ffmpeg_code=1))


class BildwerteTest(unittest.TestCase):
    def test_drei_messungen(self):
        werkzeug = werkzeug_attrappe(bildwerte={"SATAVG": 21.5, "YAVG": 128.0, "YHIGH": 155.0})
        werte = farbe.bildwerte(baue_jpeg(1328, 1184), werkzeug)
        self.assertEqual(werte, {"helligkeit": 128.0, "saettigung": 21.5, "kontrast": 45.0,
                                 "links_hell": 155.0, "rechts_hell": 155.0})
        filter_texte = [b[b.index("-vf") + 1] for b in werkzeug.befehle("ffmpeg")]
        self.assertEqual(filter_texte[0], "signalstats,metadata=print:file=-")
        self.assertTrue(filter_texte[1].startswith("crop=iw/2:ih:0:0,"))
        self.assertTrue(filter_texte[2].startswith("crop=iw/2:ih:iw/2:0,"))

    def test_ohne_werte_fehler(self):
        with self.assertRaises(farbe.FarbFehler):
            farbe.bildwerte(b"x", FakeAusfuehren(stdout="nichts"))


class PruefeWerteTest(unittest.TestCase):
    def gut(self, **extra):
        werte = {"helligkeit": 130.0, "saettigung": 20.0, "links_hell": 160.0, "rechts_hell": 160.0}
        werte.update(extra)
        return werte

    def test_gutes_bild(self):
        self.assertIsNone(farbe.pruefe_werte(self.gut()))

    def test_messwerte_vom_22_12_2026(self):
        # Himmels-/Kalibrierbild der Mastcam: Sättigung 4,9
        self.assertIn("farblos", farbe.pruefe_werte(self.gut(saettigung=4.9)))
        # Vignette: rechte Hälfte YHIGH 20
        self.assertIn("Vignette", farbe.pruefe_werte(self.gut(saettigung=9.4, rechts_hell=20.0)))
        # MAHLI-Hilfsbild: Sättigung 0
        self.assertIn("farblos", farbe.pruefe_werte(self.gut(saettigung=0.0)))
        # echte Fotos: Sättigung 18-28, Helligkeit 110-150
        self.assertIsNone(farbe.pruefe_werte(self.gut(saettigung=18.6, helligkeit=111.7, links_hell=160, rechts_hell=150)))

    def test_zu_dunkel(self):
        self.assertIn("dunkel", farbe.pruefe_werte(self.gut(helligkeit=12.0)))


if __name__ == "__main__":
    unittest.main()
