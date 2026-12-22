# Marstagebuch

Der Mars-Rover Curiosity erzählt auf Instagram in Ich-Form: jeden Tag ein
echtes neues Foto vom Mars als 12-Sekunden-Reel, dazu ein kurzer Text.
Inoffizielles Fanprojekt; Bilder: NASA/JPL-Caltech (Mastcam und MAHLI
zusätzlich MSSS), Marswind: Perseverance, NASA/JPL-Caltech.

- Nur Farbkameras (Mastcam, MAHLI); die Mastcam-Rohbilder werden aus dem
  Bayer-Raster selbst zu Farbbildern entwickelt (farbe.py), mindestens
  1100 Pixel breit.
- Claude benotet eine Vorauswahl von bis zu 24 Bildern; gepostet wird nur ab
  der Mindestnote (Variable `MINDESTNOTE`, Standard 7), sonst an dem Tag nichts.
- Läuft täglich gegen 18 Uhr deutscher Zeit über GitHub Actions.
- Python mit genau einem Zusatzpaket (`anthropic`), dazu ffmpeg für das Video.
- Musik aus `musik/`, nur mit Eintrag in `musik/lizenzen.txt`; darunter leise
  der echte Marswind.
- Das Video liegt auf dem Zweig `videos`; Instagram holt es von dort. Darum
  muss das Repository öffentlich sein.
- Schalter `MODUS`: `probe` zeigt nur, `live` veröffentlicht.

Einrichtung Schritt für Schritt: **[ANLEITUNG.md](ANLEITUNG.md)**.

Tests ohne Internet:

```
python -m unittest discover -s tests
```
