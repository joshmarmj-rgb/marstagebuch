# Anleitung: Marstagebuch einrichten

Diese Anleitung führt dich Schritt für Schritt vom leeren Konto bis zum ersten
automatischen Beitrag. Du brauchst keine Programmierkenntnisse. Rechne mit etwa
einer Stunde, die meiste Zeit geht für das Anklicken in den Meta-Menüs drauf.

**Wichtig:** Zugangsdaten (Token, Schlüssel) gehören nur in die GitHub-Secrets
(Schritt 6). Nie in eine Datei im Ordner, nie in einen Chat.

---

## Was das Programm macht

Jeden Tag gegen 18 Uhr deutscher Zeit läuft es auf den Rechnern von GitHub
(kostenlos, „GitHub Actions“):

1. Es holt die neuesten Rohfotos des Mars-Rovers Curiosity bei der NASA,
   nur von den Farbkameras (beide Mastcams, Armkamera MAHLI), lässt
   Vorschaubilder und kleine Bilder weg und prüft Größe und Format. Die
   Mastcam-Rohbilder kommen von der NASA als graue Sensordaten mit
   Rastermuster; das Programm rechnet daraus mit ffmpeg das Farbbild
   („aus Rohdaten entwickelt“, siehe unten). Graue Kalibrierbilder, fast
   schwarze Bilder und Vignetten werden automatisch aussortiert.
2. Es sammelt eine Vorauswahl von bis zu 24 Farbfotos der letzten sieben
   Marstage (aus jeder Aufnahmereihe höchstens zwei, damit nicht zwanzig
   Teile desselben Mosaiks dabei sind) und gibt ihnen den „Look“: Tonwerte,
   Kontrast, Farbe, Schärfe, denn die Rohdaten sind flau.
3. Claude (ein KI-Modell) benotet alle Bilder als Bildredakteur mit Noten von
   1 bis 10. Nur Bilder ab der **Mindestnote** (Standard 7) kommen weiter.
   Erreicht kein Bild die Mindestnote, wird an diesem Tag **nichts gepostet**:
   lieber kein Beitrag als ein schwacher. Die besten vier bekommt Claude in
   voller Größe, wählt eines, schreibt einen kurzen Text in der Ich-Form von
   Curiosity und sucht ein Musikstück aus dem Ordner `musik/` aus, das zur
   Stimmung passt.
4. Aus dem Foto baut es mit ffmpeg ein **Reel**: 12 Sekunden, Hochformat
   1080×1920, langsamer Zoom, die Ränder mit dem unscharfen Foto gefüllt.
   Darunter liegt die Musik und ganz leise der echte Marswind (Aufnahme von
   Perseverance).
5. Im Modus **probe** zeigt es Text und Bild in der Zusammenfassung des Laufs
   und hängt das Video zum Herunterladen an. Im Modus **live** legt es das
   Video auf den Zweig `videos` des Repositories und veröffentlicht es als
   Reel auf Instagram (erscheint auch im Feed).
6. Es merkt sich in `gepostet.json`, welches Bild und welche Musik schon
   verwendet wurden, und legt bei jedem Fehler ein GitHub-Issue mit einer
   einfachen Erklärung an.

---

## Was du brauchst

| Was | Wofür | Kostet |
|-----|-------|--------|
| Instagram-Konto „Marstagebuch“ als **Profi-Konto** | Nur Profi-Konten dürfen über die Schnittstelle posten | nichts |
| Meta-Entwicklerkonto + eine App | Erzeugt den Instagram-Token | nichts |
| Konto bei Anthropic (Claude API) | Schreibt die Texte | wenige Cent im Monat |
| GitHub-Konto + dieses Repository, **öffentlich** | Lässt das Programm täglich laufen und hält das Video für Instagram bereit | nichts |

**Warum öffentlich?** Instagram lädt ein Video nicht von deinem Rechner oder
aus dem Lauf, sondern holt es selbst von einer Internetadresse. Das Programm
legt das fertige Reel darum auf einen eigenen Zweig `videos` im Repository;
GitHub liefert es dann unter `raw.githubusercontent.com` aus. Das klappt nur,
wenn das Repository öffentlich ist. Im Repository liegen keine Geheimnisse
(die stehen in den Secrets), nur Programm, Texte, Musik und die letzten sieben
Videos. Wer das nicht möchte, kann stattdessen eine eigene öffentliche Adresse
in die Variable `VIDEO_BASIS_URL` eintragen (siehe Schritt 6); das ist aber
Handarbeit und hier nicht weiter beschrieben.

---

## Schritt 1: Instagram-Konto zum Profi-Konto machen

1. Öffne die Instagram-App, gehe zu deinem Profil „Marstagebuch“.
2. Menü (☰) → **Einstellungen und Aktivitäten** → **Kontotyp und Tools**
   → **Zu professionellem Konto wechseln**.
3. Wähle eine Kategorie (z. B. „Wissenschaft, Technologie“), dann
   **Creator** oder **Unternehmen**. Beides funktioniert.
4. Du musst **keine** Facebook-Seite verbinden. Wenn Instagram danach fragt,
   kannst du „Jetzt nicht“ wählen.

---

## Schritt 2: Meta-Entwicklerkonto und App anlegen

1. Gehe auf <https://developers.facebook.com> und melde dich an
   (mit deinem Facebook- oder Instagram-Konto). Beim ersten Mal musst du dich
   als Entwickler registrieren (Telefonnummer oder E-Mail bestätigen).
2. Oben rechts **Meine Apps** → **App erstellen**.
3. Meta fragt nach dem Zweck. Wähle den Eintrag mit **Instagram**
   (heißt je nach Sprache etwa „Instagram-Inhalte und Nachrichten verwalten“ /
   „Manage messaging and content on Instagram“). Wirst du nach einem
   **App-Typ** gefragt, nimm **Business** (Unternehmen).
4. Gib der App einen Namen, z. B. `Marstagebuch`, und eine E-Mail-Adresse.
   Ein „Business-Portfolio“ ist nicht nötig; wenn Meta eins verlangt, lege ein
   leeres an.
5. Klicke auf **App erstellen**. Du landest im App-Dashboard.

Die App bleibt im **Entwicklungsmodus**. Das reicht: Dein eigenes Konto darf
damit posten, ohne dass Meta die App prüft („App Review“).

---

## Schritt 3: Instagram verbinden und Token erzeugen

1. Im App-Dashboard links auf **Instagram** → **API-Einrichtung mit
   Instagram-Login** (englisch „API setup with Instagram business login“).
2. Im Abschnitt **Zugriffstoken generieren** (Generate access tokens) klicke
   **Konto hinzufügen** und melde dich mit dem Konto „Marstagebuch“ an.
   Bestätige alle Berechtigungen. Wichtig sind
   `instagram_business_basic` und `instagram_business_content_publish`.
3. Klicke neben dem Konto auf **Token generieren**. Es erscheint ein langer
   Text, der mit `IG...` beginnt. Kopiere ihn **sofort** in eine sichere
   Notiz (Passwort-Manager). Du siehst ihn nur einmal.
4. Dieser Token gilt **60 Tage**. Wie er verlängert wird, steht unten unter
   „Token erneuern“.

Falls beim Posten später ein Fehler wie „Application does not have permission“
oder „requires Advanced Access“ auftaucht: links **App-Rollen** → **Rollen**
→ **Personen hinzufügen** → **Instagram-Tester**, dort das Konto
„Marstagebuch“ eintragen und die Einladung in der Instagram-App annehmen
(Einstellungen → Website-Berechtigungen → Einladungen für Apps).

---

## Schritt 4: Claude-API-Schlüssel

1. Gehe auf <https://platform.claude.com> und lege ein Konto an
   (das ist ein eigenes Entwicklerkonto, unabhängig von claude.ai).
2. Lade ein kleines Guthaben auf (**Billing**, 5 US-Dollar reichen für mehr
   als ein Jahr: ein Tagesbeitrag kostet deutlich unter einem Cent).
3. **API Keys** → **Create Key**, Name z. B. `marstagebuch`.
   Kopiere den Schlüssel (`sk-ant-...`) in deine sichere Notiz.

Ohne diesen Schlüssel läuft das Programm trotzdem: Es nimmt dann einen der 30
vorbereiteten Texte aus `texte.json`. Nur die Bildwahl ist dann schlichter
(erstes geprüftes Foto) und die Texte wiederholen sich nach einem Monat.

---

## Schritt 5: Den Code zu GitHub bringen

1. Lege auf <https://github.com> ein Konto an, falls du keins hast.
2. Oben rechts **+** → **New repository**. Name z. B. `marstagebuch`,
   **Public** auswählen (siehe „Warum öffentlich?“ oben), sonst nichts
   ankreuzen, **Create repository**.
3. Öffne auf deinem PC die Eingabeaufforderung im Ordner
   `Insta Marstagebuch` (im Explorer in die Adresszeile `cmd` tippen) und gib
   ein (ersetze `DEINNAME`):

   ```
   git remote add origin https://github.com/DEINNAME/marstagebuch.git
   git push -u origin main
   ```

   Beim ersten Push fragt Windows nach deiner GitHub-Anmeldung.
4. Lade die Seite deines Repositories neu: Die Dateien müssen zu sehen sein.
5. Reiter **Actions** → wenn GitHub fragt, Workflows erlauben
   („I understand my workflows, go ahead and enable them“).

---

## Schritt 6: Secrets eintragen

Im Repository: **Settings** → **Secrets and variables** → **Actions**.

Reiter **Secrets** → **New repository secret**, zweimal:

| Name | Wert |
|------|------|
| `INSTAGRAM_TOKEN` | der Token aus Schritt 3 |
| `ANTHROPIC_API_KEY` | der Schlüssel aus Schritt 4 |

Reiter **Variables** → **New repository variable**:

| Name | Wert |
|------|------|
| `MODUS` | `probe` |

Optional: `MINDESTNOTE` (1 bis 10, Standard 7). Nur Bilder mit mindestens
dieser Note werden gepostet. Mit 8 wird es seltener und erlesener, mit 6
gibt es fast jeden Tag einen Beitrag. Ohne `ANTHROPIC_API_KEY` gibt es keine
Noten; dann nimmt das Programm die kontrastreichsten Bilder.

Optional, nur für Fortgeschrittene: `VIDEO_BASIS_URL` mit einer eigenen
öffentlichen Adresse (z. B. `https://DEINNAME.github.io/marstagebuch/`), unter
der die Videos vom Zweig `videos` erreichbar sind. Ohne diese Variable nimmt
das Programm `https://raw.githubusercontent.com/DEINNAME/marstagebuch/videos/`.

Secrets sind nach dem Speichern für niemanden mehr lesbar, auch nicht für
dich. Das ist gewollt. Du kannst sie jederzeit überschreiben.

---

## Schritt 7: Erster Probelauf

1. Reiter **Actions** → links **Marstagebuch** → rechts **Run workflow**.
2. Bei „modus“ lass **einstellung** stehen (dann gilt die Variable `MODUS`,
   also `probe`) → grüner Knopf **Run workflow**.
3. Nach etwa einer Minute erscheint der Lauf in der Liste. Klicke ihn an.
   Unter **Summary** siehst du:
   - das gewählte Foto und den Text,
   - alle Kandidaten mit Note und Begründung, beste zuerst,
   - die gewählte Musik und wer sie gewählt hat (Claude oder Ersatzwahl),
   - die vollständige Bildunterschrift, genau wie sie auf Instagram stünde,
   - alle Kandidaten mit Links,
   - ein Protokoll (Instagram-Konto erkannt? Token gültig? wie viele Fotos?).
4. Ganz unten auf der Seite des Laufs steht unter **Artifacts** ein Eintrag
   `reel`. Klick ihn an: Du bekommst eine ZIP-Datei mit dem fertigen Video,
   genau so, wie es auf Instagram erschiene. Sieh es dir auf dem Handy an.
5. Steht dort `Instagram-Konto: @marstagebuch`, ist der Token richtig.
   Steht dort `Textquelle: Claude (claude-haiku-5-5)`, ist der Schlüssel richtig.
   Steht dort „Ersatztext“, lies den Grund in Klammern.

Starte den Probelauf ruhig an zwei oder drei Tagen, bis dir die Beiträge gefallen.
Im Probelauf wird **nichts** gepostet und **nichts** in `gepostet.json` eingetragen.

Nach dem ersten Lauf mit Token legt das Programm `token.json` an. Darin steht
nur das geschätzte Ablaufdatum des Tokens (60 Tage ab heute), nie der Token.

---

## Schritt 8: Auf „live“ umschalten

1. **Settings** → **Secrets and variables** → **Actions** → Reiter **Variables**
   → `MODUS` bearbeiten → Wert `live` → speichern.
2. Von jetzt an veröffentlicht jeder Lauf um 18 Uhr einen Beitrag.
   Willst du nicht bis 18 Uhr warten: **Actions** → **Marstagebuch** →
   **Run workflow** → bei „modus“ **live** wählen.
3. Zurück auf Probe: Variable wieder auf `probe` setzen.

Das Programm postet **höchstens einmal pro Tag**, auch wenn du den Lauf mehrfach
startest. Es prüft dafür `gepostet.json` und zusätzlich bei Instagram, ob heute
schon ein Beitrag erschienen ist.

---

## Was täglich passiert

- GitHub startet den Lauf um 16:00 **und** 17:00 Uhr Weltzeit (UTC). Das
  Programm postet nur in dem Lauf, in dem es in Berlin 18 Uhr ist; der andere
  Lauf endet nach einer Sekunde mit „übersprungen“. So stimmt die Uhrzeit im
  Sommer und im Winter. GitHub ist bei geplanten Läufen manchmal 10 bis 30
  Minuten spät, das ist normal.
- Ein Lauf dauert zwei bis vier Minuten: Bilder laden und entwickeln,
  benoten, Video bauen, auf den Zweig `videos` legen, warten, bis Instagram
  es verarbeitet hat.
- An Tagen, an denen kein Bild die Mindestnote erreicht, postet das Programm
  nichts und schreibt das in die Zusammenfassung (kein Issue, kein Fehler).
- Auf dem Zweig `videos` bleiben nur die letzten sieben Videos; ältere werden
  entfernt. Der Zweig hat nichts mit dem Programmcode auf `main` zu tun.
- Nach dem Posten schreibt der Lauf `gepostet.json` ins Repository zurück
  (du siehst Commits von „marstagebuch-bot“). Darin stehen Bild-ID, Datum,
  Text, Musik und Link jedes Beitrags.
- Die letzten 14 Texte bekommt Claude mit, damit sich nichts wiederholt; die
  Musik der letzten 5 Beiträge wird nicht wiederholt.
- Unter jedem Text stehen die Nachweise: Bild (NASA), Musik (Titel, Lizenz,
  Quelle), Wind (Perseverance, NASA/JPL-Caltech) und der Hinweis „Text: KI.
  Inoffizielles Fanprojekt.“

---

## Farbe aus Rohdaten

Die beiden Mastcam-Kameras sind Farbkameras, aber der öffentliche NASA-Feed
liefert von ihnen seit Jahren fast nur die rohen Sensordaten: ein graues Bild,
in dem jeder Bildpunkt nur Rot, Grün oder Blau kennt (das „Bayer-Raster“, man
sieht es als feines Karomuster). Die fertig entwickelten Farbbilder gibt die
NASA nur noch selten und klein heraus. Das Programm entwickelt die Rohbilder
darum selbst, so wie es Hobby-Astronomen auch machen: ffmpeg setzt aus dem
Raster das Farbbild zusammen und glättet die Rasterfarben. Die Farben sind
echt (Mars kommt orange-braun, der Himmel hell beige), aber es ist unsere
Entwicklung, keine von der NASA. Darum steht unter solchen Beiträgen
„Bild: Courtesy NASA/JPL-Caltech/MSSS, Farbe aus Rohdaten entwickelt“.

Die Armkamera MAHLI liefert fertige Farbbilder; die Navigationskameras sind
echt schwarz-weiß und werden nicht mehr verwendet.

**Der Look.** Die Rohdaten sind flau: Die Helligkeit nutzt nur einen schmalen
Bereich, die Farben sind blass. Darum spreizt das Programm die Tonwerte (für
alle Farbkanäle gleich, damit der Mars-Farbton bleibt), hebt Kontrast und
Farbsättigung an und schärft leicht nach. Die Einstellung steht in
`farbe.py` als `LOOK_STARK`; wer es dezenter mag, kann dort die Zahlen
kleiner machen (`saturation=1.4` ist die Farbkraft, `contrast=1.15` der
Kontrast). Fertige MAHLI-Bilder bekommen nur einen Hauch (`LOOK_MILD`).

---

## Musik

Im Ordner `musik/` liegen die Musikstücke und die Datei `lizenzen.txt`. Es
gilt: **Nur Stücke, die in `lizenzen.txt` mit Quelle und Lizenz stehen, werden
verwendet.** Fehlt der Eintrag, bleibt das Stück liegen; gibt es gar kein
eingetragenes Stück, kommt das Reel ohne Musik (der Marswind bleibt).

So trägst du ein Stück ein. Eine Zeile je Datei, fünf Felder, getrennt durch
senkrechte Striche:

```
dateiname.mp3 | Titel – Künstler | Stimmung | Quelle (Link) | Lizenz
```

Beispiel:

```
stiller-morgen.mp3 | Stiller Morgen – Beispielkünstler | ruhig, nachdenklich, warm | https://beispiel.de/stiller-morgen | CC BY 4.0
```

- **Stimmung**: ein paar Stichworte. Claude liest sie und wählt danach das
  Stück, das zu seinem Text passt.
- **Quelle und Lizenz** erscheinen wörtlich unter dem Beitrag
  („Musik: Stiller Morgen – Beispielkünstler, CC BY 4.0, https://…“).
  Nimm nur Musik, deren Lizenz die Verwendung in Videos erlaubt (z. B.
  CC0, CC BY, eine gekaufte Lizenz). Bei CC BY ist die Nennung Pflicht, und
  genau die macht diese Zeile.
- Erlaubte Dateitypen: mp3, wav, m4a, aac, ogg, flac. Die Länge ist egal:
  kürzere Stücke werden mit weichem Übergang wiederholt, längere nach
  12 Sekunden ausgeblendet.
- `wind.wav` ist der Marswind, aufgenommen vom SuperCam-Mikrofon des Rovers
  Perseverance (Quelle steht in `lizenzen.txt`). Er liegt mit etwa 20 Prozent
  Lautstärke unter jedem Video und wird nie als Musik ausgewählt. Löschst du
  die Datei, fällt der Wind und seine Nachweiszeile weg.

Neue Musik kommt ins Repository wie jede Änderung: Dateien in `musik/` legen,
`lizenzen.txt` ergänzen, dann im Ordner `git add musik`, `git commit -m "Musik"`
und `git push`.

---

## Token erneuern (alle 60 Tage)

Der Instagram-Token gilt 60 Tage. Es gibt zwei Wege:

### Automatisch (empfohlen)

Das Programm kann den Token alle 30 Tage selbst verlängern und als Secret
speichern. Dafür braucht es ein persönliches GitHub-Token, weil ein Workflow
seine eigenen Secrets sonst nicht ändern darf:

1. Auf GitHub oben rechts dein Bild → **Settings** → ganz unten
   **Developer settings** → **Personal access tokens** → **Fine-grained tokens**
   → **Generate new token**.
2. Name `marstagebuch-secrets`, Laufzeit z. B. 1 Jahr, **Repository access:
   Only select repositories** → dein Repository.
3. **Permissions** → **Repository permissions** → **Secrets: Read and write**.
   Sonst nichts. **Generate token**, kopieren.
4. Im Repository als Secret `GH_PAT` eintragen (wie in Schritt 6).

Ab dann steht im Protokoll jedes Laufs „Token gilt noch … Tage“ und nach 30
Tagen „Token erneuert“. Läuft das GitHub-Token selbst ab, erinnert dich GitHub
per E-Mail.

### Von Hand

Ohne `GH_PAT` legt das Programm 10 Tage vor Ablauf ein Issue an. Dann:

1. Schritt 3 wiederholen (im Meta-Dashboard **Token generieren**).
2. Secret `INSTAGRAM_TOKEN` überschreiben (Schritt 6).
3. Im Repository die Datei `token.json` löschen (Datei anklicken → Mülleimer
   → Commit). Beim nächsten Lauf wird sie mit neuem Datum angelegt.
4. Das Issue schließen.

---

## Wenn etwas schiefgeht

Bei jedem Fehler postet das Programm nichts und legt ein Issue mit dem Label
`marstagebuch` an (Reiter **Issues**). Dort steht in einfachen Worten, was
passiert ist und was zu tun ist. Die häufigsten Fälle:

| Issue-Titel | Bedeutung | Was tun |
|-------------|-----------|---------|
| Instagram akzeptiert den Token nicht | Token abgelaufen oder zurückgezogen | Token erneuern (siehe oben) |
| Marstagebuch: eine Webseite hat nicht geantwortet | NASA, Instagram oder GitHub kurz gestört | Nichts; morgen klappt es meist. Oder den Lauf von Hand starten |
| Marstagebuch: Lauf abgebrochen | z. B. kein brauchbares Foto, Instagram nimmt kein Video, oder MODUS falsch geschrieben | Text im Issue lesen |
| Marstagebuch: Video konnte nicht erzeugt werden | ffmpeg ist gescheitert (sehr selten) | Lauf von Hand neu starten; bleibt es, Text im Issue kopieren und nachfragen |
| Marstagebuch: Video konnte nicht abgelegt werden | Zweig `videos` nicht beschreibbar oder nicht öffentlich erreichbar | Prüfen, ob das Repository öffentlich ist (Settings → ganz unten „Change visibility“) |
| Marstagebuch: unerwarteter Fehler | Programmfehler | Text im Issue kopieren und nachfragen |

Ein zweites Issue mit demselben Titel wird nicht angelegt, solange das erste
offen ist. Schließe Issues, wenn sie erledigt sind.

Wurde ein Beitrag veröffentlicht, aber der Lauf danach noch rot? Dann hat nur
das Zurückschreiben von `gepostet.json` geklemmt. Der Beitrag steht; das
Programm erkennt ihn am nächsten Tag bei Instagram wieder.

---

## Die Dateien im Ordner

| Datei | Inhalt |
|-------|--------|
| `marstagebuch.py` | Der Ablauf: holt, wählt, baut, postet, meldet |
| `nasa.py` | Schritt 1: Fotos holen und prüfen (nur Farbkameras, mindestens 1100 Pixel breit) |
| `farbe.py` | Mastcam-Rohbilder zu Farbbildern entwickeln; Bilder vermessen und flaue aussortieren; Look; Vorschauen |
| `jpeg.py` | Liest Größe und Farbkanäle aus einer JPEG-Datei |
| `texter.py` | Schritt 2 und 3: Bilder benoten, Claude fragen, Regeln prüfen, Ersatztexte, Bildunterschrift |
| `musik.py` | Musik und Lizenzen lesen, Wiederholungen vermeiden |
| `video.py` | Schritt 3: das Reel mit ffmpeg bauen (Zoom, Ränder, Musik, Wind) |
| `ablage.py` | Video auf den Zweig `videos` legen und auf Erreichbarkeit warten |
| `instagram.py` | Schritt 4: Instagram-Schnittstelle (v27.0), Reels |
| `tokenpflege.py` | Token erneuern bzw. rechtzeitig warnen |
| `github_meldung.py` | Zusammenfassung und Issues |
| `netz.py` | Internet-Zugriffe; entfernt Geheimnisse aus Fehlermeldungen |
| `texte.json` | 30 zeitlose Ersatztexte |
| `musik/` | Musikstücke, `lizenzen.txt`, `wind.wav` |
| `gepostet.json` | Verlauf aller Beiträge (schreibt der Lauf selbst) |
| `token.json` | Nur Datumsangaben zum Token (schreibt der Lauf selbst) |
| `tests/` | 147 Tests ohne Internet, ffmpeg und git |
| `.github/workflows/marstagebuch.yml` | Der Zeitplan für GitHub |
| `.github/workflows/tests.yml` | Lässt die Tests bei jeder Änderung auf `main` laufen |
| `ausgabe/` | Entsteht beim Lauf: das fertige Video (wird nicht ins Repository übernommen) |

---

## Lokal ausprobieren (optional)

Im Ordner `Insta Marstagebuch` in der Eingabeaufforderung:

```
.venv\Scripts\python.exe -m unittest discover -s tests
.venv\Scripts\python.exe marstagebuch.py --modus probe
```

Der zweite Befehl holt echte NASA-Fotos und zeigt die Zusammenfassung im
Fenster. Ohne Umgebungsvariablen `ANTHROPIC_API_KEY` und `INSTAGRAM_TOKEN`
wird ein Ersatztext genommen und Instagram nicht angesprochen. Setze die
Variablen nur für das Fenster, in dem du gerade arbeitest, z. B.
`set ANTHROPIC_API_KEY=sk-ant-...` (sie verschwinden beim Schließen).

Falls `.venv` fehlt: `python -m venv .venv` und dann
`.venv\Scripts\python.exe -m pip install -r requirements.txt`.

Für den Probelauf auf dem PC muss **ffmpeg** installiert sein (auf GitHub
installiert der Workflow es bei jedem Lauf selbst). Am einfachsten in der Eingabeaufforderung:
`winget install Gyan.FFmpeg`, danach das Fenster neu öffnen. Das fertige Video
liegt dann im Ordner `ausgabe/`.

---

## Kosten

- GitHub Actions: Ein Lauf dauert zwei bis vier Minuten, einmal täglich (der
  zweite geplante Lauf endet sofort); etwa eine Minute davon ist die
  Installation von ffmpeg. Für öffentliche Repositories ist das
  kostenlos und ohne Minutenbegrenzung.
- Claude: einmal bis zu 24 kleine Bilder zum Benoten, dann bis zu vier große
  Bilder plus Text, Modell claude-haiku-5-5. Das sind rund 25 000
  Eingabe-Token am Tag, also unter 0,3 Cent täglich.
- Das Entwickeln und Vermessen der Bilder kostet nichts; es läuft mit ffmpeg
  auf dem GitHub-Rechner (unter einer Sekunde je Bild).
- Instagram und NASA: kostenlos.

---

## Pause oder Abschalten

- Pause: Variable `MODUS` auf `probe` setzen. Die Läufe gehen weiter, posten aber nicht.
- Ganz aus: **Actions** → **Marstagebuch** → Menü „…“ → **Disable workflow**.
- Wieder an: dasselbe Menü → **Enable workflow**.
