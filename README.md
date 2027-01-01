<p align="center">
  <img src="logo.png" alt="Mixsmith-Logo" width="120">
</p>

<h1 align="center">Mixsmith</h1>

<p align="center">
  <b>Mischen und Mastern nach dem Vorbild von Songs, deren Klang dir gefällt.</b><br>
  Mit Mischpult, A/B-Vorschau und KI-Stem-Trennung. Für Windows, Linux und macOS.
</p>

<p align="center">
  <a href="https://kieselwerk.itch.io/mixsmith"><img alt="Download auf itch.io" src="https://img.shields.io/badge/Download-itch.io-256C70?style=flat-square"></a>
  <a href="https://www.paypal.com/donate/?business=kay%40kieselwerk.com&no_recurring=0&item_name=Spende+f%C3%BCr+Mixsmith&currency_code=EUR"><img alt="Spenden per PayPal" src="https://img.shields.io/badge/Spenden-PayPal-B5793A?style=flat-square"></a>
  <a href="LICENSE"><img alt="Lizenz GPLv3" src="https://img.shields.io/badge/Lizenz-GPLv3-1F2422?style=flat-square"></a>
  <img alt="Version 1.2.0" src="https://img.shields.io/badge/Version-1.2.0-A8A196?style=flat-square">
  <img alt="Windows, Linux, macOS" src="https://img.shields.io/badge/Plattform-Windows%20%C2%B7%20Linux%20%C2%B7%20macOS-A8A196?style=flat-square">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/Kieselwerk/Mixsmith/main/docs/screenshots/mix_top.jpg" alt="Mixsmith auf der Seite Mixing: Einzelspuren, Mischpult, Mix-Referenz und Regler zum Übernehmen der Referenz" width="900">
</p>

Mixsmith misst Referenzsongs Spur für Spur und überträgt Balance, Klang, Dynamik, Stereobreite sowie Hall und Delay auf den eigenen Song. Alles läuft lokal auf dem eigenen Rechner, ohne Konto und ohne Upload.

## Was Mixsmith kann

| Bereich | Was er tut |
|---|---|
| **Mixing** | Einzelspuren oder einen fertigen Rohmix nach einer Referenz mischen. Mischpult mit Fadern, Panorama, Stumm und Solo, die live während der Vorschau wirken, dazu Kanal-EQ, Kompressor und Hall. Gesang lässt sich in Hauptgesang und Backings einteilen; neben dem Mix entstehen auf Wunsch Spurgruppen: je Rolle allein („nur Gitarre“) oder alles andere („ohne Gitarre“), dazu eigene Gruppen. |
| **Mastering** | Fertige Songs an einen Referenzklang angleichen: Restauration, Stem-Balance, Spektrum, Stereobild, Glue, Soft-Clipper, Limiter und Lautheit. Zielvorgaben für Streaming, Apple Music, Club und CD. |
| **Spur-Angleich** | Eine rohe Instrumentenspur klingt wie das Instrument aus Referenzsongs. |
| **Stems extrahieren** | Songs per KI in Einzelspuren zerlegen: BS-RoFormer, Demucs, Gesang/Instrumental und DrumSep. Auf Wunsch auch der ganze Song ohne eine Spur, z. B. ohne Gitarre zum Mitspielen, und mehrere Spuren zusammen in einer Datei. |
| **Tutorial** | Zweieinhalb Minuten Video, in dem das Maskottchen Mixi die wichtigsten Funktionen zeigt. |

### Neu in 1.2.0

- **„nur“ und „ohne“ für jede Spur:** zum Beispiel nur die Gitarre oder der ganze Song ohne sie. Das geht im Mix und beim Zerlegen fertiger Songs, auch mit eigenen Gruppen.
- **Genauere Effektanalyse:** Delay, Hall, Chorus, Flanger und Tremolo werden neu gemessen und an echten Spuren mit bekannten Effekten geprüft. Die Zahlen stehen in [docs/TECHNIK.md](https://github.com/Kieselwerk/Mixsmith/blob/main/docs/TECHNIK.md#effektanalyse).
- **Bessere KI-Trennung** bei Songs mit 48 oder 96 kHz.
- **Nichts wird ungefragt überschrieben:** Mixsmith fragt, ob es nummerieren, ersetzen oder abbrechen soll.
- Viele behobene Fehler, alle aufgelistet in [docs/AENDERUNGEN.md](https://github.com/Kieselwerk/Mixsmith/blob/main/docs/AENDERUNGEN.md).

<p align="center">
  <img src="https://raw.githubusercontent.com/Kieselwerk/Mixsmith/main/docs/screenshots/stems.jpg" alt="Seite Stems extrahieren: für jede Spur lässt sich „nur“ und „ohne“ ankreuzen" width="900">
</p>

## So funktioniert es

1. **Referenz anlernen.** Ein bis fünf Songs wählen, deren Mix gefällt. Die KI zerlegt sie in Gesang, Drums, Bass, Gitarre, Keys und Rest und misst jede Rolle: Pegel im Mix, Klangfarbe, Dynamik, Breite, Hall und Delay.
2. **Eigene Spuren laden.** Einzelspuren hineinziehen, die Rolle erkennt Mixsmith am Dateinamen. Oder einen fertigen Stereomix, den die KI vorher zerlegt.
3. **Anhören und fertigstellen.** Vorschau berechnen, zwischen A und B umschalten, am Mischpult nachregeln. Am Ende stehen Mix und Master als WAV bereit.

<p align="center">
  <img src="https://raw.githubusercontent.com/Kieselwerk/Mixsmith/main/docs/screenshots/mix_preview.jpg" alt="Vorschau mit Spektrum der Referenz, Messwerten und A/B-Player, daneben die Auswahl der Spurgruppen für den Export" width="49%">
  <img src="https://raw.githubusercontent.com/Kieselwerk/Mixsmith/main/docs/screenshots/master.jpg" alt="Seite Mastering mit Spektrum, Messwerten und Zielprofil" width="49%">
</p>

## Download

Mixsmith ist kostenlos. Wer die Entwicklung unterstützen möchte, kann beim Download auf [itch.io](https://kieselwerk.itch.io/mixsmith) etwas geben.

| Paket | KI-Trennung | Installieren |
|---|---|---|
| **Windows** (`Mixsmith-1.2.0-Windows-Setup.exe`) | nicht dabei, [später nachrüstbar](#ki-trennung-nachrüsten) | Setup öffnen |
| **macOS** (`…-macOS-AppleSilicon.dmg`, `…-macOS-Intel.dmg`) | nicht dabei, auf Apple Silicon [später nachrüstbar](#ki-trennung-nachrüsten) | öffnen, Mixsmith in „Programme“ ziehen |
| **Linux** (`…-Linux-x86_64.AppImage`) | nicht dabei, [später nachrüstbar](#ki-trennung-nachrüsten) | ausführbar machen und starten |
| **macOS mit KI** (`Mixsmith-1.2.0-macOS.zip`) | auf Wunsch, nur Apple Silicon | „Mixsmith installieren.command“ öffnen, braucht Python 3.10 oder neuer |
| **Linux mit KI** (`Mixsmith-1.2.0-Linux.tar.gz`) | auf Wunsch | `./install.sh --ki`, braucht Python 3.10 oder neuer |
| **Quelltext** (`Mixsmith-1.2.0-Quelltext.zip`) | nicht dabei, [später nachrüstbar](#ki-trennung-nachrüsten) | siehe „Selbst starten und bauen“ |

### KI-Trennung

**Ohne** KI-Trennung gehen: Einzelspuren mischen, Mastering (auch das Anlernen von Mastering-Profilen) und der Spur-Angleich mit Spuren als Referenz.
**Nur mit** KI-Trennung gehen: Mix-Profile aus Songs anlernen, fertige Songs zerlegen oder als Rohmix neu mischen, die Stem-Balance beim Mastering.

Die KI-Software (PyTorch und audio-separator, etwa 3 GB) fehlt in den Paketen ohne KI, damit der Download klein bleibt. Sie lässt sich jederzeit kostenlos nachladen, siehe nächster Abschnitt. Die KI-Modelle lädt Mixsmith beim ersten Einsatz einmalig aus den Quellen ihrer Autoren herunter. Danach läuft alles offline. Auf Macs mit Intel-Prozessor gibt es keine KI-Trennung, weil PyTorch dafür nicht mehr erscheint. Ein Mix-Profil, das auf einem anderen Rechner entstanden ist, funktioniert auch ohne KI: Die Datei in den Profilordner kopieren (Mixing → Mix-Referenz → „…“ → Profilordner öffnen).

#### KI-Trennung nachrüsten

Profile und Einstellungen bleiben dabei erhalten, beide Fassungen nutzen dieselben Ordner.

**Linux:** das Paket „Linux mit KI“ von [itch.io](https://kieselwerk.itch.io/mixsmith) laden, entpacken und `./install.sh --ki` ausführen.

**macOS mit Apple Silicon:** das Paket „macOS mit KI“ laden, „Mixsmith installieren.command“ öffnen und die Frage nach der KI-Trennung mit „Ja“ beantworten.

**Windows:** Das Setup selbst kann die KI nicht nachladen. Mit KI läuft Mixsmith hier aus dem Quelltext:

1. [Python 3.13](https://www.python.org/downloads/) installieren (damit geprüft, mindestens 3.10) und dabei „Add python.exe to PATH“ ankreuzen.
2. `Mixsmith-1.2.0-Quelltext.zip` von [itch.io](https://kieselwerk.itch.io/mixsmith) laden, entpacken und in diesem Ordner ein Terminal öffnen.
3. Diese Befehle nacheinander ausführen:

   ```
   winget install Gyan.FFmpeg
   pip install -r requirements.txt
   pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu126
   pip install "audio-separator[gpu]"
   ```

   Ohne NVIDIA-Grafikkarte entfällt die dritte Zeile, und in der vierten steht `[cpu]` statt `[gpu]`. Für Karten der Reihe RTX 50 in der dritten Zeile `cu128` statt `cu126` schreiben.
4. Ein neues Terminal in dem Ordner öffnen und Mixsmith mit `python mixsmith.py` starten.

### Warum warnen Windows und macOS beim ersten Start?

Mixsmith ist noch nicht digital signiert. Windows meldet deshalb „Der Computer wurde durch Windows geschützt“, macOS einen nicht verifizierten Entwickler. Das ist keine Virenmeldung: Der komplette Quelltext liegt hier offen, und die Installer baut GitHub direkt aus diesem Repository.

Für Windows bewerbe ich mich um eine kostenlose Signatur für freie Software (siehe [Code signing policy](#code-signing-policy)). Ob das klappt, entscheidet die SignPath Foundation. Sonst kostet ein Windows-Zertifikat für Open-Source-Software etwa 50 bis 70 € im Jahr. Für macOS führt kein Weg am Apple-Entwicklerkonto für 99 $ im Jahr vorbei. Spenden fließen zuerst in diese Signaturen.

Was sich damit ändert: Auf dem Mac öffnet sich eine signierte und von Apple geprüfte App ohne den Umweg über die Systemeinstellungen. Unter Windows steht dann der Name des Herausgebers statt „Unbekannter Herausgeber“ im Dialog. Die SmartScreen-Meldung verschwindet dort nicht sofort, sondern erst, wenn genügend Leute die signierte Datei heruntergeladen haben.

- **Windows:** „Weitere Informationen“ → „Trotzdem ausführen“. Ist unter Windows 11 „Smart App Control“ (Intelligente App-Steuerung) eingeschaltet, blockiert es unbekannte Programme ohne Signatur ganz; diese Auswahl gibt es dort nicht.
- **macOS 15 und neuer:** Mixsmith (oder das Installationsskript) einmal öffnen, dann Systemeinstellungen → Datenschutz & Sicherheit → „Dennoch öffnen“. Bis macOS 14: Rechtsklick → „Öffnen“.
- **Linux:** keine Warnung. Das AppImage einmal ausführbar machen.

### Code signing policy

Mixsmith is applying for free code signing for Windows, provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org). Until the application is approved, all downloads are unsigned.

- Committer, reviewer and approver: [Kay Seufferheld](https://github.com/KaySeufferheld)
- Only installers that GitHub Actions builds from this repository are signed. Every release is approved by hand.
- Privacy: This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it. Audio files stay on the computer. AI separation downloads its models on first use from the sources of their authors, see [LIZENZEN.md](LIZENZEN.md).

### Unterstützen

Mixsmith ist kostenlos. Wer die Entwicklung und die Signaturen unterstützen möchte: [per PayPal spenden](https://www.paypal.com/donate/?business=kay%40kieselwerk.com&no_recurring=0&item_name=Spende+f%C3%BCr+Mixsmith&currency_code=EUR) oder beim Download auf [itch.io](https://kieselwerk.itch.io/mixsmith).

## Systemanforderungen

| | Mindestens | Empfohlen für die lokale KI |
|---|---|---|
| Betriebssystem | Windows 10 (64 Bit), Ubuntu 22.04, macOS 12 | Windows 11, macOS 14 mit Apple Silicon |
| Prozessor | x64 mit AVX2 oder Apple M1, 4 Kerne | 8 Kerne |
| Arbeitsspeicher | 8 GB, etwa für 10 Stereospuren zu 4 Minuten | 16 GB, etwa für 30 Stereospuren |
| Speicherplatz | 8 GB frei | SSD mit 8 GB frei |
| Grafikkarte | nicht nötig, die KI läuft dann auf dem Prozessor | NVIDIA ab 4 GB Grafikspeicher |

Beim Mischen belegt Mixsmith rund 330 MB je Stereospur von 4 Minuten (gemessen: 20 Spuren, in der Spitze 6,6 GB).

Gemessen mit einer RTX 3070: einen Song von 4 Minuten zerlegen etwa 40 Sekunden, ein Mix-Profil aus einem Song etwa 1 Minute (mit Effektanalyse etwa 1½), 7 Spuren mischen und mastern etwa 30 Sekunden.

## Selbst starten und bauen

```bash
pip install -r requirements.txt
python mixsmith.py
```

Für die KI-Trennung zusätzlich:

1. `pip install "audio-separator[gpu]"` (NVIDIA) oder `pip install "audio-separator[cpu]"`. Unter Windows mit NVIDIA-Karte vorher PyTorch mit CUDA installieren, siehe [KI-Trennung nachrüsten](#ki-trennung-nachrüsten); sonst rechnet die Trennung auf dem Prozessor.
2. `ffmpeg`: unter Windows `winget install Gyan.FFmpeg`, unter macOS `brew install ffmpeg`, unter Ubuntu `sudo apt install ffmpeg`. Alternativ `ffmpeg.exe` in den Unterordner `bin` legen.

Fehlt eines davon, sagt Mixsmith beim Start einer Trennung, was fehlt.

```bash
python build.py setup      # Windows-Installer ohne KI (PyInstaller + Inno Setup 6)
python build.py light      # Mixsmith.exe ohne KI, portabel
python build.py full       # Windows-Setup mit KI (rund 3 GB); braucht models/ mit den KI-Modellen und bin/ffmpeg.exe
python build.py source     # Quelltext-Zip
python packaging/make_unix_packages.py   # Linux- und macOS-Pakete
```

Prüfungen: `python tests/run.py` (öffnet kein Fenster und gibt keinen Ton aus).

Kommandozeile, Messverfahren, Effektanalyse und Grenzen: [docs/TECHNIK.md](https://github.com/Kieselwerk/Mixsmith/blob/main/docs/TECHNIK.md) · Änderungen: [docs/AENDERUNGEN.md](https://github.com/Kieselwerk/Mixsmith/blob/main/docs/AENDERUNGEN.md)

## Grenzen

Mixsmith gleicht Messgrößen an, es hört nicht. Bei sehr unterschiedlichem Material lohnt es sich, die Übernahme auf 50 bis 70 Prozent zu stellen und mit A/B zu prüfen. Einzelspuren liefern sauberere Ergebnisse als ein zerlegter Rohmix.

## Lizenz

Copyright © 2026–2027 Kay Seufferheld, Kieselwerk.
Mixsmith ist freie Software unter der [GNU General Public License v3](LICENSE). Alle Bibliotheken, KI-Modelle und ihre Lizenzen stehen in [LIZENZEN.md](LIZENZEN.md).
