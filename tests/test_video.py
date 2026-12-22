import tempfile
import unittest
from pathlib import Path

import video
from tests.fakes import FakeAusfuehren, werkzeug_attrappe


class BefehlTest(unittest.TestCase):
    def test_ohne_ton(self):
        befehl = video.baue_befehl(Path("f.jpg"), 1648, 1200, Path("o.mp4"))
        text = " ".join(befehl)
        self.assertEqual(befehl[0], "ffmpeg")
        self.assertIn("anullsrc=channel_layout=stereo:sample_rate=48000", text)
        self.assertIn("-map [v] -map 1:a", text)
        self.assertIn("zoompan=z='1+0.08*on/299'", text)
        self.assertIn("gblur=sigma=40", text)
        self.assertIn("scale=993:1766:force_original_aspect_ratio=decrease", text)
        self.assertIn("overlay=(W-w)/2:(H-h)/2", text)
        self.assertIn("s=1080x1920:fps=25", text)
        self.assertIn("-c:v libx264", text)
        self.assertIn("-c:a aac -b:a 128k -ar 48000 -ac 2", text)
        self.assertIn("-movflags +faststart", text)
        self.assertIn("-t 12", text)
        self.assertEqual(befehl[-1], "o.mp4")

    def test_mit_musik_und_wind(self):
        befehl = video.baue_befehl(Path("f.jpg"), 1024, 1024, Path("o.mp4"),
                                   Path("m.mp3"), 8.0, Path("w.wav"), 40.0)
        text = " ".join(befehl)
        self.assertEqual(befehl[befehl.index("-i") + 1], "f.jpg")
        self.assertIn("-i m.mp3 -i w.wav", text)
        self.assertIn("[1:a]aformat", text)
        self.assertIn("[2:a]aformat", text)
        self.assertIn("volume=0.8[m]", text)
        self.assertIn("volume=0.2[w]", text)
        self.assertIn("[m][w]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[a]", text)
        self.assertIn("-map [v] -map [a]", text)
        self.assertIn("afade=t=in:st=0:d=2.0,afade=t=out:st=10.0:d=2.0", text)
        self.assertIn("[m0]asplit=3", text)          # 8 s Musik wird geschleift
        self.assertIn("acrossfade=d=1.00", text)
        self.assertIn("[w0]anull[w1]", text)         # 40 s Wind nicht
        self.assertNotIn("anullsrc", text)

    def test_nur_wind(self):
        befehl = video.baue_befehl(Path("f.jpg"), 1024, 1024, Path("o.mp4"), wind=Path("w.wav"), wind_dauer=40.0)
        text = " ".join(befehl)
        self.assertIn("-map [v] -map [w]", text)
        self.assertNotIn("amix", text)


class SchleifeTest(unittest.TestCase):
    def test_lange_aufnahme_wird_durchgereicht(self):
        self.assertEqual(video.schleife("x", 30.0, "y"), "[x]anull[y]")
        self.assertEqual(video.schleife("x", None, "y"), "[x]anull[y]")

    def test_kurze_aufnahme_wird_mit_ueberblendung_wiederholt(self):
        f = video.schleife("x", 5.0, "y")
        self.assertIn("asplit=5", f)                 # ceil(13/4)+1
        self.assertEqual(f.count("acrossfade"), 4)
        self.assertTrue(f.endswith("[y]"))

    def test_sehr_kurze_aufnahme(self):
        f = video.schleife("x", 0.5, "y")
        self.assertIn("asplit=38", f)                # 13 s / (0,5 s - 0,17 s) + 1
        self.assertIn("acrossfade=d=0.17", f)
        self.assertIn("asplit=40", video.schleife("x", 0.3, "y"))   # Obergrenze


class ErzeugeReelTest(unittest.TestCase):
    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp())
        self._alt = video.ffmpeg_vorhanden
        video.ffmpeg_vorhanden = lambda: True

    def tearDown(self):
        video.ffmpeg_vorhanden = self._alt

    def test_schreibt_foto_und_ruft_ffmpeg(self):
        werkzeug = werkzeug_attrappe(audio_dauer=8.0)
        aus = video.erzeuge_reel(b"\xff\xd8JPEGDATEN", 1648, 1200, self.ordner / "ausgabe" / "r.mp4",
                                 Path("m.mp3"), Path("w.wav"), ausfuehren=werkzeug)
        self.assertTrue(aus.is_file())
        self.assertEqual((self.ordner / "ausgabe" / "r.jpg").read_bytes(), b"\xff\xd8JPEGDATEN")
        self.assertEqual(len(werkzeug.befehle("ffprobe")), 2)
        ffmpeg = werkzeug.befehle("ffmpeg")[0]
        self.assertIn("asplit=3", " ".join(ffmpeg))
        self.assertEqual(ffmpeg[-1], str(aus))

    def test_ffmpeg_fehlt(self):
        video.ffmpeg_vorhanden = lambda: False
        with self.assertRaises(video.VideoFehler):
            video.erzeuge_reel(b"x", 10, 10, self.ordner / "r.mp4", ausfuehren=werkzeug_attrappe())

    def test_ffmpeg_scheitert(self):
        with self.assertRaises(video.VideoFehler) as k:
            video.erzeuge_reel(b"x", 10, 10, self.ordner / "r.mp4", ausfuehren=werkzeug_attrappe(ffmpeg_code=1))
        self.assertIn("Testfehler", str(k.exception))

    def test_keine_ausgabedatei(self):
        with self.assertRaises(video.VideoFehler):
            video.erzeuge_reel(b"x", 10, 10, self.ordner / "r.mp4", ausfuehren=FakeAusfuehren(returncode=0))

    def test_audio_dauer(self):
        self.assertEqual(video.audio_dauer(Path("m.mp3"), werkzeug_attrappe(audio_dauer=12.5)), 12.5)
        self.assertIsNone(video.audio_dauer(Path("m.mp3"), FakeAusfuehren(stdout="kaputt")))


if __name__ == "__main__":
    unittest.main()
