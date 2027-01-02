# Änderungen

## 1.2.4 (Januar 2027)

- **Updates unter Windows:** Das Setup legt die neuen Programmdateien neben die alten und tauscht sie erst, wenn sie vollständig sind. Bisher löschte es die alten zuerst. Wer Mixsmith in dieser Zeit selbst startete, bekam eine Fehlermeldung, und das Update blieb hängen.
- Das Fenster des Updates sagt, was geschieht: „Mixsmith wird aktualisiert“, mit der Version, danach startet Mixsmith von selbst. Ist Mixsmith dabei noch einmal offen, wartet das Setup 20 Sekunden und beendet es dann.
- Bricht ein Update ab, startet die bisherige Version wieder.
- Installationsskripte und Quelltext können sich nicht selbst aktualisieren. Bei ihnen führt der Knopf „Update“ jetzt zur neuesten Version auf GitHub statt zu itch.io, weil nicht jede Version auf itch.io erscheint.

## 1.2.3 (Januar 2027)

- **Ältere NVIDIA-Karten:** Kann die KI-Trennung eine vorhandene Karte nicht nutzen, nennt Mixsmith sie mit dem Grund: Karte zu alt, Treiber zu alt oder Treiber fehlt (Linux mit nouveau). Bisher stand dort „Keine NVIDIA-Grafikkarte erkannt“.
- Bei einem zu alten Treiber riet Mixsmith dazu, die KI-Trennung zu entfernen und neu zu laden. Das half dort nie.
- `nvidia-smi` wird unter Windows auch im Ordner älterer Treiber gesucht, und einzelne fehlende Werte („[N/A]“) brechen die Erkennung nicht mehr ab.
- Stecken mehrere NVIDIA-Karten im Rechner, zählt eine, die die KI nutzen kann.

## 1.2.2 (Januar 2027)

- **Updates direkt im Programm:** Links erscheint der Knopf „Update“, wenn es eine neue Version gibt. Mixsmith lädt sie in Teilen von `updates.kieselwerk.com`, prüft Signatur und Prüfsummen, ersetzt sich und startet neu (Windows-Setup, AppImage und macOS-App). Die automatische Suche lässt sich unter Einstellungen abschalten. Kommandozeile: `--update`, dazu `--version`.
- **KI-Modelle einzeln laden:** Unter „Stems extrahieren“ hat jedes Modell einen eigenen Knopf mit der Größe des Downloads. Ist der Rechner dafür zu schwach, steht eine Warnung dabei; laden lässt es sich trotzdem.
- **Modelle gleich mitladen:** Im Ladefenster der KI-Trennung sind die Modelle angekreuzt, die zum Rechner passen. Andere lassen sich auf eigene Gefahr dazunehmen.
- **Laden im Hintergrund:** Das Ladefenster lässt sich schließen, ohne dass der Download abbricht. Der Fortschritt steht unten links, ein Klick darauf öffnet das Fenster wieder.
- **Einfachere Auswahl beim Speichern:** Statt zweier Spalten mit Häkchen gibt es „Jede Spur einzeln“, „Eine Spur und der Rest“ und „Eigene Auswahl“. Darunter steht, welche Dateien entstehen.
- Bei Modellen mit anderen Spuren (DrumSep, Gesang/Instrumental, Demucs mit 4 Spuren) standen ohne geladene KI-Trennung die falschen Spuren zur Auswahl.
- Nach einem abgebrochenen KI-Download war der Knopf zum Laden in den Einstellungen unsichtbar.
- Jede Modelldatei hat jetzt eine feste Prüfsumme, und ein halb geladenes Modell gilt nicht mehr als vorhanden.
- Die Warnungen bei den KI-Modellen beruhen auf dem gemessenen Speicherbedarf jedes Modells. Die angezeigten Zeiten für den Prozessor stimmen jetzt (BS-RoFormer Viperx braucht dort etwa das Fünffache der Songlänge, nicht das Zweifache).
- Abgeschnittene Texte im Ladefenster und in der Ausgabezeile.

## 1.2.1 (Januar 2027)

- **KI-Trennung zum Nachladen in jedem Paket:** Bisher brachten sie nur die Installationsskripte für Linux und Macs mit Apple Silicon mit, unter Windows ging es nur über den Quelltext. Jetzt lädt Mixsmith sie selbst: über ein Häkchen im Windows-Setup, beim ersten Start, unter Einstellungen oder wenn eine Funktion sie braucht. Kommandozeile: `--install-ai` und `--remove-ai`.
- Mixsmith wählt die Fassung passend zum Rechner (NVIDIA-Grafikkarte, Prozessor, Apple Silicon, Intel-Mac), lädt nur Dateien mit fester Prüfsumme und setzt nach einem Abbruch an derselben Stelle fort. Python und `ffmpeg` bringt die KI-Trennung selbst mit.
- **Neu auf Macs mit Intel-Prozessor:** Auch dort gibt es die KI-Trennung.
- Schaltflächen, die die KI-Trennung brauchen, sind nicht mehr gesperrt, sondern bieten das Laden an.
- Die Installationsskripte für Linux und macOS laden die KI auf demselben Weg.
- Installationsskript für macOS: Auf Intel-Macs mit Python 3.14 brach es ab, weil es ein benötigtes Paket dafür nicht gibt. Jetzt sucht es dort Python 3.10 bis 3.13.

## 1.2.0 (Januar 2027)

### Neu: „nur“ und „ohne“ für jede Spur

- **Mixing:** Unter „Zusätzlich exportieren“ gibt es je Rolle zwei Häkchen: „nur“ schreibt allein diese Rolle (`Song - Gitarre.wav`), „ohne“ den ganzen Mix ohne sie (`Song - Ohne Gitarre.wav`). Beide zusammen ergeben wieder den Mix. Bisher gab es das nur für Gesang, Hauptgesang und Backings.
- **Stems extrahieren:** dieselbe Auswahl für fertige Songs, dazu eigene Gruppen aus mehreren Spuren (z. B. Drums und Bass in einer Datei). „Ohne“ wird vom Original abgezogen, es geht also nichts verloren. Modell, Auswahl und Gruppen bleiben beim Seitenwechsel und nach dem Neustart erhalten.
- **Kommandozeile:** `--groups guitar,no_guitar …`, auch mit `--extract-stems`. Mischen ohne Referenz geht jetzt ohne `--mix-profile -`.
- **Spur-Angleich:** Der Status jeder Spur wird angezeigt.

### Neue Effektanalyse

Delay, Hall, Chorus, Flanger und Tremolo werden beim Anlernen mit neuen Verfahren gemessen. An echten Spuren mit bekannten Effekten geprüft:

- **Fehlalarme:** Bisher meldete die Analyse mit KI bei 74 % der Spuren ohne Delay eines, jetzt bei keiner. Bei Tremolo waren es 12 %, jetzt ebenfalls keine.
- **Chorus und Flanger** wurden bisher nie gefunden, jetzt in zwei von drei Fällen, mit Rate, Tiefe und Verzögerung.
- **Hall** wird in 70 % der Fälle gefunden, bisher mit KI in 24 %, und auf trockenen Spuren nicht mehr gemeldet. Sein Anteil weicht typisch 2 dB ab statt 11 dB.
- Das Mix-Profil übernimmt Hall und Delay nur noch, wenn sie sicher erkannt sind (ab 50 %). Profile aus älteren Versionen gelten hier als unsicher, neues Anlernen hilft.
- Bei mehreren Referenzen zählt für Delay, Chorus und Tremolo die am sichersten erkannte. Bisher entstand ein Mittelwert aus verschiedenen Delay-Zeiten.
- **Programmierte Musik:** Sequenzer wiederholen Noten exakt im Raster, das ähnelt einem Delay. Eine zweite Prüfung unterscheidet beides: Auf 400 trockenen Mustern meldete die Analyse einmal ein Delay, zweimal einen Chorus, zwölfmal Hall und kein Tremolo. Schwanken Anschlag oder Timing leicht, hielt sie das Muster selbst oft für einen Chorus oder Flanger; das prüft sie jetzt eigens.
- Das De-Reverb-Modell (430 MB) wird nicht mehr gebraucht.

Alle Zahlen: [TECHNIK.md](TECHNIK.md#effektanalyse).

### Behobene Fehler

| Bereich | Fehler | Jetzt |
|---|---|---|
| Export | vorhandene Dateien wurden ohne Nachfrage überschrieben | Mixsmith fragt: nummerieren, überschreiben oder abbrechen; Kommandozeile nummeriert, `--overwrite` ersetzt |
| Export | war eine Datei, die ersetzt werden sollte, in einem anderen Programm geöffnet, schlug der Export nach der Berechnung fehl | Mixsmith fragt vorher (wiederholen, nummerieren, abbrechen) und verliert kein Ergebnis |
| Export | ein nicht beschreibbarer Ausgabeordner fiel erst nach der Berechnung auf | wird vor dem Start geprüft, mit Grund |
| Export | ein abgebrochener Export konnte eine halbe WAV-Datei hinterlassen | Dateien erscheinen erst, wenn sie vollständig sind |
| Export | beim Überschreiben blieben Dateien eines früheren Exports ohne Hinweis im selben Ordner | das Protokoll nennt sie |
| Export | beim Überschreiben ging das Protokoll anderer Titel im selben Ordner verloren; ließ es sich nicht schreiben, galt der Export als fehlgeschlagen | fremde Protokolle bleiben, der Export gilt |
| Export | zu lange Pfade (Windows: 259 Zeichen) fielen erst nach der Berechnung auf | Hinweis vor dem Start |
| Export | nach einer Vorschau rechnete der Export alles noch einmal | übernimmt die aktuelle Vorschau |
| Mixing, Spur-Angleich | „Dynamik“ machte Spuren teils dynamischer statt dichter und verfehlte die Referenz im Mittel um 2,8 dB | trifft den Crest-Faktor der Referenz auf 0,3 dB |
| Mixing, Spur-Angleich | Pausen ließen eine Spur dynamischer erscheinen; sie wurde dann zu stark komprimiert | gemessen wird nur, wo etwas klingt. Mit Profilen aus älteren Versionen wirkt „Dynamik“ dadurch schwächer, neues Anlernen hilft |
| Mixing | die Stereobreite einer Rolle wurde ohne Panorama gemessen; zwei Mono-Gitarren links und rechts galten als schmal, Stereospuren derselben Rolle wurden zu breit | Panorama zählt mit, keine Spur wird breiter als die Referenz |
| Mixing | hochgezogene Fader übersteuerten die Vorschau | sie wird leiser statt zu übersteuern; der Lautheitsabgleich A/B folgt den Fadern |
| Mixing | das gewählte Mastering-Profil „Aus der Mix-Referenz“ ging beim Profilwechsel verloren | bleibt gewählt |
| Mixing | „Abbrechen“ wirkte beim Schreiben der Spuren und Gruppen nicht und ließ offen, was schon gespeichert war | bricht nach der laufenden Datei ab und nennt, was da ist; fertige Songs bekommen ihr Protokoll |
| Mixing | bei mehreren Songs blieb jeder fertige Song bis zum Schluss im Arbeitsspeicher | wird nach dem Speichern freigegeben |
| Mixing | „Keine – nur manuell“ sprang auf das erste Mix-Profil, wenn sich die Profilliste änderte | bleibt gewählt; ist ein gewähltes Profil nicht mehr da, gilt „Keine“ |
| Mixing | „Lead“, „Doubles“, „SD“, „Becken“, „Trommel“, „Flügel“ und andere Namen bekamen eine falsche Rolle | richtig zugeordnet |
| Mastering | De-Clipping veränderte unversehrte Float-Dateien | greift nur bei wirklich abgeschnittenen Spitzen |
| Mixing | stumm geschaltete Spuren zählten beim Pegelabgleich ihrer Rolle mit | zählen nicht; nach Änderung von „Stumm“ weist die Vorschau darauf hin |
| Mixing | Fader, die während der Berechnung bewegt wurden, fehlten in den Messwerten | werden nachgemessen |
| Mixing | ein beschädigtes Mix-Profil führte still zu einem Mix ohne Referenz | Meldung, der Export startet nicht |
| Mixing, Spur-Angleich | geladene Spuren, Rollen, Mischpult und Regler waren nach dem Schließen weg | werden mit der Sitzung gespeichert |
| Effekte | Echo und Hall brachen am Dateiende ab | klingen aus |
| Anlernen | „Abbrechen“ speicherte trotzdem ein Profil | speichert nichts |
| Anlernen | eine unlesbare Referenz brach das Anlernen eines Instrument-Profils ab; das Mix-Profil nannte auch übersprungene Songs als Quelle | unbrauchbare Dateien werden übersprungen und genannt |
| Anlernen | schlug die KI-Trennung eines Referenzsongs fehl, war das ganze Anlernen verloren | der Song wird übersprungen und am Ende genannt |
| Anlernen | die Kommandozeile ersetzte ein vorhandenes Profil gleichen Namens | das neue bekommt eine Nummer, `--overwrite` ersetzt |
| Spur-Angleich | nach dem Profilwechsel standen in nicht erkannten Effekten noch die Werte des vorigen Profils | Standardwerte |
| Spur-Angleich | nach dem Ausschalten von Delay oder Hall brach die Wiedergabe der neuen Vorschau am Ende ab | spielt bis zum Schluss |
| Spur-Angleich | sehr leise Spuren (unter −70 LUFS) wurden falsch angehoben | richtig gemessen |
| Profile | ein Profil mit unvollständigen Effektwerten verhinderte den Start; in den Ordner kopierte Mix-Profile erschienen erst nach einem Neustart | unbrauchbare Werte werden übergangen, neue Profile erscheinen beim Seitenwechsel |
| Dateien | Ordner mit eckigen Klammern im Namen galten als leer; Ordner ohne Audiodateien blieben ohne Hinweis | werden gelesen, sonst Meldung |
| Dateien | bei 5.1-Dateien zählten nur die ersten zwei Kanäle | sauberer Stereo-Downmix |
| Einstellungen | unbrauchbare Werte in der Einstellungsdatei verhinderten den Start | werden übergangen |
| Einstellungen | „Zwischenspeicher leeren“ löschte Stems eines laufenden Auftrags | diese bleiben, bis er fertig ist |
| Stems, Mastering, Mixing | nach einem Fehlschlag stand „Fertig: 0 von 3“ bei voller Anzeige; alte Häkchen blieben stehen | „Nicht gelungen“, der Status beginnt jedes Mal neu |
| Protokolle | Excel machte aus Zahlen mit Punkt ein Datum | Dezimalkomma |
| Kommandozeile | Optionen ohne Dateien öffneten das Fenster; unsinnige Werte wie `--peak-db 3` oder `--lufs nan` wurden angenommen | Fehlermeldung |
| KI-Trennung | Songs mit 48 oder 96 kHz wurden schlechter getrennt als solche mit 44,1 kHz: Gesang und Drums lagen im Mittel 3 bis 8 dB weiter vom Original entfernt (an 5 Songs gemessen) | rechnet vor der Trennung auf 44,1 kHz um und danach zurück, die Qualität ist gleich. Betroffene Songs werden beim nächsten Mal neu getrennt |
| KI-Trennung | nach einem Abbruch beim Laden des Modells wartete die nächste Trennung bis zu 30 Minuten | startet sofort |
| KI-Trennung | fehlte `ffmpeg`, endete die Trennung mit einer unverständlichen Meldung | Hinweis, was fehlt und wie man es bekommt |
| Linux | die Verknüpfung des AppImage zeigte auf einen Ordner, der nach dem Beenden verschwindet | zeigt auf das AppImage |
| Kommandozeile | `--lufs`, `--ceiling` und weitere Mastering-Optionen blieben bei `--master` nach einem Mix wirkungslos | gelten |
| Mixing | eine stumme oder sehr kurze Spur brach das Laden des ganzen Projekts ab; bei einer defekten Datei blieb offen, welche es war | stumme und kurze Spuren laufen mit, die Meldung nennt die Datei |
| Mixing | Rollen falsch erkannt, wenn ein Kürzel mitten im Namen stand | Erkennung nach ganzen Wörtern, auch „Ad Lib“, „Hintergrundgesang“, „2. Stimme“, „Männerchor“, „Standtom“, „Tamburin“, „EGit“, „Ukulele“, „Clavinet“ |
| Mastering, Spur-Angleich | war das gewählte Profil gelöscht, nahm Mixsmith ohne Hinweis ein anderes | nichts ist gewählt, eine Meldung nennt das fehlende Profil |
| Mastering | die Ziel-Lautheit wurde bei starkem Limiting verfehlt, ohne Hinweis | wird genauer getroffen; lässt die Spitzen-Obergrenze sie nicht zu, steht das im Protokollfenster |
| Mastering | Titelliste und Stem-Balance waren nach dem Schließen weg | werden mit der Sitzung gespeichert |
| Mastering | das Leeren einer Liste mit mehr als 1000 Titeln führte zu einem Fehler | behoben |
| Mastering, Spur-Angleich | bei Dateien mit 88 bis 192 kHz war das Klangbild gröber aufgelöst als bei 44,1 kHz | gleiche Auflösung |
| Anlernen | dieselbe Referenz ließ sich über „Ordner“ und „Dateien“ doppelt hinzufügen und zählte doppelt | zählt einmal |
| Mixing | Vorschau mit Stumm oder Solo berechnet, danach umgeschaltet: falscher Pegel | der Pegel gilt unabhängig von Stumm und Solo |
| Mixing | „Alle entfernen“ behielt den alten Songnamen; Spuren während der Vorschau zu entfernen führte zu Fehlern | behoben |
| Mixing | zwei Songs gleichen Namens überschrieben gegenseitig ihre Einzelspuren | eigener Ordner je Song |
| Mixing | sehr leise aufgenommene Einzelspuren (30 dB unter der lautesten) galten als Übersprechen und blieben leise | werden angehoben; begrenzt „max. Pegelkorr.“ die Korrektur, steht das im Protokollfenster |
| Mixing | alles stumm geschaltet: leere Datei | Meldung statt leerer Datei |
| Mastering | Stem-Balance wirkte zu stark oder zu schwach, sobald Clipping repariert wurde | Reparatur behält den Pegel |
| Mastering, Mixing | der Limiter änderte den Pegel in kleinen Stufen, auf tiefen Tönen als leises Knistern messbar | gleitet |
| Mastering, Spur-Angleich | begann eine Datei direkt mit einem Schlag, verzerrte der Limiter die ersten 3 ms | greift rechtzeitig |
| Mastering | Abbrechen traf die Vorschau statt des laufenden Exports | getrennt |
| Mastering | Vorschau vor dem Ende der Analyse schlug fehl; unlesbare Titel standen dauerhaft auf „wird noch geladen“ | Vorschau geht sofort, unlesbare Titel nennen den Grund |
| Mastering | fast stumme Dateien wurden um bis zu 60 dB angehoben | Meldung |
| Mastering, Spur-Angleich | nach „Entfernen“ blieb der Titel geladen und abspielbar, Hinweise gehörten zum vorigen Titel | wird entladen |
| Mastering, Spur-Angleich | ein Seitenwechsel erklärte die Vorschau für veraltet, geänderte Effekte dagegen nicht | verglichen wird, womit die Vorschau berechnet wurde |
| Mastering, Spur-Angleich | Standardprofile ließen sich unter anderer Groß-/Kleinschreibung überschreiben | geschützt |
| Spur-Angleich | Delay-Zeit auf 10 ms gerundet | auf 1 ms genau |
| Stems | eigene Gruppen verloren Spuren, die das gewählte Modell nicht liefert, und wurden ohne Hinweis unvollständig geschrieben | bleiben erhalten; fehlt eine Spur, steht es im Status und im Protokoll |
| Stems | Auswahl sprang beim Seitenwechsel zurück | bleibt erhalten |
| Stems | bei Modellen mit Gesang und Instrumental wurde das Playback zweimal geschrieben | einmal |
| Export | Protokoll in Excel geöffnet: der Export endete mit einem Fehler | Protokoll bekommt einen freien Namen |
| Export | einzelne ungültige Werte (NaN) in Float-Dateien machten die ganze Datei stumm | werden ersetzt |
| Stems | lag ein Song im Ausgabeordner, konnte „Überschreiben“ ihn durch eine gleichnamige Spur ersetzen | Quelldateien bleiben immer erhalten |
| Bedienung | Mausrad beim Scrollen verstellte Auswahlfelder und Werte; die Leertaste löste den zuletzt geklickten Knopf aus | Mausrad nur im aktiven Feld, Leertaste = Wiedergabe |
| Bedienung | Fenster lag nach dem Abziehen eines Bildschirms außerhalb des sichtbaren Bereichs, ein maximiertes Fenster wurde nicht gemerkt | geprüft und gemerkt |
| Bedienung | Schließen brach einen laufenden Export ohne Nachfrage ab | fragt nach |
| Bedienung | rechte Spalte und Knopfzeilen bei kleinen Fenstern abgeschnitten | passt ab 1280 × 720 |
| Speicher | Vorschauen gaben ihren Speicher erst beim Beenden frei; Reste abgebrochener Trennungen blieben liegen | wird freigegeben, Reste werden beim Start entfernt |
| Kommandozeile | negative Zahlen mit Komma (`--lufs -11,4`) galten als unbekannte Option | werden gelesen |
| Kommandozeile | `--tracks` ohne Mix-Profil masterte jede Spur einzeln | mischt ohne Referenz |
| Linux, macOS | die Installationsskripte nannten Version 1.0.0 | lesen die Version aus dem Programm |
| Linux, macOS | schlug die Installation der KI fehl, fehlte danach auch die Verknüpfung | Mixsmith wird zuerst fertig eingerichtet, die KI danach |

## 1.1.0 (Dezember 2026)

- Mixing: Gesangsspuren sind jetzt **Hauptgesang** oder **Backings**. Mixsmith erkennt das am Dateinamen (BGV, Backing, Harmony, Chor, Adlib … → Backings), änderbar in der Spalte „Rolle“. Gemischt werden beide weiterhin gemeinsam als Rolle Gesang nach der Referenz.
- Mixing: **Spurgruppen exportieren** unter „Zusätzlich exportieren“: Instrumental, Playback ohne Hauptgesang, Gesang, nur Hauptgesang, nur Backings, je Rolle eine Datei sowie eigene Gruppen aus ausgewählten Spuren (auch per Rechtsklick auf markierte Spuren). Jede Gruppe klingt wie im Mix und liegt auf seinem Pegel, sodass sich die Gruppen wieder zum Mix addieren. Kommandozeile: `--groups`.
- Dateinamen wie `Vox2` oder `BGV1` (Ziffer direkt am Kürzel) werden jetzt erkannt.

## 1.0.1 (Oktober 2026)

- Mixsmith steht unter der GNU GPLv3. `LICENSE` und `LIZENZEN.md` liegen jedem Paket bei, der Installer zeigt die Lizenz an, „Über“ nennt sie.
- Das Mastering-Profil „DistroKid-Referenz“ heißt jetzt „Laut und hell“. Ältere Einstellungen und Mix-Profile finden es weiterhin.
- Die Windows-Vollversion liefert nur noch das Demucs-Modell mit. BS-RoFormer, De-Reverb, De-Echo und DrumSep lädt Mixsmith beim ersten Einsatz aus den Quellen ihrer Autoren.
- `python build.py source` erzeugt die Quelltext-Zip für jeden Download.
- Tutorial-Video mit neuen Bildschirmen.

## 1.0.0 (September 2026)

Erste Version, Nachfolger des Mastering-Tools 2.0: Mixing nach Referenz, KI-Effektanalyse, Tutorial mit Mixi.

### Behobene Fehler aus dem Mastering-Tool 2.0

| Fehler | Auswirkung | Behebung |
|---|---|---|
| Vorschau direkt nach dem Wechsel des Titels | berechnete den **vorher** ausgewählten Titel und zeigte ihn als neuen an (Mastering und Spur-Angleich) | Vorschau erst, wenn der neue Titel geladen ist |
| Ausgabeordner = Eingabeordner mit `Song.flac` und `Song.wav` im selben Durchlauf | der Master von `Song.flac` **überschrieb die Quelldatei** `Song.wav`, bevor sie dran war | alle Quelldateien eines Durchlaufs sind geschützt |
| Programm während einer Trennung geschlossen | Trennungsprozess lief unsichtbar weiter und hielt Grafikspeicher/CPU belegt | wird beim Schließen beendet |
| zwei Trennungen laden dasselbe Modell gleichzeitig | beide schreiben in dieselbe Datei; ein abgebrochener Download blieb **dauerhaft** kaputt („Unsupported Model File“) | Sperrdatei je Modell; unvollständige Datei wird erkannt und neu geladen |
| Absturz des Trennungsprozesses | nur „ohne Ergebnis beendet (Code 1)“, Ursache unbekannt | letzte Fehlermeldung des Prozesses wird angezeigt |
| Start mit `--no-splash` (bzw. `-psn_…` älterer macOS-Versionen) | Programm startete nicht (Kommandozeilen-Fehler) | Oberflächen-Schalter werden erkannt |
| Mastering-Profil anlernen → Abbrechen | lief weiter und speicherte das Profil trotzdem | echter Abbruch |
| Spur-Angleich einer Mono-Spur mit Hall/Chorus | nur der linke Kanal wurde gespeichert | Mono-Summe beider Kanäle |
| Stem-Balance ohne passende GPU | BS-RoFormer lief auf der CPU (≈ 2,5× Songlänge) | automatische Wahl weicht auf Demucs aus |
| beschädigte Zwischenspeicher-Datei (z. B. volle Platte) | jeder spätere Lauf dieses Titels scheiterte | wird erkannt und neu erzeugt; Schreiben atomar |
| entfernter Titel | blieb geladen, Vorschau war weiter möglich | wird entladen |
| Spur-Angleich | kein Hinweis bei leerem Ausgabeordner; „Breite manuell“ auch in anderen Modi aktiv; Moduswechsel markierte die Vorschau nicht als veraltet | behoben |
| Seite „Stems“ und Stem-Balance | `nvidia-smi` lief bis zu 3× je Klick im Oberflächen-Thread (Ruckeln) | Abfrage zwischengespeichert |
| GitHub-Workflow | Windows/macOS-Build scheiterte (PNG-Icon braucht Pillow), `macos-13`-Runner abgeschaltet | Pillow ergänzt, `macos-15-intel` |
| Hilfe-Symbole (?) | Erklärung erschien erst nach ~0,7 s | sofort; alle anderen Tooltips nach 0,12 s |
