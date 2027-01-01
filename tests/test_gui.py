# The window: export questions, session, damaged files, previews. Runs offscreen; message boxes are recorded and answered.
from common import *
import threading, traceback
settings(dict(last_dir=5, vram_limit="viel", force_cpu="ja", geometry=["a", 1], page=3, mix=dict(profile=7, sliders=[1], tracks="x", song_ch=3, groups=4), master=dict(sliders=dict(x="y"), preset=[]), track=[1], stems=dict(choice=[1], groups=7)))
import mixsmith_gui as G
from PySide6.QtWidgets import *; from PySide6.QtCore import *
class Stream:                                  # never touches the sound card
    def __init__(self, **k): self.active = True
    def start(self): pass
    def stop(self): pass
    def close(self): pass
if G.sd: G.sd.OutputStream = Stream
BOX = []; PRESS = ["Nummerieren"]; ERR = []
for n in ("information", "warning", "critical"): setattr(QMessageBox, n, staticmethod(lambda *a, **k: BOX.append(str(a[2]))))
QMessageBox.question = staticmethod(lambda *a, **k: (BOX.append(str(a[2])), QMessageBox.Yes)[1])
def box_exec(self): BOX.append(self.text()); self._hit = next(b for b in self.buttons() if b.text() == PRESS[0]); return 0
QMessageBox.exec = box_exec; QMessageBox.clickedButton = lambda self: self._hit
sys.excepthook = lambda *e: (ERR.append("%s: %s" % (e[0].__name__, e[1])), traceback.print_exception(*e)); G.open_folder = lambda p: None
app = QApplication.instance() or QApplication([]); app.setStyle(G.FastTips("Fusion")); app.setStyleSheet(G.QSS)
def wait(f, s=60):
    t = time.time()
    while time.time()-t < s:
        app.processEvents()
        if f(): return True
        time.sleep(0.01)
    return False
def spin(s=0.2): t = time.time(); wait(lambda: time.time()-t > s, s+1)
old = traceback.print_exc; traceback.print_exc = lambda *a, **k: None          # restoring a damaged settings file reports on the console
win = G.MainWindow(); traceback.print_exc = old; win.show(); spin(); win.settings["open_after"] = False; mix, ma, tr, st = (win.pages[k] for k in ("mix", "master", "track", "stems"))
check("Start trotz unbrauchbarer settings.json", win.isVisible() and isinstance(win.last_dir, str))
OUT = os.path.join(D, "aus")
for p in (mix, ma, tr, st): p.out.dir.setText(OUT)
wavs = lambda d=OUT: sorted(n for n in os.listdir(d) if n.endswith(".wav")) if os.path.isdir(d) else []
run = lambda p: (p.start(), wait(lambda: not p.out.running), spin(0.1))
# --- Mixing: names, questions
A = [put("Song A/Stems/%s.wav" % n, tone(90*(i+1), 4)) for i, n in enumerate(("Kick", "Bass", "Gitarre", "Vox"))]; mix.add_files(A); check("Songname aus dem Ordner über „Stems“", mix.song_name.text() == "Song A", mix.song_name.text())
run(mix); first = wavs(); BOX.clear(); run(mix); check("Zweiter Export fragt und nummeriert", first == ["Song A - Mix.wav"] and wavs() == ["Song A (2) - Mix.wav", "Song A - Mix.wav"] and len(BOX) == 1, str(wavs())+str(BOX))
PRESS[0] = "Abbrechen"; stamp = os.stat(os.path.join(OUT, "Song A - Mix.wav")).st_mtime_ns; run(mix); check("Abbrechen exportiert nichts", len(wavs()) == 2 and not mix.out.running)
PRESS[0] = "Abbrechen"; os.rename(os.path.join(OUT, "Song A - Mix.wav"), os.path.join(OUT, "Song A - Master.wav")); BOX.clear(); run(mix); os.rename(os.path.join(OUT, "Song A - Master.wav"), os.path.join(OUT, "Song A - Mix.wav")); check("Nur ein alter Master im Ordner: Rückfrage statt stiller Nummer", len(BOX) == 1 and "Song A - Master.wav" in BOX[0], str(BOX))
PRESS[0] = "Überschreiben"; run(mix); check("Überschreiben ersetzt die Datei", len(wavs()) == 2 and os.stat(os.path.join(OUT, "Song A - Mix.wav")).st_mtime_ns != stamp, str(wavs())); PRESS[0] = "Nummerieren"
# --- Mixing: what the preview shows is what is set
mix.make_preview(); spin(0.02); mix.strips[0].fader.setValue(24); wait(lambda: not mix._busy and mix.preview); spin(1.2); shown = mix.m_lufs.val.text(); mix.on_live(0); spin(1.2); check("Fader während der Berechnung bewegt: Werte stimmen", shown == mix.m_lufs.val.text(), shown)
check("Fader machen die Vorschau nicht veraltet", "aktuell" in mix.prev_note.text(), mix.prev_note.text()); mix.c["low_db"].set(3) if mix.sel is not None else (mix.select(0), mix.c["low_db"].set(3)); spin(); check("Kanal-EQ macht die Vorschau veraltet", "neu berechnen" in mix.prev_note.text(), mix.prev_note.text())
os.makedirs(mx.MIX_DIR, exist_ok=True); open(os.path.join(mx.MIX_DIR, "Kaputt.json"), "w").write("{"); mix.reload_profiles(); mix.prof.setCurrentIndex(mix.prof.findData("Kaputt")); BOX.clear(); k = len(wavs()); run(mix); check("Beschädigtes Mix-Profil hält den Export an", any("beschädigt" in b for b in BOX) and len(wavs()) == k, str(BOX))
mix.prof.setCurrentIndex(0)
# --- Mixing: the session survives closing
mix.ttable.cellWidget(2, 1).setCurrentIndex(mx.TRACK_ROLES.index("piano")); mix.strips[1].fader.setValue(-8); mix.strips[3].m.setChecked(True); mix.song_name.setText("Mein Lied"); saved = json.loads(json.dumps(mix.state())); gone = A[0]; os.rename(gone, gone+".weg")
w2 = G.MainWindow(); m2 = w2.pages["mix"]; m2.restore(saved); check("Sitzung: Spuren, Rollen, Fader, Name", [os.path.basename(p) for p in m2.track_files] == ["Bass.wav", "Gitarre.wav", "Vox.wav"] and m2.roles[1] == "piano" and m2.channels[0]["gain_db"] == mix.channels[1]["gain_db"] and m2.channels[2]["mute"] and m2.song_name.text() == "Mein Lied", str(m2.roles))
check("Sitzung: fehlende Datei wird gemeldet", "nicht mehr da" in m2.out.log.toPlainText()); os.rename(gone+".weg", gone)
# --- Mastering
T = [put("m/Eins.wav", music(4, 1)), put("m/Zwei.wav", music(4, 2))]; ma.add_files(T); run(ma); BOX.clear(); run(ma); check("Mastering: zweiter Export nummeriert", "Eins (2).wav" in wavs() and "Eins.wav" in wavs() and len(BOX) == 1, str(BOX))
list(ma.s_st.values())[0].set(3); ma.stem_on.setChecked(True); ma.reset(); check("Zurücksetzen erfasst auch die Stem-Regler", all(abs(s.value()) < 1e-6 for s in ma.s_st.values()) and not ma.stem_on.isChecked())
bad = put("m/Weg.wav", music(3, 3)); ma.clear(); ma.add_files([bad]); wait(lambda: ma.cur_x is not None or ma.load_err, 10); ma.player.stop(); ma.unload_current()
with open(bad, "wb") as f: f.write(b"kein Ton")
ma.cur_stamp = None; run(ma); check("Kein Titel gelungen: Anzeige sagt das", ma.out.status.text().startswith("Nicht gelungen") and ma.out.prog.value() == 0, ma.out.status.text())
# --- Folders
BOX.clear(); e = os.path.join(D, "leer"); os.makedirs(e); G.folder_audio(win, e); check("Leerer Ordner: Meldung", any("keine Audiodateien" in b for b in BOX), str(BOX))
# --- AI part: offered where it is needed, downloaded beside the window (the download itself: test_ai.py)
have = mc.separation_available; on = [False]; mc.separation_available = lambda: on[0]; mc.ai_built_in = lambda: on[0]; G.ai_setup.plan = lambda: dict(flavor="win-cpu", text="Testrechner", download=3*10**8, disk=10**9); steps = []
def fake(log=None, progress=None, cancel=None, flavor=None):
    steps.append(1); log("Lade 10 MB von 300 MB"); progress(0.1)
    while not cancel.is_set() and len(steps) < 2: time.sleep(0.01)
    if cancel.is_set(): raise mc.Cancelled()
    if len(steps) == 2: raise RuntimeError("Kein Netz")
    on[0] = True
G.ai_setup.install = fake; st.add_files(T); BOX.clear(); st.start(); spin(); d = win.ai_dialog(); check("Stems ohne KI: fragt und lädt", len(BOX) == 1 and "Jetzt laden" in BOX[0] and d.busy and d.isVisible() and not d.isModal() and not st.out.running and "geladen" in win.gpu_chip.text(), str(BOX))
BOX.clear(); st.start(); spin(); check("Zweiter Klick startet nichts doppelt", not BOX and len(steps) == 1); d.reject(); wait(lambda: not d.busy, 5); check("Laden abbrechen", "Abgebrochen" in d.state.text() and d.b_go.isEnabled(), d.state.text())
ERR0 = len(ERR); old = traceback.print_exc; traceback.print_exc = lambda *a, **k: None; d.start(); wait(lambda: not d.busy, 5); traceback.print_exc = old; check("Fehler beim Laden wird gezeigt", d.state.text() == "Kein Netz" and d.b_go.isVisible())
d.start(); wait(lambda: not d.busy, 5); check("Fertig geladen: Seiten wissen es", "Fertig" in d.state.text() and "nicht installiert" not in win.gpu_chip.text() and "nicht installiert" not in st.dev.text()); d.reject(); check("Fenster schließt", not d.isVisible())
on[0] = False; dlg = G.LearnMixDialog(mix); check("Mix-Profil anlernen ist ohne KI wählbar", dlg.go.isEnabled()); dlg.deleteLater(); st.clear() if hasattr(st, "clear") else None; mc.separation_available = have
# --- Stems
real = mc.extract_stems; ev = threading.Event(); mc.separation_problem = lambda: None; mc.separation_available = lambda: True; mc.sep_plan = lambda *a, **k: dict(model="htdemucs_6s", device="gpu", message="Test")
def slow(src, dst, cancel=None, **k):
    while not cancel.is_set(): time.sleep(0.01)
    raise mc.Cancelled()
mc.extract_stems = slow; st.stems = []; st.on_model(); st.out.primary.setEnabled(True); st.add_files(T); list(st.grid.boxes.values())[0].setChecked(True); st.start(); spin(); mid = [st.table.item(r, 2).text() for r in range(2)]; st.cancel_ev.set() if getattr(st, "cancel_ev", None) else None; wait(lambda: not st.out.running); end = [st.table.item(r, 2).text() for r in range(2)]; mc.extract_stems = real
check("Stems: wartende und abgebrochene Titel sind erkennbar", mid[1] == "wartet" and all("abgebrochen" in s for s in end), "%s -> %s" % (mid, end))
# --- Track match: everything is kept
saved = None; tr.s_str.set(60); tr.s_dyn.set(40) if hasattr(tr, "s_dyn") else None; tr.lufs_on.setChecked(True); tr.s_lufs.set(-20); saved = json.loads(json.dumps(tr.state())); t2 = w2.pages["track"]; t2.restore(saved)
check("Spur-Angleich: Regler bleiben erhalten", t2.s_str.value() == tr.s_str.value() and t2.lufs_on.isChecked() and abs(t2.s_lufs.value()+20) < 0.1)
# --- Track match: tracks come back, a new profile leaves nothing of the old one
a = put("t/Git.wav", music(6, 4)); mc.learn_instrument_profile([a], "Mit", "Gitarre", log=quiet, analyse_fx=False); mc.learn_instrument_profile([a], "Ohne", "Gitarre", log=quiet, analyse_fx=False)
q = os.path.join(mc.INSTR_DIR, "Mit.json"); d = json.load(open(q, encoding="utf-8")); d["effects"] = dict(delay=dict(time_s=0.321, level=0.5, feedback=0.3, confidence=0.9, method="Messung")); json.dump(d, open(q, "w", encoding="utf-8"))
tr.reload("Mit"); had = tr.fx["delay"]["pars"]["time_s"].value(), tr.fx["delay"]["on"].isChecked(); tr.reload("Ohne"); check("Profilwechsel: Delay-Werte des alten Profils sind weg", had == (0.321, True) and tr.fx["delay"]["pars"]["time_s"].value() == mc.FX_DEFAULTS["delay"]["time_s"] and not tr.fx["delay"]["on"].isChecked(), str(had))
tr.add_files([a]); saved = json.loads(json.dumps(tr.state())); t2.restore(saved); check("Sitzung: Spuren im Spur-Angleich", t2.files == [os.path.normpath(a)], str(t2.files))
import shutil; shutil.copy(q, os.path.join(mc.INSTR_DIR, "Kopie.json")); tr.fx["delay"]["on"].setChecked(True); win.go("mix"); win.go("track"); check("Kopiertes Profil erscheint, eigene Einstellungen bleiben", tr.prof.findText("Kopie") >= 0 and tr.prof.currentText() == "Ohne" and tr.fx["delay"]["on"].isChecked())
# --- export into the folder of the sources; locked files; unusable folder
BOX.clear(); tr.out.dir.setText(os.path.dirname(a)); run(tr); run(tr); check("Ausgabe = Quellordner: Rückfrage nennt die richtige Datei", len(BOX) == 1 and "Git (angeglichen).wav" in BOX[0] and wavs(os.path.dirname(a)) == ["Git (angeglichen) (2).wav", "Git (angeglichen).wav", "Git.wav"], str(BOX)+str(wavs(os.path.dirname(a))))
if sys.platform == "win32":
    held = open(os.path.join(os.path.dirname(a), "Git (angeglichen).wav"), "rb"); BOX.clear(); texts = ["Überschreiben", "Wiederholen", "Nummerieren"]
    keep = QMessageBox.exec; QMessageBox.exec = lambda self: (BOX.append(self.text()), setattr(self, "_hit", next(b for b in self.buttons() if b.text() == texts[len(BOX)-1])))[0]
    run(tr); held.close(); QMessageBox.exec = keep; check("Geöffnete Datei: Rückfrage vor dem Export", len(BOX) == 3 and "anderes Programm" in BOX[1] and "Git (angeglichen) (3).wav" in wavs(os.path.dirname(a)), str(BOX))
f = os.path.join(D, "datei"); open(f, "w").close()
for page in (mix, tr): BOX.clear(); page.out.dir.setText(f); page.start(); check("Unbrauchbarer Ausgabeordner: Meldung statt Start (%s)" % type(page).__name__, not page.out.running and len(BOX) == 1 and "kann nicht gespeichert werden" in BOX[0], str(BOX)); page.out.dir.setText(OUT)
# --- Mixing with a reference: panorama, loud faders, choice of the mastering profile
spec = mc.smooth_spectrum(music(6, 1), SR).tolist(); role = lambda: dict(rel=-6.0, crest=12.0, transient=3.0, width=-9.0, lufs=-20.0, spec=spec)
for n, m in (("Ref", dict(lufs=-9.0, width=-9.0, lra=5.0, tp=-1.0, spec=spec)), ("RefOhneMaster", None)): mc.write_json(os.path.join(mx.MIX_DIR, n+".json"), dict(name=n, n=1, sources=["x.wav"], roles={r: role() for r in ("drums", "bass", "guitar", "vocals")}, master=m, f=mc.FL.tolist()))
win.go("master"); win.go("mix"); check("Neues Mix-Profil erscheint beim Seitenwechsel", mix.prof.findData("Ref") >= 0); mix.prof.setCurrentIndex(mix.prof.findData("Ref")); mix.reset_channels()
last = mix.mprof.count()-1; mix.mprof.setCurrentIndex(0); mix.mprof.activated.emit(0); was = mix.mprof.currentData(); mix.prof.setCurrentIndex(mix.prof.findData("RefOhneMaster")); between = mix.mprof.currentData(); mix.prof.setCurrentIndex(mix.prof.findData("Ref")); check("„Aus der Mix-Referenz“ bleibt gewählt", was == mix.mprof.currentData() == "__mix__" != between, "%s %s" % (was, between))
mix.make_preview(); wait(lambda: not mix._busy and mix.preview); spin(0.6); check("Vorschau mit Referenz aktuell", "aktuell" in mix.prev_note.text(), mix.prev_note.text())
def loudest(): pl = mix.player; n = len(pl.parts[0]); pl.duck = 1.0; return max(float(np.abs(sum(x_[i:i+1024]*g for x_, g in zip(pl.parts, pl.G))).max()) for i in range(0, n, 1024))
mix.pbar.match.setChecked(True); g0 = mix.preview["gain"], mix.player.ga
for s in mix.strips: s.fader.setValue(24)
spin(0.05); pl = mix.player; pl.duck = 1.0; early = max([float(np.abs(pl._chunk("b", i, i+1024)).max()) for i in range(0, len(pl.parts[0])-1024, 1024)][1:]); wait(lambda: mix.preview["gain"] < g0[0], 5); spin(0.3)
check("Fader ganz oben: nichts übersteuert", early/pl.gb < 1.05 and loudest() <= 1.0 and mix.preview["gain"] < g0[0], "sofort %.2f, danach %.2f" % (early/pl.gb, loudest())); la, lb = mix.preview["lufs_raw"]+20*np.log10(pl.ga), mix.preview["lufs_play"]+20*np.log10(pl.gb); check("A/B-Lautheit folgt den Fadern", abs(la-lb) < 0.1, "%.1f / %.1f LUFS" % (la, lb))
mix.strips[0].pan.setValue(-80); spin(0.5); check("Panorama geändert: Vorschau weist darauf hin", "Panorama" in mix.prev_note.text(), mix.prev_note.text())
# --- "no reference" stays chosen, a deleted profile is not replaced by another one
mix.prof.setCurrentIndex(0); mc.write_json(os.path.join(mx.MIX_DIR, "Neu.json"), mc.json.load(open(os.path.join(mx.MIX_DIR, "Ref.json"), encoding="utf-8"))); win.go("master"); win.go("mix"); check("„Keine – nur manuell“ bleibt gewählt", mix.prof.currentData() == "" and mix.prof.findData("Neu") > 0, str(mix.prof.currentData()))
mix.prof.setCurrentIndex(mix.prof.findData("Neu")); mix.delete_profile(); check("Gelöschtes Mix-Profil: danach keine Referenz", mix.prof.currentData() == "", str(mix.prof.currentData()))
# --- track match: preview with a long echo, then without
d_ = tr.fx["delay"]; lens = []
for on in (True, False): d_["pars"]["time_s"].setValue(0.5); d_["pars"]["feedback"].setValue(0.6); d_["strength"].set(1) if "strength" in d_ else None; d_["on"].setChecked(on); was = tr.preview; tr.make_preview(); wait(lambda: tr.preview is not None and tr.preview is not was, 40); spin(); lens.append((len(tr.player.a), len(tr.player.b)))
check("Echo ausgeschaltet: A und B sind wieder gleich lang", lens[0][0] == lens[0][1] > lens[1][0] == lens[1][1], str(lens))
# --- a profile that disappears is not replaced by another one; files of the session come back
ref_ = put("ref/Lang.wav", music(8, 9))
for n in ("A-Profil", "B-Profil"): mc.learn_profile([ref_], n, log=quiet)
win.go("master"); ma.reload_profiles("B-Profil"); ma.clear(); ma.add_files(T); ma.out.dir.setText(os.path.join(D, "weg")); had = ma.prof.currentText(); os.remove(os.path.join(mc.USER_PROFILE_DIR, "B-Profil.json")); win.go("mix"); win.go("master"); BOX.clear(); run(ma)
check("Mastering: gelöschtes Profil wird nicht still ersetzt", had == "B-Profil" and ma.prof.currentText() == "" and any("B-Profil" in b for b in BOX) and not wavs(os.path.join(D, "weg")), "%s -> %s %s" % (had, ma.prof.currentText(), BOX))
saved = json.loads(json.dumps(ma.state())); a2 = w2.pages["master"]; a2.restore(saved); check("Sitzung: Titel im Mastering", a2.files == ma.files and len(a2.files) == 2, str(a2.files)); a2.clear()
BOX.clear(); ma.delete_profile(); check("Fehlendes Profil: auch nach dem Neustart nichts gewählt, nichts zu löschen", saved["profile"] == "B-Profil" and a2.prof.currentText() == "" and not BOX, str((saved["profile"], a2.prof.currentText(), BOX)))
ma.prof.setCurrentIndex(ma.prof.findText("A-Profil"))
# --- learning: one reference through the folder and once more as a file
dlg = G.LearnProfileDialog(ma); dlg.add(T); dlg.add([p.replace("\\", "/") for p in T]); check("Anlernen: dieselbe Referenz zählt einmal", len(dlg.paths) == 2, str(dlg.paths)); dlg.reject()
# --- many titles at once, then cleared
many = [put("viel/%04d.wav" % i, 0.1*np.sin(np.arange(8800)*0.3)[:, None], 8000, "PCM_16") for i in range(1400)]; ma.clear(); ma.add_files(many); spin(0.5); ma.clear(); spin(0.5); check("1400 Titel laden und die Liste leeren", not ma.files and ma.table.rowCount() == 0 and not ERR, str(ERR[:1]))
# --- the same file in another spelling, groups with stems of another model
if sys.platform == "win32": n_ = len(tr.files), len(st.files); tr.add_files([p.upper() for p in tr.files]); st.add_files([a]); st.add_files([a.upper()]); check("Andere Schreibweise ist keine neue Datei", (len(tr.files), len(st.files)) == (n_[0], n_[1]+1), str((n_, len(tr.files), len(st.files))))
st.stems = ["vocals", "drums", "bass", "other"]; st.groups = [dict(name="Band", members=["drums", "guitar"], on=True)]; real_dlg = QDialog.exec; QDialog.exec = lambda self: (self.accept(), 1)[1]; st.edit_group(0); QDialog.exec = real_dlg; check("Gruppe behält Spuren, die das Modell nicht liefert", sorted(st.groups[0]["members"]) == ["drums", "guitar"], str(st.groups))
# --- several songs: the audio of finished ones is released
import weakref
parts_ = lambda: [dict(name=r, role=r, part=r, key=r, path=r, x=music(5, i), mono=False) for i, r in enumerate(("drums", "bass", "guitar"))]; alive = []; refs = []
def song_parts(p, **k): import gc; gc.collect(); alive.append(sum(r() is not None for r in refs)); t = parts_(); refs.extend(weakref.ref(q["x"]) for q in t); return t, SR, None
keep = mx.song_parts, G.separation_ready; mx.song_parts = song_parts; G.separation_ready = lambda *a: True; mix.set_mode("song"); mix.add_files([put("lieder/%d.wav" % i, music(5, i)) for i in range(4)]); mix.out.dir.setText(os.path.join(D, "viele")); run(mix)
mx.song_parts, G.separation_ready = keep; rows_ = open(os.path.join(D, "viele", "Mix-Protokoll.csv"), encoding="utf-8-sig").read().splitlines(); check("Mehrere Songs: fertige werden nicht im Speicher gehalten", len(alive) == 4 and max(alive) <= 3 and len(rows_) == 13, "%s, %d Zeilen" % (alive, len(rows_))); mix.set_mode("tracks")
# --- closing the window while a file is being written
real = mc.sf.write; ENDE = os.path.join(D, "ende")
def slow_write(*a, **k): real(*a, **k); time.sleep(1.0)
mc.sf.write = slow_write; tr.out.dir.setText(ENDE); tr.start(); wait(lambda: mc.WRITING, 30); win.close(); mc.sf.write = real; check("Schließen während des Schreibens: keine halbe Datei", not mc.WRITING and not [n for n in os.listdir(ENDE) if n.endswith(".part")] and "Git.wav" in os.listdir(ENDE), str(os.listdir(ENDE)))
check("keine unbehandelten Fehler", not ERR, str(ERR)); finish()
