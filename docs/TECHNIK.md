# Mixsmith – Technik

Wie Mixsmith misst, mischt und mastert, und wie man es selbst baut. Überblick und Download: [README](../README.md).

## Mixing – so funktioniert es

**1. Mix-Profil anlernen** (Mixing → Mix-Referenz → „…“ → *Mix-Profil aus Songs anlernen*): ein oder mehrere Songs wählen, deren Mix gefällt.
Die KI zerlegt jeden Song in Gesang, Drums, Bass, Gitarre, Piano/Keys und Andere. Für jede Rolle werden gemessen:

| Messgröße | Bedeutung |
|---|---|
| Pegel relativ zum Mix (LU) | z. B. Gesang −5,3 LU, Drums −4,5, Bass −7,2 – die Balance der Referenz |
| Langzeitspektrum | Klangfarbe der Rolle (1/3-Oktav-geglättet) |
| Crest-Faktor, Transienten | Dynamik und Anschlag |
| Stereobreite, Links/Rechts-Balance | Räumlichkeit |
| Hall, Delay *(optional)* | siehe Effektanalyse |

Bei mehreren Songs zählt der Median. Rollen, die in einem Song nur als Trennungsrest vorkommen (mehr als 24 LU unter dem Mix), zählen nicht.
Das Profil speichert außerdem das Mastering der Referenz (Lautheit, Spektrum, Breite); auf Wunsch wird es zusätzlich als Mastering-Profil abgelegt.

**2. Quelle wählen**
- **Einzelspuren**: die Spuren eines Songs hineinziehen. Die Rolle erkennt Mixsmith am Dateinamen (Kick, Snare, OH → Drums; Vox, Lead → Hauptgesang; BGV, Backing, Harmony, Chor, Adlib → Backings; Gtr → Gitarre; Keys, Rhodes → Piano/Keys; Bass, Sub, 808 → Bass …) und lässt sie sich je Spur ändern. Hauptgesang und Backings werden gemeinsam als Rolle Gesang nach der Referenz gemischt; die Einteilung zählt für den Gruppen-Export. Unterschiedliche Längen und Sample-Raten werden angeglichen.
- **Song / Rohmix**: fertige Stereo-Mixe. Die KI zerlegt sie (einmalig, danach zwischengespeichert) in dieselben Rollen plus „Rest“, sodass nichts verloren geht. Mehrere Songs werden nacheinander mit denselben Einstellungen gemischt.

**3. Einstellen und anhören**: „Von der Referenz übernehmen“ (Balance, Klang, Dynamik, Transienten, Stereobreite je 0–100 %, Hall & Delay 0–150 %), Mischpult und Kanal-Regler. **Vorschau berechnen** → A (Rohmix) / B (Mix) vergleichen; Fader, Panorama, Stumm und Solo wirken sofort. Die Tabelle „Mix-Referenz“ zeigt je Rolle Ziel, Ist und Korrektur.

**4. Mix erstellen**: `<Song> - Mix.wav` (Spitzenpegel einstellbar, Standard −3 dBTP), optional `<Song> - Master.wav` (Mastering der Referenz oder ein Mastering-Profil + Plattform), dazu `Mix-Protokoll.csv`. Unter „Zusätzlich exportieren“:
- die bearbeiteten Einzelspuren (`<Song> - Spuren/`),
- **Spurgruppen** (`<Song> - Gruppen/<Song> - <Gruppe>.wav`): „Jede Rolle einzeln“, „Eine Rolle und der Rest“ (z. B. `Gitarre` und `Ohne Gitarre`) oder „Eigene Auswahl“ (beides für jede Rolle; ohne Gesang heißt `Instrumental`, ohne Hauptgesang `Playback ohne Hauptgesang`), dort auch eigene Gruppen aus beliebig ausgewählten Spuren (Spuren in der Liste markieren → Rechtsklick → „Als Exportgruppe …“). Jede Gruppe ist die Summe ihrer Spuren genau wie im Mix (Bearbeitung, Balance, Fader, Panorama, Stumm/Solo, gleicher Pegel): eine Rolle und der Rest ergeben zusammen wieder den Mix. Gruppen werden nicht gemastert. Hauptgesang und Backings gibt es nur bei Einzelspuren – die KI-Trennung eines Rohmixes liefert den Gesang als Ganzes; eigene Gruppen bestehen dort aus den getrennten Rollen und gelten für alle Songs der Liste.

**Wie gemischt wird**
Dynamik heißt: Der Crest-Faktor (Abstand zwischen Spitzen und mittlerem Pegel) der Rolle soll dem der Referenz entsprechen. Pausen zählen beim mittleren Pegel nicht mit, sonst wirkte eine Spur mit wenigen Einsätzen dynamischer, als sie ist. Zuerst versucht das ein sanfter Kompressor (1,5:1 bis 8:1); reicht er nicht, weil einzelne Anschläge herausstehen, senkt ein zweiter mit 2 ms Vorlauf nur die Spitzen ab. Nach jedem Schritt wird neu gemessen, die Einstellung mit dem kleinsten Abstand gewinnt. Ist die eigene Spur schon dichter als die Referenz, bleibt sie, wie sie ist. An 16 echten Spuren gemessen sank der Abstand zur Referenz so von 3,1 auf 0,2 dB.

1. je Spur: Low-Cut, Tiefen (100 Hz), Präsenz (3 kHz), Höhen (10 kHz), Kompressor mit Aufholverstärkung, Breite, Hall
2. je Rolle: gemessen an der Summe ihrer Spuren mit eingestelltem Panorama, angewendet auf jede Spur einzeln (EQ, Kompressor- und Transienten-Gainkurven, Breite und Hall sind linear) – so bleibt jeder Kanal einzeln regelbar
3. Balance: Pegelverhältnisse der Rollen wie in der Referenz, begrenzt (Standard ±12 dB); die Fader verschieben relativ dazu
4. Summe → Spitzenpegel, optional Mastering-Kette

## Effektanalyse

Beim Anlernen sucht Mixsmith in den lautesten 40 Sekunden jeder Spur nach vier Effekten. Jeder hinterlässt etwas, das beim bloßen Spielen nicht entsteht:

1. **Delay:** eine schwächere Kopie von allem, immer im selben Abstand. Kandidaten sind einzeln stehende Spitzen der Autokorrelation (die Tonhöhe einer Note ergibt dagegen ein ganzes Gitter davon). Danach vergleicht Mixsmith jeden lauten Moment mit dem, was eine Delay-Zeit später kommt: Ein Echo ist nie lauter als sein Original und immer gleich viel leiser. Musik, die sich wiederholt, ist das nicht. Am ähnlichsten sind einem Echo Noten aus einem Sequenzer, die sich exakt im Raster wiederholen. Eine zweite Prüfung sucht deshalb, was gegen ein Echo spricht: Stellen, an denen die Kopie fehlt, Kopien so laut wie das Original, andere Abstände, die genauso gut passen.
2. **Hall:** Zwei Fragen. Gibt es einen Nachhall? Ohne Hall verstummt eine Tonhöhe, sobald die Note endet oder wechselt, auch wenn Saite oder Taste langsam ausklingt; mit Hall klingt sie unter der nächsten Note weiter. Wie lang und wie laut ist er? Abklingkurven nach Notenenden in vier Frequenzbändern, geteilt in Ton und Nachhall, ergeben Nachhallzeit und Anteil, übersetzt in die Einstellungen des programmeigenen Halls. Wird es zwischen den Noten leiser, als es der gefundene Nachhall zuließe, gibt es keinen.
3. **Chorus und Flanger:** eine Kopie, deren kurze Verzögerung wie ein Sinus schwingt. Mixsmith verfolgt diese Kurve durch den ganzen Ausschnitt und erhält Rate, Tiefe und Verzögerung.
4. **Tremolo:** ein Lautstärkeverlauf, den alle Frequenzbänder gemeinsam haben, von Anfang bis Ende im selben Takt.

Wiederholt sich eine Spur Ton für Ton exakt, meldet Mixsmith weder Chorus, Flanger noch Tremolo: Deren Schwingung stünde bei der Wiederholung an einer anderen Stelle. Schwingt ein vermeintlicher Chorus genau im Takt des Musters, gilt er ebenfalls als unsicher.

Ist die KI-Trennung installiert, trennt **UVR De-Echo** zusätzlich das Echo ab. Passt das Abgetrennte als spätere Kopie auf den Rest, steht die Delay-Zeit fest – außer bei Spuren, die sich exakt wiederholen: Dort hält auch die KI Noten für Echos, und die Messung entscheidet. Entspricht sie beim Tempo des Songs einem Notenwert, nennt Mixsmith ihn („Delay 571 ms (1/4 bei 105 BPM)“).

Jeder Fund hat eine Konfidenz. **Ab 50 % gilt er als sicher** und wird angewendet, darunter füllt er nur die Felder vor. Profile aus Mixsmith 1.1 und älter gelten bei Hall und Delay als unsicher; neues Anlernen behebt das.

Gemessen mit bekannten Effekten auf 30 echten Spuren aus Songs, die nicht zum Einstellen der Analyse dienten (gezählt ab 50 % Konfidenz):

| Effekt | gefunden | Fehlalarm | gefunden in 1.1 | Fehlalarm in 1.1 |
|---|---|---|---|---|
| Delay, mit KI-Trennung | 88 % | 0 % | 88 % | 74 % |
| Delay, ohne KI | 71 % | 0 % | 79 % | 12 % |
| Hall | 70 % | 4 % | 24 % (mit KI), 38 % (ohne) | 21 % (mit KI), 4 % (ohne) |
| Chorus, Flanger | 68 % | 0 % | 0 % | 0 % |
| Tremolo | 47 % | 0 % | 40 % | 12 % |

Typische Abweichung der Werte: Delay-Zeit unter 0,1 ms, Echo-Pegel 1 dB, Hall-Anteil 2 dB, Nachhallzeit ein Viertel, Tremolo-Tiefe 1,3 dB. Hall über 2,4 Sekunden misst die Analyse deutlich zu kurz, um ein bis zwei Drittel.

Dasselbe mit Spuren, die erst gemischt und dann von der KI wieder getrennt wurden (180 Spuren), wie beim Anlernen aus fertigen Songs: Delay 74 %, Chorus und Flanger 60 %, Tremolo 80 %, Hall 29 %, Fehlalarme höchstens 1 %. Leiser Hall geht beim Trennen teilweise verloren.

Auf trockenen Spuren meldete die Analyse in keinem Fall Hall; die Fehlalarme stammen von Spuren mit Delay, dessen Wiederholungen einem Nachhall ähneln. Programmierte Musik für sich gemessen: Auf 400 trockenen Mustern (Drums, Bässe, Arpeggien, Akkorde im Raster) meldete die Analyse ohne KI einmal ein Delay, zweimal einen Chorus, zwölfmal Hall und kein Tremolo. Auf 72 Mustern, bei denen Anschlag oder Timing von Note zu Note leicht schwanken, waren es ein Chorus und ein Delay. Vorhandene Effekte findet sie auf programmierten Mustern dafür seltener als auf gespielter Musik: Delay in 15 % der Fälle (mit KI 30 %), Chorus und Flanger in 38 %. Dort stellt man sie besser von Hand ein.

Referenzen unter 15 Sekunden sind für Delay, Chorus und Flanger zu kurz.

Die Effektanalyse lässt sich beim Anlernen abwählen.

## Kommandozeile

```bash
python mixsmith.py --learn-mix ref1.wav ref2.wav --name "Mein Mix"
```
```bash
python mixsmith.py --mix-profile "Mein Mix" --tracks --name "Song" --master --out "C:\Ausgabe" kick.wav snare.wav bass.wav vox.wav
```
```bash
python mixsmith.py --mix-profile "Mein Mix" --master --preset stream --out "C:\Ausgabe" rohmix1.wav rohmix2.wav
```
Mix-Optionen: `--balance --tone --dynamics --transients --stereo --fx` (0..1), `--peak-db -3`, `--master [--master-profile NAME] [--preset stream|apple|loud|club|cd]`, `--save-tracks`, `--groups` (Spurgruppen, kommagetrennt: `vocals,lead,backing,drums,bass,guitar,piano,other` = nur diese Rolle; `instrumental,no_lead,no_backing,no_drums,no_bass,no_guitar,no_piano,no_other` = alles andere; `roles` = je Rolle eine Datei), `--no-fx-analysis` (beim Anlernen), `--mix-profile` weglassen = Mix ohne Referenz (dann `--tracks`, `--groups`, `--save-tracks` oder `--master` angeben, sonst wird nur gemastert).

Stems: `--extract-stems --groups guitar,no_guitar` schreibt nur die Gitarre und den Song ohne Gitarre, ohne `--groups` entstehen alle Spuren. „Ohne“ ist das Original minus die getrennte Spur – beide zusammen ergeben wieder genau den Song.

Vorhandene Dateien im Ausgabeordner bleiben erhalten, neue bekommen eine Nummer (`Song (2) - Mix.wav`). Dasselbe gilt für Profile (`--learn`, `--learn-track`, `--learn-mix`). `--overwrite` ersetzt das Vorhandene. Die Optionen des Masterings (`--lufs --ceiling --peak --strength --max-eq …`) gelten auch für `--master` nach einem Mix.

Schlägt eine Datei fehl, werden die übrigen verarbeitet; der Rückgabewert ist dann 1.

Mastering, Spur-Angleich und Stems wie bisher: `--profile`, `--learn`, `--learn-track`, `--track-profile`, `--extract-stems`, `--model …` (siehe `python mixsmith.py --help`).

## Dateien

- Prüfungen: `tests/` (`python tests/run.py`).
- Updates: `update.py` holt `<Programm>/neueste.json` und die Signatur dazu von `updates.kieselwerk.com` (statische Dateien bei Cloudflare), prüft sie mit dem eingebauten Ed25519-Schlüssel, lädt das Paket in Teilen von höchstens 20 MB (SHA-256 je Teil, SHA-512 für das Ganze) in den Ordner `update` neben der KI-Trennung und ersetzt das Programm: unter Windows mit dem Setup (`/SILENT /UPDATE=…`), beim AppImage und auf dem Mac durch Austausch der Datei beziehungsweise der App. Programme in der Ablage: `mixsmith-windows`, `mixsmith-linux`, `mixsmith-mac-arm`, `mixsmith-mac-intel`.
- KI-Trennung: `ai_setup.py` lädt auf Wunsch ein eigenes Python (3.12) mit PyTorch, audio-separator und ffmpeg in den Benutzerordner (Windows: `%LOCALAPPDATA%\Mixsmith\ki`, sonst Unterordner `ki` der Benutzerdaten). `ai_packages.json` legt für jedes System die Dateien mit Adresse, SHA-256 und Größe fest, `packaging/make_ai_packages.py` erzeugt sie. Die Trennung läuft als eigener Prozess mit diesem Python, der dafür nur `audio_core.py` braucht.
- Quelltext: `audio_core.py` (Messung, Mastering-Kette, Spur-Angleich, KI-Trennung, Effektanalyse), `mix_core.py` (Mix-Profile, Mischpult, Referenz-Mix), `mixsmith_gui.py` (Oberfläche), `mixsmith.py` (Start, Kommandozeile, Trennungs-Worker), `make_logo.py`, `build.py`.
- Benutzerdaten: `%APPDATA%\Mixsmith` (Windows), `~/.local/share/Mixsmith` (Linux), `~/Library/Application Support/Mixsmith` (macOS) – Mastering-, Instrument- und Mix-Profile (`mix_profiles`), Einstellungen, Zwischenspeicher, Modell-Downloads.

## KI-Modelle auf dem Prozessor

Ohne passende Grafikkarte trennt die KI auf dem Prozessor. Ab wann Mixsmith dabei vor zu wenig Arbeitsspeicher warnt, beruht auf eigenen Messungen:

| Modell | Spitze bei 4 Minuten | Warnung unter | Dauer |
|---|---|---|---|
| Demucs v4 | 3,4 GB | 6 GB | 0,3× Songlänge |
| BS-RoFormer SW | 3,6 GB* | 6 GB | 2,5× |
| Demucs v4 fine-tuned | 4,5 GB* | 7 GB | 2× |
| BS-RoFormer Viperx | 3,4 GB* | 6 GB | 5× |
| DrumSep | 2,5 GB* | 5 GB | 1× |
| De-Echo | 3,7 GB* | 6 GB | 0,5× |

\* aus Messungen mit bis zu 2 oder 3 Minuten hochgerechnet. Die Schwelle enthält etwa 2,5 GB für Betriebssystem und Mixsmith. Die Dauer gilt für einen Prozessor mit 16 Threads, mit weniger Kernen dauert es länger.

## Tutorial-Video

„Tutorial ansehen“ in der Seitenleiste (oder unter Einstellungen → Über) spielt ein zweieinhalbminütiges Video ab, in dem das Maskottchen **Mixi** die wichtigsten Funktionen zeigt – mit Kapiteln, Stimme und Untertiteln. Das Video wird per Code erzeugt und lässt sich nach Änderungen an der Oberfläche neu bauen:

```bash
python tutorial/capture_screens.py
```
```bash
python tutorial/make_tutorial.py
```
- `capture_screens.py` bedient Mixsmith selbst (eigener, leerer Datenordner) und nimmt die Bildschirme samt Position der Bedienelemente auf.
- `make_tutorial.py` erzeugt die Stimme und rendert das Video (1920×1080, 30 fps, H.264/AAC über ffmpeg): Kamerafahrten und Spotlight auf die erklärten Elemente, Mixi mit Lippenbewegung zur Stimme, Sprechblasen, Kapitel. Der Sprechertext steht oben in `SCRIPT`.
- Stimme: Microsoft-Neural-Stimme **Katja** über `edge-tts` (+6 % Tempo, +35 Hz Tonhöhe, direkt im Sprachmodell). Offline-Alternative: [Piper](https://github.com/OHF-Voice/piper1-gpl) mit Praats „Change Gender“ (`tutorial/voices/mixi_voice.py`), umschaltbar über `VOICE` in `make_tutorial.py`.
- Zum Bauen nötig: `pip install edge-tts PySide6-Addons` (für die Offline-Stimme zusätzlich `piper-tts praat-parselmouth`).

## Selbst bauen

```bash
pip install -r requirements.txt
```
```bash
python build.py light full
```
`setup` → Windows-Setup (Standard), `light` → `Mixsmith.exe` (portabel), `msi` → MSI; alle drei laden die KI-Trennung auf Wunsch nach. `full` → Setup, das sie schon enthält (rund 3 GB, 15–25 min). Linux/macOS: `python packaging/make_unix_packages.py`.

## Grenzen

- Mixsmith gleicht Messgrößen an, es hört nicht. Bei sehr unterschiedlichem Material die Übernahme-Regler auf 50–70 % stellen und mit A/B prüfen.
- Rohmix-Zerlegung hat Trennungsreste; große Pegeländerungen einzelner Rollen (> 6 dB) machen sie hörbar. Einzelspuren liefern das sauberste Ergebnis.
- Effekte werden in die Einstellungen des programmeigenen Halls/Delays übersetzt – ein Plate, Federhall oder Tape-Echo wird angenähert, nicht kopiert. Nicht jeder Effekt wird erkannt (Zahlen oben), am wenigsten leiser Hall in fertigen Songs und Delays auf Loops, die sich exakt wiederholen.

## Quellen

- MVSEP, BS Roformer SW: https://mvsep.com/algorithms/77
- python-audio-separator (Modell UVR De-Echo von FoxJoy): https://github.com/nomadkaraoke/python-audio-separator
- EBU Tech 3342 (LRA), ITU-R BS.1770 (Lautheit)
