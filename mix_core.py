# -*- coding: utf-8 -*-
"""
Mixsmith – Mixing-Kern (ohne Oberfläche).

Mix-Profil (aus einem oder mehreren Referenzsongs):
  Song → KI-Trennung in Gesang, Drums, Bass, Gitarre, Piano/Keys, Andere → je Spur: Pegel relativ zum Mix (LU), Spektrum,
  Crest-Faktor, Transienten, Stereobreite, Links/Rechts-Balance, optional Hall/Delay → Median über die Songs (Delay: der am sichersten erkannte).
  Zusätzlich die Mastering-Kennwerte des ganzen Songs (Lautheit, Spektrum, Breite), damit auch das Mastering übernommen werden kann.

Mix (Einzelspuren oder ein per KI zerlegter Rohmix):
  1. je Spur manuell: Low-Cut, Tiefen, Präsenz, Höhen, Kompressor, Breite, Hall, Panorama
  2. je Rolle (Gruppe aller Spuren einer Rolle): Klang, Dynamik, Transienten, Breite und Effekte in Richtung der Referenz.
     Gemessen wird an der Gruppe, angewendet auf jede ihrer Spuren (EQ, Gain-Kurven, Breite und Hall sind linear) –
     die Spuren bleiben dadurch einzeln regelbar.
  3. Balance: die Lautstärkeverhältnisse der Rollen wie in der Referenz; Fader wirken als Abweichung davon.
  4. Summe → Spitzenpegel (unbearbeiteter Mix) und optional Mastering mit dem Mastering-Kern.
"""
import os, re, time
import numpy as np
from scipy import signal

import audio_core as mc
from audio_core import FL, Cancelled

MIX_DIR = os.path.join(mc.USER_DIR, "mix_profiles")
ROLES = ["vocals", "drums", "bass", "guitar", "piano", "other"]
ROLE_DE = {"vocals": "Gesang", "drums": "Drums", "bass": "Bass", "guitar": "Gitarre", "piano": "Piano/Keys", "other": "Andere", "rest": "Rest",
           "lead": "Hauptgesang", "backing": "Backings"}
ROLE_COLORS = {"vocals": "#f5b23a", "drums": "#ff7a7a", "bass": "#8b7cf6", "guitar": "#5ad28b", "piano": "#4fc8d6", "other": "#c58af0", "rest": "#5b6676",
               "lead": "#f5b23a", "backing": "#e9cf8f"}
# A single track is lead or backing vocals, the rest as in ROLES. Both vocal parts are mixed as ONE group "vocals" (the reference
# only knows "vocals"); the part decides which file a track goes into on group exports. t["role"] = base role, t["part"] = part.
VOCAL_PARTS = ("lead", "backing")
TRACK_ROLES = ["lead", "backing", "drums", "bass", "guitar", "piano", "other"]

def base_role(part):
    """Role used for mixing and the reference: lead and backing vocals are both 'vocals'."""
    return "vocals" if part in VOCAL_PARTS else part

def track_part(t):
    return t.get("part") or t["role"]
ABSENT_LU = 30.0        # a separated stem this far below the mix is only separation bleed: "not present"
LEARN_ABSENT_LU = 24.0  # stricter when learning a reference: a stem 24 LU under the mix is inaudible in it

# ============================================================== roles from file names
# Checked from top to bottom, the first hit wins. Words say nothing about the instrument on their own (room, loop, acoustic) come last,
# so "Piano Room" is piano, "Acoustic Bass" bass and "Bass Drum" drums.
_ROLE_WORDS = [   # (role, whole words, pattern inside the name without separators)
    ("vocals", {"vox", "vocal", "vocals", "voc", "vocs", "gesang", "stimme", "stimmen", "voice", "voices", "singer", "lv", "leadvox", "bgv", "bgvs", "bvox",
                "sänger", "saenger", "sängerin", "saengerin"},
               r"vocal|gesang|stimme|bgv|(?:lead|back|backing|background)vox|(?:männer|maenner|frauen|kinder|gospel|hintergrund)chor"),
    ("drums", {"kick", "kik", "bd", "snare", "snr", "sn", "sd", "becken", "triangel", "hat", "hats", "hihat", "hh", "tom", "toms", "ride", "crash", "cymbal", "cymbals", "perc", "percs",
               "clap", "claps", "snap", "snaps", "shaker", "tamb", "tamburin", "cowbell", "cowbells", "kuhglocke", "drum", "drums", "beat", "conga", "bongo", "cajon", "808kick"},
              r"drum|standtom|floortom|overhead|snare|hihat|percussion|schlagzeug|trommel|tambourine|cymbal"),
    ("bass", {"bass", "bs", "sub", "808", "bassline", "kontrabass", "upright", "db"}, r"bass(?!oon)"),
    ("guitar", {"gtr", "gtrs", "guitar", "guitars", "git", "gitarre", "gitarren", "strat", "tele", "riff",
                "egit", "agit", "egtr", "agtr", "acgtr", "ukulele", "uke", "banjo", "mandoline", "mandolin"}, r"guitar|gitarre|akustikgit"),
    ("piano", {"piano", "pno", "keys", "key", "keyboard", "keyboards", "klavier", "rhodes", "wurli", "wurlitzer", "ep", "epiano", "organ", "orgel", "hammond",
               "b3", "clav", "clavinet", "harmonium", "flügel", "fluegel"}, r"piano|klavier|keyboard|rhodes|wurli|hammond|orgel|organ(?!i)"),
    ("other", {"playback", "harmonica", "mundharmonika", "harp"}, r"harmoni[ck]a"),
    ("vocals", {"chor", "choir", "bv", "bvs", "backing", "backings", "harmony", "harmonies", "adlib", "adlibs", "rap"},
               r"backing|(?<!phil)harmon(?:y|ie)|begleit|adlib"),
    ("other", {"synth", "synths", "pad", "pads", "strings", "str", "brass", "horn", "horns", "sax", "fx", "sfx", "violin", "cello", "flute", "arp"}, r"synth|string"),
    ("vocals", {"lead", "leads", "double", "doubles", "dbl", "dbls", "doppler", "dopplung", "doppelung", "ooh", "oohs", "aah", "aahs",
                "sopran", "soprano", "tenor", "bariton", "falsett", "falsetto", "sprecher", "speech",
                "background", "backgrounds", "shout", "shouts"}, None),          # only now: "Lead Synth", "Gtr Double"
    ("drums", {"oh", "ohs", "triangle", "room", "rooms", "loop", "loops"}, None),
    ("guitar", {"ag", "eg", "acoustic", "akustik"}, None),
]
# vocal tracks with one of these are backing vocals, all other vocal tracks lead vocals (doubles of the lead included)
_BACKING_WORDS = {"bgv", "bgvs", "bv", "bvs", "bvox", "backing", "backings", "background", "backgrounds", "harmony", "harmonies", "harm", "harms",
                  "chor", "choir", "adlib", "adlibs", "stack", "stacks", "ooh", "oohs", "aah", "aahs", "gang", "shout", "shouts"}
_BACKING_SUBS = r"backing|background|backvo[cx]|hintergrund|zweitstimme|(?:^|[^0-9])[234](?:te)?stimme|satzgesang|(?:männer|maenner|frauen|kinder|gospel)chor|(?<!phil)harmon(?:y|ie)|bgv|begleit|choir|adlib"

def _name_tokens(name):
    """Words of a file name (camelCase split, lower case; 'Vox2' also counts as 'vox') and the name without separators."""
    n, ext = os.path.splitext(os.path.basename(name)); n = n if ext.lower() in mc.AUDIO_EXT else n+ext           # "01. Kick" has no extension
    n = re.sub(r"([a-z])([A-Z])", r"\1 \2", n).lower(); n = re.sub(r"backing[^a-z0-9]*tracks?", "playback", n)
    toks = set(t for t in re.split(r"[^a-z0-9äöüß]+", n) if t)
    toks |= {s for s in (re.sub(r"\d+$", "", t) for t in toks) if len(s) >= 2}
    return toks, re.sub(r"[^a-z0-9äöüß]+", "", n)

def guess_role(name):
    """Role of a track from its file name (English and German studio abbreviations). Unknown → 'other'."""
    toks, compact = _name_tokens(name)
    for role, words, pat in _ROLE_WORDS:
        if toks & words or (pat and re.search(pat, compact)): return role
    return "other"

def guess_track_role(name):
    """Like guess_role, but vocals split into 'lead' and 'backing' (BGV, Backing, Harmony, Chor, Adlib … → backing)."""
    r = guess_role(name)
    if r != "vocals": return r
    toks, compact = _name_tokens(name)
    return "backing" if toks & _BACKING_WORDS or re.search(_BACKING_SUBS, compact) else "lead"

# ============================================================== loading
def load_tracks(paths, log=print):
    """Reads tracks and brings them to one sample rate (the most common one) and one length.
    Silent or very short tracks (an unused track, a single hit) stay in. Returns (list of dict(path, name, x float32 (n,2), mono), sr)."""
    raw = []
    for p in paths:
        try: x, sr, mono = mc.load_audio(p, min_seconds=0.0, allow_silent=True, log=log)
        except RuntimeError as e: raise RuntimeError("%s: %s" % (os.path.basename(p), e))
        if np.max(np.abs(x)) < 1e-6: log("  %s ist stumm und hat keinen Einfluss auf den Mix" % os.path.basename(p))
        raw.append((p, x.astype(np.float32), sr, mono)); del x                # 32 bit at once: twenty tracks of a whole song fill the memory otherwise
    if not raw: raise RuntimeError("Keine Spuren.")
    rates = [r[2] for r in raw]; sr = max(set(rates), key=rates.count)
    out = []
    while raw:
        p, x, s, mono = raw.pop(0)
        if s != sr:
            log("  %s: %d Hz → %d Hz" % (os.path.basename(p), s, sr)); x = signal.resample_poly(x.astype(np.float64), sr, s, axis=0).astype(np.float32)
        out.append(dict(path=p, name=os.path.splitext(os.path.basename(p))[0], x=x, mono=mono))
    n = max(len(t["x"]) for t in out)
    if n < int(0.5*sr): raise RuntimeError("Die Spuren sind zu kurz (mindestens 0,5 s nötig).")
    for t in out:
        if len(t["x"]) < n: t["x"] = np.concatenate([t["x"], np.zeros((n-len(t["x"]), 2), np.float32)])
    return out, sr

def add_up(signals, gains=None):
    """Sum of tracks (times their left/right gains) in 64 bit, one after the other: np.sum of a list would copy all of them first."""
    y = np.zeros(signals[0].shape, np.float64)
    for i, x in enumerate(signals): y += x if gains is None else x*gains[i]
    return y

def song_parts(path, model="auto", log=print, progress=None, cancel=None):
    """A raw mix split into its stems plus 'rest' (mix minus all stems, so nothing gets lost). Returns (tracks, sr, x_mix)."""
    x, sr, _ = mc.load_audio(path, log=log)
    st = mc.song_stems(path, sr, len(x), model=model, log=log, progress=progress, cancel=cancel)
    tracks = []; tot = np.zeros_like(x)
    for r in ROLES:
        if r in st:
            tracks.append(dict(path=path, name=ROLE_DE[r], key=r, role=r, part=r, x=st[r].astype(np.float32), mono=False, separated=True)); tot += st[r]
    tracks.append(dict(path=path, name=ROLE_DE["rest"], key="rest", role="rest", part="rest", x=(x-tot).astype(np.float32), mono=False))
    return tracks, sr, x

# ============================================================== features
def lr_balance_db(x):
    """Level difference left minus right in dB (positive = left louder)."""
    l, r = float(np.mean(x[:, 0]**2))+1e-14, float(np.mean(x[:, 1]**2))+1e-14
    return float(np.clip(10*np.log10(l/r), -12, 12))

def stem_features(x, sr, mix_lufs):
    f = mc.track_features(x, sr); f["rel"] = f["lufs"]-mix_lufs; f["balance"] = lr_balance_db(x); return f

def _median(rows, k): return float(np.median([r[k] for r in rows]))

# ============================================================== mix profiles
def list_mix_profiles():
    return sorted((os.path.splitext(os.path.basename(p))[0] for p in mc.files_in(MIX_DIR, ".json")), key=str.lower)

def load_mix_profile(name):
    f = os.path.join(MIX_DIR, name+".json")
    if not os.path.exists(f): raise RuntimeError("Mix-Profil „%s“ nicht gefunden." % name)
    def check(p):
        if not p["roles"]: raise ValueError("roles")
        p["roles"] = {k: r for k, r in p["roles"].items() if k in ROLES}
        for r in p["roles"].values(): mc.check_values(r, "rel", "crest", "transient", "width"); r["fx"] = mc.clean_effects(r.get("fx"))
        if p.get("master"): mc.check_values(p["master"], "lufs", "width")
        mc.check_names(p, name); p["model"] = p["model"] if isinstance(p.get("model"), str) else None
    return mc.read_profile(f, name, check)

def delete_mix_profile(name):
    p = os.path.join(MIX_DIR, name+".json")
    if not os.path.exists(p): raise RuntimeError("Mix-Profil nicht gefunden.")
    os.remove(p)

def master_profile_from_mix(prof):
    """The mastering part of a mix profile as mastering profile (for render_master)."""
    m = prof.get("master")
    if not m: return None
    return dict(m, name=prof["name"]+" (Mix-Referenz)", spec=np.asarray(m["spec"]))

def learn_mix_profile(files, name, model="auto", log=print, progress=None, cancel=None, analyse_fx=True, stems_dir=None, save_master=False):
    """Learns a mix profile from reference songs. Returns the profile dict (also saved to MIX_DIR)."""
    name = mc.safe_name(name)
    if not files: raise RuntimeError("Keine Referenzsongs angegeben.")
    if save_master and mc.is_builtin(name): raise RuntimeError("„%s“ ist ein Standardprofil für das Mastering. Bitte einen anderen Namen wählen." % name)
    if stems_dir: mc.prepare_folder(stems_dir)
    dirs = mc.OutputNames(); per_role = {r: [] for r in ROLES}; masters = []; nf = len(files); used_model = None; used = []; why = []
    for i, p in enumerate(files):
        if cancel is not None and cancel.is_set(): raise Cancelled()
        base = i/nf; span = 1.0/nf
        def prog(a, b):
            return (lambda f: progress(base+span*(a+(b-a)*f))) if progress else None
        song = os.path.splitext(os.path.basename(p))[0]; log("%s" % song)
        try:
            x, sr, _ = mc.load_audio(p, min_seconds=5, log=log)
            st = mc.song_stems(p, sr, len(x), model=model, log=log, progress=prog(0.0, 0.45 if analyse_fx else 0.9), cancel=cancel)
        except Cancelled: raise
        except Exception as e:                  # one song that cannot be read or separated does not cost the others
            why.append((os.path.basename(p), str(e))); log("  übersprungen: %s" % e); continue
        mix_l = mc.integrated(x, sr); used.append(os.path.basename(p)); used_model = mc.sep_plan(model, refresh=False)["model"] if model == "auto" else model
        masters.append(dict(lufs=mix_l, tp=mc.db(mc.true_peak(x, sr)), lra=mc.lra(x, sr), width=mc.width_db(x, sr), spec=mc.smooth_spectrum(x, sr)))
        if stems_dir:
            dest = mc.unique_dir(os.path.join(stems_dir, mc.safe_name(song)), dirs)
            try:
                os.makedirs(dest, exist_ok=True)
                for k, y in st.items(): mc.write_audio(os.path.join(dest, "%s - %s.wav" % (song, mc.safe_name(ROLE_DE.get(k, k)))), y, sr, 32)
            except (RuntimeError, OSError) as e: log("  Die Stems konnten nicht gespeichert werden: %s" % e)          # the profile does not need them
        present = [r for r in ROLES if r in st]; parts = []; fxs = {}
        for j, r in enumerate(present):
            if cancel is not None and cancel.is_set(): raise Cancelled()
            f = stem_features(st[r], sr, mix_l)
            if f["rel"] < -LEARN_ABSENT_LU:
                parts.append("%s –" % ROLE_DE[r]); continue
            if analyse_fx and f["rel"] >= -20:                 # quieter stems are mostly separation residue: no reliable effect estimate
                log("  Effektanalyse %s …" % ROLE_DE[r])
                f["fx"] = mc.analyse_effects(st[r], sr, log=log, cancel=cancel, context=x, want=("reverb", "delay"),
                                             progress=prog(0.45+0.55*j/len(present), 0.45+0.55*(j+1)/len(present))); fxs[r] = f["fx"]
            per_role[r].append(f); parts.append("%s %+.1f" % (ROLE_DE[r], f["rel"]))
        log("  Mix %.1f LUFS · Pegel relativ zum Mix (LU): %s" % (mix_l, " · ".join(parts)))
        for r, fx in fxs.items():
            if fx: log("    %s: %s" % (ROLE_DE[r], "; ".join(mc.describe_effect(k, v)+("" if mc.fx_reliable(v) else " (unsicher, wird nicht übernommen)") for k, v in fx.items())))
        if progress: progress((i+1)/nf)
    if not masters: raise mc.none_usable(why)
    if cancel is not None and cancel.is_set(): raise Cancelled()          # cancelled during the last song: do not save (or replace) anything
    roles = {}
    for r, rows in per_role.items():
        if not rows: continue
        roles[r] = dict(n=len(rows), rel=_median(rows, "rel"), crest=_median(rows, "crest"), width=_median(rows, "width"),
                        transient=_median(rows, "transient"), lra=_median(rows, "lra"), balance=_median(rows, "balance"),
                        spec=np.median(np.array([f["spec"] for f in rows]), axis=0).tolist())
        if analyse_fx:
            fx = mc.merge_effects([f.get("fx", {}) for f in rows])
            if fx: roles[r]["fx"] = fx
    tp = float(np.median([m["tp"] for m in masters]))
    master = dict(lufs=float(np.median([m["lufs"] for m in masters])), tp=tp, lra=float(np.median([m["lra"] for m in masters])),
                  width=float(np.median([m["width"] for m in masters])), spec=np.median(np.array([m["spec"] for m in masters]), axis=0).tolist(),
                  peak_mode="sample" if tp > -0.3 else "true", n=len(masters))
    prof = dict(name=name, kind="mix", version=mc.APP_VERSION, n=len(masters), sources=used,
                model=used_model, fx_analysed=bool(analyse_fx), created=time.strftime("%Y-%m-%d %H:%M"), roles=roles, master=master, f=FL.tolist())
    out = mc.write_json(os.path.join(MIX_DIR, name+".json"), prof)
    log("Mix-Profil gespeichert: %s" % out); mc.log_skipped(why, nf, log)
    if save_master:
        mp = mc.save_profile(dict(master, name=name, source="Mix-Profil", sources=prof["sources"]))
        log("Mastering-Profil gespeichert: %s" % mp)
    return load_mix_profile(name)

def describe_role(r):
    s = "%+.1f LU · Crest %.1f dB · Breite %s" % (r["rel"], r["crest"], mc.width_text(r["width"]))
    fx = r.get("fx") or {}
    for k, t in (("reverb", "Hall %.1f s"), ("delay", "Delay %.0f ms")):
        if k in fx: s += " · "+t % (fx[k]["rt60_s"] if k == "reverb" else fx[k]["time_s"]*1000)+("" if mc.fx_reliable(fx[k]) else " (unsicher)")
    return s

def role_fx(ref, strength):
    """Reverb and delay of a reference role that were measured surely enough to be used in the mix."""
    return {k: dict(v, strength=strength) for k, v in ((ref or {}).get("fx") or {}).items() if k in ("reverb", "delay") and mc.fx_reliable(v)} if strength > 0.01 else {}

# ============================================================== manual channel strip
CHANNEL_DEFAULTS = dict(gain_db=0.0, pan=0.0, mute=False, solo=False, lowcut_hz=0.0, low_db=0.0, presence_db=0.0, high_db=0.0,
                        comp=0.0, width_db=0.0, reverb=0.0)
CHANNEL_RANGES = dict(gain_db=(-30, 12), pan=(-1, 1), lowcut_hz=(0, 300), low_db=(-8, 8), presence_db=(-8, 8), high_db=(-8, 8), comp=(0, 1), width_db=(-6, 6), reverb=(0, 1))

def peaking(x, sr, f0, gain_db, Q=0.9):
    """RBJ peaking EQ, zero-phase (half gain per pass)."""
    if abs(gain_db) < 0.05 or f0 >= 0.45*sr: return x
    A = 10**((gain_db/2)/40); w0 = 2*np.pi*f0/sr; a = np.sin(w0)/(2*Q); c = np.cos(w0)
    b = np.array([1+a*A, -2*c, 1-a*A]); d = np.array([1+a/A, -2*c, 1-a/A])
    return signal.sosfiltfilt(signal.tf2sos(b/d[0], d/d[0]), x, axis=0)

def pan_gains(p, mono_source):
    """Left/right gains: constant-power panning for mono sources, balance control for stereo ones. p in [-1, 1] (right = +)."""
    if abs(p) < 0.005: return np.array([1.0, 1.0])
    if mono_source:
        a = (p+1)*np.pi/4; return np.array([np.cos(a), np.sin(a)])*np.sqrt(2)
    return np.array([min(1.0, 1-p), min(1.0, 1+p)])

def manual_reverb(ch):
    """Reverb of the channel strip as effect settings."""
    a = float((ch or {}).get("reverb") or 0.0); return dict(room_size=0.62, damping=0.5, predelay_ms=15.0, wet=0.45, strength=a if a > 0.01 else 0.0)

def channel_chain(x, sr, ch, mono_source=False):
    """Manual inserts of one track (fader, panorama, mute and solo are applied live afterwards, see mixdown)."""
    c = {**CHANNEL_DEFAULTS, **(ch or {})}; y = np.asarray(x, dtype=np.float64)
    if c["lowcut_hz"] > 10: y = mc.hpf(y, sr, float(c["lowcut_hz"]), 2)
    y = mc.shelf(y, sr, 100, c["low_db"], "low"); y = peaking(y, sr, 3000, c["presence_db"]); y = mc.shelf(y, sr, 10000, c["high_db"], "high")
    if c["comp"] > 0.01:
        a = float(c["comp"]); thr = mc.gated_rms_db(y, sr)+4.0-8.0*a; before = mc.gated_rms_db(y, sr)
        y, _ = mc.compress(y, sr, thr, 1.5+4.5*a, att=0.008, rel=0.120, hop=32, knee_db=6.0)
        y = y*10**((before-mc.gated_rms_db(y, sr))/20)             # make-up: same loudness, less dynamics
    if abs(c["width_db"]) > 0.05 and not mono_source: y = mc.widen(y, sr, 200, float(c["width_db"]))
    if c["reverb"] > 0.01:
        y = mc.apply_effects(y, sr, {"reverb": manual_reverb(c)})
    return y

# ============================================================== bus analysis (reference matching per role)
MIX_DEFAULTS = dict(balance=1.0, tone=0.7, dynamics=0.6, transients=0.5, width=0.7, fx=0.0, max_eq=6.0, eq_lo=40.0, eq_hi=16000.0,
                    max_gain=12.0, peak_db=-3.0)

def bus_ops(bus, sr, ref, p, log=print):
    """Measures one role group against its reference stem. Returns operations that are applied to every track of the group."""
    ops = dict(eq=None, gain=None, width=0.0, fx=None, info={})
    if ref is None: return ops
    y = bus
    if p["tone"] > 0.01:
        corr = np.clip(p["tone"]*(ref["spec"]-mc.smooth_spectrum(bus, sr)), -p["max_eq"], p["max_eq"])
        corr = corr*np.clip(np.log2(FL/p["eq_lo"])*3+1, 0, 1)*np.clip(np.log2(p["eq_hi"]/FL)*3+1, 0, 1)
        ops["eq"] = corr; y = mc.fir_eq(bus, sr, corr); ops["info"].update(eq_min=float(corr.min()), eq_max=float(corr.max()))
    g = np.ones(len(y))
    if p["transients"] > 0.01:
        d = float(np.clip((ref["transient"]-mc.transient_db(y, sr))*p["transients"], -4.0, 6.0)); g = mc.transient_gain(y, sr, d); ops["info"]["transient"] = d
    if p["dynamics"] > 0.01:
        yy = y*g[:, None]; c0 = mc.crest_db(yy, sr); gc, dyn = mc.match_crest(yy, sr, c0-(c0-ref["crest"])*p["dynamics"])
        if gc is not None: g = g*gc*10**((mc.gated_rms_db(yy, sr)-mc.gated_rms_db(yy*gc[:, None], sr))/20); ops["info"].update(dyn)          # with make-up gain
    if not np.allclose(g, 1.0): ops["gain"] = g.astype(np.float32)
    if p["width"] > 0.01:
        ops["width"] = float(np.clip(p["width"]*(ref["width"]-mc.width_db(y*g[:, None], sr)), -6, 6))
    ops["fx"] = role_fx(ref, p["fx"]) or None
    return ops

def apply_ops(x, sr, ops):
    y = x
    if ops.get("eq") is not None: y = mc.fir_eq(y, sr, ops["eq"])
    if ops.get("gain") is not None: y = y*ops["gain"][:len(y), None]
    if abs(ops.get("width", 0.0)) > 0.05: y = mc.widen(y, sr, 200, ops["width"])
    if ops.get("fx"): y = mc.apply_effects(y, sr, ops["fx"])
    return y

def is_absent(role, L, loudest, recorded=()):
    """Nothing but silence, or bleed of the separation? A track that was recorded on its own is there, however quiet it is."""
    return L <= (-70.0 if role in recorded else loudest-ABSENT_LU)

def balance_gains(levels, ref_roles, strength, max_gain, loudest=None, silent=(), recorded=()):
    """dB gains per role so that the level differences between the roles follow the reference.
    levels: role -> LUFS of the processed group (faders at 0 dB). Roles that are absent (bleed, silence)
    or missing in the reference keep their level. The mean change is 0 dB (the mix keeps its overall level).
    silent: muted roles – they get a gain that fits the others but do not influence them. recorded: roles with tracks of their own, not separated ones."""
    loudest = max(levels.values()) if loudest is None else loudest
    use = [r for r, L in levels.items() if r in (ref_roles or {}) and not is_absent(r, L, loudest, recorded)]
    gains = {r: 0.0 for r in levels}
    if strength <= 0 or len(use) < 2: return gains
    C = float(np.mean([levels[r]-ref_roles[r]["rel"] for r in use if r not in silent] or [levels[r]-ref_roles[r]["rel"] for r in use]))
    for r in use: gains[r] = float(np.clip(strength*(ref_roles[r]["rel"]+C-levels[r]), -max_gain, max_gain))
    return gains

# ============================================================== render
def active_mask(channels):
    solo = any(c.get("solo") for c in channels)
    return [(not c.get("mute")) and (c.get("solo") or not solo) for c in channels]

def render_session(tracks, sr, prof=None, channels=None, log=print, progress=None, cancel=None, **kw):
    """Mixes tracks (dicts with x, role, mono). channels: manual settings per track (list, same order).
    Returns dict(parts = float32 (n,2) per track, processed and balanced, fader not applied;
    role_gain, info per role, levels) – the mix is sum(parts[i] * fader_i) over the active tracks.
    Tracks muted in channels are processed along with their role (they can be switched on again), but do not count when the role is measured.
    The panorama counts: two mono guitars on the left and right are a wide role.
    With delay or reverb the parts are longer than the tracks, so that the effect rings out."""
    p = {**MIX_DEFAULTS, **kw}; channels = channels or [{} for _ in tracks]
    def step(f):
        if cancel is not None and cancel.is_set(): raise Cancelled()
        if progress: progress(f)
    roles = sorted({t["role"] for t in tracks}, key=lambda r: (ROLES+["rest"]).index(r) if r in ROLES+["rest"] else 99)
    ref_roles = (prof or {}).get("roles", {}); nt = len(tracks)
    on = [not ch.get("mute") for ch in channels]; silent = {r for r in roles if not any(o for o, t in zip(on, tracks) if t["role"] == r)}
    fxs = [{"reverb": manual_reverb(ch)} for ch in channels]
    fxs += [role_fx(ref_roles.get(r), p["fx"]) for r in roles]
    unsure = [ROLE_DE[r] for r in roles if p["fx"] > 0.01 and any(not mc.fx_reliable(v) for v in (ref_roles.get(r, {}).get("fx") or {}).values())]
    old = any(v.get("method") not in mc.FX_METHODS for r in roles for v in (ref_roles.get(r, {}).get("fx") or {}).values())
    if unsure: log("  Hall/Delay unsicher erkannt, deshalb nicht übernommen: %s.%s" % (", ".join(unsure), " Das Profil stammt aus einer älteren Version, neues Anlernen hilft." if old else ""))
    n = len(tracks[0]["x"]); pad = int(max(mc.fx_tail(f) for f in fxs)*sr)
    parts = [None]*nt; info = {}; levels = {}; ready = 0
    for r in roles:
        idx = [i for i, t in enumerate(tracks) if t["role"] == r]; use = [i for i in idx if on[i]] or idx; pre = {}
        for i in idx:
            pre[i] = channel_chain(mc.pad_end(tracks[i]["x"], pad), sr, channels[i], mono_source=tracks[i].get("mono", False)).astype(np.float32); ready += 0.4; step(0.9*ready/nt)
        pan = {i: pan_gains(float(channels[i].get("pan") or 0.0), tracks[i].get("mono", False)).astype(np.float32) for i in idx}        # measured as it sounds
        bus = add_up([pre[i] for i in use], [pan[i] for i in use]); L0 = mc.integrated(bus, sr)
        ref = ref_roles.get(r) if (r != "rest" and prof is not None and L0 > -70) else None
        ops = bus_ops(bus, sr, ref, p, log=log); del bus
        done = [0.0]
        for i in idx:
            y = pre.pop(i).astype(np.float64); own = dict(ops)
            if ops["width"] and ref is not None:                 # no track goes beyond the reference, even if it is the only stereo one of its role
                gap = ref["width"]-mc.width_db(y, sr); own["width"] = 0.0 if tracks[i].get("mono") or gap*ops["width"] <= 0 else float(np.clip(ops["width"], -abs(gap), abs(gap)))
                done.append(own["width"])
            parts[i] = apply_ops(y, sr, own).astype(np.float32); ready += 0.6; step(0.9*ready/nt)
        levels[r] = mc.integrated(add_up([parts[i] for i in use], [pan[i] for i in use]), sr)
        info[r] = dict(ops["info"], width=max(done, key=abs), fx=ops["fx"], ref=ref is not None, lufs_before=L0)
    heard = [L for r, L in levels.items() if r != "rest" and r not in silent]; loudest = max(heard or list(levels.values()))
    recorded = {t["role"] for t in tracks if not t.get("separated")}
    gains, wanted = [balance_gains({r: L for r, L in levels.items() if r != "rest"}, ref_roles if prof is not None else {}, p["balance"], m, loudest, silent, recorded) for m in (p["max_gain"], 1e9)]
    for r, g in gains.items():
        if abs(wanted[r]-g) > 0.5: log("  %s: Pegelkorrektur auf %+.1f dB begrenzt, der Referenz entsprächen %+.1f dB. Mehr geht mit „max. Pegelkorr.“ oder dem Fader." % (ROLE_DE[r], g, wanted[r]))
    gains["rest"] = 0.0
    keep = mc.sounding_length(parts, n) if pad else n
    for i, t in enumerate(tracks): parts[i] = (parts[i][:keep]*np.float32(10**(gains.get(t["role"], 0.0)/20)))
    for r in roles:
        info[r]["gain"] = gains.get(r, 0.0); info[r]["lufs_after"] = levels[r]+gains.get(r, 0.0)
        info[r]["absent"] = r != "rest" and is_absent(r, levels[r], loudest, recorded); info[r]["limited"] = abs(wanted.get(r, 0.0)-gains.get(r, 0.0)) > 0.5
    step(0.95)
    return dict(parts=parts, sr=sr, info=info, roles=roles, levels=levels)

def fader_gains(channels, tracks=None):
    """(n, 2) left/right gains per track from fader, panorama, mute and solo."""
    act = active_mask(channels); G = []
    for i, ch in enumerate(channels):
        mono = bool(tracks[i].get("mono")) if tracks else False
        G.append(pan_gains(float(ch.get("pan", 0.0)), mono)*(10**(float(ch.get("gain_db", 0.0))/20) if act[i] else 0.0))
    return np.array(G)

def mixdown(parts, channels, tracks=None):
    """Sum of the parts with faders, panorama, mute and solo."""
    y = np.zeros(parts[0].shape, np.float64)
    for x, g in zip(parts, fader_gains(channels, tracks)):
        if g[0] or g[1]: y += x.astype(np.float64)*g[None, :]
    return y

def balance_report(res, prof, tracks, channels):
    """Level of every role group relative to the whole mix (LU, with faders, mute and solo) next to the reference value."""
    ref = (prof or {}).get("roles", {}); rows = []; sr = res["sr"]; act = active_mask(channels); G = fader_gains(channels, tracks)
    mix = mixdown(res["parts"], channels, tracks); L_mix = mc.integrated(mix, sr)
    for r in res["roles"]:
        if r == "rest": continue
        idx = [i for i, t in enumerate(tracks) if t["role"] == r and act[i]]
        L = mc.integrated(add_up([res["parts"][i] for i in idx], G[idx]), sr) if idx else -100.0
        rows.append(dict(role=r, rel=L-L_mix if L > -70 else None, ref=ref[r]["rel"] if r in ref else None, gain=res["info"][r]["gain"],
                         absent=res["info"][r]["absent"], limited=res["info"][r]["limited"], muted=not idx))
    return rows, L_mix

# ============================================================== finishing
def finish_mix(y, sr, peak_db=-3.0):
    """Unmastered mix: normalised to the given true-peak level (headroom for mastering)."""
    tp = mc.true_peak(y, sr)
    return y*(10**(peak_db/20)/max(tp, 1e-9)) if tp > 1e-9 else y

GENERIC_DIRS = {"stem", "stems", "spur", "spuren", "einzelspuren", "track", "tracks", "multitrack", "multitracks", "audio", "audio files", "audiofiles", "wav", "wavs", "files",
                "export", "exports", "bounce", "bounces", "mixdown", "aufnahmen", "recordings", "samples"}
def song_name_for(path):
    """Song name from the folder of its tracks. Folders that are only called 'Stems', 'Spuren', 'Audio Files' … say nothing: then the folder above."""
    d = os.path.dirname(os.path.abspath(path))
    while os.path.basename(d):
        b = os.path.basename(d)
        if b.casefold().strip(" _-.0123456789") not in GENERIC_DIRS: return b
        d = os.path.dirname(d)
    return "Mix"

def song_outputs(out_dir, name, master=True, parts=True, groups=True):
    """Everything an export of this song writes: files and folders."""
    b = os.path.join(out_dir, mc.safe_name(name)); return [b+" - Mix.wav"]+[b+s for s, on in ((" - Master.wav", master), (" - Spuren", parts), (" - Gruppen", groups)) if on]

def free_song_name(out_dir, name, taken=None, protect=()):
    """Name under which nothing exists yet ('Song', 'Song (2)' …), so that mix, master, tracks and groups of one export carry the same name
    and no earlier export is replaced (see mc.OutputNames)."""
    guard = {mc._norm(p) for p in protect} | set(taken or ()); cand = name; i = 2
    while any(mc._norm(p) in guard or mc._blocked(p, taken) for p in song_outputs(out_dir, cand)): cand = "%s (%d)" % (name, i); i += 1
    return cand

def write_mix(name, out_dir, y, sr, bits=24, parts=None, tracks=None, channels=None, gain=1.0, taken=None, protect=(), log=print, cancel=None, done=None):
    """Writes '<name> - Mix.wav' and optionally the processed tracks into '<name> - Spuren/'. Returns the paths. done: list that also gets every
    finished file at once, so that it is known after a cancellation."""
    os.makedirs(out_dir, exist_ok=True); name = mc.safe_name(name)
    out = mc.output_path(out_dir, os.path.join(out_dir, name+" - Mix.wav"), taken, protect=protect, tag="neu", src_is_input=False)
    written = [] if done is None else done; written.append(mc.write_audio(out, y, sr, bits, log=log))
    if parts is not None:
        d = mc.unique_dir(os.path.join(out_dir, name+" - Spuren"), taken); os.makedirs(d, exist_ok=True); G = fader_gains(channels, tracks)
        for i, (x, t) in enumerate(zip(parts, tracks)):
            if not (G[i][0] or G[i][1]): continue
            if cancel is not None and cancel.is_set(): raise Cancelled()
            z = x.astype(np.float64)*gain*G[i][None, :]
            b = 32 if np.max(np.abs(z)) > 1.0 else bits
            op = os.path.join(d, "%02d %s.wav" % (i+1, mc.safe_name(t["name"]))); written.append(mc.write_audio(op, z, sr, b, log=log))
        mc.log_leftovers(d, written[1:], log)
    return list(written)

# ============================================================== group exports (several tracks summed into one file)
# For every role there are two files: "nur" (only this role) and "ohne" (the whole mix without it) – both together are the mix again.
GROUP_ROLES = ["vocals", "lead", "backing", "drums", "bass", "guitar", "piano", "other"]
_WITHOUT = {"vocals": ("instrumental", "Instrumental"), "lead": ("no_lead", "Playback ohne Hauptgesang")}      # key, file name
def without_key(role): return _WITHOUT[role][0] if role in _WITHOUT else "no_"+role
def without_name(role): return _WITHOUT[role][1] if role in _WITHOUT else "Ohne "+ROLE_DE[role]
GROUP_KEYS = {**{r: (r, False) for r in GROUP_ROLES}, **{without_key(r): (r, True) for r in GROUP_ROLES}}        # key -> (role, without)
GROUP_PRESETS = [k for r in GROUP_ROLES for k in (r, without_key(r))]+["roles"]                                  # order of the files; roles = one file per role
PART_ORDER = ["lead", "backing", "vocals", "drums", "bass", "guitar", "piano", "other", "rest"]

def member_id(t):
    """How a custom group names a track: its file (single tracks) or its stem (separated songs: 'vocals', 'drums' …)."""
    return t.get("key") or os.path.normcase(os.path.abspath(t["path"]))

def has_vocal_split(tracks):
    return any(track_part(t) in VOCAL_PARTS for t in tracks)

def export_groups(tracks, presets=(), custom=(), log=print):
    """The groups wanted for one song as [(file label, [track indices])].
    presets: keys of GROUP_PRESETS ('guitar' = only the guitars, 'no_guitar' = everything else, 'roles' = one file per role). custom: dicts(name, members) with members = member_id of the tracks."""
    parts = [track_part(t) for t in tracks]; split = has_vocal_split(tracks); out = []
    sel = lambda f: [i for i, p in enumerate(parts) if f(p)]
    for key in GROUP_PRESETS:
        if key not in presets: continue
        if key == "roles":
            for r in sorted(set(parts), key=lambda r: PART_ORDER.index(r) if r in PART_ORDER else 99):
                out.append((ROLE_DE.get(r, r), sel(lambda p, r=r: p == r)))
            continue
        role, without = GROUP_KEYS[key]; fname = without_name(role) if without else ROLE_DE[role]
        if role in VOCAL_PARTS and not split:
            log("  Gruppe „%s“ übersprungen: keine Spur ist als Hauptgesang oder Backings eingeteilt" % fname); continue
        mine = set(sel(lambda p: p == role or (role == "vocals" and base_role(p) == "vocals")))
        if not mine: log("  Gruppe „%s“ übersprungen: keine Spur hat die Rolle %s" % (fname, ROLE_DE[role])); continue
        out.append((fname, [i for i in range(len(tracks)) if (i in mine) != without]))
    for g in custom or ():
        mem = set(g.get("members") or ())
        out.append((g.get("name") or "Gruppe", [i for i, t in enumerate(tracks) if member_id(t) in mem]))
    seen = set(); uniq = []                       # e.g. "Nur Backings" and "Je Rolle eine Datei" both give "Backings": write it once
    for label, idx in out:
        k = (label.lower(), tuple(idx))
        if k not in seen: seen.add(k); uniq.append((label, idx))
    return uniq

def write_groups(name, out_dir, parts, tracks, channels, gain, groups, sr, bits=24, log=print, taken=None, protect=(), cancel=None, done=None):
    """Every group as '<name> - <group>.wav' in '<name> - Gruppen/': the sum of its tracks exactly as they sound in the mix
    (processing, balance, fader, panorama, mute and solo, same level) – 'Instrumental' plus 'Gesang' is the mix again. Returns the paths."""
    G = fader_gains(channels, tracks); d = os.path.join(out_dir, mc.safe_name(name)+" - Gruppen"); written = []
    if taken is not None: taken.add(mc._norm(d))
    for label, idx in groups:
        on = [i for i in idx if G[i][0] or G[i][1]]
        if not idx: log("  Gruppe „%s“: keine passenden Spuren – übersprungen" % label); continue
        if not on: log("  Gruppe „%s“: keine ihrer Spuren ist im Mix zu hören (stumm/Solo) – übersprungen" % label); continue
        if cancel is not None and cancel.is_set(): raise Cancelled()
        os.makedirs(d, exist_ok=True)
        z = np.zeros(parts[0].shape, np.float64)
        for i in on: z += parts[i].astype(np.float64)*G[i][None, :]
        z *= gain; b = 32 if np.max(np.abs(z)) > 1.0 else bits
        op = mc.output_path(d, "%s - %s.wav" % (mc.safe_name(name), mc.safe_name(label)), taken, protect=protect, tag="neu", src_is_input=False)
        op = mc.write_audio(op, z, sr, b, log=log); written.append(op)
        if done is not None: done.append(op)
        log("  → Gruppe %s (%d Spur%s): %s" % (label, len(on), "" if len(on) == 1 else "en", op))
    if written: mc.log_leftovers(d, written, log)
    return written

def protocol_rows(song, res, prof, tracks, channels):
    """Lines of the protocol for one song. Only these are kept until the end of a batch, not the audio."""
    num = mc.num; rep = {b["role"]: b for b in balance_report(res, prof, tracks, channels)[0]}; rows = []
    for r in res["roles"]:
        i = res["info"][r]; b = rep.get(r, {})
        rows.append([song, ROLE_DE.get(r, r), num(i["lufs_before"]), num(i["lufs_after"]), num(i["gain"]),
                     num(b["rel"]) if b.get("rel") is not None else "", num(b["ref"]) if b.get("ref") is not None else "",
                     num(i.get("eq_min", 0)), num(i.get("eq_max", 0)), num(i.get("ratio", 1)), num(i.get("gr", 0)),
                     num(i.get("transient", 0)), num(i.get("width", 0)), ", ".join(i["fx"]) if i.get("fx") else ""])
    return rows

def write_mix_protocol(rows, out_dir, taken=None, log=print):
    """rows: lines of protocol_rows of all songs."""
    return mc.write_csv_protocol(os.path.join(out_dir, "Mix-Protokoll.csv"), ["Song", "Rolle", "Pegel vorher (LUFS)", "Pegel nachher (LUFS)", "Balance-Korrektur (dB)", "Relativ zum Mix (LU)", "Referenz (LU)",
                                 "EQ min", "EQ max", "Kompression (x:1)", "Absenkung bis (dB)", "Transienten (dB)", "Breite (dB)", "Effekte"], rows, log, taken)

def master_settings(preset="profil"):
    """Keyword arguments for render_master from a platform preset."""
    d = mc.PRESETS.get(preset, mc.PRESETS["profil"])
    return dict(target_lufs=d["lufs"], peak_mode=d["peak_mode"], ceiling_db=d["ceiling"])

def process_mix(tracks, sr, name, out_dir, prof=None, channels=None, master=None, master_kw=None, bits=24, save_parts=False, groups=None,
                log=print, progress=None, cancel=None, taken=None, protect=(), res=None, **kw):
    """Whole job for one song: render, mixdown, write mix (+ tracks, + groups), optionally master. Returns (res, dict of outputs).
    res: result of render_session with exactly these settings (the current preview), saves time and memory.
    groups: dict(presets=[keys of GROUP_PRESETS], custom=[dict(name, members)]) – see export_groups."""
    p = {**MIX_DEFAULTS, **kw}; channels = channels or [{} for _ in tracks]; taken = taken if taken is not None else mc.OutputNames()
    mc.prepare_folder(out_dir); name = free_song_name(out_dir, name, taken, protect)
    prog = (lambda a, b: (lambda f: progress(a+(b-a)*f))) if progress else (lambda a, b: None)
    if res is not None: log("  Die Berechnung der Vorschau wird übernommen.")
    else: res = render_session(tracks, sr, prof, channels, log=log, progress=prog(0.0, 0.7 if master else 0.9), cancel=cancel, **p)
    raw = mixdown(res["parts"], channels, tracks); tp = mc.true_peak(raw, sr)
    if tp < 1e-6: raise RuntimeError("Im Mix ist nichts zu hören – alle Spuren sind stumm geschaltet oder leer.")
    gain = 10**(p["peak_db"]/20)/max(tp, 1e-9)
    y = raw*gain; outs = dict(name=name, mix=None, master=None, parts=[], groups=[]); saved = []; del raw
    def saving(f, *a, **k):
        """Runs one step that writes files; a cancellation names what is already there."""
        try: return f(*a, **k)
        except Cancelled:
            by = {}
            for q in saved: by.setdefault(os.path.dirname(q), []).append(q)
            if saved: log("  Abgebrochen. Schon gespeichert: %s" % ", ".join([os.path.basename(saved[0])]+["%d Datei%s in „%s“" % (len(v), "" if len(v) == 1 else "en", os.path.basename(d)) for d, v in by.items() if d != os.path.dirname(saved[0])]))
            raise
    if cancel is not None and cancel.is_set(): raise Cancelled()
    files = saving(write_mix, name, out_dir, y, sr, bits, res["parts"] if save_parts else None, tracks, channels, gain, taken, protect, log, cancel, saved)
    outs["mix"] = files[0]; outs["parts"] = files[1:]
    L = mc.integrated(y, sr)
    for b in balance_report(res, prof, tracks, channels)[0]:
        if b["absent"]: log("  %-11s nicht vorhanden (nur Übersprechen) – unverändert" % ROLE_DE[b["role"]]); continue
        if b["rel"] is None: continue
        log("  %-11s %+5.1f LU%s  (Korrektur %+.1f dB)" % (ROLE_DE[b["role"]], b["rel"], ("  Ziel %+.1f" % b["ref"]) if b["ref"] is not None else "", b["gain"]))
    log("  → Mix: %.1f LUFS, Spitze %.1f dBTP · %s" % (L, p["peak_db"], outs["mix"]))
    if groups and (groups.get("presets") or groups.get("custom")):
        gl = export_groups(tracks, groups.get("presets") or (), groups.get("custom") or (), log=log)
        outs["groups"] = saving(write_groups, name, out_dir, res["parts"], tracks, channels, gain, gl, sr, bits, log=log, taken=taken, protect=protect, cancel=cancel, done=saved)
    if master is not None:
        if progress: progress(0.72)
        ym, info = saving(mc.render_master, y, sr, master, log=log, cancel=cancel, progress=prog(0.72, 0.98), **(master_kw or {}))
        mp = mc.output_path(out_dir, os.path.join(out_dir, mc.safe_name(name)+" - Master.wav"), taken, protect=protect, tag="neu", src_is_input=False)
        mp = outs["master"] = mc.write_audio(mp, ym, sr, bits, log=log)
        log("  → Master: %.1f LUFS, %+.1f dBTP (Limiter %.1f dB) · %s" % (mc.integrated(ym, sr), mc.db(mc.true_peak(ym, sr)), info["limiter_gr"], mp))
    return res, outs
