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
  <img alt="Version 1.2.4" src="https://img.shields.io/badge/Version-1.2.4-A8A196?style=flat-square">
  <img alt="Windows, Linux, macOS" src="https://img.shields.io/badge/Plattform-Windows%20%C2%B7%20Linux%20%C2%B7%20macOS-A8A196?style=flat-square">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/Kieselwerk/Mixsmith/main/docs/screenshots/mix_top.jpg" alt="Mixsmith auf der Seite Mixing: Einzelspuren, Mischpult, Mix-Referenz und Regler zum Übernehmen der Referenz" width="900">
</p>

Mixsmith misst Referenzsongs Spur für Spur und überträgt Balance, Klang, Dynamik, Stereobreite sowie Hall und Delay auf den eigenen Song. Alles läuft lokal auf dem eigenen Rechner, ohne Konto und ohne Upload.

## Was Mixsmith kann

| Bereich | Was er tut |
|---|---|
| **Mixing** | Einzelspuren oder einen fertigen Rohmix nach einer Referenz mischen. Mischpult mit Fadern, Panorama, Stumm und Solo, die live während der Vorschau wirken, dazu Kanal-EQ, Kompressor und Hall. Gesang lässt sich in Hauptgesang und Backings einteilen; neben dem Mix entstehen auf Wunsch weitere Dateien: jede Rolle einzeln, eine Rolle und der Mix ohne sie (z. B. „Gitarre“ und „Ohne Gitarre“) oder eigene Gruppen. |
| **Mastering** | Fertige Songs an einen Referenzklang angleichen: Restauration, Stem-Balance, Spektrum, Stereobild, Glue, Soft-Clipper, Limiter und Lautheit. Zielvorgaben für Streaming, Apple Music, Club und CD. |
| **Spur-Angleich** | Eine rohe Instrumentenspur klingt wie das Instrument aus Referenzsongs. |
| **Stems extrahieren** | Songs per KI in Einzelspuren zerlegen: BS-RoFormer, Demucs, Gesang/Instrumental und DrumSep. Auf Wunsch auch der ganze Song ohne eine Spur, z. B. ohne Gitarre zum Mitspielen, und mehrere Spuren zusammen in einer Datei. |
| **Tutorial** | Zweieinhalb Minuten Video, in dem das Maskottchen Mixi die wichtigsten Funktionen zeigt. |

### Neu in 1.2.4

- **Updates unter Windows:** Ein Fenster zeigt jetzt an, dass Mixsmith aktualisiert wird. Die bisherige Version bleibt startbar, bis die neue vollständig auf der Platte liegt. Wer Mixsmith während des Updates selbst startete, bekam bisher eine Fehlermeldung, und das Update blieb hängen.

### Neu in 1.2.3

- **Ältere NVIDIA-Karten:** Mixsmith erkennt sie und nennt den Grund, wenn die KI-Trennung sie nicht nutzen kann, zum Beispiel einen zu alten Treiber. Bisher hieß es nur, es gebe keine Grafikkarte, oder das Programm riet vergeblich zum erneuten Laden.

### Neu in 1.2.2

- **Updates direkt im Programm:** Gibt es eine neue Version, erscheint links der Knopf „Update“. Mixsmith lädt sie, prüft sie und startet danach neu. Auf 1.2.2 selbst wechselst du noch einmal von Hand, danach geht es über den Knopf. [Mehr dazu](#updates)
- **KI-Modelle einzeln laden:** Jedes Modell hat seinen eigenen Knopf. Ist der Rechner dafür zu schwach, steht eine Warnung dabei. Beim gemeinsamen Laden ist nur angekreuzt, was zum Rechner passt.
- **Laden im Hintergrund:** Das Fenster lässt sich schließen, der Fortschritt steht dann unten links.
- **Einfachere Auswahl beim Speichern:** „Jede Spur einzeln“, „Eine Spur und der Rest“ oder „Eigene Auswahl“. Darunter steht, welche Dateien entstehen, und angeboten werden nur Spuren, die das gewählte Modell liefert.

### Neu in 1.2.1

- **KI-Trennung auf Wunsch in jedem Paket:** Mixsmith lädt sie selbst herunter und richtet sie ein, auf Windows, Linux und macOS. Beim Windows-Setup genügt ein Häkchen, sonst fragt das Programm beim ersten Start oder wenn eine Funktion sie braucht.
- **Auch auf Macs mit Intel-Prozessor** gibt es die KI-Trennung jetzt.

### Neu in 1.2.0

- **Jede Spur allein oder der Song ohne sie:** zum Beispiel nur die Gitarre oder der ganze Song ohne Gitarre. Das geht im Mix und beim Zerlegen fertiger Songs, auch mit eigenen Gruppen.
- **Genauere Effektanalyse:** Delay, Hall, Chorus, Flanger und Tremolo werden neu gemessen und an echten Spuren mit bekannten Effekten geprüft. Die Zahlen stehen in [docs/TECHNIK.md](https://github.com/Kieselwerk/Mixsmith/blob/main/docs/TECHNIK.md#effektanalyse).
- **Bessere KI-Trennung** bei Songs mit 48 oder 96 kHz.
- **Nichts wird ungefragt überschrieben:** Mixsmith fragt, ob es nummerieren, ersetzen oder abbrechen soll.
- Viele behobene Fehler, alle aufgelistet in [docs/AENDERUNGEN.md](https://github.com/Kieselwerk/Mixsmith/blob/main/docs/AENDERUNGEN.md).

<p align="center">
  <img src="https://raw.githubusercontent.com/Kieselwerk/Mixsmith/main/docs/screenshots/stems.jpg" alt="Seite Stems extrahieren: Modelle mit eigenem Ladeknopf, darunter die Auswahl, welche Dateien entstehen" width="900">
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

| Paket | Installieren |
|---|---|
| **Windows** (`Mixsmith-1.2.4-Windows-Setup.exe`) | Setup öffnen, Adminrechte sind nicht nötig |
| **macOS** (`…-macOS-AppleSilicon.dmg`, `…-macOS-Intel.dmg`) | öffnen, Mixsmith in „Programme“ ziehen |
| **Linux** (`…-Linux-x86_64.AppImage`) | ausführbar machen und starten |
| **Installationsskript für Linux** (`Mixsmith-1.2.4-Linux.tar.gz`) | entpacken, `./install.sh` ausführen (mit `--ki` gleich samt KI), braucht Python 3.10 oder neuer |
| **Installationsskript für macOS** (`Mixsmith-1.2.4-macOS.zip`) | „Mixsmith installieren.command“ öffnen, braucht Python 3.10 oder neuer (auf Intel-Macs 3.10 bis 3.13) |
| **Quelltext** (auf der [Veröffentlichungsseite](https://github.com/Kieselwerk/Mixsmith/releases/latest) als „Source code“) | siehe „Selbst starten und bauen“ |

Die KI-Trennung ist in keinem Paket enthalten, damit die Downloads klein bleiben. Mixsmith lädt sie auf Wunsch nach, in jedem Paket gleich.

### Updates

Mixsmith sieht kurz nach dem Start und danach alle vier Stunden nach, ob es eine neue Version gibt. Dann erscheint links der Knopf **Update**: Er zeigt, was neu ist, lädt die neue Version, prüft sie und startet Mixsmith neu. Einstellungen, Profile und die geladene KI-Trennung bleiben erhalten. Von selbst wird nichts installiert.

- Selbst nachsehen: **Einstellungen → Nach Updates suchen**. Dort lässt sich die automatische Suche auch abschalten. In der Kommandozeile installiert `--update` die neueste Version.
- Abgerufen wird nur eine kleine Datei mit der Versionsnummer von `updates.kieselwerk.com`. Angaben über dich oder deinen Rechner schickt Mixsmith nicht mit.
- Jedes Update trägt eine eigene Prüfsignatur (Ed25519). Mixsmith installiert nur, was zu dem Schlüssel passt, der im Programm steckt. Mit der Herausgeber-Signatur, nach der Windows und macOS fragen, hat das nichts zu tun.
- Liegt Mixsmith unter Windows in „Programme“, fragt Windows vor der Installation um Erlaubnis. Auf dem Mac muss Mixsmith im Ordner „Programme“ liegen.
- Installationsskripte und Quelltext aktualisieren sich nicht selbst, dort führt der Knopf zur neuesten Version auf [GitHub](https://github.com/Kieselwerk/Mixsmith/releases/latest). Die Pakete dort (Setup, DMG, AppImage) aktualisieren sich danach selbst.

### KI-Trennung

**Ohne** KI-Trennung gehen: Einzelspuren mischen, Mastering (auch das Anlernen von Mastering-Profilen) und der Spur-Angleich mit Spuren als Referenz.
**Nur mit** KI-Trennung gehen: Mix-Profile aus Songs anlernen, fertige Songs zerlegen oder als Rohmix neu mischen, die Stem-Balance beim Mastering.

#### KI-Trennung laden

- **Im Windows-Setup:** das Häkchen „KI-Trennung nach der Installation laden“ gesetzt lassen.
- **Im Programm:** beim ersten Start „Jetzt laden“ wählen, später unter **Einstellungen → KI-Trennung laden**, bei der Modellauswahl unter „Stems extrahieren“ oder mit einem Klick auf die Anzeige unten links. Ein abgebrochener Download geht dort auch weiter.
- **In der Kommandozeile:** `--install-ai` lädt sie, `--remove-ai` entfernt sie.

Mixsmith sucht die passende Fassung selbst aus:

| Rechner | Download | belegt danach etwa |
|---|---|---|
| Windows oder Linux mit NVIDIA-Grafikkarte (Treiber ab 528) | 2,8 bis 4,2 GB | 5 bis 8 GB |
| Windows oder Linux ohne NVIDIA-Grafikkarte | 0,3 bis 0,4 GB | 1,2 bis 1,6 GB |
| Mac mit Apple Silicon (ab macOS 14) | 0,3 GB | 1,2 GB |
| Mac mit Intel-Prozessor (ab macOS 13) | 0,4 GB | 1,4 GB |

Die KI nutzt NVIDIA-Karten ab etwa GeForce GTX 900. Für ältere Karten gibt es keinen passenden Treiber mehr, etwa GeForce 400 bis 700 oder Quadro 600. Mixsmith nennt dann unter **Einstellungen** den Grund und rechnet auf dem Prozessor. Mixing, Mastering und Spur-Angleich brauchen keine Grafikkarte.

Alles landet in einem eigenen Ordner im Benutzerkonto, am System ändert sich nichts. Jede Datei wird mit einer festen Prüfsumme verglichen. Bricht das Laden ab, geht es beim nächsten Mal an derselben Stelle weiter. Unter **Einstellungen → KI-Trennung entfernen** wird der Platz wieder frei; die Deinstallation unter Windows räumt den Ordner mit auf.

Die KI-Modelle (je 55 bis 700 MB) lädt Mixsmith mit der KI-Trennung, einzeln unter „Stems extrahieren“ oder spätestens beim ersten Einsatz aus den Quellen ihrer Autoren. Danach läuft alles offline. Ein Mix-Profil, das auf einem anderen Rechner entstanden ist, funktioniert auch ohne KI: Die Datei in den Profilordner kopieren (Mixing → Mix-Referenz → „…“ → Profilordner öffnen).

### Warum warnen Windows und macOS beim ersten Start?

Mixsmith ist noch nicht digital signiert. Windows meldet deshalb „Der Computer wurde durch Windows geschützt“, macOS einen nicht verifizierten Entwickler. Das ist keine Virenmeldung: Der komplette Quelltext liegt hier offen, und die Installer baut GitHub direkt aus diesem Repository.

Ein Windows-Zertifikat für Open-Source-Software kostet etwa 50 bis 70 € im Jahr. Für macOS führt kein Weg am Apple-Entwicklerkonto für 99 $ im Jahr vorbei. Spenden fließen zuerst in diese Signaturen.

Was sich damit ändert: Auf dem Mac öffnet sich eine signierte und von Apple geprüfte App ohne den Umweg über die Systemeinstellungen. Unter Windows steht dann der Name des Herausgebers statt „Unbekannter Herausgeber“ im Dialog. Die SmartScreen-Meldung verschwindet dort nicht sofort, sondern erst, wenn genügend Leute die signierte Datei heruntergeladen haben.

- **Windows:** „Weitere Informationen“ → „Trotzdem ausführen“. Ist unter Windows 11 „Smart App Control“ (Intelligente App-Steuerung) eingeschaltet, blockiert es unbekannte Programme ohne Signatur ganz; diese Auswahl gibt es dort nicht.
- **macOS 15 und neuer:** Mixsmith (oder das Installationsskript) einmal öffnen, dann Systemeinstellungen → Datenschutz & Sicherheit → „Dennoch öffnen“. Bis macOS 14: Rechtsklick → „Öffnen“.
- **Linux:** keine Warnung. Das AppImage einmal ausführbar machen.

### Unterstützen

Mixsmith ist kostenlos. Wer die Entwicklung und die Signaturen unterstützen möchte: [per PayPal spenden](https://www.paypal.com/donate/?business=kay%40kieselwerk.com&no_recurring=0&item_name=Spende+f%C3%BCr+Mixsmith&currency_code=EUR) oder beim Download auf [itch.io](https://kieselwerk.itch.io/mixsmith).

## Systemanforderungen

| | Mindestens | Empfohlen für die lokale KI |
|---|---|---|
| Betriebssystem | Windows 10 (64 Bit), Ubuntu 22.04, macOS 12 | Windows 11, macOS 14 mit Apple Silicon |
| Prozessor | x64 mit AVX2 oder Apple M1, 4 Kerne | 8 Kerne |
| Arbeitsspeicher | 8 GB, etwa für 10 Stereospuren zu 4 Minuten | 16 GB, etwa für 30 Stereospuren |
| Speicherplatz | 8 GB frei | SSD mit 15 GB frei |
| Grafikkarte | nicht nötig, die KI läuft dann auf dem Prozessor | NVIDIA ab 4 GB Grafikspeicher |

Beim Mischen belegt Mixsmith rund 330 MB je Stereospur von 4 Minuten (gemessen: 20 Spuren, in der Spitze 6,6 GB).

Gemessen mit einer RTX 3070: einen Song von 4 Minuten zerlegen etwa 40 Sekunden, ein Mix-Profil aus einem Song etwa 1 Minute (mit Effektanalyse etwa 1½), 7 Spuren mischen und mastern etwa 30 Sekunden.

## Selbst starten und bauen

```bash
pip install -r requirements.txt
python mixsmith.py
```

Die KI-Trennung lädt auch diese Fassung auf Wunsch: im Programm oder mit `python mixsmith.py --install-ai`. Sind `audio-separator`, PyTorch und `ffmpeg` schon im eigenen Python installiert, benutzt Mixsmith diese.

```bash
python build.py setup      # Windows-Installer (PyInstaller + Inno Setup 6)
python build.py light      # Mixsmith.exe, portabel
python build.py full       # Windows-Setup, das die KI schon enthält (rund 3 GB); braucht models/ mit den KI-Modellen und bin/ffmpeg.exe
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
