"""Tests für den ganzen Ablauf mit nachgebauten Antworten (kein Internet, kein ffmpeg, kein git)."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import marstagebuch
import video
from tests.fakes import FakeClaude, FakeNetz, baue_jpeg, feed_eintrag, feed_seite, instagram_fehler, werkzeug_attrappe

BERLIN = timezone(timedelta(hours=1))
JETZT = datetime(2026, 12, 22, 18, 7, tzinfo=BERLIN)
RAW = "https://raw.githubusercontent.com/a/b/videos/"


def umgebung_bauen(anzahl_bilder=4, heutiger_beitrag=False):
    netz = FakeNetz()
    eintraege = []
    for i in range(1, anzahl_bilder + 1):
        kamera = ["MAST_LEFT", "MAHLI", "MAST_RIGHT", "MAHLI"][(i - 1) % 4]
        e = feed_eintrag(i, 5110, kamera)
        eintraege.append(e)
        netz.bilder[e["https_url"]] = baue_jpeg(1648, 1200)
    netz.bei_get("page=0&", feed_seite(eintraege, False, 0))
    netz.bei_get("/me?", {"user_id": "1789", "username": "marstagebuch"})
    beitraege = [{"id": "alt", "timestamp": "2026-12-22T17:05:00+0000",
                  "permalink": "https://www.instagram.com/p/alt/", "caption": "Marstag 5109. Alt."}] if heutiger_beitrag else []
    netz.bei_get("/1789/media?", {"data": beitraege})
    netz.bei_get("status_code", {"status_code": "FINISHED"})
    netz.bei_get("permalink", {"permalink": "https://www.instagram.com/p/neu/"})
    netz.bei_get("api.github.com", [])
    netz.bei_head("raw.githubusercontent.com", (200, {}))
    netz.bei_post("/1789/media_publish", {"id": "m1"})
    netz.bei_post("/1789/media", {"id": "c1"})
    netz.bei_post("api.github.com", {"html_url": "https://github.com/a/b/issues/1"})
    return netz


class AblaufTest(unittest.TestCase):
    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp())
        self.zusammenfassung = self.ordner / "summary.md"
        os.environ["GITHUB_STEP_SUMMARY"] = str(self.zusammenfassung)
        self.musik = self.ordner / "musik"
        self.musik.mkdir()
        (self.musik / "lizenzen.txt").write_text(
            "a.mp3 | Stiller Morgen – A | ruhig | https://a.example | CC BY 4.0\n"
            "wind.wav | Marswind | Wind | https://nasa.example | NASA\n", encoding="utf-8")
        (self.musik / "a.mp3").write_bytes(b"musik")
        (self.musik / "wind.wav").write_bytes(b"wind")
        self._ffmpeg = video.ffmpeg_vorhanden
        video.ffmpeg_vorhanden = lambda: True

    def tearDown(self):
        os.environ.pop("GITHUB_STEP_SUMMARY", None)
        video.ffmpeg_vorhanden = self._ffmpeg

    def einst(self, **extra):
        werte = dict(modus="probe", ordner=self.ordner, instagram_token="TOK", github_token="GT",
                     repo="a/b", ereignis="workflow_dispatch", jetzt=JETZT, musik_ordner=self.musik)
        werte.update(extra)
        return marstagebuch.Einstellungen(**werte)

    def dienste(self, netz, claude=None, werkzeug=None):
        return marstagebuch.Dienste(netz=netz, claude_client=claude, schlaf=lambda s: None,
                                    ausfuehren=werkzeug or werkzeug_attrappe())

    def gelesen(self):
        return self.zusammenfassung.read_text(encoding="utf-8")

    def instagram_posts(self, netz):
        return [p for p in netz.posts if "graph.instagram.com" in p[0]]

    def verlauf(self):
        return json.loads((self.ordner / "gepostet.json").read_text(encoding="utf-8"))

    # ------------------------------------------------------------- probe
    def test_probelauf_zeigt_nur(self):
        netz = umgebung_bauen()
        werkzeug = werkzeug_attrappe()
        code = marstagebuch.fuehre_aus(self.einst(), self.dienste(netz, werkzeug=werkzeug))
        self.assertEqual(code, 0)
        text = self.gelesen()
        self.assertIn("Probelauf", text)
        self.assertIn("ohne Benotung (kein ANTHROPIC_API_KEY gesetzt)", text)
        self.assertIn("BILD0001.JPG", text)
        self.assertIn("Marstag 5110.", text)
        self.assertIn("#Marstagebuch", text)
        self.assertIn("@marstagebuch", text)
        self.assertIn("**Musik:** a.mp3 (Stiller Morgen – A)", text)
        self.assertIn("Musik: Stiller Morgen – A, CC BY 4.0, https://a.example", text)
        self.assertIn("Wind: Perseverance, NASA/JPL-Caltech", text)
        self.assertIn("**Reel:** `marstag-5110-2026-12-22-1.mp4`", text)
        self.assertTrue((self.ordner / "ausgabe" / "marstag-5110-2026-12-22-1.mp4").is_file())
        self.assertEqual(self.instagram_posts(netz), [])
        self.assertEqual(werkzeug.befehle("git"), [])            # nichts abgelegt
        self.assertFalse((self.ordner / "gepostet.json").exists())
        self.assertTrue((self.ordner / "token.json").exists())
        ffmpeg = " ".join(werkzeug.befehle("ffmpeg")[-1])   # der letzte Lauf baut das Reel
        self.assertIn(str(self.musik / "a.mp3"), ffmpeg)
        self.assertIn(str(self.musik / "wind.wav"), ffmpeg)

    def test_probelauf_mit_claude(self):
        netz = umgebung_bauen()
        # Benotung: Kandidatenreihenfolge BILD0001 (MAST_LEFT), BILD0003 (MAST_RIGHT), BILD0002 (MAHLI), BILD0004 (MAHLI)
        noten = {"noten": [{"bild": 1, "note": 6, "grund": "flach"}, {"bild": 2, "note": 9, "grund": "Klippe"},
                           {"bild": 3, "note": 8, "grund": "Struktur"}, {"bild": 4, "note": 3, "grund": "unscharf"}]}
        # Zum Schreiben bekommt Claude nur die Top-Bilder: Bild 1 = BILD0003, Bild 2 = BILD0002
        text_antwort = {"bild": 2, "begruendung": "Schöne Struktur.", "musik": "a.mp3", "text":
                        "Der Himmel ist heute hell und leer. Ich habe lange hingeschaut und nichts vermisst. "
                        "Unter mir Staub, über mir Staub, dazwischen ich. Es ist ein ehrlicher Ort."}
        claude = FakeClaude(antworten=[noten, text_antwort])
        werkzeug = werkzeug_attrappe()
        marstagebuch.fuehre_aus(self.einst(), self.dienste(netz, claude, werkzeug))
        text = self.gelesen()
        self.assertIn("Claude (claude-haiku-5-5)", text)
        self.assertIn("Schöne Struktur.", text)
        self.assertIn("**Bild:** Marstag 5110, MAHLI", text)
        self.assertIn("/MSSS", text)
        self.assertIn("a.mp3 (Stiller Morgen – A) – Claude", text)
        self.assertIn("Benotung: Claude (claude-haiku-5-5), Mindestnote 7.", text)
        self.assertIn("Beste Note 9, 2 Bilder ab Note 7.", text)
        self.assertIn("**Note 9** – Klippe –", text)
        self.assertTrue(text.index("**Note 9**") < text.index("**Note 8**") < text.index("**Note 6**"))
        self.assertEqual(len(claude.aufrufe), 2)
        bilder_zum_schreiben = [b for b in claude.aufrufe[1]["messages"][0]["content"] if b["type"] == "image"]
        self.assertEqual(len(bilder_zum_schreiben), 2)
        self.assertEqual(sum("scale=640:-2" in " ".join(b) for b in werkzeug.befehle("ffmpeg")), 4)   # vier Vorschauen

    def test_kein_bild_gut_genug_postet_nichts(self):
        netz = umgebung_bauen()
        noten = {"noten": [{"bild": i, "note": 5, "grund": "mittel"} for i in range(1, 5)]}
        claude = FakeClaude(antworten=[noten, {"bild": 1, "text": "x", "begruendung": "", "musik": ""}])
        code = marstagebuch.fuehre_aus(self.einst(modus="live"), self.dienste(netz, claude))
        self.assertEqual(code, 0)
        self.assertEqual(self.instagram_posts(netz), [])
        self.assertFalse((self.ordner / "gepostet.json").exists())
        self.assertEqual([p for p in netz.posts if "api.github.com" in p[0]], [])     # kein Issue
        text = self.gelesen()
        self.assertIn("kein Bild gut genug", text)
        self.assertIn("Mindestnote 7", text)
        self.assertEqual(len(claude.aufrufe), 1)                                    # kein Text geschrieben

    def test_mindestnote_aus_umgebung(self):
        netz = umgebung_bauen()
        noten = {"noten": [{"bild": i, "note": 5, "grund": "mittel"} for i in range(1, 5)]}
        claude = FakeClaude(antworten=[noten, {"bild": 1, "begruendung": "", "musik": "", "text":
                                               "Der Himmel ist heute hell und leer. Ich habe lange hingeschaut und nichts vermisst. "
                                               "Unter mir Staub, über mir Staub, dazwischen ich. Es ist ein ehrlicher Ort."}])
        code = marstagebuch.fuehre_aus(self.einst(mindestnote=5), self.dienste(netz, claude))
        self.assertEqual(code, 0)
        self.assertIn("Probelauf", self.gelesen())
        self.assertEqual(marstagebuch._ganzzahl("8", 7, 1, 10), 8)
        self.assertEqual(marstagebuch._ganzzahl("quatsch", 7, 1, 10), 7)
        self.assertEqual(marstagebuch._ganzzahl("99", 7, 1, 10), 10)
        self.assertEqual(marstagebuch._ganzzahl(None, 7, 1, 10), 7)

    def test_rohbild_wird_entwickelt(self):
        netz = umgebung_bauen(anzahl_bilder=1)
        url = list(netz.bilder)[0]
        netz.bilder[url] = baue_jpeg(1648, 1200, kanaele=1)             # Mastcam-Rohbild, Graustufen
        werkzeug = werkzeug_attrappe()
        marstagebuch.fuehre_aus(self.einst(), self.dienste(netz, werkzeug=werkzeug))
        text = self.gelesen()
        self.assertIn("Farbe aus Rohdaten entwickelt", text)
        self.assertIn("Bild: Courtesy NASA/JPL-Caltech/MSSS, Farbe aus Rohdaten entwickelt", text)
        self.assertIn("davon 1 aus Rohdaten entwickelt", text)
        self.assertTrue(any("bayer_rggb8" in " ".join(b) for b in werkzeug.befehle("ffmpeg")))

    def test_probelauf_ohne_token_geht_auch(self):
        netz = umgebung_bauen()
        code = marstagebuch.fuehre_aus(self.einst(instagram_token=None), self.dienste(netz))
        self.assertEqual(code, 0)
        self.assertNotIn("/me?", " ".join(netz.gets))
        self.assertIn("Probelauf", self.gelesen())

    def test_ohne_musik_und_wind(self):
        netz = umgebung_bauen()
        leer = self.ordner / "leer"
        leer.mkdir()
        werkzeug = werkzeug_attrappe()
        marstagebuch.fuehre_aus(self.einst(musik_ordner=leer), self.dienste(netz, werkzeug=werkzeug))
        text = self.gelesen()
        self.assertIn("keine Musik (kein lizenziertes Stück", text)
        self.assertNotIn("Wind: Perseverance", text)
        self.assertIn("anullsrc", " ".join(werkzeug.befehle("ffmpeg")[-1]))

    def test_ohne_ffmpeg(self):
        video.ffmpeg_vorhanden = lambda: False
        netz = umgebung_bauen()
        code = marstagebuch.fuehre_aus(self.einst(), self.dienste(netz))
        self.assertEqual(code, 1)
        self.assertIn("ffmpeg fehlt", self.gelesen())

    # -------------------------------------------------------------- live
    def test_live_postet_und_speichert(self):
        netz = umgebung_bauen()
        werkzeug = werkzeug_attrappe()
        code = marstagebuch.fuehre_aus(self.einst(modus="live"), self.dienste(netz, werkzeug=werkzeug))
        self.assertEqual(code, 0)
        posts = self.instagram_posts(netz)
        self.assertEqual([p[0].rsplit("/", 1)[1] for p in posts], ["media", "media_publish"])
        daten = posts[0][1]
        self.assertEqual(daten["media_type"], "REELS")
        self.assertEqual(daten["share_to_feed"], "true")
        self.assertEqual(daten["video_url"], RAW + "marstag-5110-2026-12-22-1.mp4")
        self.assertIn("Gute Nacht, Erde.", daten["caption"])
        self.assertIn("Musik: Stiller Morgen – A", daten["caption"])
        self.assertIn("Wind: Perseverance, NASA/JPL-Caltech", daten["caption"])
        self.assertEqual(posts[1][1]["creation_id"], "c1")
        self.assertEqual(werkzeug.befehle("git")[-1][3:], ["push", "-q", "--force", "origin", "HEAD:videos"])
        self.assertIn(RAW + "marstag-5110-2026-12-22-1.mp4", netz.heads[0])

        beitrag = self.verlauf()["beitraege"][0]
        self.assertEqual(beitrag["bild_id"], 1)
        self.assertEqual(beitrag["imageid"], "BILD0001")
        self.assertEqual(beitrag["datum"], "2026-12-22")
        self.assertEqual(beitrag["link"], "https://www.instagram.com/p/neu/")
        self.assertEqual(beitrag["musik"], "a.mp3")
        self.assertEqual(beitrag["video_url"], RAW + "marstag-5110-2026-12-22-1.mp4")
        self.assertTrue(beitrag["text"].startswith("Marstag 5110."))
        self.assertIn("veröffentlicht", self.gelesen())
        self.assertIn("https://www.instagram.com/p/neu/", self.gelesen())

    def test_zweiter_lauf_am_selben_tag_postet_nicht(self):
        netz = umgebung_bauen()
        marstagebuch.fuehre_aus(self.einst(modus="live"), self.dienste(netz))
        netz2 = umgebung_bauen()
        code = marstagebuch.fuehre_aus(self.einst(modus="live"), self.dienste(netz2))
        self.assertEqual(code, 0)
        self.assertEqual(self.instagram_posts(netz2), [])
        self.assertIn("heute schon gepostet", self.gelesen())

    def test_instagram_hat_heute_schon_einen_beitrag(self):
        netz = umgebung_bauen(heutiger_beitrag=True)
        code = marstagebuch.fuehre_aus(self.einst(modus="live"), self.dienste(netz))
        self.assertEqual(code, 0)
        self.assertEqual(self.instagram_posts(netz), [])
        self.assertEqual(self.verlauf()["beitraege"][0]["link"], "https://www.instagram.com/p/alt/")
        self.assertIn("schon gepostet", self.gelesen())

    def test_gepostete_bilder_und_musik_werden_nicht_wiederholt(self):
        (self.musik / "b.mp3").write_bytes(b"musik")
        with open(self.musik / "lizenzen.txt", "a", encoding="utf-8") as datei:
            datei.write("b.mp3 | Zweites – B | hell | https://b.example | CC0\n")
        netz = umgebung_bauen()
        marstagebuch.fuehre_aus(self.einst(modus="live"), self.dienste(netz))
        erste_musik = self.verlauf()["beitraege"][0]["musik"]
        netz2 = umgebung_bauen()
        morgen = JETZT + timedelta(days=1)
        marstagebuch.fuehre_aus(self.einst(modus="live", jetzt=morgen), self.dienste(netz2))
        posts = self.instagram_posts(netz2)
        # Reihenfolge der Kandidaten: Kameras wechseln ab (MAST_LEFT, MAST_RIGHT, MAHLI), BILD0001 ist vergeben
        self.assertEqual(posts[0][1]["video_url"], RAW + "marstag-5110-2026-12-23-3.mp4")
        beitraege = self.verlauf()["beitraege"]
        self.assertEqual([b["imageid"] for b in beitraege], ["BILD0001", "BILD0003"])
        self.assertNotEqual(beitraege[1]["musik"], erste_musik)

    def test_video_nicht_ladbar_dann_naechster_kandidat(self):
        netz = umgebung_bauen()
        netz.json_antworten = [(t, a) for t, a in netz.json_antworten if t != "status_code"]
        zustaende = iter(["ERROR", "FINISHED"])
        netz.bei_get("status_code", lambda url, p: {"status_code": next(zustaende)})
        code = marstagebuch.fuehre_aus(self.einst(modus="live"), self.dienste(netz))
        self.assertEqual(code, 0)
        posts = self.instagram_posts(netz)
        self.assertEqual([p[0].rsplit("/", 1)[1] for p in posts], ["media", "media", "media_publish"])
        self.assertIn("marstag-5110-2026-12-22-3.mp4", posts[1][1]["video_url"])
        self.assertEqual(self.verlauf()["beitraege"][0]["imageid"], "BILD0003")
        self.assertIn("Versuch 1", self.gelesen())

    def test_kein_video_ladbar_dann_issue(self):
        netz = umgebung_bauen()
        netz.json_antworten = [(t, a) for t, a in netz.json_antworten if t != "status_code"]
        netz.bei_get("status_code", {"status_code": "ERROR"})
        code = marstagebuch.fuehre_aus(self.einst(modus="live"), self.dienste(netz))
        self.assertEqual(code, 1)
        self.assertFalse(any(p[0].endswith("media_publish") for p in netz.posts))
        issues = [p for p in netz.posts if "api.github.com" in p[0]]
        self.assertEqual(len(issues), 1)
        self.assertIn("keines der erzeugten Videos", issues[0][1]["body"])
        self.assertTrue((self.ordner / ".fehler_gemeldet").exists())
        self.assertFalse((self.ordner / "gepostet.json").exists())

    def test_video_nicht_erreichbar(self):
        netz = umgebung_bauen()
        netz.head_antworten = [("raw.githubusercontent.com", (404, {}))]
        code = marstagebuch.fuehre_aus(self.einst(modus="live"), self.dienste(netz))
        self.assertEqual(code, 1)
        self.assertEqual(self.instagram_posts(netz), [])
        issues = [p for p in netz.posts if "api.github.com" in p[0]]
        self.assertIn("nicht abgelegt", issues[0][1]["title"])
        self.assertIn("öffentlich", issues[0][1]["body"])

    def test_unklare_veroeffentlichung_wird_bei_instagram_geprueft(self):
        from netz import NetzFehler
        netz = umgebung_bauen()
        netz.post_antworten = [(t, a) for t, a in netz.post_antworten if "media_publish" not in t]
        netz.bei_post("/1789/media_publish", NetzFehler("Verbindung abgebrochen"))
        netz.json_antworten = [(t, a) for t, a in netz.json_antworten if t != "/1789/media?"]
        antworten = iter([{"data": []}, {"data": [{"id": "m9", "timestamp": "2026-12-22T17:08:00+0000",
                                                    "permalink": "https://www.instagram.com/p/m9/"}]}])
        netz.bei_get("/1789/media?", lambda url, p: next(antworten))
        code = marstagebuch.fuehre_aus(self.einst(modus="live"), self.dienste(netz))
        self.assertEqual(code, 0)
        self.assertEqual(self.verlauf()["beitraege"][0]["beitrag_id"], "m9")

    def test_unklare_veroeffentlichung_ohne_beitrag_ist_fehler(self):
        from netz import NetzFehler
        netz = umgebung_bauen()
        netz.post_antworten = [(t, a) for t, a in netz.post_antworten if "media_publish" not in t]
        netz.bei_post("/1789/media_publish", NetzFehler("Verbindung abgebrochen"))
        code = marstagebuch.fuehre_aus(self.einst(modus="live"), self.dienste(netz))
        self.assertEqual(code, 1)
        self.assertFalse((self.ordner / "gepostet.json").exists())
        self.assertIn("abgebrochen", self.gelesen())

    # ------------------------------------------------------------ Fehler
    def test_live_ohne_token_ist_fehler_mit_issue(self):
        netz = umgebung_bauen()
        code = marstagebuch.fuehre_aus(self.einst(modus="live", instagram_token=None), self.dienste(netz))
        self.assertEqual(code, 1)
        issues = [p for p in netz.posts if "api.github.com" in p[0]]
        self.assertEqual(issues[0][1]["title"], "Marstagebuch: Lauf abgebrochen")
        self.assertIn("INSTAGRAM_TOKEN fehlt", issues[0][1]["body"])

    def test_live_ohne_repository_ist_fehler(self):
        netz = umgebung_bauen()
        code = marstagebuch.fuehre_aus(self.einst(modus="live", repo=None), self.dienste(netz))
        self.assertEqual(code, 1)
        self.assertIn("GITHUB_REPOSITORY", self.gelesen())

    def test_token_fehler_erklaert(self):
        netz = umgebung_bauen()
        netz.json_antworten = [(t, a) for t, a in netz.json_antworten if t != "/me?"]
        netz.bei_get("/me?", instagram_fehler(190, "Error validating access token TOK"))
        netz.geheimnisse = ["TOK"]
        code = marstagebuch.fuehre_aus(self.einst(modus="live"), self.dienste(netz))
        self.assertEqual(code, 1)
        issues = [p for p in netz.posts if "api.github.com" in p[0]]
        self.assertEqual(issues[0][1]["title"], "Instagram akzeptiert den Token nicht")
        self.assertNotIn("TOK\n", issues[0][1]["body"])
        self.assertIn("Token erneuern", issues[0][1]["body"])

    def test_ffmpeg_fehler_erklaert(self):
        netz = umgebung_bauen()
        code = marstagebuch.fuehre_aus(self.einst(), self.dienste(netz, werkzeug=werkzeug_attrappe(ffmpeg_code=1, ffmpeg_fehler_bei=".mp4")))
        self.assertEqual(code, 1)
        issues = [p for p in netz.posts if "api.github.com" in p[0]]
        self.assertEqual(issues[0][1]["title"], "Marstagebuch: Video konnte nicht erzeugt werden")
        self.assertIn("Testfehler", issues[0][1]["body"])

    def test_keine_fotos_ist_fehler(self):
        netz = umgebung_bauen(anzahl_bilder=0)
        code = marstagebuch.fuehre_aus(self.einst(), self.dienste(netz))
        self.assertEqual(code, 1)
        self.assertIn("kein brauchbares Foto", self.gelesen())

    def test_kein_doppeltes_issue(self):
        netz = umgebung_bauen(anzahl_bilder=0)
        netz.json_antworten = [(t, a) for t, a in netz.json_antworten if t != "api.github.com"]
        netz.bei_get("api.github.com", [{"title": "Marstagebuch: Lauf abgebrochen", "html_url": "https://github.com/a/b/issues/7"}])
        marstagebuch.fuehre_aus(self.einst(), self.dienste(netz))
        self.assertEqual([p for p in netz.posts if "api.github.com" in p[0]], [])
        self.assertIn("issues/7", self.gelesen())

    def test_falscher_modus(self):
        netz = umgebung_bauen()
        code = marstagebuch.fuehre_aus(self.einst(modus="Scharf"), self.dienste(netz))
        self.assertEqual(code, 1)
        self.assertIn("probe", self.gelesen())

    # ----------------------------------------------------------- Uhrzeit
    def test_geplanter_lauf_zur_falschen_stunde_wird_uebersprungen(self):
        netz = umgebung_bauen()
        um17 = JETZT.replace(hour=17)
        code = marstagebuch.fuehre_aus(self.einst(ereignis="schedule", jetzt=um17), self.dienste(netz))
        self.assertEqual(code, 0)
        self.assertEqual(netz.gets, [])
        self.assertIn("übersprungen", self.gelesen())

    def test_geplanter_lauf_um_18_uhr_laeuft(self):
        netz = umgebung_bauen()
        code = marstagebuch.fuehre_aus(self.einst(ereignis="schedule"), self.dienste(netz))
        self.assertEqual(code, 0)
        self.assertIn("Probelauf", self.gelesen())

    def test_erzwingen_uebergeht_die_uhrzeit(self):
        netz = umgebung_bauen()
        um17 = JETZT.replace(hour=17)
        marstagebuch.fuehre_aus(self.einst(ereignis="schedule", jetzt=um17, erzwingen=True), self.dienste(netz))
        self.assertIn("Probelauf", self.gelesen())


class ErklaerungTest(unittest.TestCase):
    def test_bekannte_fehler_haben_einfache_texte(self):
        import ablage
        from instagram import TokenFehler
        from netz import NetzFehler
        titel, text = marstagebuch.erklaere(TokenFehler("x"))
        self.assertIn("Token", titel)
        self.assertIn("60 Tage", text)
        titel, text = marstagebuch.erklaere(NetzFehler("y"))
        self.assertIn("nicht geantwortet", titel)
        titel, text = marstagebuch.erklaere(video.VideoFehler("v"))
        self.assertIn("Video", titel)
        titel, text = marstagebuch.erklaere(ablage.AblageFehler("a"))
        self.assertIn("abgelegt", titel)
        titel, text = marstagebuch.erklaere(KeyError("z"))
        self.assertIn("unerwartet", titel)
        self.assertIn("KeyError", text)


if __name__ == "__main__":
    unittest.main()
