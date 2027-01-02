# The window: download of the AI part and its models, choice of the files, cut off texts, update. Nothing is really downloaded.
from common import *
settings(dict())
from gui import *
T = [put("m/Eins.wav", music(4, 1)), put("m/Zwei.wav", music(4, 2))]; w2 = G.MainWindow()
label = lambda b: " ".join(l.text() for l in b.findChildren(QLabel)) or b.text()
# --- AI part: offered where it is needed, downloaded beside the window (the download itself: test_ai.py)
have = mc.separation_available; on = [False]; mc.separation_available = lambda: on[0]; mc.ai_built_in = lambda: on[0]; G.ai_setup.plan = lambda: dict(flavor="win-cpu", text="Testrechner", download=3*10**8, disk=10**9); steps = []
here = set(); mc.model_present = lambda k: k in here; LEVEL = {k: ("ok", "") for k in mc.SEP_MODELS}; LEVEL["drumsep"] = ("no", "Zu wenig Arbeitsspeicher: 4 GB vorhanden, etwa 6 GB nötig. Die Trennung kann abbrechen."); LEVEL["bs_roformer_sw"] = ("slow", "Keine passende Grafikkarte gefunden. Auf dem Prozessor langsam (etwa 3× Songlänge)."); G.ai_setup.fits = lambda refresh=False: LEVEL
good = [k for k in mc.SEP_MODELS if LEVEL[k][0] == "ok"]; loads = []; gate = threading.Event()
def fake(log=None, progress=None, cancel=None, flavor=None):
    steps.append(1); log("Lade 10 MB von 300 MB"); progress(0.1)
    while not cancel.is_set() and len(steps) < 2: time.sleep(0.01)
    if cancel.is_set(): raise mc.Cancelled()
    if len(steps) == 2: raise RuntimeError("Kein Netz")
    on[0] = True
def fake_models(keys, log=quiet, progress=quiet, cancel=None, on_model=None):
    loads.append(list(keys)); log("Lade 1 MB von 2 MB"); on_model(keys[0], 0.4); progress(0.4)
    while not gate.is_set():
        if cancel.is_set(): raise mc.Cancelled()
        time.sleep(0.01)
    here.update(keys)
G.ai_setup.install = fake; G.ai_setup.fetch_models = fake_models; st.add_files(T); win.go("stems"); BOX.clear(); st.start(); spin(); d = win.ai_dialog(); ticked = lambda: [k for k, (cb, _s, _w) in d.mods.items() if cb.isChecked()]
check("Stems ohne KI: Ladefenster öffnet sich, lädt aber nicht von selbst", not BOX and d.isVisible() and not d.isModal() and not d.busy and not steps and not st.out.running, str(BOX))
check("Angekreuzt ist nur, was zum Rechner passt", ticked() == good and not d.mods["drumsep"][2].isHidden() and "4 GB" in d.mods["drumsep"][2].text() and d.mods["htdemucs_6s"][2].isHidden(), str(ticked())); d.tick(list(mc.SEP_MODELS)); check("Andere lassen sich auf eigene Gefahr dazunehmen", ticked() == list(mc.SEP_MODELS)); d.tick(None)
bad = cut_off(d); check("Ladefenster: kein Text abgeschnitten", not bad, str(bad[:3]))
d.start(); spin(); check("Laden läuft, Seiten und Anzeige links sagen es", d.busy and "geladen" in win.gpu_chip.text() and label(st.ai_get).endswith("Fortschritt anzeigen") and len(steps) == 1, win.gpu_chip.text()); d.b_hide.click(); spin(0.05); check("Im Hintergrund laden: Fenster weg, Laden geht weiter", not d.isVisible() and d.busy)
BOX.clear(); st.start(); spin(); check("Zweiter Klick startet nichts doppelt", not BOX and len(steps) == 1 and d.isVisible()); d.close(); spin(0.05); check("Fenster schließen bricht das Laden nicht ab", d.busy and not d.isVisible()); win.show_ai(); d.stop(); wait(lambda: not d.busy, 5); check("Laden abbrechen", "Abgebrochen" in d.state.text() and d.b_go.isEnabled() and len(BOX) == 1, d.state.text())
ERR0 = len(ERR); old = traceback.print_exc; traceback.print_exc = lambda *a, **k: None; d.start(); d.hide(); wait(lambda: not d.busy, 5); traceback.print_exc = old; check("Fehler beim Laden wird gezeigt, auch aus dem Hintergrund", d.state.text() == "Kein Netz" and d.isVisible() and d.b_go.isVisible())
d.start(); wait(lambda: loads, 5); spin(); check("Nach der KI folgen die Modelle", loads == [good] and on[0] and d.busy and "KI-Modelle" in win.gpu_chip.text() and "wird geladen … 40 %" in st.mrows[good[0]][1].text(), win.gpu_chip.text()); gate.set(); wait(lambda: not d.busy, 5)
check("Fertig geladen: Seiten wissen es", "Fertig" in d.state.text() and "nicht installiert" not in win.gpu_chip.text() and "nicht installiert" not in st.dev.text() and all("vorhanden" in st.mrows[k][1].text() and not st.mload[k].isVisible() for k in good if k in st.mrows)); d.reject(); check("Fenster schließt", not d.isVisible())
# one model alone: a button beside each missing model, a question when it does not suit this computer
shown = [k for k in st.mload if st.mload[k].isVisible()]; check("Jedes fehlende Modell hat einen Ladeknopf, Warnung steht dabei", set(shown) == {"bs_roformer_sw", "drumsep"} and not st.mwarn["drumsep"].isHidden() and st.mwarn["htdemucs_6s"].isHidden() and "B)" in label(st.mload["drumsep"]), str(shown))
loads.clear(); BOX.clear(); ask = QMessageBox.question; QMessageBox.question = staticmethod(lambda *a, **k: (BOX.append(str(a[2])), QMessageBox.No)[1]); st.mload["drumsep"].click(); spin(); no = list(loads); QMessageBox.question = ask; st.mload["drumsep"].click(); wait(lambda: "drumsep" in here, 5); wait(lambda: not d.busy, 5)
check("Ein Modell laden: Warnung, dann still im Hintergrund", not no and loads == [["drumsep"]] and len(BOX) == 2 and "eigene Gefahr" in BOX[0] and not d.isVisible() and "vorhanden" in st.mrows["drumsep"][1].text(), str(BOX))
# a card that the AI cannot use: every place names it and the reason
gpu_ = mc.gpu_info; mc.gpu_info = lambda refresh=False: dict(ok=False, name="NVIDIA GeForce GTX 1050 Ti with Max-Q Design", total_gb=4, free_gb=3, reason="der Treiber 472.12 ist zu alt (nötig: 528 oder neuer)"); se = win.pages["settings"]; size_ = win.size(); win.resize(1280, 720)
win.update_chip(); win.go("settings"); se.refresh(); spin(0.1); t1 = se.gpu.text(); bad = cut_off(win); win.go("stems"); st.refresh_dev(); spin(0.1); t2 = st.dev.text(); bad += cut_off(win)
check("Unbrauchbare Grafikkarte wird mit Grund genannt", all("GTX 1050" in t and "472.12" in t for t in (t1, t2)) and "entfernen und neu laden" not in t1 and "nicht nutzbar" in win.gpu_chip.text() and not bad, str((t1, t2, win.gpu_chip.text(), bad[:3]))); mc.gpu_info = gpu_; win.resize(size_); win.update_chip(); se.refresh(); st.refresh_dev()
# what is saved: only what the chosen model delivers
plan_ = mc.sep_plan; mc.sep_plan = lambda *a, **k: dict(model="htdemucs_6s", device="cpu", message="Test"); win.go("stems"); spin(0.05); wrong = []
for k, (rb, _dl) in st.mrows.items():
    rb.setChecked(True); want = mc.SEP_MODELS["htdemucs_6s" if k == "auto" else k]["stems"]; items = [st.what.combo.itemData(i) for i in range(st.what.combo.count())]; st.what.set("all"); alone = st.export_choice()
    if st.stems != want or items != want or alone != (want, [], []) or set(st.grid.lines) != set(want) or any(mc.stem_label(t) not in st.what.files.text() for t in want): wrong.append(k)
check("Jedes Modell zeigt nur seine eigenen Spuren", not wrong, str(wrong)); st.mrows["htdemucs_6s"][0].setChecked(True); st.what.set("one"); st.what.combo.setCurrentIndex(st.what.combo.findData("guitar")); st.what._picked()
check("Eine Spur und der Rest", st.export_choice() == (["guitar"], ["guitar"], []) and "Gitarre, Ohne Gitarre" in st.what.files.text() and not st.what.own.isVisible(), st.what.files.text()); st.mrows["htdemucs_ft"][0].setChecked(True); off = st.what.one(); st.mrows["vocals_roformer"][0].setChecked(True); only = st.what.value(), st.what.radios["one"].isVisible(); st.mrows["htdemucs_6s"][0].setChecked(True); st.what.set("one")
check("Modellwechsel: fehlende Spur wird ersetzt und kommt wieder", off == "vocals" and only == ("all", False) and st.what.one() == "guitar", "%s %s %s" % (off, only, st.what.one()))
st.what.set("own"); for_ = st.what.files.text(); st.grid.boxes["bass"].setChecked(True); st.grid.boxes["no_drums"].setChecked(True); check("Eigene Auswahl", "nichts" in for_ and st.what.own.isVisible() and st.export_choice() == (["bass"], ["drums"], []) and "2 Dateien: Bass, Ohne Drums" in st.what.files.text(), for_+" | "+st.what.files.text())
saved = json.loads(json.dumps(st.state())); w2.pages["stems"].restore(saved); check("Auswahl bleibt erhalten", w2.pages["stems"].what.value() == "own" and w2.pages["stems"].export_choice() == st.export_choice()); st.grid.boxes["bass"].setChecked(False); st.grid.boxes["no_drums"].setChecked(False); mc.sep_plan = plan_
# nothing is cut off, at the smallest size that the window has on a normal screen
win.resize(1280, 720); spin(); bad = []
for k in win.pages: win.go(k); spin(0.1); bad += [(k,)+b for b in cut_off(win)]
check("Kein Text abgeschnitten bei 1280 × 720", not bad, " | ".join(map(str, bad)))
# --- update from inside the program (the download itself: test_update.py)
import update as U
NEWS = dict(version="99.1.0", groesse=128*10**6, notizen=["Neu: erste Sache", "Behoben: zweite Sache, mit einem langen Satz, der in diesem Fenster nicht mehr in eine Zeile passt und deshalb umbricht."]); ans = [None]; U.check = lambda: ans[0]; U.target = lambda: "x"; se = win.pages["settings"]
win.go("settings"); se.upd_btn.click(); wait(lambda: se.upd_btn.isEnabled(), 5); check("Nach Updates suchen: nichts Neues", "neuesten Stand" in se.upd_note.text() and win.upd.isHidden() and win._upd is None, se.upd_note.text())
def nonet(): raise RuntimeError("Kein Netz")
U.check = nonet; traceback.print_exc = lambda *a, **k: None; win.look_for_update(); spin(); still = se.upd_note.text(); se.upd_btn.click(); wait(lambda: se.upd_btn.isEnabled(), 5); traceback.print_exc = old; check("Ohne Internet: nur die eigene Suche meldet sich", still != "Kein Netz" and se.upd_note.text() == "Kein Netz" and not BOX[2:]); U.check = lambda: ans[0]
ans[0] = NEWS; se.auto_upd.setChecked(False); win.look_for_update(); spin(); off = win.news; se.auto_upd.setChecked(True); win.look_for_update(); wait(lambda: win.news, 5); spin(0.05); check("Update da: Knopf links, kein Fenster von selbst; abschaltbar", off is None and win.upd.isVisible() and "99.1.0" in win.upd_text.text() and win._upd is None, win.upd_text.text())
go_ = threading.Event(); got = []; done_ = []; U.fetch = lambda n, log=None, progress=None, cancel=None: (log("Lade 1 MB von 128 MB"), progress(0.25), [time.sleep(0.01) for _ in iter(lambda: go_.is_set() or cancel.is_set(), True)], (_ for _ in ()).throw(mc.Cancelled()) if cancel.is_set() else None, got.append(n["version"]), "paket")[-1]
U.install = lambda p: (done_.append(p), False)[1]; win.upd.click(); spin(); u = win._upd; bad = cut_off(u); check("Update-Fenster zeigt, was neu ist", u.isVisible() and not u.busy and not bad and any("erste Sache" in l.text() for l in u.findChildren(QLabel)), str(bad))
u.b_go.click(); spin(); u.b_hide.click(); spin(0.05); check("Update lädt im Hintergrund", u.busy and not u.isVisible() and "25 %" in win.upd_text.text(), win.upd_text.text()); win.upd.click(); u.b_close.click(); wait(lambda: not u.busy, 5); check("Update abbrechen", "Abgebrochen" in u.state.text() and not got)
tr.out.running = True; u.b_go.click(); u.hide(); go_.set(); wait(lambda: not u.busy, 5); spin(); check("Aus dem Hintergrund fertig: fragt, statt das Programm zu schließen", u.isVisible() and not done_ and "bereit" in win.upd_text.text() and win.isVisible()); u.b_go.click(); spin(); check("Während eines Exports wird nicht installiert", not done_ and "Export" in u.state.text(), u.state.text()); tr.out.running = False
u.b_go.click(); wait(lambda: done_ and not u.busy, 5); check("Nicht installiert (z. B. Rückfrage von Windows abgelehnt): Programm bleibt offen", done_ == ["paket"] and "nicht installiert" in u.state.text() and win.isVisible() and u.b_go.isEnabled(), u.state.text())
U.install = lambda p: (U.RESTART.append("neu"), setattr(tr.out, "running", True), True)[-1]; ask = QMessageBox.question; BOX.clear(); QMessageBox.question = staticmethod(lambda *a, **k: (BOX.append(str(a[2])), QMessageBox.No)[1]); u.b_go.click(); wait(lambda: BOX and not u.busy, 5); spin(); QMessageBox.question = ask; tr.out.running = False
check("Export während der Installation begonnen: Programm bleibt offen", win.isVisible() and len(BOX) == 1 and "Export" in BOX[0] and not U.RESTART and not mc.CLOSING, str(BOX)); u.reject()
sites = []; desk = G.QDesktopServices; G.QDesktopServices = type("Desk", (), dict(openUrl=staticmethod(lambda q: sites.append(q.toString())))); U.target = lambda: None; u = G.UpdateDialog(win, NEWS); u.show(); spin(); bad = cut_off(u); text = label(u.b_go); u.b_go.click(); spin(); G.QDesktopServices = desk; U.target = lambda: "x"
check("Ohne Selbst-Update (Skript, Quelltext): Knopf öffnet die neueste Version auf GitHub", sites == ["https://github.com/Kieselwerk/Mixsmith/releases/latest"] and "Downloadseite" in text and not bad and not u.busy and not u.isVisible(), str((sites, text, bad)))
# highlighted buttons have dark text: without their colour behind it they are invisible (1.2.1, settings page after a cancelled download)
on[0] = False; cur = win.cur_key; bad = []; seen = []
for k, p in win.pages.items():
    win.go(k); spin()
    for b in p.findChildren(G.QPushButton):
        if b.objectName() == "primary" and b.isVisible(): seen.append(k); im = b.grab().toImage(); bad += [] if im.pixelColor(im.width()//2, 4).name() in (G.C["acc"].lower(), "#22414a") else [(k, im.pixelColor(im.width()//2, 4).name())]
check("Hervorgehobene Knöpfe sind sichtbar", not bad and "settings" in seen, str(bad or seen)); BOX.clear(); win.pages["settings"].ai_get.click(); spin(); check("Einstellungen: Knopf öffnet das Laden", d.isVisible() and not d.busy and d.b_go.isVisible()); d.reject(); win.go(cur)
on[0] = False; dlg = G.LearnMixDialog(mix); check("Mix-Profil anlernen ist ohne KI wählbar", dlg.go.isEnabled()); dlg.deleteLater(); st.clear() if hasattr(st, "clear") else None; mc.separation_available = have
check("keine unbehandelten Fehler", not [e for e in ERR if "Kein Netz" not in e], str(ERR)); finish()
