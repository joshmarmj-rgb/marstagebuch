import json
import random
import unittest

import musik
import texter
from nasa import Foto
from tests.fakes import FakeClaude, baue_jpeg


def stueck(name, titel="Titel", stimmung="ruhig"):
    return musik.Stueck(name, titel, stimmung, "https://q.example", "CC BY 4.0", __import__("pathlib").Path(name))


def foto(nr=1, sol=5110, kamera="MAST_LEFT"):
    return Foto(id=nr, imageid=f"BILD{nr:04d}", sol=sol, kamera=kamera,
                url=f"https://mars.nasa.gov/x/{nr}.JPG", aufgenommen="2026-12-21T13:09:33.000Z",
                credit="NASA/JPL-Caltech", breite=1648, hoehe=1200, groesse=200000,
                daten=baue_jpeg(1648, 1200))


GUT = ("Heute habe ich lange auf den Horizont geschaut. Er hat zurückgeschaut, glaube ich. "
       "Zwischen uns nur Staub und ein paar Steine, die sich nicht bewegen. Ich auch nicht. "
       "Wir verstehen uns.")


class NormalisierenTest(unittest.TestCase):
    def test_anfang_und_ende_werden_gesetzt(self):
        text = texter.normalisiere(GUT, 5110)
        self.assertTrue(text.startswith("Marstag 5110."))
        self.assertTrue(text.endswith("Gute Nacht, Erde."))
        self.assertIsNone(texter.pruefe_text(text, 5110))

    def test_falscher_marstag_und_doppeltes_ende_werden_bereinigt(self):
        text = texter.normalisiere("Marstag 5009. " + GUT + " Gute Nacht, Erde!", 5110)
        self.assertTrue(text.startswith("Marstag 5110. Heute"))
        self.assertEqual(text.count("Gute Nacht"), 1)
        self.assertNotIn("5009", text)

    def test_anfuehrungszeichen_und_zeilenumbrueche(self):
        text = texter.normalisiere('"Heute\n\nStaub.\nMorgen auch."', 5110)
        self.assertEqual(text, "Marstag 5110. Heute Staub. Morgen auch. Gute Nacht, Erde.")


class PruefeTextTest(unittest.TestCase):
    def test_zu_kurz_und_zu_lang(self):
        self.assertIn("zu kurz", texter.pruefe_text("Marstag 5110. Staub. Gute Nacht, Erde.", 5110))
        lang = "Marstag 5110. " + "Staub " * 60 + "Gute Nacht, Erde."
        self.assertIn("zu lang", texter.pruefe_text(lang, 5110))

    def test_emoji_und_hashtag(self):
        text = texter.normalisiere(GUT + " 🚀", 5110)
        self.assertIn("Emojis", texter.pruefe_text(text, 5110))
        text = texter.normalisiere(GUT + " #Mars", 5110)
        self.assertIn("Hashtags", texter.pruefe_text(text, 5110))

    def test_falscher_anfang(self):
        self.assertIn("beginnt nicht", texter.pruefe_text("Marstag 1. " + GUT + " Gute Nacht, Erde.", 5110))


class ErsatztextTest(unittest.TestCase):
    def test_alle_dreissig_texte_halten_die_regeln(self):
        texte = texter.lade_texte()
        self.assertEqual(len(texte), 30)
        for vorlage in texte:
            text = vorlage.replace("{sol}", "5110")
            self.assertIsNone(texter.pruefe_text(text, 5110), text)

    def test_setzt_marstag_ein_und_meidet_benutzte(self):
        texte = ["Marstag {sol}. A. Gute Nacht, Erde.", "Marstag {sol}. B. Gute Nacht, Erde."]
        letzte = ["Marstag 5100. A. Gute Nacht, Erde."]
        for _ in range(10):
            text = texter.ersatztext(5110, letzte, texte, random.Random(1))
            self.assertEqual(text, "Marstag 5110. B. Gute Nacht, Erde.")

    def test_alle_benutzt_dann_irgendeiner(self):
        texte = ["Marstag {sol}. A. Gute Nacht, Erde."]
        self.assertEqual(texter.ersatztext(5, ["Marstag 1. A. Gute Nacht, Erde."], texte), "Marstag 5. A. Gute Nacht, Erde.")


class BildunterschriftTest(unittest.TestCase):
    def test_nachweis_je_kamera(self):
        self.assertEqual(texter.bildnachweis(foto(kamera="MAST_LEFT")), "Bild: Courtesy NASA/JPL-Caltech/MSSS")
        self.assertEqual(texter.bildnachweis(foto(kamera="MAST_RIGHT")), "Bild: Courtesy NASA/JPL-Caltech/MSSS")
        self.assertEqual(texter.bildnachweis(foto(kamera="MAHLI")), "Bild: Courtesy NASA/JPL-Caltech/MSSS")
        self.assertEqual(texter.bildnachweis(foto(kamera="NAV_LEFT_B")), "Bild: Courtesy NASA/JPL-Caltech")
        self.assertEqual(texter.bildnachweis(foto(kamera="NAV_RIGHT_B")), "Bild: Courtesy NASA/JPL-Caltech")

    def test_aufbau(self):
        text = texter.normalisiere(GUT, 5110)
        unterschrift = texter.bildunterschrift(text, foto(kamera="NAV_LEFT_B"))
        self.assertTrue(unterschrift.startswith(text + "\n\n"))
        self.assertIn("\nText: KI. Inoffizielles Fanprojekt.\n", unterschrift)
        self.assertTrue(unterschrift.endswith("#Mars #Curiosity #Weltraum #Marstagebuch"))
        self.assertNotIn("Musik:", unterschrift)
        self.assertNotIn("Wind:", unterschrift)
        self.assertLess(len(unterschrift), 2200)

    def test_mit_musik_und_wind(self):
        text = texter.normalisiere(GUT, 5110)
        unterschrift = texter.bildunterschrift(text, foto(kamera="MAST_LEFT"), stueck("a.mp3", "Stiller Morgen – A"), True)
        zeilen = unterschrift.split("\n")
        self.assertEqual(zeilen[2], "Bild: Courtesy NASA/JPL-Caltech/MSSS")
        self.assertEqual(zeilen[3], "Musik: Stiller Morgen – A, CC BY 4.0, https://q.example")
        self.assertEqual(zeilen[4], "Wind: Perseverance, NASA/JPL-Caltech")
        self.assertEqual(zeilen[5], "Text: KI. Inoffizielles Fanprojekt.")

    def test_nur_wind(self):
        unterschrift = texter.bildunterschrift("T", foto(), None, True)
        self.assertIn("Wind: Perseverance, NASA/JPL-Caltech\nText: KI.", unterschrift)
        self.assertNotIn("Musik:", unterschrift)


class ClaudeTest(unittest.TestCase):
    def setUp(self):
        self.kandidaten = [foto(1, 5110, "MAST_LEFT"), foto(2, 5109, "NAV_RIGHT_B"), foto(3, 5110, "MAHLI")]

    def test_claude_waehlt_und_schreibt(self):
        client = FakeClaude({"bild": 2, "begruendung": "Weiter Horizont.", "text": GUT})
        auswahl = texter.waehle_und_schreibe(self.kandidaten, ["Marstag 5100. Alt. Gute Nacht, Erde."], client)
        self.assertIs(auswahl.foto, self.kandidaten[1])
        self.assertTrue(auswahl.text.startswith("Marstag 5109."))
        self.assertTrue(auswahl.text.endswith("Gute Nacht, Erde."))
        self.assertEqual(auswahl.quelle, "Claude (claude-haiku-5-5)")
        self.assertEqual(auswahl.begruendung, "Weiter Horizont.")

        aufruf = client.aufrufe[0]
        self.assertEqual(aufruf["model"], "claude-haiku-5-5")
        self.assertEqual(aufruf["output_config"]["format"]["type"], "json_schema")
        inhalt = aufruf["messages"][0]["content"]
        bilder = [b for b in inhalt if b["type"] == "image"]
        self.assertEqual(len(bilder), 3)
        self.assertEqual(bilder[0]["source"]["media_type"], "image/jpeg")
        texte = " ".join(b["text"] for b in inhalt if b["type"] == "text")
        self.assertIn("Bild 2: Marstag 5109", texte)
        self.assertIn("Marstag 5100. Alt.", texte)
        self.assertIn("Gute Nacht, Erde.", aufruf["system"])
        self.assertIn("Plutonium", aufruf["system"])

    def test_nur_die_letzten_vierzehn_texte(self):
        client = FakeClaude({"bild": 1, "begruendung": "", "text": GUT})
        letzte = [f"Marstag {i}. Eintrag {i}. Gute Nacht, Erde." for i in range(1, 21)]
        texter.waehle_und_schreibe(self.kandidaten, letzte, client)
        texte = " ".join(b["text"] for b in client.aufrufe[0]["messages"][0]["content"] if b["type"] == "text")
        self.assertIn("Eintrag 20.", texte)
        self.assertIn("Eintrag 7.", texte)
        self.assertNotIn("Eintrag 6.", texte)

    def test_ungueltige_bildnummer_fuehrt_zum_ersatztext(self):
        client = FakeClaude({"bild": 9, "begruendung": "", "text": GUT})
        auswahl = texter.waehle_und_schreibe(self.kandidaten, [], client)
        self.assertIs(auswahl.foto, self.kandidaten[0])
        self.assertIn("Ersatztext", auswahl.quelle)
        self.assertIn("Bildnummer", auswahl.quelle)
        self.assertIsNone(texter.pruefe_text(auswahl.text, 5110))

    def test_regelverstoss_fuehrt_zum_ersatztext(self):
        client = FakeClaude({"bild": 1, "begruendung": "", "text": "Kurz. 🚀"})
        auswahl = texter.waehle_und_schreibe(self.kandidaten, [], client)
        self.assertIn("Ersatztext", auswahl.quelle)
        self.assertIsNone(texter.pruefe_text(auswahl.text, 5110))

    def test_api_fehler_fuehrt_zum_ersatztext(self):
        client = FakeClaude(fehler=RuntimeError("Verbindung weg"))
        auswahl = texter.waehle_und_schreibe(self.kandidaten, [], client)
        self.assertEqual(auswahl.quelle, "Ersatztext (Verbindung weg)")

    def test_abgebrochene_antwort(self):
        client = FakeClaude({"bild": 1, "begruendung": "", "text": GUT}, stop_reason="max_tokens")
        with self.assertRaises(texter.TextUnbrauchbar):
            texter.frage_claude(client, self.kandidaten, [])

    def test_kein_json(self):
        client = FakeClaude(roh="Das ist kein JSON")
        with self.assertRaises(texter.TextUnbrauchbar):
            texter.frage_claude(client, self.kandidaten, [])

    def test_ohne_client_ersatztext(self):
        auswahl = texter.waehle_und_schreibe(self.kandidaten, [], None)
        self.assertIn("kein ANTHROPIC_API_KEY", auswahl.quelle)
        self.assertTrue(auswahl.text.startswith("Marstag 5110."))

    def test_schema_ist_gueltiges_json(self):
        json.dumps(texter.SCHEMA)
        self.assertFalse(texter.SCHEMA["additionalProperties"])
        self.assertIn("musik", texter.SCHEMA["required"])


class MusikwahlTest(unittest.TestCase):
    def setUp(self):
        self.kandidaten = [foto(1, 5110, "MAST_LEFT"), foto(2, 5109, "NAV_RIGHT_B")]
        self.stuecke = [stueck("a.mp3", "A", "ruhig"), stueck("b.mp3", "B", "fröhlich")]

    def test_claude_waehlt_musik(self):
        client = FakeClaude({"bild": 1, "begruendung": "", "text": GUT, "musik": "b.mp3"})
        auswahl = texter.waehle_und_schreibe(self.kandidaten, [], client, stuecke=self.stuecke)
        self.assertEqual(auswahl.musik.datei, "b.mp3")
        self.assertEqual(auswahl.musik_quelle, "Claude")
        texte = " ".join(b["text"] for b in client.aufrufe[0]["messages"][0]["content"] if b["type"] == "text")
        self.assertIn("Musik zur Auswahl", texte)
        self.assertIn("a.mp3: A (Stimmung: ruhig)", texte)
        self.assertIn("Musik", client.aufrufe[0]["system"])

    def test_zuletzt_benutztes_stueck_wird_ersetzt(self):
        client = FakeClaude({"bild": 1, "begruendung": "", "text": GUT, "musik": "b.mp3"})
        auswahl = texter.waehle_und_schreibe(self.kandidaten, [], client, stuecke=self.stuecke, letzte_musik=["b.mp3"])
        self.assertEqual(auswahl.musik.datei, "a.mp3")
        self.assertIn("Ersatzwahl", auswahl.musik_quelle)
        self.assertIn("b.mp3", auswahl.musik_quelle)

    def test_unbekanntes_stueck_wird_ersetzt(self):
        client = FakeClaude({"bild": 1, "begruendung": "", "text": GUT, "musik": "gibtsnicht.mp3"})
        auswahl = texter.waehle_und_schreibe(self.kandidaten, [], client, stuecke=self.stuecke)
        self.assertIn(auswahl.musik.datei, ("a.mp3", "b.mp3"))
        self.assertIn("Ersatzwahl", auswahl.musik_quelle)

    def test_keine_musik_angeboten(self):
        client = FakeClaude({"bild": 1, "begruendung": "", "text": GUT, "musik": "a.mp3"})
        auswahl = texter.waehle_und_schreibe(self.kandidaten, [], client, stuecke=[])
        self.assertIsNone(auswahl.musik)
        self.assertIn("keine Musik", auswahl.musik_quelle)
        texte = " ".join(b["text"] for b in client.aufrufe[0]["messages"][0]["content"] if b["type"] == "text")
        self.assertIn("keine Musik zur Auswahl", texte)

    def test_ohne_client_ersatzwahl(self):
        auswahl = texter.waehle_und_schreibe(self.kandidaten, [], None, stuecke=self.stuecke, letzte_musik=["a.mp3"])
        self.assertEqual(auswahl.musik.datei, "b.mp3")
        self.assertIn("Ersatzwahl", auswahl.musik_quelle)

    def test_api_fehler_trotzdem_musik(self):
        client = FakeClaude(fehler=RuntimeError("weg"))
        auswahl = texter.waehle_und_schreibe(self.kandidaten, [], client, stuecke=self.stuecke)
        self.assertIsNotNone(auswahl.musik)


if __name__ == "__main__":
    unittest.main()


class BenotungTest(unittest.TestCase):
    def setUp(self):
        self.kandidaten = [foto(1, 5110), foto(2, 5109), foto(3, 5108, "MAHLI"), foto(4, 5110, "MAST_RIGHT"), foto(5, 5107)]
        for k, kontrast in zip(self.kandidaten, (40, 90, 60, 70, 10)):
            k.werte = {"kontrast": kontrast}
        self.vorschauen = [baue_jpeg(640, 466)] * 5
        self.noten = {"noten": [{"bild": 1, "note": 9, "grund": "Horizont"}, {"bild": 2, "note": 5, "grund": "flach"},
                                {"bild": 3, "note": 7, "grund": "Struktur"}, {"bild": 4, "note": 9, "grund": "Klippe"},
                                {"bild": 5, "note": 2, "grund": "unscharf"}]}

    def test_claude_benotet_und_top_sortiert(self):
        client = FakeClaude(self.noten)
        bewertung = texter.bewerte(self.kandidaten, self.vorschauen, client, mindestnote=7)
        self.assertEqual([f.id for f in bewertung.top], [1, 4, 3])        # 9, 9 (gleiche Note: neuerer Sol zuerst, dann Reihenfolge), 7
        self.assertEqual(bewertung.beste, 9)
        self.assertIn("Claude", bewertung.quelle)
        self.assertEqual([n.note for n in bewertung.noten], [9, 5, 7, 9, 2])
        aufruf = client.aufrufe[0]
        self.assertEqual(aufruf["system"], texter.NOTEN_SYSTEM)
        self.assertEqual(aufruf["output_config"]["format"]["schema"], texter.NOTEN_SCHEMA)
        bilder = [b for b in aufruf["messages"][0]["content"] if b["type"] == "image"]
        self.assertEqual(len(bilder), 5)

    def test_keins_gut_genug(self):
        client = FakeClaude(self.noten)
        bewertung = texter.bewerte(self.kandidaten, self.vorschauen, client, mindestnote=10)
        self.assertEqual(bewertung.top, [])
        self.assertEqual(bewertung.beste, 9)

    def test_hoechstens_vier(self):
        client = FakeClaude({"noten": [{"bild": i, "note": 8, "grund": ""} for i in range(1, 6)]})
        bewertung = texter.bewerte(self.kandidaten, self.vorschauen, client, mindestnote=7)
        self.assertEqual(len(bewertung.top), texter.TOP_ANZAHL)

    def test_fehlende_und_falsche_noten(self):
        client = FakeClaude({"noten": [{"bild": 2, "note": 14, "grund": ""}, {"bild": 99, "note": 9, "grund": ""}, {"bild": "x", "note": 9, "grund": ""}]})
        bewertung = texter.bewerte(self.kandidaten, self.vorschauen, client, mindestnote=7)
        self.assertEqual([n.note for n in bewertung.noten], [0, 10, 0, 0, 0])
        self.assertEqual([f.id for f in bewertung.top], [2])

    def test_ohne_claude_nach_kontrast(self):
        bewertung = texter.bewerte(self.kandidaten, None, None, mindestnote=7)
        self.assertEqual([f.id for f in bewertung.top], [2, 4, 1, 5])     # MAHLI (3) hinter alle Mastcam-Bilder, auch das kontrastarme (5)
        self.assertIn("kein ANTHROPIC_API_KEY", bewertung.quelle)
        self.assertEqual(bewertung.beste, 0)

    def test_fehler_bei_claude_faellt_zurueck(self):
        for client in (FakeClaude(fehler=RuntimeError("weg")), FakeClaude(roh="kein json"),
                       FakeClaude({"noten": []}), FakeClaude(self.noten, stop_reason="max_tokens")):
            bewertung = texter.bewerte(self.kandidaten, self.vorschauen, client, mindestnote=7)
            self.assertEqual([f.id for f in bewertung.top], [2, 4, 1, 5])
            self.assertIn("ohne Benotung", bewertung.quelle)

    def test_keine_kandidaten(self):
        self.assertEqual(texter.bewerte([], [], None).top, [])
