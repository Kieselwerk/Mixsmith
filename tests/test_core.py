# Measuring, mastering, track match, file names, profiles - without a window.
from common import *
import threading
from contextlib import suppress
settings({})
# --- dynamics: the crest factor lands on the target, never above the source
x = music(8, 1); have = mc.crest_db(x, SR); g, info = mc.match_crest(x, SR, have-4); got = mc.crest_db(x*np.asarray(g).reshape(len(x), -1), SR); check("Dynamik trifft den Ziel-Crest", abs(got-(have-4)) < 1, "%.1f -> %.1f dB, Ziel %.1f" % (have, got, have-4))
check("Dynamik lässt dichtere Spuren in Ruhe", mc.match_crest(x, SR, have+3)[0] is None)
# --- de-clipping only touches real flat tops
f = music(4, 2, 0.9).astype(np.float32).astype(float); y, n = mc.declip(f); check("De-Clipping lässt unversehrte Dateien in Ruhe", n == 0 and np.array_equal(np.asarray(y), f), str(n))
c = np.clip(f*2.2, -0.98, 0.98); y, n = mc.declip(c); check("De-Clipping findet echte Übersteuerung", n > 20 and np.abs(y).max() > 0.99, "%d Stellen, Spitze %.2f" % (n, np.abs(y).max()))
e0, e1 = np.sqrt(np.mean((c-f*2.2)**2)), np.sqrt(np.mean((np.asarray(y)-f*2.2)**2)); check("De-Clipping nähert sich dem Original", e1 < e0, "%.4f -> %.4f" % (e0, e1))
# --- file names
out = os.path.join(D, "aus"); os.makedirs(out); a = put("quelle/Lied.wav", x)
for k in range(3):
    mc.run_batch([a], mc.load_profile((mc.list_profiles() or [None])[0]), out, log=quiet, taken=mc.OutputNames()); names = sorted(n for n in os.listdir(out) if n.endswith(".wav"))
check("Export überschreibt nichts, sondern nummeriert", names == ["Lied (2).wav", "Lied (3).wav", "Lied.wav"], str(names))
before = read(os.path.join(out, "Lied.wav")); mc.run_batch([a], mc.load_profile(mc.list_profiles()[0]), out, log=quiet, taken=mc.OutputNames(overwrite=True), target_lufs=-20.0); names = sorted(n for n in os.listdir(out) if n.endswith(".wav"))
check("Überschreiben auf Wunsch", len(names) == 3 and not np.allclose(before, read(os.path.join(out, "Lied.wav"))), str(names))
src = os.path.join(D, "quelle"); mc.run_batch([a], mc.load_profile(mc.list_profiles()[0]), src, log=quiet, taken=mc.OutputNames(overwrite=True)); check("Die Quelle selbst wird nie überschrieben", np.allclose(read(a), x, atol=1e-6), str(sorted(os.listdir(src))))
br = put("Mix [final] (1)/A.wav", x); check("Ordner mit Klammern werden gelesen", mc.audio_files_in(os.path.dirname(br)) == [br] or [os.path.normpath(q) for q in mc.audio_files_in(os.path.dirname(br))] == [os.path.normpath(br)])
# --- cancel saves nothing
ev = threading.Event()
with suppress(mc.Cancelled): mc.learn_profile(os.path.dirname(a), "Abbruch", log=lambda m: ev.set(), cancel=ev)
check("Abbrechen beim Lernen speichert kein Profil", "Abbruch" not in mc.list_profiles(), str(mc.list_profiles()))
# --- damaged profiles are reported, not silently ignored
os.makedirs(mx.MIX_DIR, exist_ok=True); open(os.path.join(mx.MIX_DIR, "Kaputt.json"), "w").write('{"name": "Kaputt", "roles": {')
try: mx.load_mix_profile("Kaputt"); msg = ""
except Exception as e: msg = str(e)
check("Beschädigtes Mix-Profil: verständliche Meldung", "Kaputt" in msg and "JSON" not in msg, msg)
open(os.path.join(mx.MIX_DIR, "Typ.json"), "w").write('{"name": "Typ", "roles": {"vocals": {"rel": "laut"}}}')
try: mx.load_mix_profile("Typ"); msg = ""
except Exception as e: msg = str(e)
check("Mix-Profil mit falschen Werten: verständliche Meldung", "Typ" in msg, msg)
settings("[1, 2"); check("Kaputte settings.json ergibt leere Einstellungen", mc.load_settings() == {}); settings({})
# --- surround files: centre stays in the middle
s6 = np.zeros((SR, 6)); s6[:, 2] = 0.5*np.sin(2*np.pi*440*np.arange(SR)/SR); d = mc.to_stereo(s6); check("5.1 wird sauber auf Stereo gemischt", d.shape[1] == 2 and np.allclose(d[:, 0], d[:, 1]) and np.abs(d).max() > 0.2)
# --- echoes ring out at the end of a track
g = tone(440, 3); pr = dict(name="P", sr=SR); fx = dict(delay=dict(time_s=0.4, level=0.5, feedback=0.5, strength=1.0)); check("Delay klingt am Ende aus", mc.fx_tail(fx) > 1.5, "%.1f s" % mc.fx_tail(fx))
# --- muted tracks do not count when a role is matched
ref = dict(roles={r: dict(rel=-5.0) for r in ("vocals", "drums", "bass")}, name="R"); p = dict(balance=1.0, tone=0, dynamics=0, transients=0, width=0, fx=0); got = []
mk = lambda s, role: dict(x=music(6, s, 0.3).astype(np.float32), role=role, part=role, name=role+str(s), path=role+str(s), mono=False)
for takes in (1, 4):
    tr = [mk(1, "drums"), mk(2, "bass")]+[mk(3, "vocals") for _ in range(takes)]; ch = [dict(mx.CHANNEL_DEFAULTS, mute=i >= 3) for i in range(len(tr))]; res = mx.render_session(tr, SR, ref, ch, **p); rep, _L = mx.balance_report(res, ref, tr, ch); got.append({b["role"]: round(b["rel"], 2) for b in rep})
check("Stumme Spuren verändern die Balance nicht", got[0] == got[1], str(got))
# --- groups add up to the mix
tr = [mk(1, "drums"), mk(2, "bass"), mk(3, "vocals"), mk(4, "guitar")]; res = mx.render_session(tr, SR, None, [dict(mx.CHANNEL_DEFAULTS) for _ in tr], **p); parts = res["parts"]; whole = sum(np.asarray(q, float) for q in parts)
check("Stems der Sitzung ergeben den Mix", np.isfinite(whole).all() and np.abs(whole).max() > 0.01)
# --- pauses do not make a track look more dynamic
x = music(8, 1); gap = np.concatenate([x, np.zeros((len(x)*3, 2))]); a, b = mc.crest_db(x, SR), mc.crest_db(gap, SR); check("Pausen ändern den Crest-Faktor nicht", abs(a-b) < 0.1, "%.2f / %.2f dB" % (a, b))
g, info = mc.match_crest(gap, SR, a-4); got = mc.crest_db(gap*np.asarray(g)[:, None], SR); check("Dynamik trifft das Ziel auch mit Pausen", abs(got-(a-4)) < 1, "%.1f, Ziel %.1f" % (got, a-4))
# --- width: the panorama counts, and no track gets wider than the reference
T = lambda x, mono: dict(x=x.astype(np.float32), role="guitar", part="guitar", name="g", path="g", mono=mono); L, R = music(6, 2)[:, :1]*[1, 1], music(6, 3)[:, :1]*[1, 1]
tr = [T(L, True), T(R, True), T(music(6, 5)*0.3, False)]; ch = [dict(pan=-1.0), dict(pan=1.0), {}]; W = mc.width_db(mx.mixdown([t["x"] for t in tr], ch, tr), SR)
ref = dict(name="R", roles=dict(guitar=mx.stem_features(np.stack([L[:, 0], R[:, 0]], 1), SR, -14))); off = dict(tone=0, dynamics=0, transients=0, balance=0, fx=0)
r = mx.render_session(tr, SR, ref, ch, log=quiet, width=1.0, **off); have = mc.width_db(r["parts"][2].astype(float), SR); out_w = mc.width_db(mx.mixdown(r["parts"], ch, tr), SR); want = ref["roles"]["guitar"]["width"]
check("Breite wird mit Panorama gemessen", abs(out_w-want) <= abs(W-want)+0.1, "Mix %.1f -> %.1f, Ziel %.1f" % (W, out_w, want)); check("Keine Stereospur wird breiter als die Referenz", have <= max(want, mc.width_db(tr[2]["x"].astype(float), SR))+0.2, "%.1f dB" % have)
# --- writing: complete files only, clear messages, nothing lost
p = mc.write_audio(os.path.join(D, "w.wav"), x, SR, 24); check("Keine Reste nach dem Schreiben", os.path.exists(p) and not [n for n in os.listdir(D) if n.endswith(".part")])
if sys.platform == "win32":
    held = open(p, "rb"); msg = []; q = mc.write_audio(p, x*0.5, SR, 24, log=msg.append); ok = mc.is_locked(p); held.close(); check("Geöffnete Datei: Ergebnis bekommt eine Nummer", q.endswith("w (2).wav") and os.path.exists(q) and ok and len(msg) == 1 and not mc.is_locked(p), str(msg))
blocked = os.path.join(D, "keinordner"); open(blocked, "w").close(); calls = []
try: mc.run_batch([a_ for a_ in [put("quelle/B.wav", x)]], mc.load_profile(mc.list_profiles()[0]), blocked, log=calls.append); msg = ""
except RuntimeError as e: msg = str(e)
check("Unbrauchbarer Ausgabeordner fällt vor der Berechnung auf", "kann nicht gespeichert werden" in msg and not calls, msg)
# --- learning: one bad file costs only itself
bad = os.path.join(D, "quelle", "kaputt.wav"); open(bad, "wb").write(b"kein Ton"); log = []; pr = mc.learn_instrument_profile([bad, put("quelle/C.wav", x)], "Lernprobe", "Gitarre", log=log.append, analyse_fx=False)
check("Unlesbare Referenz wird übersprungen und genannt", pr["n"] == 1 and pr["sources"] == ["C.wav"] and any("kaputt.wav übersprungen" in m for m in log), str(log))
try: mc.learn_instrument_profile([bad], "Nichts", "Gitarre", log=quiet); msg = ""
except RuntimeError as e: msg = str(e)
check("Keine brauchbare Referenz: Meldung, kein Profil", "kaputt.wav" in msg and "Nichts" not in mc.list_instrument_profiles(), msg)
# --- effects of a profile: unusable ones are dropped
fx = mc.clean_effects(dict(delay=dict(time_s="x", level=0.3), reverb=dict(rt60_s=1.0, wet=0.2, method="Messung", confidence=None), tremolo=5, unbekannt={}, modulation=dict(rate_hz=1, depth_ms=2, centre_ms=8)))
check("Unbrauchbare Effektwerte werden übergangen", sorted(fx) == ["modulation", "reverb"] and fx["reverb"]["confidence"] == 0 and fx["modulation"]["feedback"] == 0, str(fx))
# --- very quiet tracks
y = mc.render_track(x*10**(-80/20), SR, False, dict(mc.load_instrument_profile("Lernprobe"), lufs=-20.0), log=quiet, fx={})[0]; check("Sehr leise Spur erreicht den Pegel", abs(mc.integrated(y, SR)+20) < 0.3, "%.1f LUFS" % mc.integrated(y, SR))
# --- roles from file names
want = {"Lead": "lead", "Lead Gtr": "guitar", "Lead Synth": "other", "SD": "drums", "Becken": "drums", "Große Trommel": "drums", "Bass-Trommel": "drums", "Flügel": "piano", "Oohs": "backing", "Vox Dbl": "lead", "Doubles": "lead", "Gtr Double": "guitar", "Double Bass": "bass"}
got = {n: mx.guess_track_role(n+".wav") for n in want}; check("Rollen aus Dateinamen", got == want, str({n: got[n] for n in want if got[n] != want[n]}))
# --- a file that starts on a hit is limited from the first sample on
t_ = np.arange(SR)/SR; hit = np.exp(-t_*30)*np.sin(2*np.pi*190*t_+1.2); hit = np.stack([hit/np.abs(hit).max()]*2, 1)*2; late = np.concatenate([np.zeros((SR, 2)), hit])
a_, b_ = mc.limiter(hit, SR, -0.5)[0][:130], mc.limiter(late, SR, -0.5)[0][SR:SR+130]; check("Limiter: Schlag am Dateianfang klingt wie später", np.abs(a_-b_).max() < 0.03 and np.abs(a_).max() < 1, "Abweichung %.3f" % np.abs(a_-b_).max())
# --- the lock of a model that was left behind by a cancelled separation
import subprocess
ld = os.path.join(D, "modelle"); os.makedirs(ld); gone = subprocess.Popen([sys.executable, "-c", "pass"]); gone.wait()
with open(os.path.join(ld, "m.lock"), "w") as fh: fh.write(str(gone.pid))
t0 = time.time()
with mc._model_lock(ld, "m"): inside = os.path.exists(os.path.join(ld, "m.lock"))
check("Abgebrochenes Laden eines Modells sperrt nicht", time.time()-t0 < 3 and inside and not os.listdir(ld), "%.1f s" % (time.time()-t0))
with mc._model_lock(ld, "m"):
    other = subprocess.Popen([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import audio_core as mc\nwith mc._model_lock(%r, 'm'): print('drin', flush=True)" % (SRC, ld)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    line = other.stderr.readline().decode("utf-8", "replace"); blocked = other.poll() is None
other.wait(30); check("Ein zweiter Lauf wartet, solange das Modell geladen wird", mc.WAIT_MSG in line and blocked and b"drin" in other.stdout.read(), line)
# --- separation (stand-in for the AI): one bad song does not cost the others, incomplete groups are named
def fake(path, model="auto", log=print, progress=None, cancel=None, sr=None, device=None, fallback=None):
    if "schlecht" in path: raise RuntimeError("Grafikspeicher reicht nicht")
    y, r = mc.sf.read(path, always_2d=True); w = os.path.join(mc.USER_DIR, "stems_tmp", "probe_%d" % time.time_ns()); os.makedirs(w); mc._ACTIVE_TMP.add(w); outs = {}
    for i, k in enumerate(("vocals", "drums", "bass", "other")): outs[k] = os.path.join(w, k+".wav"); mc.sf.write(outs[k], y*(0.4, 0.3, 0.2, 0.1)[i], r, subtype="FLOAT")
    return outs, w, "htdemucs_ft"
real_sep = mc.separate; mc.separate = fake; songs = [put("lieder/gut.wav", x), put("lieder/schlecht.wav", x), put("lieder/auch gut.wav", x)]; log = []
pm = mx.learn_mix_profile(songs, "Mit Ausfall", model="htdemucs_ft", log=log.append, analyse_fx=False); pi_ = mc.learn_instrument_profile(songs, "Mit Ausfall", "Drums", separate=True, model="htdemucs_ft", log=quiet, analyse_fx=False)
check("Ein Song ohne Trennung kostet die anderen nicht", pm["n"] == pi_["n"] == 2 and pm["sources"] == ["gut.wav", "auch gut.wav"] and "schlecht.wav" in log[-1], log[-1])
log = []; st_ = mc.extract_stems(songs[0], os.path.join(D, "st"), model="htdemucs_ft", want=["drums"], without=["drums"], groups=[dict(name="Rhythmus", members=["drums", "guitar"])], log=log.append)[1]
check("Unvollständige Gruppe wird genannt", any("Rhythmus" in m and "Gitarre" in m for m in log) and len(st_) == 3, str(log)); check("nur + ohne = Song", np.allclose(read(st_[0])+read(st_[1]), read(songs[0]), atol=1e-6))
check("Temporäre Ordner sind weg", not mc._ACTIVE_TMP and not [n for n in os.listdir(os.path.join(mc.USER_DIR, "stems_tmp")) if n.startswith("probe")]); mc.separate = real_sep
# --- cancelling while the tracks are written
ev = threading.Event(); log = []; tk = [dict(path=p, name=os.path.basename(p), role="guitar", part="guitar", x=read(p).repeat(1, axis=1), mono=False) for p in songs]; real_w = mc.write_audio
def stop_after(*a, **k): r = real_w(*a, **k); ev.set() if "Spuren" in r else None; return r
mc.write_audio = stop_after
try: mx.process_mix(tk, SR, "Halt", os.path.join(D, "halt"), save_parts=True, log=log.append, cancel=ev); halted = False
except mc.Cancelled: halted = True
mc.write_audio = real_w; check("Abbrechen beim Schreiben der Spuren wirkt sofort", halted and len(os.listdir(os.path.join(D, "halt", "Halt - Spuren"))) == 1 and "Schon gespeichert" in log[-1], log[-1])
# --- protocols: an export that replaces files keeps the protocol of other songs
p_ = os.path.join(D, "prot"); pr_ = mc.load_profile(mc.list_profiles()[0]); s1, s2 = put("prot_q/Eins.wav", music(3, 11)), put("prot_q/Zwei.wav", music(3, 12)); csvs = lambda: {n: open(os.path.join(p_, n), encoding="utf-8-sig").read() for n in sorted(os.listdir(p_)) if n.endswith(".csv")}
for s in (s1, s2, s2): mc.run_batch([s], pr_, p_, log=quiet, taken=mc.OutputNames(overwrite=True))
c_ = csvs(); check("Überschreiben: das Protokoll anderer Titel bleibt", len(c_) == 2 and "Eins" in c_["Mastering-Protokoll.csv"] and "Zwei" in c_["Mastering-Protokoll (2).csv"], str(list(c_)))
real_open = mc.csv.writer
def broken(*a, **k): raise OSError(28, "No space left on device")
mc.csv.writer = broken; log = []
try: mc.run_batch([s1], pr_, os.path.join(D, "prot2"), log=log.append); ok = os.path.exists(os.path.join(D, "prot2", "Eins.wav"))
except OSError: ok = False
mc.csv.writer = real_open; check("Protokoll nicht schreibbar: der Export gilt trotzdem", ok and any("Protokoll" in m for m in log), str(log[-1:]))
# --- loudness: the target is reached, or the log says why not
log = []; r = mc.master_file(s1, pr_, os.path.join(D, "laut"), log=log.append, target_lufs=-14.0, peak_mode="true", ceiling_db=-1.0); ok = abs(r["after"]["lufs"]+14) < 0.3 and not any("nicht erreichbar" in m for m in log); got = r["after"]["lufs"]
log = []; r = mc.master_file(s1, pr_, os.path.join(D, "laut"), log=log.append, target_lufs=-3.0, peak_mode="true", ceiling_db=-6.0); check("Ziel-Lautheit getroffen, sonst Hinweis", ok and any("nicht erreichbar" in m for m in log), "%.1f LUFS / %.1f LUFS" % (got, r["after"]["lufs"]))
log = []; mo = put("prot_q/Mono.wav", music(3, 13)[:, :1]); mc.run_batch([mo], pr_, os.path.join(D, "mono"), log=log.append); t_ = open(os.path.join(D, "mono", "Mastering-Protokoll.csv"), encoding="utf-8-sig").read(); check("Mono: keine Fantasiezahl für die Breite", "mono" in t_ and "-120" not in t_ and any("Breite mono" in m for m in log), t_.splitlines()[-1])
# --- roles of common names
R_ = {"Ad Lib": "backing", "Background": "backing", "Back Vocals": "backing", "Shouts": "backing", "Sänger": "lead", "Percs": "drums", "Tamburin": "drums", "Cowbell": "drums", "Snaps": "drums", "01. Kick": "drums", "2. Stimme": "backing", "Hintergrundgesang": "backing", "Männerchor": "backing", "Standtom": "drums", "EGit": "guitar", "Ukulele": "guitar", "Clavinet": "piano", "Vox Double": "lead", "Chorus Gtr": "guitar"}; bad = {n: (mx.guess_track_role(n), mx.guess_track_role(n+".wav")) for n, r in R_.items() if not mx.guess_track_role(n) == mx.guess_track_role(n+".wav") == r}; check("Rollen aus üblichen Namen", not bad, str(bad or ""))
# --- the export takes over the calculation of the preview
tk = [dict(path=p, name=os.path.basename(p), role=r, part=r, x=read(p), mono=False) for p, r in zip(songs, ("drums", "bass", "guitar"))]; ch = [dict(gain_db=-2.0), {}, dict(pan=0.3)]
pre = mx.render_session(tk, SR, None, ch, log=quiet, **{k: v for k, v in mx.MIX_DEFAULTS.items()}); log = []; o1 = mx.process_mix(tk, SR, "Neu", os.path.join(D, "pv"), channels=ch, log=quiet)[1]["mix"]; o2 = mx.process_mix(tk, SR, "Übernommen", os.path.join(D, "pv"), channels=ch, log=log.append, res=pre)[1]["mix"]
check("Export aus der Vorschau = neu berechnet", np.array_equal(read(o1), read(o2)) and any("übernommen" in m for m in log))
# --- a track recorded very quietly is there; only a separated stem that quiet is bleed
spec_ = mc.smooth_spectrum(x, SR); pq = dict(roles={r: dict(rel=-6.0, crest=12.0, transient=3.0, width=-9.0, lufs=-20.0, spec=spec_) for r in ("drums", "bass", "guitar")})
quiet_ = [dict(path=songs[0], name=r, role=r, part=r, x=(read(songs[0])*g).astype(np.float32), mono=False) for r, g in (("drums", 1.0), ("bass", 1.0), ("guitar", 10**(-34/20)))]; log = []
only = dict(tone=0.0, dynamics=0.0, transients=0.0, width=0.0, balance=1.0); r1 = mx.render_session(quiet_, SR, pq, log=log.append, **only)["info"]["guitar"]; r2 = mx.render_session([dict(t, separated=True) for t in quiet_], SR, pq, log=quiet, **only)["info"]["guitar"]
check("Leise aufgenommene Spur wird angehoben, Übersprechen nicht", abs(r1["gain"]-12) < 0.01 and not r1["absent"] and r1["limited"] and any("begrenzt" in m for m in log) and r2["absent"] and r2["gain"] == 0, "%s / %s" % (r1["gain"], r2["gain"]))
# --- limiter: no steps in the gain on deep tones
t_ = np.arange(4*SR)/SR; lo = (0.95*np.sin(2*np.pi*50*t_)*(0.6+0.4*np.sin(2*np.pi*0.7*t_)))[:, None].repeat(2, 1); y_, gr = mc.limiter(lo, SR, -6.0, osf=1); hp = mc.hpf(y_, SR, 6000, 4)[SR//2:-SR//2]; check("Limiter: kein Knistern auf tiefen Tönen", gr > 3 and np.abs(y_).max() <= 10**(-6/20)+1e-9 and mc.db(np.abs(hp).max()) < -50, "%.1f dB, Störung %.0f dBFS" % (gr, mc.db(np.abs(hp).max())))
# --- a model with vocals and instrumental: the instrumental is written once
def fake2(path, model="auto", log=print, progress=None, cancel=None, sr=None, device=None, fallback=None):
    y, r = mc.sf.read(path, always_2d=True); w = os.path.join(mc.USER_DIR, "stems_tmp", "probe_%d" % time.time_ns()); os.makedirs(w); mc._ACTIVE_TMP.add(w); outs = {}
    for k, g in (("vocals", 0.4), ("instrumental", 0.6)): outs[k] = os.path.join(w, k+".wav"); mc.sf.write(outs[k], y*g, r, subtype="FLOAT")
    return outs, w, "probe"
mc.separate = fake2; st_ = [os.path.basename(p) for p in mc.extract_stems(songs[0], os.path.join(D, "st2"), without=["vocals"], log=quiet)[1]]; mc.separate = real_sep; check("Playback wird nur einmal geschrieben", len(st_) == 2, str(st_))
# --- stems: a source that lies in the output folder of another song, and broken samples
b_ = x.copy(); b_[5000] = np.nan; b_[9000] = np.inf; q1 = put("lieder/Song.wav", b_); q2 = put("aus3/Song/Song - Drums.wav", x); mc.separate = lambda p, *a, **k: fake(songs[0], *a, **k); st_ = mc.extract_stems(q1, os.path.join(D, "aus3"), without=["vocals"], taken=mc.OutputNames(overwrite=True), protect=[q1, q2], log=quiet)[1]; mc.separate = real_sep
check("Stems überschreiben nie eine Quelldatei", np.array_equal(read(q2), x.astype(np.float32)) and "Song (2)" in st_[0], st_[0]); y_ = read(st_[-1]); check("Ohne-Datei: defekte Samples ohne Knackser", np.abs(y_[[5000, 9000]]).max() < 0.5, str(np.abs(y_[[5000, 9000]]).max()))
# --- command line: profiles are not replaced, options without files are an error
cli = lambda *a: subprocess.run([sys.executable, os.path.join(SRC, "mixsmith.py"), *a], capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"), timeout=300)
ref_ = put("ref/R.wav", x); r1 = cli("--learn-track", ref_, "--name", "Zeile"); r2 = cli("--learn-track", ref_, "--name", "Zeile"); check("Kommandozeile nummeriert Profile", r1.returncode == r2.returncode == 0 and {"Zeile", "Zeile (2)"} <= set(mc.list_instrument_profiles()), (r1.stdout+r2.stdout+r2.stderr)[-300:])
r4 = cli(s1, "--lufs", "-11,4", "--peak", "true", "--ceiling", "-1,5", "--out", os.path.join(D, "komma")); check("Kommandozeile: negative Zahlen mit Komma", r4.returncode == 0 and "→ -11." in r4.stdout, r4.stdout[-200:]+r4.stderr[-200:])
r3 = cli("--lufs", "-14"); check("Optionen ohne Dateien: Fehlermeldung", r3.returncode == 1 and "Keine Dateien" in r3.stdout, r3.stdout[-200:]+r3.stderr[-200:])
bad = [a for a in (["--peak-db", "3"], ["--lufs", "nan"], ["--width", "breit"], ["--ceiling", "5"]) for r in [cli(s1, *a, "--out", os.path.join(D, "cli"))] if r.returncode != 2 or "Traceback" in r.stderr]; check("Kommandozeile lehnt unsinnige Zahlen ab", not bad and not os.path.exists(os.path.join(D, "cli")), str(bad or ""))
finish()
