import random
import tempfile
import unittest
from pathlib import Path

import musik


LIZENZEN = """# Kommentar
a.mp3 | Stiller Morgen – A | ruhig, warm | https://a.example | CC BY 4.0
b.mp3 | Ohne Quelle – B | fröhlich |  | CC0
c.mp3 | Zu kurz
d.mp3 | Fehlt auf der Platte – D | traurig | https://d.example | CC0
wind.wav | Marswind – Perseverance | Wind | https://nasa.example | NASA
"""


class MusikTest(unittest.TestCase):
    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp())
        (self.ordner / "lizenzen.txt").write_text(LIZENZEN, encoding="utf-8")
        for name in ("a.mp3", "b.mp3", "c.mp3", "e.mp3", "notiz.txt", "wind.wav"):
            (self.ordner / name).write_bytes(b"x")

    def test_lizenzen_lesen(self):
        eintraege = musik.lies_lizenzen(self.ordner / "lizenzen.txt")
        self.assertEqual(set(eintraege), {"a.mp3", "d.mp3", "wind.wav"})
        self.assertEqual(eintraege["a.mp3"]["titel"], "Stiller Morgen – A")
        self.assertEqual(eintraege["a.mp3"]["stimmung"], "ruhig, warm")

    def test_nur_lizenzierte_dateien(self):
        stuecke = musik.verfuegbare_stuecke(self.ordner)
        self.assertEqual([s.datei for s in stuecke], ["a.mp3"])     # b ohne Quelle, c unvollständig, d fehlt, e ohne Eintrag, wind.wav ausgeschlossen
        self.assertEqual(stuecke[0].nachweis(), "Musik: Stiller Morgen – A, CC BY 4.0, https://a.example")

    def test_ohne_ordner_oder_datei(self):
        self.assertEqual(musik.verfuegbare_stuecke(self.ordner / "gibtsnicht"), [])
        (self.ordner / "lizenzen.txt").unlink()
        self.assertEqual(musik.verfuegbare_stuecke(self.ordner), [])

    def test_wind(self):
        self.assertEqual(musik.wind(self.ordner), self.ordner / "wind.wav")
        (self.ordner / "wind.wav").unlink()
        self.assertIsNone(musik.wind(self.ordner))

    def test_letzte_fuenf_nicht_wiederholen(self):
        stuecke = [musik.Stueck(f"{i}.mp3", f"T{i}", "", "q", "l", self.ordner / f"{i}.mp3") for i in range(7)]
        letzte = ["0.mp3", "1.mp3", "2.mp3", "3.mp3", "4.mp3", "5.mp3"]       # sechs: nur die letzten fünf zählen
        erlaubt = [s.datei for s in musik.erlaubte(stuecke, letzte)]
        self.assertEqual(erlaubt, ["0.mp3", "6.mp3"])
        for _ in range(20):
            self.assertIn(musik.waehle_ersatz(stuecke, letzte, random.Random()).datei, erlaubt)

    def test_alle_gesperrt_dann_alle_erlaubt(self):
        stuecke = [musik.Stueck("a.mp3", "A", "", "q", "l", Path("a.mp3"))]
        self.assertEqual(musik.erlaubte(stuecke, ["a.mp3"]), stuecke)
        self.assertIsNone(musik.waehle_ersatz([], []))

    def test_echte_lizenzdatei(self):
        eintraege = musik.lies_lizenzen(musik.MUSIK_ORDNER / "lizenzen.txt")
        self.assertIn("wind.wav", eintraege)
        self.assertIsNotNone(musik.wind())


if __name__ == "__main__":
    unittest.main()
