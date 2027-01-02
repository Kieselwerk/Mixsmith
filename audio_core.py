# -*- coding: utf-8 -*-
"""
Mixsmith – Audio-Kern (ohne Oberfläche): Messung, Mastering-Kette, Spur-Angleich, KI-Stem-Trennung.
Das Mixing (Mix-Profile, Mischpult, Referenz-Mix) liegt in mix_core.py und baut auf diesen Funktionen auf.

Mastering-Kette je Titel:
  1. Restauration: Hochpass 20 Hz, De-Clipping abgeschnittener Wellenberge (nur wenn nötig)
  2. Stem-Balance (optional): KI-Trennung in Gesang/Drums/Bass/Rest, Pegel einzelner Gruppen verschieben (verlustfrei: Mix + Δ·Stem)
  3. Spektrum-Angleich an ein Referenzprofil (1/3-Oktav-geglättet, linearphasiger FIR, Präsenzschutz 2-8 kHz, dynamisches De-Harsh)
  4. Wärme/Luft-Shelves, Bass mono, Stereobreite
  5. Glue-Kompressor (optional), Soft-Clipper (4x Oversampling) und Lookahead-Limiter auf Ziel-LUFS
  6. 24-Bit-WAV (oder 16 Bit mit TPDF-Dither) in nativer Sample-Rate

Stem-Trennung (audio-separator) läuft in einem eigenen Prozess; die Einstellungen werden nach freiem Grafikspeicher
gestaffelt (fp16, kleinere Blöcke, kleineres Modell) und bei Speichermangel automatisch heruntergestuft, zuletzt CPU.
"""
import os, sys, json, math, time, csv, re, glob, hashlib, shutil, subprocess, threading
import numpy as np
import soundfile as sf
from scipy import signal, interpolate, ndimage

try:
    import pyloudnorm as pyln
except ImportError:
    pyln = None
try:
    from numba import njit
except Exception:
    def njit(f): return f

APP_NAME = "Mixsmith"
APP_VERSION = "1.2.3"
FROZEN = getattr(sys, "frozen", False)
HERE = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
RES = getattr(sys, "_MEIPASS", HERE)                      # bundled resources (PyInstaller onefile) or program folder
def _user_base():
    if sys.platform == "win32": return os.environ.get("APPDATA", os.path.expanduser("~"))
    if sys.platform == "darwin": return os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    return os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
USER_DIR = os.path.join(_user_base(), APP_NAME)
LEGACY_DIR = os.path.join(_user_base(), "Mastering-Tool")     # data folder of the predecessor (Mastering-Tool 2.x)
USER_PROFILE_DIR = os.path.join(USER_DIR, "profiles")    # learned profiles (always writable, survives updates)
INSTR_DIR = os.path.join(USER_DIR, "instrument_profiles")
CACHE_DIR = os.path.join(USER_DIR, "cache")
BUILTIN = {"Laut und hell", "Streaming-Standard"}   # protected, cannot be deleted
RENAMED = {"DistroKid-Referenz": "Laut und hell"}      # old built-in names (1.0.0) still found in settings and mix profiles
def _ai_dir():
    """Folder of the AI part that ai_setup.py downloads. Windows: not in the roaming profile, because it is several GB."""
    if os.environ.get("MIXSMITH_AI_DIR"): return os.environ["MIXSMITH_AI_DIR"]
    base = os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else None
    return os.path.join(base, APP_NAME, "ki") if base else os.path.join(USER_DIR, "ki")
AI_DIR = _ai_dir()
MODEL_SR = 44100              # sample rate of all separation models
AUDIO_EXT = (".wav", ".flac", ".aif", ".aiff", ".ogg", ".mp3")
FL = np.logspace(np.log10(30), np.log10(18000), 200)    # log-frequency grid of all profiles
MIN_SECONDS = 1.0

class Cancelled(Exception):
    pass

def migrate_legacy():
    """First start: take over learned profiles, instrument profiles and hardware settings of Mastering-Tool 2.x.
    Nothing is deleted there; the (large) stem cache is not copied."""
    marker = os.path.join(USER_DIR, ".migrated")
    if os.path.exists(marker) or not os.path.isdir(LEGACY_DIR): return []
    moved = []
    try:
        for sub in ("profiles", "instrument_profiles"):
            src = os.path.join(LEGACY_DIR, sub); dst = os.path.join(USER_DIR, sub)
            for f in files_in(src, ".json"):
                os.makedirs(dst, exist_ok=True); t = os.path.join(dst, os.path.basename(f))
                if not os.path.exists(t): shutil.copy2(f, t); moved.append(t)
        old = os.path.join(LEGACY_DIR, "settings.json")
        if os.path.exists(old) and not os.path.exists(os.path.join(USER_DIR, "settings.json")):
            with open(old, encoding="utf-8") as fh: d = json.load(fh)
            keep = {k: d[k] for k in ("force_cpu", "vram_limit", "open_after", "last_dir") if k in d}
            keep["asked_shortcut"] = False
            for page in ("master", "track", "stems"):
                if page in d: keep[page] = d[page]
            save_settings(keep); moved.append("settings.json")
        os.makedirs(USER_DIR, exist_ok=True)
        with open(marker, "w", encoding="utf-8") as fh: fh.write("\n".join(moved))
    except Exception:
        pass
    return moved

def res_path(name):
    for d in (RES, HERE):
        p = os.path.join(d, name)
        if os.path.exists(p): return p
    return None

def builtin_profile_dirs():
    out = []
    for d in (os.path.join(HERE, "profiles"), os.path.join(RES, "profiles")):
        if os.path.isdir(d) and d not in out: out.append(d)
    return out

def safe_name(name):
    """Profile/file name without characters Windows forbids."""
    n = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", str(name)).strip(" .")
    return n or "Profil"

def write_json(path, d):
    """Writes JSON through a temporary file, so an interrupted write never leaves half a profile behind."""
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = path+".tmp"
    with open(tmp, "w", encoding="utf-8") as fh: json.dump(d, fh, indent=1)
    os.replace(tmp, path); return path

def is_builtin(name):
    """Built-in profile? Windows ignores upper/lower case in file names, so the check does too."""
    return str(name).casefold() in {b.casefold() for b in BUILTIN}

class OutputNames(set):
    """File and folder names one export already uses. Names that exist on the disk count as used too, so that a new export never
    replaces an older one – unless overwrite is set (the person was asked)."""
    def __init__(self, overwrite=False): super().__init__(); self.overwrite = bool(overwrite)

def _blocked(path, taken):
    """Exists already and must not be replaced? (An empty folder is free.)"""
    if getattr(taken, "overwrite", False) or not os.path.exists(path): return False
    try: return not os.path.isdir(path) or bool(os.listdir(path))
    except OSError: return True

def _protocol_of(path, names):
    """Is this protocol only about these titles? Then an export that replaces their files may replace it as well."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as fh: old = {r[0] for r in list(csv.reader(fh, delimiter=";"))[1:] if r}
        return old <= set(names)
    except (OSError, ValueError, csv.Error): return False

def write_csv_protocol(path, header, rows, log=print, taken=None):
    """Writes the CSV protocol of an export (first column: title) and logs where it is. An older protocol stays and the new one gets a number;
    when overwriting, one that only lists the titles of this export is replaced. Excel locks an open file – then a number is used too.
    The audio files are finished at this point, so a failure is only reported. Returns the path or None."""
    base, ext = os.path.splitext(path); names = {str(r[0]) for r in rows}
    for i in range(1, 1000):
        p = path if i == 1 else "%s (%d)%s" % (base, i, ext)
        if os.path.exists(p) and not (getattr(taken, "overwrite", False) and _protocol_of(p, names)): continue
        try:
            with open(p, "w", newline="", encoding="utf-8-sig") as fh: w = csv.writer(fh, delimiter=";"); w.writerow(header); w.writerows(rows)      # BOM, damit Excel Umlaute richtig zeigt
            log("Protokoll: %s" % p); return p
        except PermissionError as e:
            if not os.path.exists(p): err = e; break             # not the file, the folder
        except OSError as e: err = e; break
    else: err = None
    log("Das Protokoll kann nicht gespeichert werden, die Audiodateien sind fertig. %s" % (os_reason(err) if err else "")); return None

def num(v, fmt="%.1f"):
    """Number for the CSV protocols, which use semicolons: with decimal comma (a German Excel reads 5.2 as 5 February)."""
    return (fmt % v).replace(".", ",")

def files_in(folder, endings):
    """Files of a folder with one of the endings, sorted. (No glob: it would read brackets in the folder name as a pattern.)"""
    try:
        with os.scandir(folder) as it: return sorted(f.path for f in it if not f.name.startswith(".") and f.name.lower().endswith(endings) and f.is_file())
    except OSError: return []

def audio_files_in(folder): return files_in(folder, AUDIO_EXT)

# ============================================================== basics
def db(x): return 20*np.log10(max(float(x), 1e-12))

def hpf(x, sr, f, order=2):
    sos = signal.butter(order, f, "highpass", fs=sr, output="sos"); return signal.sosfiltfilt(sos, x, axis=0)

def ms(x): return (x[:, 0]+x[:, 1])/2, (x[:, 0]-x[:, 1])/2
def lr(M, S): return np.stack([M+S, M-S], axis=1)

def true_peak(x, sr, osf=4):
    up = signal.resample_poly(x, osf, 1, axis=0) if osf > 1 else x
    return float(np.max(np.abs(up)))

def integrated(x, sr):
    if pyln is None: raise RuntimeError("pyloudnorm fehlt: pip install pyloudnorm")
    if len(x) < int(0.5*sr): return -100.0
    v = pyln.Meter(sr).integrated_loudness(x); return float(v) if np.isfinite(v) else -100.0

def k_short_term(x, sr, win=3.0, hop=0.1):
    meter = pyln.Meter(sr); y = x.copy()
    for f in meter._filters.values(): y = f.apply_filter(y)
    sq = (y**2).sum(axis=1); cs = np.concatenate([[0.0], np.cumsum(sq)])
    W = int(win*sr); H = int(hop*sr); starts = np.arange(0, max(1, len(sq)-W), H)
    msq = (cs[np.minimum(starts+W, len(sq))]-cs[starts])/W
    return starts/sr+win/2, -0.691+10*np.log10(np.maximum(msq, 1e-20))

def lra(x, sr):
    """Loudness Range nach EBU Tech 3342 (Kurzzeit 3 s, absolutes Gate −70, relatives −20 LU, 10.–95. Perzentil)."""
    t, st = k_short_term(x, sr); v = st[st > -70]
    if len(v) < 2: return 0.0
    rel = 10*np.log10(np.mean(10**(v/10)))-20; v = v[v > rel]
    return float(np.percentile(v, 95)-np.percentile(v, 10)) if len(v) > 1 else 0.0

def correlation(x):
    a, b = x[:, 0], x[:, 1]
    if np.std(a) < 1e-9 or np.std(b) < 1e-9: return 1.0
    return float(np.corrcoef(a, b)[0, 1])

def width_db(x, sr, f=200):
    M, S = ms(x); Sh = hpf(S[:, None], sr, f)[:, 0]; Mh = hpf(M[:, None], sr, f)[:, 0]
    return float(10*np.log10((np.mean(Sh**2)+1e-20)/(np.mean(Mh**2)+1e-20)))

def width_text(w):
    """Width for the display. Without a side signal it is no useful number (−170 dB), the track is mono."""
    return "mono" if w < -60 else "%.1f dB" % w

def widen(x, sr, f, gain_db):
    M, S = ms(x); Sh = hpf(S[:, None], sr, f)[:, 0]; return lr(M, S+Sh*(10**(gain_db/20)-1))

def bass_mono(x, sr, f=150):
    M, S = ms(x); return lr(M, hpf(S[:, None], sr, f, 4)[:, 0])

def smooth_spectrum(x, sr):
    """1/3-octave gaussian-smoothed Welch spectrum on the FL grid, normalised to its 200 Hz - 4 kHz mean.
    Grid points above the file's Nyquist frequency repeat the last valid value. The resolution is the same at every sample rate."""
    f, P = signal.welch(_one_channel(x) if x.shape[1] == 2 else x.mean(axis=1), sr, nperseg=min(8192*2**max(0, round(math.log2(sr/44100))), len(x))); Pdb = 10*np.log10(P+1e-20)
    lf = np.log2(np.maximum(f, 1)); out = np.empty(len(FL)); ok = FL < 0.95*sr/2
    for i, fc in enumerate(FL):
        if not ok[i]: out[i] = out[i-1]; continue
        w = np.exp(-0.5*((lf-np.log2(fc))/(1/6))**2); w[f < 20] = 0; out[i] = np.sum(w*Pdb)/(np.sum(w)+1e-20)
    return out-np.mean(out[(FL >= 200) & (FL <= 4000)])

def fir_eq(x, sr, corr_db):
    """Linear-phase FIR from a correction curve on the FL grid (dB). Works at any sample rate:
    grid points at or above Nyquist are dropped, the filter length grows with the sample rate."""
    nyq = sr/2; keep = FL < 0.97*nyq; f = FL[keep]; g = corr_db[keep]
    taps = max(4095, int(2**math.ceil(math.log2(sr/11.0)))-1)
    fir = signal.firwin2(taps, np.concatenate([[0], f, [nyq]]), 10**(np.concatenate([[g[0]], g, [0]])/20), fs=sr)
    return np.stack([signal.fftconvolve(x[:, c], fir, mode="same") for c in range(x.shape[1])], axis=1)

# ============================================================== audio I/O
def finite(x):
    """Without the broken samples (nan, infinite) of some float files – a single one would silence everything that is calculated from it."""
    return x if np.isfinite(x).all() else np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)

def to_stereo(x):
    """Any number of channels to two. Surround (WAV order L R C LFE Ls Rs …) is mixed down after ITU-R BS.775: centre and surrounds
    3 dB lower, without the LFE channel."""
    c = x.shape[1]
    if c == 2: return x
    if c == 1: return np.repeat(x, 2, axis=1)
    both, pairs = {3: ([2], []), 4: ([], [(2, 3)]), 5: ([2], [(3, 4)]), 6: ([2], [(4, 5)]), 7: ([2, 4], [(5, 6)]), 8: ([2], [(4, 5), (6, 7)])}.get(c, ([], []))
    y = x[:, :2].copy(); h = math.sqrt(0.5)
    for k in both: y += h*x[:, k:k+1]
    for a, b in pairs: y[:, 0] += h*x[:, a]; y[:, 1] += h*x[:, b]
    return y

def channel_text(n):
    """Channels of a file as shown in the lists."""
    return "mono" if n == 1 else "stereo" if n == 2 else "%d Kanäle" % n

def unreadable(path, e):
    """Error for a file that cannot be read, in plain words."""
    if not os.path.isfile(path): return RuntimeError("Datei ist nicht mehr da (verschoben, umbenannt oder gelöscht).")
    return RuntimeError("Datei kann nicht gelesen werden: beschädigt oder kein unterstütztes Audioformat." if "ormat" in str(e) else "Datei kann nicht gelesen werden (%s)." % str(e).rsplit("': ", 1)[-1].rstrip("."))

def load_audio(path, min_seconds=MIN_SECONDS, allow_silent=False, log=None):
    """Reads any soundfile format as float64 stereo. Returns (x, sr, was_mono). Rejects too short or (unless allowed) silent files."""
    try:
        x, sr = sf.read(path, dtype="float64", always_2d=True)
    except Exception as e: raise unreadable(path, e) from e
    mono = x.shape[1] == 1
    if x.shape[1] > 2 and log: log("  %s: %d Kanäle → auf Stereo heruntergemischt" % (os.path.basename(path), x.shape[1]))
    x = to_stereo(x)
    if not len(x): raise RuntimeError("Datei enthält kein Audio.")
    if len(x) < int(min_seconds*sr): raise RuntimeError("Datei ist zu kurz (mindestens %s s nötig)." % ("%g" % min_seconds).replace(".", ","))
    x = finite(x)
    if not allow_silent:                # raising the level of such a file would only bring up noise
        pk = float(np.max(np.abs(x)))
        if pk < 1e-3: raise RuntimeError("Datei ist stumm." if pk < 1e-6 else "Datei ist fast stumm (Spitze %.0f dBFS)." % db(pk))
    return x, sr, mono

def os_reason(e):
    """Why a folder or file cannot be used, in plain words."""
    if isinstance(e, PermissionError): return "Dafür fehlt die Berechtigung, oder ein anderes Programm hält die Datei offen."
    if isinstance(e, (FileExistsError, NotADirectoryError)): return "Unter diesem Namen gibt es schon eine Datei."
    if isinstance(e, FileNotFoundError): return "Das Laufwerk oder der übergeordnete Ordner ist nicht da."
    if getattr(e, "errno", None) == 28 or getattr(e, "winerror", None) in (39, 112): return "Auf dem Laufwerk ist kein Platz mehr."
    return str(e)

def path_too_long(path):
    """Windows only opens names of up to 259 characters unless long paths are switched on. Returns the message or None."""
    if sys.platform != "win32" or len(os.path.abspath(path)) < 255: return None           # 5 less: the file is first written as '….part'
    try:
        import ctypes
        if ctypes.WinDLL("ntdll").RtlAreLongPathsEnabled(): return None
    except (OSError, AttributeError): pass
    return "Der Name ist mit allen Ordnern zu lang (%d Zeichen, Windows erlaubt 259): „%s“. Bitte einen Ausgabeordner mit kürzerem Pfad wählen." % (len(os.path.abspath(path)), os.path.basename(path))

def prepare_folder(d):
    """Creates an output folder and tries to write there – before a long calculation, not after it."""
    try:
        os.makedirs(d, exist_ok=True); t = os.path.join(d, ".mixsmith-%d.tmp" % os.getpid())
        with open(t, "wb"): pass
        os.remove(t)
    except OSError as e: raise RuntimeError("In den Ausgabeordner „%s“ kann nicht gespeichert werden. %s" % (d, os_reason(e))) from e

def is_locked(path):
    """Existing file that cannot be replaced, because another program has it open or it is write-protected?"""
    if os.path.isdir(path): return any(is_locked(os.path.join(path, n)) for n in os.listdir(path) if os.path.isfile(os.path.join(path, n)))
    if not os.path.isfile(path): return False
    try:
        with open(path, "r+b"): pass
        os.rename(path, path); return False            # Windows: also fails if a player has the file open
    except OSError: return True

def log_leftovers(folder, written, log=print):
    """After overwriting: names the files of an earlier export that stay in the folder (other tracks or groups were chosen then)."""
    new = {_norm(p) for p in written}; old = [n for n in sorted(os.listdir(folder)) if n.lower().endswith(".wav") and _norm(os.path.join(folder, n)) not in new] if os.path.isdir(folder) else []
    if old: log("  Aus einem früheren Export %s noch in „%s“: %s" % ("liegt" if len(old) == 1 else "liegen", os.path.basename(folder), ", ".join(old[:6])+(" …" if len(old) > 6 else "")))

WRITING = set()               # files being written right now: closing the window waits for them
CLOSING = False               # the window is being closed: no new file is started

def write_audio(path, y, sr, bits=24, log=None):
    """Writes a WAV file and returns its path. The file only gets its name when it is complete: an interrupted export leaves no half song and
    a file that is to be replaced stays until then. If that one is open in another program, the new file gets a number."""
    if int(bits) == 32: sub = "FLOAT"                 # 32-bit float keeps peaks above 0 dBFS (e.g. stems of loud masters)
    else:
        y = np.clip(y, -1, 1); sub = "PCM_24"
        if int(bits) == 16: rng = np.random.default_rng(1); y = np.clip(y+(rng.random(y.shape)-rng.random(y.shape))/32768.0, -1, 1); sub = "PCM_16"   # TPDF ±1 LSB
    if CLOSING: raise Cancelled()
    if path_too_long(path): raise RuntimeError(path_too_long(path))
    tmp = path+".part"; WRITING.add(tmp)
    try:
        sf.write(tmp, y, sr, subtype=sub, format="WAV"); base, ext = os.path.splitext(path); i = 1
        while True:
            try: os.replace(tmp, path); return path
            except PermissionError:
                if i == 1 and log: log("  „%s“ ist in einem anderen Programm geöffnet, das Ergebnis bekommt deshalb eine Nummer." % os.path.basename(path))
                i += 1
                while os.path.exists("%s (%d)%s" % (base, i, ext)): i += 1
                if i > 999: raise
                path = "%s (%d)%s" % (base, i, ext)
    except Exception as e:
        try: os.remove(tmp)
        except OSError: pass
        raise RuntimeError("„%s“ kann nicht gespeichert werden. %s" % (os.path.basename(path), os_reason(e) if isinstance(e, OSError) else "Ist auf dem Laufwerk noch Platz? (%s)" % e)) from e
    finally: WRITING.discard(tmp)

def _norm(p): return os.path.normcase(os.path.abspath(p))

def unique_dir(path, taken=None, avoid=()):
    """Folder name that is free: not used by another song of the same export (taken), not by an earlier one and none of avoid: 'Song', then 'Song (2)' …"""
    taken = taken if taken is not None else OutputNames(); cand = path; i = 2
    while _norm(cand) in taken or _norm(cand) in avoid or os.path.isfile(cand) or _blocked(cand, taken): cand = "%s (%d)" % (path, i); i += 1
    taken.add(_norm(cand)); return cand

def output_path(out_dir, src, taken=None, suffix="", protect=(), tag="Master", src_is_input=True):
    """Output file that destroys nothing: never the source file itself nor any other source file of the batch (protect), never
    twice the same name in one export and no file of an earlier export (taken, see OutputNames). src_is_input=False: src only gives the wanted name."""
    base = os.path.splitext(os.path.basename(src))[0]+suffix; taken = taken if taken is not None else OutputNames()
    guard = ({_norm(src)} if src_is_input else set()) | {_norm(p) for p in protect}
    path = lambda name: os.path.join(out_dir, name+".wav")
    used = lambda p: _norm(p) in guard or _norm(p) in taken
    if used(path(base)): base = "%s (%s)" % (base, tag)
    cand = path(base); i = 2
    while used(cand) or _blocked(cand, taken): cand = path("%s (%d)" % (base, i)); i += 1
    taken.add(_norm(cand)); return cand

def envelope_preview(x, points=1200):
    """Min/max pairs for waveform drawing."""
    m = x.mean(axis=1); n = len(m); step = max(1, n//points); k = n//step
    b = m[:k*step].reshape(k, step); return np.stack([b.min(axis=1), b.max(axis=1)], axis=1).astype(np.float32)

def analyse(x, sr):
    return dict(lufs=integrated(x, sr), tp=db(true_peak(x, sr)), lra=lra(x, sr), width=width_db(x, sr), corr=correlation(x),
                clips=clip_runs(x), spec=smooth_spectrum(x, sr), dur=len(x)/sr, sr=sr)

# ============================================================== restoration
def _flat_tops(v, level=0.98, tol=4e-5, edge=2.4e-4, min_len=3):
    """Clipped places of one channel: at least min_len practically equal samples at the top of the wave with a sharp bend on both
    sides. A loud but intact wave is round at the top, so it is never mistaken for clipping – not even above 0 dBFS (float files).
    Returns (starts, ends)."""
    n = len(v); none = np.zeros(0, np.int64); a = np.abs(v); hot = a >= level
    if n < min_len+2 or not hot.any(): return none, none
    same = hot[:-1] & hot[1:] & (np.abs(np.diff(v)) <= tol)
    d = np.diff(np.concatenate([[0], same.astype(np.int8), [0]])); s = np.where(d == 1)[0]; e = np.where(d == -1)[0]+1
    k = e-s >= min_len; s, e = s[k], e[k]
    k = ((s == 0) | (a[s]-a[np.maximum(s-1, 0)] >= edge)) & ((e == n) | (a[e-1]-a[np.minimum(e, n-1)] >= edge))
    return s[k], e[k]

def declip(x, K=8, over=2.0):
    """Rebuilds clipped peaks from the samples around them (cubic spline), at most 6 dB (over) above the clipping level. Everything else stays untouched."""
    y = x.copy(); fixed = 0; n = len(x)
    for ch in range(x.shape[1]):
        starts, ends = _flat_tops(x[:, ch]); m = np.zeros(n, bool)
        for s, e in zip(starts, ends): m[s:e] = True
        for s, e in zip(starts, ends):
            idx = np.concatenate([np.arange(max(0, s-K), s), np.arange(e, min(n, e+K))]); idx = idx[~m[idx]]
            if len(idx) < 4 or (idx < s).sum() < 2 or (idx >= e).sum() < 2: continue
            v = interpolate.CubicSpline(idx, x[idx, ch])(np.arange(s, e)); sgn = float(np.sign(x[s, ch])) or 1.0; top = float(np.abs(x[s:e, ch]).max())
            mag = np.maximum(sgn*v, top); y[s:e, ch] = sgn*top*(1+(over-1)*np.tanh((mag/top-1)/(over-1))); fixed += 1
    return y, fixed

def clip_runs(x):
    """Number of clipped places in all channels."""
    return int(sum(len(_flat_tops(x[:, ch])[0]) for ch in range(x.shape[1])))

# ============================================================== dynamics
@njit
def _smooth(t, a_att, a_rel):
    g = np.zeros_like(t); prev = 0.0
    for i in range(len(t)):
        a = a_att if t[i] > prev else a_rel; prev = prev+(t[i]-prev)*a; g[i] = prev
    return g

def _block_db(x, hop):
    n = len(x)//hop; return 10*np.log10((x[:n*hop]**2).reshape(n, hop, -1).mean(axis=(1, 2))+1e-14), n

def dyn_band(x, sr, lo, hi, ratio=2.0, max_db=3.0, hop=64, pct=80):
    """Reduces [lo,hi] only when that band exceeds its typical loud level (de-harsh / de-ess style)."""
    sos = signal.butter(2, [lo, min(hi, 0.45*sr)], "bandpass", fs=sr, output="sos"); b = signal.sosfiltfilt(sos, x, axis=0)
    be, n = _block_db(b, hop); loud = _block_db(x, hop)[0] > -40
    if loud.sum() < 10: return x
    thr = np.percentile(be[loud], pct); t = np.minimum(np.maximum(be-thr, 0)*(1-1/ratio), max_db)
    fc = sr/hop; g = _smooth(t, 1-math.exp(-1/(0.005*fc)), 1-math.exp(-1/(0.150*fc)))
    G = np.interp(np.arange(len(x)), np.arange(n)*hop+hop/2, g)
    return x-b*(1-10**(-G/20))[:, None]

def gated_rms_db(x, sr, hop=None):
    """RMS level of the audible part only (blocks within 30 dB of the loudest), so pauses do not lower it."""
    hop = hop or max(64, int(0.05*sr)); e, n = _block_db(x, hop)
    if n == 0: return -120.0
    loud = e > e.max()-30
    return float(10*np.log10(np.mean(10**(e[loud]/10))+1e-20))

def compress_gain(x, sr, thr_db, ratio, att=0.010, rel=0.150, hop=32, knee_db=6.0):
    """Gain curve (linear, per sample) of a stereo-linked feed-forward compressor with soft knee, and its maximum reduction in dB."""
    n = len(x)//hop
    if n < 2: return np.ones(len(x)), 0.0
    e = 10*np.log10((x[:n*hop]**2).reshape(n, hop, -1).mean(axis=(1, 2))+1e-18)
    over = e-thr_db; k = knee_db/2
    t = np.where(over <= -k, 0.0, np.where(over >= k, over*(1-1/ratio), (1-1/ratio)*(over+k)**2/(4*k)))
    fc = sr/hop; g = _smooth(t, 1-math.exp(-1/(att*fc)), 1-math.exp(-1/(rel*fc)))
    return 10**(-np.interp(np.arange(len(x)), np.arange(n)*hop+hop/2, g)/20), float(g.max())

def compress(x, sr, thr_db, ratio, att=0.010, rel=0.150, hop=32, knee_db=6.0):
    """Stereo-linked feed-forward compressor with soft knee (gain computed on block RMS, applied smoothly)."""
    g, gr = compress_gain(x, sr, thr_db, ratio, att, rel, hop, knee_db)
    return x*g[:, None], gr

def match_crest(x, sr, target_db, tol=0.5, hop=16):
    """Gain curve (linear, per sample) that lowers the crest factor of x to target_db, and what was done: dict(ratio, gr, peaks).
    Two ways, the gentler one first: levelling compression above the average level, and – when the peaks are what sticks out (drums, plucked
    strings) – a peak compressor with 2 ms look-ahead. The setting that comes closest wins; (None, {}) if nothing gets closer."""
    c0 = crest_db(x, sr); n = len(x)//hop
    if n < 8 or c0 <= target_db+tol: return None, {}
    b = x[:n*hop].reshape(n, hop, -1); pk = np.abs(b).max(axis=(1, 2)); en = (b*b).sum(axis=(1, 2)); pk_db = 20*np.log10(pk+1e-9); fc = sr/hop
    m = max(1, min(n, int(round(0.05*sr/hop)))); k = n//m
    def crest(g):                                                                                       # like crest_db, but on blocks: fast enough to try many settings
        e = (en*g*g)[:k*m].reshape(k, m).sum(axis=1)/(m*hop*x.shape[1]); return 20*np.log10(np.max(pk*g)+1e-12)-10*np.log10(np.mean(e[e > e.max()*1e-3])+1e-24)
    best = [c0-target_db, None, {}]; rms = gated_rms_db(x, sr)
    def try_(g, **info):
        c = crest(g); d = abs(c-target_db)
        if d < best[0]-0.1: best[:] = [d, g, info]
        return c
    for ratio in (1.5, 2.0, 3.0, 4.0, 6.0, 8.0):
        g, gr = compress_gain(x, sr, rms+2.0, ratio)
        if try_(g[hop//2::hop][:n], ratio=ratio, gr=gr, peaks=False) <= target_db+tol: break
    if best[0] > tol+0.1:
        L = max(1, int(0.002*fc)); decay = np.arange(n)/(0.080*fc); top = float(pk_db.max())
        def peaks(thr, ratio):
            over = pk_db-thr; t = np.where(over <= -2, 0.0, np.where(over >= 2, over*(1-1/ratio), (1-1/ratio)*(over+2)**2/8))          # soft knee 4 dB
            t = ndimage.maximum_filter1d(t, 2*L+1); r = np.exp(np.maximum.accumulate(np.log(t+1e-12)+decay)-decay)                     # holds over the look-ahead, releases in 80 ms
            return 10**(-ndimage.uniform_filter1d(r, 2*L+1)/20), float(r.max())
        for ratio in (4.0, 8.0):
            hi, lo = top, None
            for thr in np.arange(top-2.5, rms-2.0, -2.5):
                g, gr = peaks(thr, ratio)
                if try_(g, ratio=ratio, gr=gr, peaks=True) <= target_db: lo = thr; break
                hi = thr
            for _ in range(4 if lo is not None else 0):
                mid = (hi+lo)/2; g, gr = peaks(mid, ratio); c = try_(g, ratio=ratio, gr=gr, peaks=True)
                if abs(c-target_db) < 0.3: break
                if c > target_db: hi = mid
                else: lo = mid
            if best[0] <= tol: break
    if best[1] is None: return None, {}
    g = np.interp(np.arange(len(x)), np.arange(n)*hop+hop/2, best[1])
    return (g, best[2]) if abs(crest_db(x*g[:, None], sr)-target_db) < c0-target_db else (None, {})

def describe_dynamics(info):
    """'1:3', 'Spitzen 1:4' or '–', with the largest gain reduction."""
    if not info.get("gr"): return "–"
    return "%s1:%g bis %.1f dB" % ("Spitzen " if info.get("peaks") else "", info["ratio"], info["gr"])

def glue(x, sr, amount):
    """Gentle bus compression ('glue'): 1.4:1 … 2.5:1, 30 ms attack, 200 ms release, threshold below the loud level.
    amount 0..1; about 1-3 dB gain reduction on loud passages."""
    if amount <= 0.01: return x, 0.0
    hop = max(64, int(0.05*sr)); e, n = _block_db(x, hop); loud = e[e > e.max()-20]
    thr = float(np.percentile(loud, 70))-1.0-3.0*amount
    return compress(x, sr, thr, 1.4+1.1*amount, att=0.030, rel=0.200, hop=64, knee_db=8.0)

def soft_clip(x, thr, knee=0.7, osf=4):
    """Oversampled soft clipper: linear up to knee*thr, then a tanh curve that approaches thr."""
    up = signal.resample_poly(x, osf, 1, axis=0) if osf > 1 else x
    a = np.abs(up); k = knee*thr; over = a > k
    if over.any():
        up = up.copy(); up[over] = np.sign(up[over])*(k+(thr-k)*np.tanh((a[over]-k)/(thr-k)))
    y = signal.resample_poly(up, 1, osf, axis=0) if osf > 1 else up
    return y[:len(x)]

@njit
def _release(g_att, a_rel):
    g = np.empty_like(g_att); prev = 1.0
    for i in range(len(g_att)):
        up = prev+(1.0-prev)*a_rel; prev = g_att[i] if g_att[i] < up else up; g[i] = prev
    return g

def limiter(x, sr, ceiling_db, osf=4, lookahead_ms=2.0, hold_ms=1.0, release_ms=120.0, D=32):
    """Look-ahead limiter with oversampling. 10 ms of silence are added at both ends, so that a file that starts directly on a hit is reduced in time as well."""
    N = len(x); edge = int(0.01*sr); x = np.pad(x, ((edge, edge), (0, 0)))
    xo = signal.resample_poly(x, osf, 1, axis=0) if osf > 1 else x; fso = sr*osf
    n = len(xo); nb = int(math.ceil(n/D)); pad = nb*D-n
    xp = np.concatenate([xo, np.zeros((pad, xo.shape[1]))]) if pad else xo
    p = np.abs(xp).reshape(nb, D, -1).max(axis=(1, 2)); ceil = 10**(ceiling_db/20)
    g_req = np.minimum(1.0, ceil/np.maximum(p, 1e-9))
    L = max(1, int(math.ceil(lookahead_ms/1000*fso/D))); H = max(0, int(math.ceil(hold_ms/1000*fso/D)))
    g_min = np.lib.stride_tricks.sliding_window_view(np.concatenate([g_req, np.ones(L+H)]), L+H).min(axis=1)[:nb]
    g_att = np.convolve(np.concatenate([np.ones(L-1), g_min]), np.ones(L)/L, mode="valid")[:nb]
    g = _release(g_att, 1-math.exp(-D/(fso*release_ms/1000)))
    e = np.minimum(np.append(g[0], g), np.append(g, g[-1])); r = np.arange(D)/D          # a straight line within each block, never above its value: steps would crackle on deep tones
    yo = np.clip(xo*(e[:-1, None]*(1-r)+e[1:, None]*r).ravel()[:n][:, None], -ceil, ceil)
    y = signal.resample_poly(yo, 1, osf, axis=0) if osf > 1 else yo
    return y[edge:edge+N], float(-20*np.log10(max(g.min(), 1e-9)))

def shelf(x, sr, f0, gain_db, kind="low", Q=0.7071):
    """RBJ shelving filter, zero-phase (applied forward+backward with half the gain each pass)."""
    if abs(gain_db) < 0.05 or f0 >= 0.45*sr: return x
    A = 10**((gain_db/2)/40); w0 = 2*np.pi*f0/sr; a = np.sin(w0)/(2*Q); c = np.cos(w0); s2 = 2*np.sqrt(A)*a
    if kind == "low":
        b = [A*((A+1)-(A-1)*c+s2), 2*A*((A-1)-(A+1)*c), A*((A+1)-(A-1)*c-s2)]; d = [(A+1)+(A-1)*c+s2, -2*((A-1)+(A+1)*c), (A+1)+(A-1)*c-s2]
    else:
        b = [A*((A+1)+(A-1)*c+s2), -2*A*((A-1)+(A+1)*c), A*((A+1)+(A-1)*c-s2)]; d = [(A+1)-(A-1)*c+s2, 2*((A-1)-(A+1)*c), (A+1)-(A-1)*c-s2]
    sos = signal.tf2sos(np.array(b)/d[0], np.array(d)/d[0]); return signal.sosfiltfilt(sos, x, axis=0)

# ============================================================== profiles
def learn_profile(folder, name, log=print, progress=None, cancel=None):
    name = safe_name(name)
    if is_builtin(name): raise RuntimeError(f"„{name}“ ist ein Standardprofil und kann nicht überschrieben werden. Bitte einen anderen Namen wählen.")
    files = audio_files_in(folder) if isinstance(folder, str) else list(folder)
    if not files: raise RuntimeError("Keine Audiodateien im Referenzordner.")
    rows = []; why = []
    for i, p in enumerate(files):
        if cancel is not None and cancel.is_set(): raise Cancelled()
        if progress: progress(i/len(files))
        try: x, sr, _ = load_audio(p, min_seconds=5)
        except RuntimeError as e: why.append((os.path.basename(p), str(e))); log(f"  {os.path.basename(p)} übersprungen: {e}"); continue
        log(os.path.splitext(os.path.basename(p))[0])
        r = dict(lufs=integrated(x, sr), tp=db(true_peak(x, sr)), lra=lra(x, sr), width=width_db(x, sr), spec=smooth_spectrum(x, sr))
        rows.append(r); log(f"  {r['lufs']:.1f} LUFS, TP {r['tp']:+.2f} dBTP, LRA {r['lra']:.1f}, Breite {width_text(r['width'])}")
    if not rows: raise none_usable(why)
    log_skipped(why, len(files), log)
    if cancel is not None and cancel.is_set(): raise Cancelled()          # cancelled during the last file: do not save (or replace) anything
    prof = dict(name=name, source=folder if isinstance(folder, str) else "Dateiliste", n=len(rows),
                lufs=float(np.median([r["lufs"] for r in rows])), tp=float(np.median([r["tp"] for r in rows])),
                lra=float(np.median([r["lra"] for r in rows])), width=float(np.median([r["width"] for r in rows])),
                f=FL.tolist(), spec=np.median(np.array([r["spec"] for r in rows]), axis=0).tolist(),
                peak_mode="sample" if np.median([r["tp"] for r in rows]) > -0.3 else "true")
    out = save_profile(prof)
    log(f"Profil gespeichert: {out}  ({prof['lufs']:.1f} LUFS, Breite {prof['width']:.1f} dB, Peak-Modus {prof['peak_mode']})")
    return prof

def save_profile(prof):
    """Writes a mastering profile (dict with name, lufs, tp, lra, width, spec on the FL grid, peak_mode) to the user folder."""
    name = safe_name(prof["name"])
    if is_builtin(name): raise RuntimeError(f"„{name}“ ist ein Standardprofil und kann nicht überschrieben werden.")
    return write_json(os.path.join(USER_PROFILE_DIR, name+".json"), dict(prof, name=name, spec=np.asarray(prof["spec"]).tolist(), f=FL.tolist()))

def profile_path(name):
    for n in (name, RENAMED.get(name)):                # an own profile with an old built-in name wins over the renamed built-in one
        for d in (builtin_profile_dirs() if is_builtin(n) else [USER_PROFILE_DIR]+builtin_profile_dirs()) if n else ():
            p = os.path.join(d, n+".json")
            if os.path.exists(p): return p
    return None

def list_profiles():
    names = {}
    for d in builtin_profile_dirs()+[USER_PROFILE_DIR]:
        for p in files_in(d, ".json"): n = os.path.splitext(os.path.basename(p))[0]; names.setdefault(n.casefold(), n)
    return sorted(names.values(), key=lambda n: (n not in BUILTIN, n.lower()))

def read_profile(path, name, check):
    """JSON of a profile; check(d) tests and converts it. A damaged or incomplete file gives a clear message."""
    try:
        with open(path, encoding="utf-8") as fh: d = json.load(fh)
        check(d); return d
    except Exception as e: raise RuntimeError("Das Profil „%s“ ist %s. Bitte löschen und neu anlernen." % (name, "nicht lesbar" if isinstance(e, (OSError, UnicodeError)) else "beschädigt (Datei unvollständig)" if isinstance(e, json.JSONDecodeError) else "beschädigt (Werte fehlen oder sind ungültig)")) from e

def check_values(d, *keys):
    """The given values must be numbers and the spectrum a curve on the FL grid."""
    for k in keys:
        d[k] = float(d[k])
        if not math.isfinite(d[k]): raise ValueError(k)
    d["spec"] = np.array(d["spec"], dtype=float)
    if d["spec"].shape != FL.shape or not np.isfinite(d["spec"]).all(): raise ValueError("spec")

FX_NEEDS = {"tremolo": ("rate_hz", "depth_db"), "modulation": ("rate_hz", "depth_ms", "centre_ms"), "delay": ("time_s", "level"), "reverb": ("rt60_s", "wet")}
def clean_effects(fx):
    """Effects of a profile as they can be used: known ones with all the numbers they need, the optional ones filled in."""
    out = {}
    for k, v in (fx if isinstance(fx, dict) else {}).items():
        if k not in FX_NEEDS or not isinstance(v, dict): continue
        num = {a: float(b) for a, b in v.items() if is_number(b)}
        if any(a not in num for a in FX_NEEDS[k]) or (k == "delay" and not 0 < num["time_s"] < 10): continue
        out[k] = {**{a: b for a, b in FX_OPTIONAL.get(k, {}).items()}, **{a: b for a, b in v.items() if a in ("method", "kind", "note") and isinstance(b, str)}, **num, "confidence": num.get("confidence", 0.0)}
        if out[k].get("note") and "tempo" not in num: del out[k]["note"]
    return out
FX_OPTIONAL = {"modulation": dict(kind="Chorus", feedback=0.0), "delay": dict(feedback=0.0)}

def is_number(v): return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
def check_names(d, name):
    """Name, number and list of the references – only for display, so a damaged entry does not make the profile useless."""
    d["name"] = name; d["n"] = int(d["n"]) if is_number(d.get("n")) else 1
    d["sources"] = [s for s in d["sources"] if isinstance(s, str)] if isinstance(d.get("sources"), list) else []

def load_profile(name):
    p = profile_path(name)
    if not p: raise RuntimeError("Profil „%s“ nicht gefunden." % name)
    def check(d):
        check_values(d, "lufs", "width"); check_names(d, os.path.splitext(os.path.basename(p))[0])
        if d.get("peak_mode") != "sample": d["peak_mode"] = "true"
    return read_profile(p, name, check)

def delete_profile(name):
    if is_builtin(name): raise RuntimeError(f"„{name}“ ist ein Standardprofil und bleibt erhalten.")
    p = os.path.join(USER_PROFILE_DIR, name+".json")
    if not os.path.exists(p): raise RuntimeError("Profil nicht gefunden (nur selbst angelernte Profile können gelöscht werden).")
    os.remove(p)

def load_settings():
    try:
        with open(os.path.join(USER_DIR, "settings.json"), encoding="utf-8") as fh: d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except Exception: return {}

def save_settings(d):
    write_json(os.path.join(USER_DIR, "settings.json"), d)

def _launch_cmd():
    if FROZEN: return [os.environ.get("APPIMAGE") or sys.executable]          # AppImage: the file itself, the unpacked folder is gone after the exit
    return [sys.executable, os.path.join(HERE, "mixsmith.py")]

def create_desktop_shortcut():
    """Windows: 'Mixsmith.lnk' on the desktop. Linux: .desktop entry in the menu and on the desktop. macOS: not needed (app bundle)."""
    if sys.platform == "darwin":
        raise RuntimeError("Unter macOS liegt das Programm als App im Programme-Ordner – einfach ins Dock ziehen.")
    if sys.platform.startswith("linux"):
        icon = res_path("logo.png") or ""
        if icon and FROZEN:                     # an AppImage unpacks into a temporary folder: keep an own copy of the icon
            os.makedirs(USER_DIR, exist_ok=True); icon = shutil.copy(icon, os.path.join(USER_DIR, "logo.png"))
        entry = "\n".join(["[Desktop Entry]", "Type=Application", "Name=" + APP_NAME, "Comment=Mixing, Mastering, Spur-Angleich und KI-Stems",
                           "Exec=" + " ".join('"%s"' % c for c in _launch_cmd()), "Icon=" + icon, "Terminal=false", "Categories=AudioVideo;Audio;", ""])
        apps = os.path.join(os.path.expanduser("~"), ".local", "share", "applications"); os.makedirs(apps, exist_ok=True)
        out = os.path.join(apps, "mixsmith.desktop")
        with open(out, "w", encoding="utf-8") as fh: fh.write(entry)
        os.chmod(out, 0o755)
        desk = os.path.join(os.path.expanduser("~"), "Desktop")
        try: desk = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=10).stdout.strip() or desk          # "Schreibtisch" on German systems
        except Exception: pass
        if os.path.isdir(desk) and not os.path.samefile(desk, os.path.expanduser("~")):
            d2 = os.path.join(desk, "mixsmith.desktop"); shutil.copy(out, d2); os.chmod(d2, 0o755); return d2
        return out
    desktop = os.path.join(os.environ.get("USERPROFILE", os.path.expanduser("~")), "Desktop")
    utf8 = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "        # otherwise umlauts in the user name arrive garbled
    try:   # the real desktop folder (can be redirected, e.g. to OneDrive)
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", utf8+"[Environment]::GetFolderPath('Desktop')"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 0 and os.path.isdir(r.stdout.strip()): desktop = r.stdout.strip()
    except Exception: pass
    lnk = os.path.join(desktop, APP_NAME + ".lnk")
    if FROZEN:
        target, args, workdir = sys.executable, "", os.path.dirname(sys.executable)
    else:
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe"); target = pyw if os.path.exists(pyw) else sys.executable
        args, workdir = '"%s"' % os.path.join(HERE, "mixsmith.py"), HERE
    icon = res_path("logo.ico") or target
    q = lambda v: "'" + str(v).replace("'", "''") + "'"
    ps = ("$s=(New-Object -COM WScript.Shell).CreateShortcut(%s); $s.TargetPath=%s; $s.Arguments=%s; $s.WorkingDirectory=%s; "
          "$s.IconLocation=%s; $s.Description=%s; $s.Save()") % (q(lnk), q(target), q(args), q(workdir), q(icon+",0"), q(APP_NAME))
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", utf8+ps], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not os.path.exists(lnk): raise RuntimeError(r.stderr.strip() or "Verknüpfung konnte nicht angelegt werden.")
    return lnk

# ============================================================== the mastering chain
PRESETS = {   # platform targets; None = keep the profile's value
    "profil":  dict(label="Wie Profil", lufs=None, peak_mode=None, ceiling=None),
    "stream":  dict(label="Spotify · YouTube · Tidal  (−14 LUFS, −1 dBTP)", lufs=-14.0, peak_mode="true", ceiling=-1.0),
    "apple":   dict(label="Apple Music  (−16 LUFS, −1 dBTP)", lufs=-16.0, peak_mode="true", ceiling=-1.0),
    "loud":    dict(label="Laut & streamingsicher  (−11 LUFS, −1 dBTP)", lufs=-11.0, peak_mode="true", ceiling=-1.0),
    "club":    dict(label="Club / DJ  (−9 LUFS, −0,3 dBTP)", lufs=-9.0, peak_mode="true", ceiling=-0.3),
    "cd":      dict(label="CD  (−10 LUFS, −0,3 dBTP)", lufs=-10.0, peak_mode="true", ceiling=-0.3),
}

DEFAULTS = dict(
    peak_mode=None,        # None = wie Profil, "sample" oder "true"
    ceiling_db=None,       # None = Standard je Modus (-0,1 dBFS / -1,0 dBTP)
    target_lufs=None,      # None = Profil
    strength=1.0, max_eq=9.0, eq_lo=35.0, eq_hi=16000.0,
    presence_full=4.0, presence_cap=7.0, deharsh_scale=0.5,
    low_shelf_db=0.0, high_shelf_db=0.0,
    bass_mono_hz=150.0, width_mode="profil", width_db_manual=0.0, width_max=4.0,
    do_declip=True, release_ms=120.0, out_bits=24,
    glue=0.0,              # 0..1 Bus-Kompression
    clip_db=1.0,           # dB, die der Soft-Clipper vor dem Limiter von den Spitzen nimmt (0 = aus)
    stem_gains=None,       # {"vocals": dB, "drums": dB, "bass": dB, "other": dB}
)

def rebalance(x, sr, stems, gains):
    """Mix + Σ(g-1)·stem: exact when all gains are 0 dB, separation errors only matter where a stem is changed."""
    y = x.copy()
    for k, g in (gains or {}).items():
        if abs(g) < 0.05 or k not in stems: continue
        s = stems[k]
        if len(s) < len(y): s = np.concatenate([s, np.zeros((len(y)-len(s), 2))])
        y += s[:len(y)]*(10**(g/20)-1)
    return y

def render_master(x, sr, prof, log=print, stems=None, progress=None, cancel=None, **kw):
    """The whole chain in memory. x: float64 (n,2). Returns (y, info)."""
    p = {**DEFAULTS, **kw}; info = dict(declip_runs=0, deharsh_db=0.0, glue_db=0.0, width_change=0.0)
    def step(frac):
        if cancel is not None and cancel.is_set(): raise Cancelled()
        if progress: progress(frac)
    step(0.02)
    # 1. restoration
    if p["do_declip"] and clip_runs(x) > 20:
        x, nfix = declip(x); info["declip_runs"] = nfix; log(f"  De-Clipping: {nfix} Läufe rekonstruiert")
    x = hpf(x, sr, 20)
    # 2. stem balance
    if stems and p["stem_gains"] and any(abs(v) >= 0.05 for v in p["stem_gains"].values()):
        x = rebalance(x, sr, stems, p["stem_gains"]); log("  Stem-Balance: " + ", ".join("%s %+.1f dB" % (STEM_DE.get(k, k), v) for k, v in p["stem_gains"].items() if abs(v) >= 0.05))
    step(0.15)
    # 3. spectral match with presence protection
    cur = smooth_spectrum(x, sr); corr = np.clip(p["strength"]*(prof["spec"]-cur), -p["max_eq"], p["max_eq"])
    pf, pc = p["presence_full"], max(p["presence_cap"], p["presence_full"])
    pres = (FL >= 2000) & (FL <= 8000); ex = corr[pres]; corr[pres] = np.where(ex > pf, np.minimum(pf+0.5*(ex-pf), pc), ex)
    hi = (FL > 8000) & (FL <= 10000); corr[hi] = np.minimum(corr[hi], pc)
    fade = np.clip(np.log2(FL/p["eq_lo"])*3+1, 0, 1)*np.clip(np.log2(p["eq_hi"]/FL)*3+1, 0, 1)    # 1/3-octave fade at the range edges
    corr = corr*fade
    x = fir_eq(x, sr, corr); info["eq_curve"] = corr; info["eq_min"], info["eq_max"] = float(corr.min()), float(corr.max())
    boost = float(np.mean(np.clip(corr[(FL >= 3000) & (FL <= 7000)], 0, None))); deharsh = float(np.clip(p["deharsh_scale"]*boost, 0, 4.0)); info["deharsh_db"] = deharsh
    if deharsh > 0.2:
        x = dyn_band(x, sr, 3000, 7000, 2.0, deharsh); log(f"  Präsenz-Anhebung Ø {boost:+.1f} dB → dynamische Absenkung 3–7 kHz bis {deharsh:.1f} dB")
    step(0.35)
    # 4. taste + stereo
    x = shelf(x, sr, 100, p["low_shelf_db"], "low"); x = shelf(x, sr, 10000, p["high_shelf_db"], "high")
    if p["bass_mono_hz"] > 0: x = bass_mono(x, sr, p["bass_mono_hz"])
    wd = 0.0
    if p["width_mode"] == "profil": wd = float(np.clip(prof["width"]-width_db(x, sr), -p["width_max"], p["width_max"]))
    elif p["width_mode"] == "manuell": wd = float(p["width_db_manual"])
    if abs(wd) > 0.05: x = widen(x, sr, 200, wd)
    info["width_change"] = wd
    step(0.45)
    # 5. glue, clipper, limiter, loudness
    if p["glue"] > 0.01:
        x, info["glue_db"] = glue(x, sr, p["glue"]); log(f"  Glue-Kompressor: bis {info['glue_db']:.1f} dB")
    target = prof["lufs"] if p["target_lufs"] is None else p["target_lufs"]
    mode = p["peak_mode"] or prof.get("peak_mode", "true")
    osf = 1 if mode == "sample" else 4
    ceiling = p["ceiling_db"] if p["ceiling_db"] is not None else (-0.1 if mode == "sample" else -1.0)
    ceil_lin = 10**(ceiling/20); gain = 10**((target-quiet_lufs(x, sr))/20); clip_db = max(0.0, float(p["clip_db"]))
    for it in range(4):
        z = x*gain
        if clip_db > 0.05:
            pk = float(np.max(np.abs(z))); thr = max(ceil_lin, pk*10**(-clip_db/20))
            if pk > thr: z = soft_clip(z, thr)
        y, gr = limiter(z, sr, ceiling, osf=osf, release_ms=p["release_ms"]); L = integrated(y, sr)
        step(0.5+0.1*it)
        if abs(L-target) < 0.15: break
        gain *= 10**((target-L)/20)
    if mode == "true":
        tpk = db(true_peak(y, sr))
        if tpk > ceiling+0.05: y *= 10**((ceiling-tpk)/20)
    y = np.clip(y, -1, 1); info.update(limiter_gr=gr, target=target, mode=mode, ceiling=ceiling); log_target(integrated(y, sr), target, log)
    step(0.95)
    return y, info

def log_target(L, target, log=print):
    """Says so when the peak limit does not allow the wanted loudness."""
    if L < target-0.5: log("  Die Ziel-Lautheit %.1f LUFS ist mit dieser Spitzen-Obergrenze nicht erreichbar, es sind %.1f LUFS." % (target, L))

def master_file(path, prof, out_dir, log=print, stems=None, taken=None, cancel=None, progress=None, protect=(), **kw):
    p = {**DEFAULTS, **kw}; t0 = time.time(); name = os.path.splitext(os.path.basename(path))[0]
    x, sr, _ = load_audio(path, log=log)
    before = dict(lufs=integrated(x, sr), tp=db(true_peak(x, sr)), clips=clip_runs(x), width=width_db(x, sr), corr=correlation(x))
    log(f"{name}: {before['lufs']:.1f} LUFS, TP {before['tp']:+.2f} dBTP, Clip-Läufe {before['clips']}")
    y, info = render_master(x, sr, prof, log=log, stems=stems, cancel=cancel, progress=progress, **p)
    os.makedirs(out_dir, exist_ok=True); out = output_path(out_dir, path, taken, protect=protect)
    out = write_audio(out, y, sr, p["out_bits"], log=log)
    after = dict(lufs=integrated(y, sr), tp=db(true_peak(y, sr)), width=width_db(y, sr), corr=correlation(y), lra=lra(y, sr))
    log(f"  → {after['lufs']:.1f} LUFS, TP {after['tp']:+.2f} dBTP, LRA {after['lra']:.1f}, Breite {width_text(after['width'])}, EQ {info['eq_min']:+.1f}..{info['eq_max']:+.1f} dB, Limiter max {info['limiter_gr']:.1f} dB  ({time.time()-t0:.0f} s)")
    return dict(name=name, out=out, before=before, after=after, **info)

def write_protocol(rows, out_dir, taken=None, log=print):
    wide = lambda w: "mono" if w < -60 else num(w); lines = []
    for r in rows:
        b, a = r["before"], r["after"]
        lines.append([r["name"], os.path.basename(r["out"]), num(b["lufs"], "%.2f"), num(a["lufs"], "%.2f"), num(b["tp"], "%.2f"), num(a["tp"], "%.2f"), num(a["lra"]), wide(b["width"]), wide(a["width"]),
                      b["clips"], r["declip_runs"], num(r["eq_min"]), num(r["eq_max"]), num(r["deharsh_db"]), num(r.get("glue_db", 0)), num(r["limiter_gr"])])
    return write_csv_protocol(os.path.join(out_dir, "Mastering-Protokoll.csv"), ["Titel", "Datei", "LUFS vorher", "LUFS nachher", "dBTP vorher", "dBTP nachher", "LRA nachher", "Breite vorher", "Breite nachher", "Clip-Läufe vorher", "De-Clip", "EQ min", "EQ max", "De-Harsh dyn", "Glue", "Limiter max GR"], lines, log, taken)

def run_batch(files, prof, out_dir, log=print, progress=None, cancel=None, stem_model="auto", taken=None, **kw):
    rows = []; taken = taken if taken is not None else OutputNames(); prepare_folder(out_dir)
    for i, p in enumerate(files):
        if cancel is not None and cancel.is_set(): log("Abgebrochen."); break
        try:
            stems = None
            if kw.get("stem_gains") and any(abs(v) >= 0.05 for v in kw["stem_gains"].values()):
                x, sr, _ = load_audio(p); stems = mix_stems(p, sr, len(x), model=stem_model, log=log, cancel=cancel)
            rows.append(master_file(p, prof, out_dir, log=log, stems=stems, taken=taken, cancel=cancel, protect=files, **kw))
        except Cancelled: log("Abgebrochen."); break
        except Exception as e: log(f"FEHLER {os.path.basename(p)}: {e}")
        if progress: progress(i+1, len(files))
    if rows: write_protocol(rows, out_dir, taken, log)
    return rows

# ============================================================== stem separation
STEM_DE = {"vocals": "Gesang", "drums": "Drums", "bass": "Bass", "guitar": "Gitarre", "piano": "Piano", "other": "Andere",
           "instrumental": "Instrumental", "kick": "Kick", "snare": "Snare", "toms": "Toms", "hh": "HiHat", "ride": "Ride", "crash": "Crash"}
SEP_MODELS = {   # vram tiers: (fp16, segment_size or 0 = model default, approx. GB needed incl. margin)
                 # ram_gb: memory of the computer for the separation on the processor, 2.5 to 4.5 GB for a song of 4 minutes (measured with 2 to 4 minutes, the rest projected) plus 2.5 GB for the system and Mixsmith
    "bs_roformer_sw": dict(file="BS-Roformer-SW.ckpt", ram_gb=6, label="BS-RoFormer SW · 6 Spuren · beste Qualität", size_mb=700,
                           stems=["vocals", "drums", "bass", "guitar", "piano", "other"], tiers=[(True, 0, 2.4), (True, 128, 1.7)], cpu_speed="langsam (~2,5× Songlänge)"),
    "htdemucs_6s":   dict(file="htdemucs_6s.yaml", ram_gb=6, label="Demucs v4 · 6 Spuren · schnell, wenig Speicher", size_mb=55,
                           stems=["vocals", "drums", "bass", "guitar", "piano", "other"], tiers=[(False, 0, 1.1)], cpu_speed="zügig (~0,3× Songlänge)"),
    "htdemucs_ft":   dict(file="htdemucs_ft.yaml", ram_gb=7, label="Demucs v4 fine-tuned · 4 Spuren · sauberer Bass/Drums", size_mb=320,
                           stems=["vocals", "drums", "bass", "other"], tiers=[(False, 0, 1.1)], cpu_speed="langsam (~2× Songlänge)"),
    "vocals_roformer": dict(file="model_bs_roformer_ep_317_sdr_12.9755.ckpt", ram_gb=6, label="BS-RoFormer Viperx · Gesang / Instrumental (Karaoke)", size_mb=640,
                           stems=["vocals", "instrumental"], tiers=[(True, 0, 2.4), (True, 128, 1.7)], cpu_speed="langsam (~5× Songlänge)"),
    "drumsep":       dict(file="MDX23C-DrumSep-aufr33-jarredou.ckpt", ram_gb=5, label="DrumSep · Schlagzeug → Kick, Snare, Toms, HiHat, Ride, Crash", size_mb=420,
                           stems=["kick", "snare", "toms", "hh", "ride", "crash"], tiers=[(True, 0, 2.0), (True, 128, 1.4)], cpu_speed="mittel (~1× Songlänge)"),
    # internal: effect analysis (splits off the echo); not offered on the Stems page
    "deecho":        dict(file="UVR-De-Echo-Normal.pth", ram_gb=6, label="UVR De-Echo · Echo erkennen, für Mix-Profile", size_mb=120, internal=True,
                           stems=["no echo", "echo"], tiers=[(False, 0, 1.0)], cpu_speed="zügig"),
}
def _mf(url, size, sha256, file=None): return dict(file=file or url.rsplit("/", 1)[1], url=url, size=size, sha256=sha256)
_AS = "https://github.com/nomadkaraoke/python-audio-separator/releases/download/model-configs/"; _UVR = "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/"
_DEM = "https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/"; _DATA = "https://raw.githubusercontent.com/TRvlvr/application_data/08b5a45777dc75f03bec9f8e2c106023b3b0278c/"
MODEL_FILES = {          # the files of each model, from the same places audio-separator takes them, but checked. Model files can contain program code: only exactly these are accepted
    "bs_roformer_sw": [_mf(_AS+"BS-Roformer-SW.ckpt", 699412152, "24e7d35ee9c64415673d3fd33e06a67cac2c103c5df6267ba1576459c775916e"),
                       _mf(_AS+"BS-Roformer-SW.yaml", 4653, "b558996f1e25eb48798bd6502505a5de94c4f966d6edfb1a0420f06cc40b501a")],
    "htdemucs_6s": [_mf(_DEM+"5c90dfd2-34c22ccb.th", 54996327, "34c22ccb381c6f9fdbf324f04e1e2fe21aaaf293f5ded163a162697ff9a02ddd"),
                    _mf(_UVR+"htdemucs_6s.yaml", 21, "207405151270af8fd81c2373c25d27950916682ac91dca7884a11ce13dad6f58")],
    "htdemucs_ft": [_mf(_DEM+"f7e0c4bc-ba3fe64a.th", 84141271, "ba3fe64ae8ef66ac9a4857222ce48efbdc5eb3ad375cb79dd13debee5aaa4066"),
                    _mf(_DEM+"d12395a8-e57c48e6.th", 84141271, "e57c48e6b0e38af4f7118d7bd08c49f0a0c0edf7d09143bdd902ea0d237303e6"),
                    _mf(_DEM+"92cfc3b6-ef3bcb9c.th", 84141271, "ef3bcb9c8b40d14ae5d51b6db2587339cc12c6b77c0be151ce6d69002e087bf2"),
                    _mf(_DEM+"04573f0d-f3cf25b2.th", 84141271, "f3cf25b222c4eed7cd49dd8b2c9597d50c18bd154090f7b919cfa5f93cf22c49"),
                    _mf(_UVR+"htdemucs_ft.yaml", 149, "69470b8c1bbd674437b51bc9fb491327a10ab0396b702c93389b9cf750016346")],
    "vocals_roformer": [_mf(_UVR+"model_bs_roformer_ep_317_sdr_12.9755.ckpt", 639331213, "5b84f37e8d444c8cb30c79d77f613a41c05868ff9c9ac6c7049c00aefae115aa"),
                        _mf(_AS+"model_bs_roformer_ep_317_sdr_12.9755.yaml", 2273, "2bfdd16c656bd9519aba757cc4f8834b7ede675eb1e00ec4772d74ae1c41af7f")],
    "drumsep": [_mf(_AS+"MDX23C-DrumSep-aufr33-jarredou.ckpt", 437652699, "d2a4aa53eb584d21eead358a4e66d1882ad182911be018f052b5da73be9096d0"),
                _mf(_AS+"config_drumsep_mdx23c.yaml", 2417, "17d1649a227f841165bdb4c11a42082898192a1ea3ceab7e7e0b9293d6589dd6")],
    "deecho": [_mf(_UVR+"UVR-De-Echo-Normal.pth", 127139365, "b849dd575643b075c257fb7a96c2ef5a79d7a5e7df74a2b319ad47118f1ee769")],
}
MODEL_COMMON = [_mf(_DATA+"filelists/download_checks.json", 28486, "4cea98897eb6784e7dbd5b03eb397f508a72b92ed4b3ec773fdea8b1587d7d29"),          # lists that audio-separator reads; with them the models work without internet
                _mf(_DATA+"vr_model_data/model_data_new.json", 4380, "6a2021b9aa355c10f845b68c73944d47bd9e1fdf37b8a584b14ce8f88b09bb2f", "vr_model_data.json"),
                _mf(_DATA+"mdx_model_data/model_data_new.json", 15358, "1aca8f9bcc57233bc714029663a9ec2345d9c7721f91e5e08f46392a879c6a9a", "mdx_model_data.json")]
MIX_MODELS = ("bs_roformer_sw", "htdemucs_6s")        # 6-stem models usable for mixing

_AI_INFO = {}
def ai_info(refresh=False):
    """The downloaded AI part: dict(flavor, torch, gpu, …), empty when there is none."""
    if refresh or "d" not in _AI_INFO:
        try:
            with open(os.path.join(AI_DIR, "ready.json"), encoding="utf-8") as fh: d = json.load(fh)
            py = os.path.join(AI_DIR, "python", *(("python.exe",) if sys.platform == "win32" else ("bin", "python3")))
            _AI_INFO["d"] = dict(d, python=py) if os.path.exists(py) else {}
        except Exception: _AI_INFO["d"] = {}
    return _AI_INFO["d"]

def ai_built_in():
    """Are PyTorch and audio-separator part of this program (full version) or of this Python?"""
    try:
        import importlib.util
        return importlib.util.find_spec("audio_separator") is not None and importlib.util.find_spec("torch") is not None
    except Exception:
        return False

def separation_available():
    return bool(ai_info()) or ai_built_in()

def ffmpeg_dir():
    """Folder of the ffmpeg that the separation needs: '' = found on the search path, None = missing."""
    for d in (os.path.join(HERE, "bin"), os.path.join(RES, "bin"), os.path.join(AI_DIR, "bin")):        # bundled with the full version, or downloaded with the AI part
        if any(os.path.exists(os.path.join(d, f)) for f in ("ffmpeg.exe", "ffmpeg")): return d
    return "" if shutil.which("ffmpeg") else None

def separation_problem():
    """Why the separation cannot run (text for the user), or None."""
    if not separation_available(): return "Die KI-Trennung ist noch nicht installiert. Mixsmith lädt sie auf Wunsch: unter Einstellungen „KI-Trennung laden“ wählen (Kommandozeile: --install-ai)."
    if ffmpeg_dir() is None:
        how = "in PowerShell:  winget install Gyan.FFmpeg" if sys.platform == "win32" else ("im Terminal:  brew install ffmpeg" if sys.platform == "darwin" else "z. B.  sudo apt install ffmpeg")
        return "Für die KI-Trennung fehlt das Programm ffmpeg. Installieren Sie es (%s) und starten Sie %s danach neu." % (how, APP_NAME)
    return None

def bundled_model_dirs():
    return [d for d in (os.path.join(HERE, "models"), os.path.join(RES, "models")) if os.path.isdir(d)]

def _model_in(key, folder):
    """Is the model complete in this folder? A half-downloaded file has the wrong size."""
    def there(f):
        try: n = os.path.getsize(os.path.join(folder, f["file"]))
        except OSError: return False
        return n == f["size"] or (n > 0 and f["file"].endswith(".yaml"))
    return all(there(f) for f in MODEL_FILES[key])

def model_dir_for(key):
    """Bundled folder if it already holds the model, otherwise the per-user folder (downloads land there)."""
    for d in bundled_model_dirs():
        if _model_in(key, d): return d
    d = os.path.join(USER_DIR, "models"); os.makedirs(d, exist_ok=True); return d

def model_present(key):
    return any(_model_in(key, d) for d in bundled_model_dirs()+[os.path.join(USER_DIR, "models")])

FORCE_CPU = False        # Einstellung „nur CPU verwenden“
VRAM_LIMIT_GB = None     # Einstellung „höchstens so viel Grafikspeicher belegen“ (None = frei verfügbarer Speicher)
NVIDIA_MIN_DRIVER = 528  # the AI part that Mixsmith downloads (CUDA 12.6). The last drivers for old cards: Fermi (GeForce 400/500, Quadro 600) 391, Kepler (GeForce 600/700) 475
NVIDIA_MIN_CAP = 5.0     # compute capability: Maxwell (about GeForce GTX 900) and newer
_GPU_CACHE = {}
def _nvidia_smi():
    """Path of nvidia-smi. Windows drivers from before 2019 do not put it on the PATH."""
    exe = shutil.which("nvidia-smi")
    if exe or sys.platform != "win32": return exe
    for base in (os.environ.get("ProgramW6432"), os.environ.get("ProgramFiles")):
        p = os.path.join(base or "", "NVIDIA Corporation", "NVSMI", "nvidia-smi.exe")
        if base and os.path.isfile(p): return p
    return None

def nvidia_cards():
    """The NVIDIA cards of this computer: list of dict(name, total, free = MB, driver, cap = compute capability). Values that the driver does not know are None."""
    exe = _nvidia_smi(); out = []
    def num(s):
        try: return float(s)
        except ValueError: return None          # "[N/A]", "[Not Supported]"
    for extra in (",compute_cap", "") if exe else ():          # old drivers do not know the capability and then refuse the whole query
        try: r = subprocess.run([exe, "--query-gpu=name,memory.total,memory.free,driver_version"+extra, "--format=csv,noheader,nounits"],
                                capture_output=True, text=True, errors="replace", timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError): break
        for line in r.stdout.splitlines() if r.returncode == 0 else ():
            v = [s.strip() for s in line.split(",")]
            if len(v) != (5 if extra else 4): continue
            tot, free = num(v[1]), num(v[2]); out.append(dict(name=v[0], total=tot, free=tot if free is None else free, driver=v[3], cap=num(v[4]) if extra else None))
        if out: break
    return out

def nvidia_reason(card):
    """Why the AI separation cannot use this card, "" = it can. An AI part from the own Python can be older than the downloaded one and is happy with less."""
    own = ai_built_in(); need = 450 if own else NVIDIA_MIN_DRIVER; m = re.match(r"\d+", card["driver"])
    if card["cap"] and card["cap"] < NVIDIA_MIN_CAP and not own: return "die Karte ist zu alt"
    if m and int(m.group()) < need: return "der Treiber %s ist zu alt (nötig: %d oder neuer)" % (card["driver"], need)
    return "" if card["total"] else "der Grafikspeicher lässt sich nicht abfragen"

def _nvidia_without_driver():
    """Linux: an NVIDIA card is there, but not the driver of NVIDIA (e.g. nouveau is used)."""
    for d in glob.glob("/sys/bus/pci/devices/*") if sys.platform.startswith("linux") else ():
        try:
            with open(d+"/vendor") as a, open(d+"/class") as b:
                if a.read().strip() == "0x10de" and b.read().startswith("0x03"): return True
        except OSError: pass
    return False

def gpu_info(refresh=False):
    """Graphics card for the AI separation, without loading PyTorch: dict(ok, name, total_gb, free_gb, reason). A card that cannot be used keeps its name, reason says why."""
    if _GPU_CACHE and not refresh: return dict(_GPU_CACHE)
    info = dict(ok=False, name="", total_gb=0.0, free_gb=0.0, reason="")
    if sys.platform == "darwin":
        import platform
        if platform.machine() == "arm64":      # Apple Silicon: unified memory, Metal (MPS) is used by PyTorch
            try: mem = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout.strip())/2**30
            except Exception: mem = 8.0
            info.update(ok=True, name="Apple Silicon (Metal)", total_gb=mem, free_gb=mem*0.5)
        _GPU_CACHE.clear(); _GPU_CACHE.update(info); return dict(info)
    cards = [(nvidia_reason(c), c) for c in nvidia_cards()]
    if cards:
        why, c = min(cards, key=lambda t: (t[0] != "", -(t[1]["free"] or 0)))          # a card that works, with the most free memory
        info.update(ok=not why, name=c["name"], total_gb=(c["total"] or 0)/1024, free_gb=(c["free"] or 0)/1024, reason=why)
    elif _nvidia_without_driver(): info.update(name="NVIDIA-Grafikkarte", reason="der NVIDIA-Treiber fehlt oder läuft nicht")
    _GPU_CACHE.clear(); _GPU_CACHE.update(info); return dict(info)

def sep_plan(model="auto", refresh=True):
    """Chooses model and device for the current free graphics memory. Returns dict(model, device, message)."""
    g = gpu_info(refresh=refresh)
    if FORCE_CPU or (not ai_built_in() and ai_info().get("flavor", "").endswith("-cpu")):          # the version for the processor cannot use the card
        if g["ok"]: g = dict(g, ok=False, reason="geladen ist die KI-Trennung für den Prozessor")
    elif VRAM_LIMIT_GB: g["free_gb"] = min(g["free_gb"], float(VRAM_LIMIT_GB))
    if model == "auto":
        if g["ok"] and g["free_gb"] >= SEP_MODELS["bs_roformer_sw"]["tiers"][-1][2]: model = "bs_roformer_sw"
        else: model = "htdemucs_6s"
    need = SEP_MODELS[model]["tiers"][-1][2]
    if VRAM_LIMIT_GB and g["ok"]: g["name"] += " (Grenze %.1f GB)" % float(VRAM_LIMIT_GB)
    if FORCE_CPU:
        return dict(model=model, device="cpu", message="Nur CPU (Einstellung): %s." % SEP_MODELS[model]["cpu_speed"])
    if not g["ok"] and g.get("reason"):
        return dict(model=model, device="cpu", message="%s: %s. Trennung auf der CPU (%s)." % (g["name"], g["reason"], SEP_MODELS[model]["cpu_speed"]))
    if not g["ok"]:
        return dict(model=model, device="cpu", message="Keine NVIDIA-Grafikkarte gefunden: Trennung auf der CPU (%s)." % SEP_MODELS[model]["cpu_speed"])
    if g["free_gb"] < need:
        return dict(model=model, device="cpu", message="%s: nur %.1f GB Grafikspeicher frei (mind. %.1f GB nötig). Trennung auf der CPU (%s)." % (g["name"], g["free_gb"], need, SEP_MODELS[model]["cpu_speed"]))
    return dict(model=model, device="gpu", message="%s · %.1f von %.1f GB frei → GPU" % (g["name"], g["free_gb"], g["total_gb"]))

WAIT_MSG = "Warte auf das Modell"
class _model_lock:
    """Inter-process lock per model file: two separations must not download the same model into the same file at once.
    The file holds the process id: a separation that was cancelled while the model was loading leaves it behind, but does not block the next one."""
    def __init__(self, folder, file, cancel=None):
        self.p = os.path.join(folder, file+".lock"); self.fd = None; self.cancel = cancel
    def _left_behind(self):
        if sys.platform == "win32": return True          # just try: a file that its owner still has open cannot be deleted
        try:
            with open(self.p, encoding="ascii", errors="replace") as fh: pid = fh.read().strip()
            age = time.time()-os.path.getmtime(self.p)
            return age > 4*3600 or (not _pid_alive(pid) if pid.isdigit() else age > 5)          # without a number: from an older version
        except OSError: return False
    def __enter__(self):
        said = False; denied = 0
        while True:
            try:
                self.fd = os.open(self.p, os.O_CREAT | os.O_EXCL | os.O_WRONLY); os.write(self.fd, str(os.getpid()).encode()); return self
            except (FileExistsError, PermissionError):
                if not os.path.exists(self.p):          # just released, or a read-only folder: then no lock is possible, carry on
                    denied += 1
                    if denied > 3: return self
                    time.sleep(0.2); continue
                if self._left_behind():
                    try: os.remove(self.p); continue
                    except OSError: pass
                if self.cancel is not None and self.cancel.is_set(): raise Cancelled()
                if not said: print("%s: Ein anderes Mixsmith lädt es gerade …" % WAIT_MSG, file=sys.stderr, flush=True); said = True
                time.sleep(0.5)
            except OSError:
                return self
    def __exit__(self, *a):
        if self.fd is not None:
            os.close(self.fd)
            try: os.remove(self.p)
            except OSError: pass

def _sep_worker(job_file):
    """Separate process: picks the largest setting that fits into free VRAM, steps down on out-of-memory."""
    with open(job_file, encoding="utf-8") as fh: job = json.load(fh)
    try: sys.stderr.reconfigure(encoding="utf-8", errors="replace")           # the program reads the error output as UTF-8
    except Exception: pass
    if ffmpeg_dir(): os.environ["PATH"] = ffmpeg_dir()+os.pathsep+os.environ.get("PATH", "")          # bundled ffmpeg for audio-separator
    result = dict(ok=False); m = SEP_MODELS[job["model"]]
    try:
        import logging, torch
        if job.get("cpu"):          # hide every accelerator (CUDA and Apple Metal) from audio-separator
            torch.cuda.is_available = lambda: False
            try: torch.backends.mps.is_available = lambda: False
            except Exception: pass
        from audio_separator.separator import Separator
        cuda = torch.cuda.is_available() and not job.get("cpu")
        mps = (not cuda) and not job.get("cpu") and getattr(getattr(torch.backends, "mps", None), "is_available", lambda: False)()
        tiers = list(m["tiers"]) if cuda else [(False, 0, 0.0)]
        if cuda:
            free, total = [v/2**30 for v in torch.cuda.mem_get_info()]
            if job.get("vram_limit"):
                lim = float(job["vram_limit"]); free = min(free, lim)
                torch.cuda.set_per_process_memory_fraction(min(1.0, lim/total))     # hard cap: exceeding it counts as out-of-memory
            fit = [t for t in tiers if t[2] <= free]
            tiers = fit or tiers[-1:]
        # Separate a copy 6 dB down and raise the stems again afterwards (32-bit float): audio-separator would otherwise
        # normalise loud stems (peak > threshold) and change their level, and stems of loud masters could clip.
        HEAD = 0.5; src_in = os.path.join(job["outdir"], "input.wav")
        xin, sr_in = sf.read(job["path"], dtype="float32", always_2d=True); xin = finite(xin if xin.shape[1] == 1 else to_stereo(xin)); n_in = len(xin); sr_out = int(job.get("sr") or sr_in)
        if sr_in != MODEL_SR: xin = signal.resample_poly(xin, MODEL_SR, sr_in, axis=0)          # the models were trained at 44.1 kHz and hear everything else too low
        sf.write(src_in, xin*HEAD, MODEL_SR, subtype="FLOAT"); del xin
        for fp16, seg, need in tiers:
            kw = dict(log_level=logging.ERROR, model_file_dir=job["model_dir"], output_dir=job["outdir"], output_format="WAV",
                      normalization_threshold=1.0, amplification_threshold=0.0,
                      sample_rate=MODEL_SR, use_autocast=bool(fp16 and cuda))
            if m["file"].endswith(".ckpt"):
                kw["mdxc_params"] = dict(segment_size=seg or 256, override_model_segment_size=seg > 0, batch_size=1, overlap=2, pitch_shift=0)
            try:
                sep = Separator(**kw)
                with _model_lock(job["model_dir"], m["file"]):
                    try: sep.load_model(model_filename=m["file"])
                    except ValueError as e:         # half-downloaded file (aborted download): fetch it again once
                        if "MD5" not in str(e) and "Unsupported Model File" not in str(e): raise
                        print("Modelldatei unvollständig, lade neu …", file=sys.stderr, flush=True)
                        try: os.remove(os.path.join(job["model_dir"], m["file"]))
                        except OSError: pass
                        sep = Separator(**kw); sep.load_model(model_filename=m["file"])
                outs = sep.separate(src_in)
                found = {}
                for o in outs:
                    op = o if os.path.isabs(o) else os.path.join(job["outdir"], o)
                    mm = re.search(r"\(([^()]+)\)[^()]*$", os.path.basename(op))
                    if mm:
                        y, s2 = sf.read(op, dtype="float32", always_2d=True)
                        if s2 != sr_out: y = signal.resample_poly(y, sr_out, s2, axis=0)[:int(math.ceil(n_in*sr_out/sr_in))]
                        sf.write(op, y/HEAD, sr_out, subtype="FLOAT")
                        found[mm.group(1).lower()] = op
                result = dict(ok=True, outputs=found, device="gpu" if (cuda or mps) else "cpu", fp16=bool(fp16 and cuda), segment=seg); break
            except BaseException as e:        # audio-separator calls sys.exit() when a model does not fit while loading
                oom = "out of memory" in str(e).lower() or type(e).__name__ in ("OutOfMemoryError", "SystemExit")
                if cuda:
                    try: del sep
                    except Exception: pass
                    torch.cuda.empty_cache()
                if not oom: raise
                print("Speicher reicht nicht (fp16=%s, Block %s), nächste Stufe …" % (fp16, seg), file=sys.stderr, flush=True)
        else:
            result = dict(ok=False, oom=True, error="Grafikspeicher reicht nicht")
    except BaseException as e:
        result = dict(ok=False, error="%s: %s" % (type(e).__name__, e))
    with open(os.path.join(job["outdir"], "_result.json"), "w", encoding="utf-8") as fh: json.dump(result, fh)

_WORKERS = set(); _ACTIVE_TMP = set()          # running separation processes and temporary folders in use (until their stems have been read)
def drop_tmp(work):
    """Removes the temporary folder of a separation after use."""
    shutil.rmtree(work, ignore_errors=True); _ACTIVE_TMP.discard(work)

def kill_workers():
    """Stops running separation processes (called when the program closes; otherwise they keep the GPU busy)."""
    for proc in list(_WORKERS):
        try: proc.kill()
        except Exception: pass
    _WORKERS.clear()
import atexit; atexit.register(kill_workers)

def _worker_cmd():
    if not ai_built_in() and ai_info():          # downloaded AI part: its own Python runs a copy of this file (a folder without the packages of the program)
        return [ai_info()["python"], "-I", res_path(os.path.join("ai_worker", "audio_core.py")) or os.path.join(HERE, "audio_core.py")]
    if FROZEN: return [sys.executable]
    return [sys.executable, os.path.join(HERE, "mixsmith.py")]

def worker_env():
    """Environment for the Python of the AI part: without the library folders of the packed program, whose files would not fit."""
    env = dict(os.environ)
    if not FROZEN: return env
    for k in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH"):
        old = env.pop(k+"_ORIG", None)
        if old: env[k] = old
        else: env.pop(k, None)
    res = os.path.normcase(os.path.abspath(RES)); env["PATH"] = os.pathsep.join(p for p in env.get("PATH", "").split(os.pathsep) if p and not os.path.normcase(os.path.abspath(p)).startswith(res))
    return {k: v for k, v in env.items() if not k.startswith(("_PYI", "_MEI"))}

def separate(path, model="auto", log=print, progress=None, cancel=None, sr=None, device=None, fallback=None):
    """Runs the separation worker. Returns (dict stem -> wav path in a temporary folder, temp folder, used model).
    The caller must remove the folder after use (drop_tmp); until then "Zwischenspeicher leeren" leaves it alone. fallback: model to use instead when the GPU fails and the
    separation has to run on the CPU (default: Demucs 6s for automatic BS-RoFormer selection, because it is much faster there)."""
    if separation_problem(): raise RuntimeError(separation_problem())
    auto = model == "auto"; plan = sep_plan(model); model = plan["model"]; dev = device or plan["device"]; m = SEP_MODELS[model]
    if sr is None:
        try: sr = sf.info(path).samplerate
        except Exception as e: raise unreadable(path, e) from e
    work = os.path.join(USER_DIR, "stems_tmp", "%d_%d" % (os.getpid(), int(time.time()*1000))); os.makedirs(work, exist_ok=True); _ACTIVE_TMP.add(work)
    log("  Trennung: %s · %s · %s" % (os.path.basename(path), m["label"].split(" · ")[0], plan["message"] if dev == plan["device"] else "CPU"))
    def run(cpu):
        if cancel is not None and cancel.is_set(): raise Cancelled()
        if not model_present(model):
            import ai_setup; log("  Modell %s wird einmalig heruntergeladen (%d MB) …" % (SEP_MODELS[model]["label"].split(" · ")[0], SEP_MODELS[model]["size_mb"]))
            ai_setup.fetch_models([model], log=lambda t: None, progress=progress, cancel=cancel)
        job = dict(path=path, model=model, outdir=work, model_dir=model_dir_for(model), sr=sr, cpu=cpu, vram_limit=VRAM_LIMIT_GB)
        jf = os.path.join(work, "_job.json"); rf = os.path.join(work, "_result.json")
        with open(jf, "w", encoding="utf-8") as fh: json.dump(job, fh)
        if os.path.exists(rf): os.remove(rf)
        cmd = _worker_cmd(); env = worker_env() if ai_info() and cmd[0] == ai_info()["python"] else dict(os.environ)
        if cpu: env["CUDA_VISIBLE_DEVICES"] = "-1"          # "" would be dropped on Windows and the GPU used anyway
        proc = subprocess.Popen(cmd+["--sep-worker", jf], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _WORKERS.add(proc)
        tail = [b""]
        def reader():
            line = b""
            while True:
                ch = proc.stderr.read1(4096)
                if not ch: break
                tail[0] = (tail[0]+ch)[-4096:]; *lines, line = re.split(rb"[\r\n]", line+ch)
                for s in lines+[line]:
                    for pct in re.findall(rb"(\d{1,3})%\|", s):
                        if progress: progress(min(1.0, int(pct)/100))
                for s in lines:
                    if "nächste Stufe".encode() in s: log("  Grafikspeicher knapp: kleinere Einstellung …")
                    elif WAIT_MSG.encode() in s: log("  "+s.decode("utf-8", "replace").strip())
        th = threading.Thread(target=reader, daemon=True); th.start()
        try:
            while proc.poll() is None:
                if cancel is not None and cancel.is_set():
                    proc.kill(); proc.wait(); raise Cancelled()
                time.sleep(0.2)
        finally:
            _WORKERS.discard(proc)
        th.join(timeout=2)
        if cancel is not None and cancel.is_set(): raise Cancelled()
        if not os.path.exists(rf):
            lines = [l.strip() for l in re.split(r"[\r\n]+", tail[0].decode("utf-8", "replace")) if l.strip() and "%|" not in l]
            return dict(ok=False, error="Trennungsprozess ohne Ergebnis beendet (Code %s)%s" % (proc.returncode, (": " + lines[-1][:300]) if lines else "."))
        with open(rf, encoding="utf-8") as fh: return json.load(fh)
    try:
        r = run(dev == "cpu")
        if not r["ok"] and dev == "gpu":
            log("  GPU-Trennung nicht möglich (%s). Neuer Versuch auf der CPU …" % r.get("error", "?"))
            fb = fallback or ("htdemucs_6s" if auto and model == "bs_roformer_sw" else None)
            if fb and fb != model: model = fb; log("  (auf der CPU mit %s, weil deutlich schneller)" % SEP_MODELS[fb]["label"].split(" · ")[0])
            r = run(True)
        if not r["ok"]: raise RuntimeError(r.get("error", "Stem-Trennung fehlgeschlagen."))
    except BaseException:
        drop_tmp(work); raise
    if r.get("device") == "gpu": log("  GPU%s%s" % (", fp16" if r.get("fp16") else "", ", kleine Blöcke (wenig VRAM)" if r.get("segment") else ""))
    return r["outputs"], work, model

def stem_label(key, without=False):
    """File label of a stem ('Gitarre') or of everything except it ('Ohne Gitarre'; without vocals: 'Instrumental')."""
    if without: return "Instrumental" if key == "vocals" else "Ohne "+STEM_DE.get(key, key.capitalize())
    return STEM_DE.get(key, key.capitalize())

def extract_stems(path, out_dir, model="auto", want=None, bits=24, log=print, progress=None, cancel=None, without=(), groups=(), taken=None, protect=()):
    """Separates a song and writes '<Song> - <Stem>.wav' into out_dir/<Song>/. want = list of stem keys or None (all).
    without: stem keys; for each one the rest of the song is written as one file (original minus that stem, so both add up to the original).
    groups: dicts(name, members) – several stems summed into one file. taken: set shared by a batch, so that two songs
    with the same file name get separate folders. protect: all songs of the batch; a folder that holds one of them is not written to."""
    prepare_folder(out_dir); song = os.path.splitext(os.path.basename(path))[0]; dest = unique_dir(os.path.join(out_dir, safe_name(song)), taken, {_norm(os.path.dirname(os.path.abspath(p))) for p in (path, *protect)})
    outs, work, used = separate(path, model, log=log, progress=progress, cancel=cancel)
    written = []; names = set()
    def save(label, y, sr):
        if cancel is not None and cancel.is_set(): raise Cancelled()
        op = os.path.join(dest, "%s - %s.wav" % (song, safe_name(label))); b = bits; n = 2
        while _norm(op) in names: op = os.path.join(dest, "%s - %s (%d).wav" % (song, safe_name(label), n)); n += 1
        names.add(_norm(op)); pk = float(np.max(np.abs(y))) if len(y) else 0.0
        if pk > 1.0 and int(bits) != 32:
            b = 32; log("  %s liegt über 0 dBFS (%.2f) – als 32-Bit-Float gespeichert, damit nichts abgeschnitten wird" % (label, pk))
        os.makedirs(dest, exist_ok=True); written.append(write_audio(op, y, sr, b, log=log))
    def stem(k):
        y, sr = sf.read(outs[k], dtype="float64", always_2d=True); return to_stereo(y), sr
    try:
        for k in outs:
            if want is not None and k not in want or k == "instrumental" and "vocals" in without and "vocals" in outs: continue          # "Ohne Gesang" has the same name
            y, sr = sf.read(outs[k], dtype="float64", always_2d=True); save(stem_label(k), y, sr)
        for k in want or ():
            if k not in outs: log("  „%s“ übersprungen: Die Trennung mit %s liefert diese Spur nicht" % (stem_label(k), SEP_MODELS[used]["label"].split(" · ")[0]))
        mix = None
        for k in without:
            if k not in outs: log("  „%s“ übersprungen: Die Trennung hat keine Spur „%s“ geliefert" % (stem_label(k, True), stem_label(k))); continue
            y, sr = stem(k)
            if mix is None:
                mix, sr0 = sf.read(path, dtype="float64", always_2d=True); mix = finite(to_stereo(mix))
                if sr0 != sr: mix = signal.resample_poly(mix, sr, sr0, axis=0)
            rest = mix.copy(); n = min(len(rest), len(y)); rest[:n] -= y[:n]; save(stem_label(k, True), rest, sr)
        for g in groups:
            mem = [k for k in g["members"] if k in outs]
            if not mem: log("  Gruppe „%s“ übersprungen: Keine ihrer Spuren kommt in dieser Trennung vor" % g["name"]); continue
            gone = [stem_label(k) for k in g["members"] if k not in outs]
            if gone: log("  Gruppe „%s“ ist unvollständig: Die Trennung mit %s liefert %s nicht" % (g["name"], SEP_MODELS[used]["label"].split(" · ")[0], " und ".join(gone)))
            tot = None
            for k in mem: y, sr = stem(k); tot = y if tot is None else tot+y
            save(g["name"], tot, sr)
    except Cancelled:
        if written: log("  Abgebrochen. Schon gespeichert: %d Datei%s in %s" % (len(written), "" if len(written) == 1 else "en", dest))
        raise
    finally:
        drop_tmp(work)
    if not written: raise RuntimeError("Keine der gewünschten Spuren kommt in dieser Trennung vor – es wurde nichts gespeichert.")
    log("  %d Datei%s gespeichert: %s" % (len(written), "" if len(written) == 1 else "en", dest)); log_leftovers(dest, written, log)
    return dest, written

def _cache_key(path, model, sr=MODEL_SR):
    st = os.stat(path); new = "" if sr == MODEL_SR else "|44k"            # up to 1.1 other rates were separated without conversion, worse
    return hashlib.sha1(("%s|%d|%d|%s%s" % (os.path.abspath(path), st.st_size, int(st.st_mtime), model, new)).encode()).hexdigest()[:16]

_CACHE_BUSY = set()           # cache entries that a running job reads or writes
def _cache_entries():
    """(date, folder) of every cache entry that nobody is using right now."""
    out = []
    try:
        with os.scandir(CACHE_DIR) as it: dirs = [f.path for f in it if f.is_dir()]
    except OSError: return []
    for d in dirs:
        try:
            tmp = os.path.join(d, "stems.tmp.npz")             # another Mixsmith window is writing it
            if d in _CACHE_BUSY or (os.path.exists(tmp) and time.time()-os.path.getmtime(tmp) < 600): continue
            out.append((os.path.getmtime(d), d))
        except OSError: pass
    return sorted(out)

def _dir_size(d):
    try:
        with os.scandir(d) as it: return sum(f.stat().st_size for f in it if f.is_file())
    except OSError: return 0

def prune_cache(max_gb=3.0):
    entries = [(d, _dir_size(d)) for _, d in _cache_entries()]; total = cache_size_mb()*2**20
    for d, size in entries:
        if total <= max_gb*2**30: break
        total -= size; shutil.rmtree(d, ignore_errors=True)

def cache_size_mb():
    try:
        with os.scandir(CACHE_DIR) as it: return sum(_dir_size(f.path) for f in it if f.is_dir())/2**20
    except OSError: return 0.0

def _pid_alive(pid):
    """Is the process still running (another Mixsmith window)?"""
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32; h = k.OpenProcess(0x1000, False, int(pid))
        if not h: return False
        code = ctypes.c_ulong(); ok = k.GetExitCodeProcess(h, ctypes.byref(code)); k.CloseHandle(h); return bool(ok) and code.value == 259
    try: os.kill(int(pid), 0); return True
    except ProcessLookupError: return False
    except OSError: return True

def clean_tmp(max_age_h=0.0):
    """Removes temporary separation folders left behind by crashes (older than max_age_h hours), never those of a running separation."""
    tmp = os.path.join(USER_DIR, "stems_tmp")
    for name in os.listdir(tmp) if os.path.isdir(tmp) else ():
        p = os.path.join(tmp, name); m = re.match(r"(?:fx_)?(\d+)_", name)
        try:
            if p in _ACTIVE_TMP or time.time()-os.path.getmtime(p) < max_age_h*3600: continue
            if m and int(m.group(1)) != os.getpid() and _pid_alive(m.group(1)): continue
            if os.path.isdir(p): shutil.rmtree(p, ignore_errors=True)
            elif not _ACTIVE_TMP: os.remove(p)
        except OSError: pass

def clear_cache():
    """Empties the stem cache. Entries that a running job is using stay."""
    for _, d in _cache_entries(): shutil.rmtree(d, ignore_errors=True)
    clean_tmp(); shutil.rmtree(os.path.join(USER_DIR, "stems"), ignore_errors=True)      # leftovers of versions before 2.0

_FALLBACK = {}        # cache key -> model that really ran (GPU failed, the separation switched to another model), for this program run
def song_stems(path, sr, n, model="auto", log=print, progress=None, cancel=None):
    """All stems of a song (6-stem model: vocals, drums, bass, guitar, piano, other) as float64 (n,2) arrays at sr, cached per
    file and model. Automatic choice uses BS-RoFormer SW when it fits into the free graphics memory, otherwise Demucs 6s."""
    plan_model = sep_plan(model)["model"] if model == "auto" else model
    if model == "auto": plan_model = _FALLBACK.get(_cache_key(path, plan_model, sr), plan_model)
    d = os.path.join(CACHE_DIR, _cache_key(path, plan_model, sr)); npz = os.path.join(d, "stems.npz")
    st = None; _CACHE_BUSY.add(d)
    if os.path.exists(npz):
        try:
            with np.load(npz) as z: st = {k: z[k].astype(np.float64) for k in z.files}
            os.utime(d); log("  Stems aus dem Zwischenspeicher")
        except Exception:
            st = None; shutil.rmtree(d, ignore_errors=True)          # damaged cache entry (e.g. disk full while writing)
        finally: _CACHE_BUSY.discard(d)
    _CACHE_BUSY.discard(d)
    if st is None:
        outs, work, used = separate(path, plan_model, log=log, progress=progress, cancel=cancel, sr=sr,
                                    fallback="htdemucs_6s" if model == "auto" else None)
        try:
            st = {}
            for k, p in outs.items():
                y, s2 = sf.read(p, dtype="float64", always_2d=True)
                if y.shape[1] == 1: y = np.repeat(y, 2, axis=1)
                if s2 != sr: y = signal.resample_poly(y, sr, s2, axis=0)
                st[k] = y[:, :2]
        finally:
            drop_tmp(work)
        if used != plan_model:          # keep the stems under the model that made them, so the better model gets its chance next time
            _FALLBACK[_cache_key(path, plan_model, sr)] = used; d = os.path.join(CACHE_DIR, _cache_key(path, used, sr)); npz = os.path.join(d, "stems.npz")
        _CACHE_BUSY.add(d)
        try:
            os.makedirs(d, exist_ok=True); tmp = os.path.join(d, "stems.tmp.npz")
            np.savez(tmp, **{k: v.astype(np.float32) for k, v in st.items()}); os.replace(tmp, npz); prune_cache()
        except Exception as e:
            shutil.rmtree(d, ignore_errors=True); log("  Zwischenspeicher nicht geschrieben (%s)" % e)
        finally: _CACHE_BUSY.discard(d)
    for k in st:
        if len(st[k]) < n: st[k] = np.concatenate([st[k], np.zeros((n-len(st[k]), 2))])
        st[k] = st[k][:n]
    return st

def mix_stems(path, sr, n, model="auto", log=print, progress=None, cancel=None):
    """Four stem groups (vocals, drums, bass, other = everything else) for stem balance."""
    st = song_stems(path, sr, n, model=model, log=log, progress=progress, cancel=cancel); out = {}
    for k, y in st.items():
        g = k if k in ("vocals", "drums", "bass") else "other"
        out[g] = out[g]+y if g in out else y
    return out

# ============================================================== instrument tracks (Spur-Angleich)
INSTRUMENTS = ["Gitarre", "Bass", "Drums", "Gesang", "Piano/Keys", "Andere"]
SEP_MAP = {"Gitarre": "guitar", "Bass": "bass", "Drums": "drums", "Gesang": "vocals", "Piano/Keys": "piano", "Andere": "other"}

def separate_instrument(path, instrument, log=print, save_dir=None, model="auto", progress=None, cancel=None, taken=None):
    """Extracts one instrument from a full song. Returns the stem as array (x, sr). Temporary files are removed."""
    if model == "auto":
        plan = sep_plan("auto"); model = plan["model"]
    if SEP_MAP[instrument] not in SEP_MODELS[model]["stems"]: model = "htdemucs_6s"
    outs, work, used = separate(path, model, log=log, progress=progress, cancel=cancel)
    try:
        key = SEP_MAP[instrument]
        if key not in outs: raise RuntimeError("Instrument %s nicht in der Trennung gefunden." % instrument)
        if save_dir:
            song = os.path.splitext(os.path.basename(path))[0]; dest = unique_dir(os.path.join(save_dir, safe_name(song)), taken); os.makedirs(dest, exist_ok=True)
            try:
                for k, p in outs.items(): shutil.copy(p, os.path.join(dest, "%s - %s.wav" % (song, STEM_DE.get(k, k))))
                log("  Stems gespeichert: %s" % dest)
            except OSError as e: log("  Die Stems konnten nicht gespeichert werden. %s" % os_reason(e))          # the profile does not need them
        x, sr = sf.read(outs[key], dtype="float64", always_2d=True)
        if x.shape[1] == 1: x = np.repeat(x, 2, axis=1)
        return x[:, :2], sr
    finally:
        drop_tmp(work)

def _env_ratio(x, sr, hop=16):
    n = len(x)//hop; e = np.sqrt((x[:n*hop]**2).reshape(n, hop, -1).mean(axis=(1, 2))); fc = sr/hop
    ef = _smooth(e, 1-math.exp(-1/(0.001*fc)), 1-math.exp(-1/(0.030*fc))); es = _smooth(e, 1-math.exp(-1/(0.025*fc)), 1-math.exp(-1/(0.150*fc)))
    return e, ef, es, n

def transient_db(x, sr):
    e, ef, es, n = _env_ratio(x, sr); loud = e > 0.05*e.max()
    if loud.sum() < 10: return 0.0
    return float(np.mean(20*np.log10((ef[loud]+1e-9)/(es[loud]+1e-9))))

def transient_gain(x, sr, amount_db, hop=16):
    """Gain curve (linear, per sample) of the transient shaper: positive amount_db boosts attacks, negative softens them."""
    if abs(amount_db) < 0.1 or len(x) < 4*hop: return np.ones(len(x))
    e, ef, es, n = _env_ratio(x, sr, hop); r = 20*np.log10(np.maximum(ef/np.maximum(es, 1e-9), 1.0))
    gd = np.clip(r*(amount_db/6.0), min(0, amount_db), max(0, amount_db))
    return 10**(np.interp(np.arange(len(x)), np.arange(n)*hop+hop/2, gd)/20)

def transient_shape_db(x, sr, amount_db, hop=16):
    """Positive amount_db boosts attacks (up to that many dB), negative softens them."""
    if abs(amount_db) < 0.1: return x
    return x*transient_gain(x, sr, amount_db, hop)[:, None]

def crest_db(x, sr):
    """Peak above the average level while something is playing. Pauses do not count: they would make a track look more dynamic than it is."""
    pk = float(np.max(np.abs(x), initial=0.0)); return 20*math.log10(pk)-gated_rms_db(x, sr) if pk > 1e-9 else 0.0

def quiet_lufs(x, sr):
    """Integrated loudness, right for very quiet tracks as well: the meter ignores everything below −70 LUFS, so they are measured louder."""
    L = integrated(x, sr)
    if L > -55 or not np.any(x): return L
    g = -20-gated_rms_db(x, sr); return integrated(x*10**(g/20), sr)-g

def saturate(x, amount):
    """Soft tape/tube-style saturation, amount 0..1 (adds harmonics, gentle level compression)."""
    if amount <= 0.001: return x
    d = 1.0+4.0*amount; rms0 = np.sqrt(np.mean(x**2))+1e-12
    y = np.tanh(x*d)/np.tanh(d); y = (1-amount)*x+amount*y
    return y*(rms0/(np.sqrt(np.mean(y**2))+1e-12))

def track_features(x, sr):
    return dict(spec=smooth_spectrum(x, sr), lufs=integrated(x, sr), crest=crest_db(x, sr), width=width_db(x, sr), lra=lra(x, sr), transient=transient_db(x, sr))

def list_instrument_profiles():
    return sorted((os.path.splitext(os.path.basename(p))[0] for p in files_in(INSTR_DIR, ".json")), key=str.lower)

def load_instrument_profile(name):
    f = os.path.join(INSTR_DIR, name+".json")
    if not os.path.exists(f): raise RuntimeError("Instrument-Profil „%s“ nicht gefunden." % name)
    def check(d):
        check_values(d, "lufs", "crest", "transient", "width"); check_names(d, name); d["instrument"] = str(d.get("instrument") or "?"); d["effects"] = clean_effects(d.get("effects"))
    return read_profile(f, name, check)

def delete_instrument_profile(name):
    p = os.path.join(INSTR_DIR, name+".json")
    if not os.path.exists(p): raise RuntimeError("Profil nicht gefunden.")
    os.remove(p)

def log_skipped(why, n, log):
    """Repeats at the end which references are not part of the profile: the messages in between are easily missed. why: [(file, reason)]"""
    if why: log("Nur %d von %d Referenzen sind im Profil. Übersprungen: %s" % (n-len(why), n, "; ".join("%s: %s" % w for w in why)))

def none_usable(why):
    """Error when no reference is left. The same reason for all files is named once."""
    same = len({e for _, e in why}) == 1; return RuntimeError("Keine der Referenzen ist verwendbar.\n" + (why[0][1] if same and len(why) > 1 else "\n".join("%s: %s" % w for w in why)))

def learn_instrument_profile(files, name, instrument, separate=False, log=print, stems_dir=None, analyse_fx=True, model="auto", progress=None, cancel=None):
    """Learns an instrument profile from reference tracks (isolated stems, or full songs with separate=True).
    With separate=True all stems of every song are saved to stems_dir/<song>/ when stems_dir is given."""
    name = safe_name(name)
    if not files: raise RuntimeError("Keine Referenzdateien angegeben.")
    if separate and stems_dir: prepare_folder(stems_dir)
    rows = []; fxs = []; taken = OutputNames(); used = []; why = []
    def skip(p, e): why.append((os.path.basename(p), str(e))); log("  %s übersprungen: %s" % (os.path.basename(p), e))
    for i, p in enumerate(files):
        if cancel is not None and cancel.is_set(): raise Cancelled()
        log(os.path.splitext(os.path.basename(p))[0])
        try: x, sr, _ = load_audio(p, log=log)
        except RuntimeError as e: skip(p, e); continue
        if separate:
            try: x, sr = separate_instrument(p, instrument, log=log, save_dir=stems_dir, model=model, cancel=cancel, taken=taken,
                                             progress=(lambda f, i=i: progress((i+f)/len(files))) if progress else None)
            except Cancelled: raise
            except Exception as e: skip(p, e); continue
            if np.max(np.abs(x)) < 1e-3 or integrated(x, sr) < -60: skip(p, "Das Instrument „%s“ ist in diesem Song nicht zu hören." % instrument); continue
        f = track_features(x, sr); rows.append(f); used.append(os.path.basename(p))
        log("  %.1f LUFS, Crest %.1f dB, Transienten %+.1f dB, Breite %s" % (f["lufs"], f["crest"], f["transient"], width_text(f["width"])))
        if analyse_fx:
            if len(x) < FX_MIN_S*sr: log("    Die Datei ist zu kurz, um Delay, Chorus und Flanger zu erkennen. Dafür braucht es mindestens %d Sekunden." % FX_MIN_S)
            fx = analyse_effects(x, sr, log=log, cancel=cancel); fxs.append(fx)
            log("    Effekte: " + ("; ".join(describe_effect(k, v)+" (Konfidenz %.0f %%)" % (v["confidence"]*100) for k, v in fx.items()) if fx else "keine erkannt"))
        if progress: progress((i+1)/len(files))
    if cancel is not None and cancel.is_set(): raise Cancelled()          # cancelled during the last file: do not save (or replace) anything
    if not rows: raise none_usable(why)
    log_skipped(why, len(files), log)
    effects = merge_effects(fxs) if fxs else {}
    prof = dict(name=name, instrument=instrument, version=APP_VERSION, n=len(rows), sources=used, separated=bool(separate), effects=effects,
                lufs=float(np.median([r["lufs"] for r in rows])), crest=float(np.median([r["crest"] for r in rows])), width=float(np.median([r["width"] for r in rows])),
                lra=float(np.median([r["lra"] for r in rows])), transient=float(np.median([r["transient"] for r in rows])),
                f=FL.tolist(), spec=np.median(np.array([r["spec"] for r in rows]), axis=0).tolist())
    out = write_json(os.path.join(INSTR_DIR, name+".json"), prof)
    log("Instrument-Profil gespeichert: %s  (%s, %.1f LUFS, Crest %.1f dB)" % (out, instrument, prof["lufs"], prof["crest"]))
    return prof

# ---------------------------------------------------------------- effect analysis from the signal (tremolo, modulation, delay, reverb)
# Each effect leaves a trace that playing alone does not. Several properties of this trace are weighed into one probability.
# The weights (constant first) were fitted to 504 tracks with known effects (reverb: 192 held notes as well) and checked on 486 others: below 0.5 an effect counts as unsure.
# Delay is checked a second time (_DELAY_GRID): programmed parts repeat identical notes exactly on the grid. Fitted to 660 tracks and 900 programmed patterns.
# Checked as well on 180 stems that were mixed and separated again by the AI: reverb is found less often there, false findings are not more frequent.
_TREMOLO    = (-11.97, -0.1248, -0.0194, 13.82, -7.276, 2.198, -1.964, 0.312, -5.041, -3.852, -1.634, -4.458, 0.9365)
_MODULATION = (-13.5, 14.91, 14.51)
_DELAY      = (-0.544, 1.322, -0.5569, 1.389, -2.993, -1.146, 0.6448, -0.4204, 0.0563, -1.246, -4.798, -0.0582, -5.528, 20.7, 0.0887, 2.527)
_DELAY_GRID = (1.011, -1.28, -0.4729, -2.105, 1.926, -0.1937, -0.2813, -1.075, -0.2403, -1.976, 0.3924, 0.05782)
_REVERB     = (0.861, 0.1804, 0.0887, 0.3576, -0.1429, 0.0231, 0.0459, 1.722, 5.783, -0.6735, -0.0199, -0.1074, 0.6323, 0.3002, 0.0252, -0.0366, -0.0812, 0.026, -0.0075, -0.0494)
_REVERB_RT  = (-1.993, -0.0936, 0.2878, 0.5276, 1.029, -0.0172, 0.0098, 1.094, 0.0132, 0.2664, -0.0625, 0.0275, 0.154, -0.1074)
_REVERB_DB  = (-16.2, 3.182, 1.854, -0.6461, 0.0203, 0.4182, -0.046, -2.04, 0.9238, -3.85, -3.21, 3.536, 1.674, 0.233)

FX_KEYS = ("tremolo", "modulation", "delay", "reverb")

def _linear(feat, table): return table[0]+float(np.dot(table[1:], np.asarray(feat, float)))
def _prob(feat, table): return 1/(1+math.exp(-float(np.clip(_linear(feat, table), -30, 30))))

def _one_channel(x):
    """Mid signal, or the side signal where left and right cancel each other out."""
    M, S = ms(x); return M if np.sum(M**2) > 0.1*np.sum(S**2) else S

def _pulse_at(x, sr, rate):
    """Does the playing itself return at this rate? Compares the loudness curve with itself one to four swings later and with the best similarity at any interval.
    Patterns with small differences in velocity or timing escape _repeats, but a 'chorus' that swings exactly along with them is made of their notes."""
    q = max(1, int(round(sr/7350))); m = _one_channel(x); m = signal.resample_poly(m, 1, q) if q > 1 else m; fs = sr/q; b = signal.sosfiltfilt(signal.butter(2, [80, min(2800, 0.45*fs)], "bandpass", fs=fs, output="sos"), m)
    e = np.sqrt(np.maximum(signal.resample_poly(np.abs(signal.hilbert(b)), 1, 16), 0)); fe = fs/16; e = e-signal.sosfiltfilt(signal.butter(2, 0.3, "low", fs=fe, output="sos"), e)
    r = _self_similarity(e); w = max(1, int(0.01*fe)); best = float(r[int(0.08*fe):].max(initial=0.0))
    at = [float(r[max(0, i-v):i+v+1].max(initial=0.0)) for i, v in ((int(round(k*fe/rate)), max(w, int(0.01*fe/rate)) if k == 1 else w) for k in (1, 2, 3, 4))]          # the measured rate is good for about 1 %
    return at[0] > max(0.4, 0.7*best) or max(at) > max(0.6, 0.9*best)

def _self_similarity(b):
    """Normalised autocorrelation for intervals up to half the length."""
    n = len(b); nf = int(2**np.ceil(np.log2(2*n))); ac = np.fft.irfft(np.abs(np.fft.rfft(b, nf))**2, nf)[:n//2]; c = np.concatenate([[0], np.cumsum(b**2)]); k = np.arange(n//2)
    return ac/(np.sqrt(c[n-k]*(c[n]-c[k]))+1e-9*c[n]+1e-20)

def _repeats(x, sr):
    """How exactly does the signal repeat itself after some interval? 1 = sample by sample, as from a step sequencer or a loop, played music stays below 0.7.
    A chorus, flanger or tremolo with a rate of its own would be at another point of its swing the next time – so above REPEAT_MAX there is none."""
    q = max(1, int(round(sr/7350))); m = _one_channel(x); m = signal.resample_poly(m, 1, q) if q > 1 else m; fs = sr/q; b = signal.sosfiltfilt(signal.butter(2, [80, min(2800, 0.45*fs)], "bandpass", fs=fs, output="sos"), m)
    return float(_self_similarity(b)[int(0.08*fs):].max(initial=0.0))
REPEAT_MAX = 0.96

# --- Tremolo: one gain curve for all bands, at a constant rate over the whole excerpt.
def analyse_tremolo(x, sr):
    """Level swings that all bands share, in the same phase from beginning to end. Playing in time does that too, but with sharp attacks
    (overtones in the curve), differently in every band, and with relatives at half or a third of the rate."""
    hop = int(0.008*sr); fs = sr/hop; m = _one_channel(x); n = len(m)//hop; E = []
    if n < 4*fs: return None
    for lo, hi in ((150, 400), (400, 900), (900, 1800), (1800, 3500), (3500, 8000)):
        if lo >= 0.4*sr: continue
        b = signal.sosfiltfilt(signal.butter(2, [lo, min(hi, 0.45*sr)], "bandpass", fs=sr, output="sos"), m); e = (b[:n*hop]**2).reshape(n, hop).mean(axis=1)
        E.append(10*np.log10(np.convolve(e, [0.25, 0.5, 0.25], "same")+1e-12))
    E = np.array(E); top = np.percentile(E, 95, axis=1, keepdims=True); W = (E > top-38) & (E > -95); use = (W.mean(axis=1) > 0.25) & (top[:, 0] > top.max()-45)
    if not use.any(): return None
    E, W = E[use], W[use].astype(float); t = np.arange(n)/fs; ker = np.hanning(int(fs) | 1)
    mu = np.array([np.convolve(e*w, ker, "same")/(np.convolve(w, ker, "same")+1e-9) for e, w in zip(E, W)]); D = np.clip(E-mu, -25, 25)*W          # the swing around the level of the last second
    nfft = int(2**np.ceil(np.log2(n*8))); A = 2*np.fft.rfft(D, nfft)/W.sum(axis=1, keepdims=True); f = np.fft.rfftfreq(nfft, 1/fs); df = f[1]; C = np.abs(A.mean(axis=0)); ix = np.where((f >= 0.8) & (f <= 12))[0]; seg = C[ix].copy(); best = None
    for _ in range(3):
        q = int(seg.argmax()); j = ix[q]; r = f[j]; a = A[:, j]; c = C[j]; bg = np.median(C[ix]); seg[max(0, q-int(0.15/df)):q+int(0.15/df)+1] = 0
        if c <= 0: continue
        w0 = int(max(2.5, 4/r)*fs); z = []
        for s in range(0, n-w0+1, w0//2):                       # window by window: same depth, same phase?
            ww = W[:, s:s+w0]
            if ww.mean() >= 0.5: z.append((2*(D[:, s:s+w0]*np.exp(-2j*np.pi*r*t[s:s+w0])).sum(axis=1)/np.maximum(ww.sum(axis=1), w0*0.3)).mean())
        if len(z) < 4: continue
        u = np.array(z)*np.exp(-1j*np.angle(a.mean())); NB = 24; b = np.floor((r*t) % 1*NB).astype(int)
        curve = np.array([D[:, b == k].sum()/(W[:, b == k].sum()+1e-9) for k in range(NB)]); F = np.abs(np.fft.rfft(curve))/NB*2; dv = np.diff(np.append(curve, curve[0])); mean = np.abs(a).mean()+1e-9
        at = lambda v: float(C[max(0, int(v/df)-16):int(v/df)+17].max())
        feat = (min(c, 10), np.log(c/bg), c/mean, min(np.std(np.abs(a))/mean, 1.5), np.mean((np.abs(np.angle(u)) < 0.6) & (np.abs(u) > 0.4*c)), min(np.std(u)/c, 2), np.percentile(u.real, 15)/c,
                min(F[2]/(F[1]+1e-9), 1.5), min(F[3]/(F[1]+1e-9), 1), abs((dv**3).mean()/((dv**2).mean()**1.5+1e-9)), min(max(at(r/2), at(r/4), at(r/3), at(r*2/3), at(r*3/2))/c, 1.5), np.log(r))
        p = _prob(feat, _TREMOLO)
        if best is None or p > best[0]: best = (p, r, F[1])
    if best is None or best[0] < 0.3: return None
    depth = np.arange(1, 24.1, 0.25); g = 20*np.log10(1-(1-10**(-depth[:, None]/20))*(0.5-0.5*np.cos(2*np.pi*(np.arange(24)+0.5)/24))); swing = np.abs(np.fft.rfft(g, axis=1))[:, 1]/12
    return dict(rate_hz=round(float(best[1]), 2), depth_db=round(float(1.1*depth[int(np.argmin(np.abs(swing-best[2])))]), 1), confidence=round(float(best[0]), 2))

# --- Chorus and flanger: the signal plus a copy of itself whose short delay swings like a sine (LFO).
_DRIFT = np.arange(-30.0, 30.1, 6.0)            # how fast the delay of the copy moves, ms per second

def _copy_map(x, sr, win=0.055, hop=0.03, hi=0.024):
    """Similarity of every short frame with the signal a little earlier, over the delay and its drift (a moving delay stretches the copy).
    Returns map (drift, frame, delay in samples), frame weights, sample rate of the delays, seconds per frame."""
    q = max(1, int(round(sr/22050))); m = signal.resample_poly(x, 1, q) if q > 1 else x; fs = sr/q
    m = signal.sosfilt(signal.butter(2, [250, min(8500, 0.45*fs)], "bandpass", fs=fs, output="sos"), m).astype(np.float32)
    n, h, pad, L = int(win*fs), int(hop*fs), int(hi*fs)+4, int(hi*fs)+2; nf = int(2**np.ceil(np.log2(2*n+pad))); f = np.fft.rfftfreq(nf, 1/fs)
    s = np.arange(pad, len(m)-n-4, h); u = np.arange(n); w = np.hanning(n).astype(np.float32); X = np.fft.rfft(m[s[:, None]+u]*w, nf).astype(np.complex64); P = np.abs(X)**2
    # flatten the spectrum: otherwise the pitch of the music outweighs the copy
    k = max(3, int(700/(fs/nf))); c = np.cumsum(np.concatenate([np.zeros((len(P), 1)), P], axis=1), axis=1); i = np.arange(P.shape[1]); a, e = np.maximum(0, i-k), np.minimum(P.shape[1], i+k+1)
    sm = ((c[:, e]-c[:, a])/(e-a)).astype(np.float32); H = ((f > 300) & (f < 8000))/(sm+3e-4*sm.max(axis=1, keepdims=True)+1e-20)
    lev = np.sqrt(P.sum(axis=1)); on = lev > lev.max()*10**(-45/20); A = np.empty((len(_DRIFT), len(s), L), np.float32); v = u-(n-1)/2
    for j, drift in enumerate(_DRIFT):
        pos = v*(1-drift*1e-3)+(n-1)/2; i0 = np.floor(pos).astype(int); fr = (pos-i0).astype(np.float32)
        G = m[s[:, None]+i0]*(1-fr)+m[s[:, None]+i0+1]*fr; A[j] = np.fft.irfft(X*np.conj(np.fft.rfft(G*w, nf))*H, nf)[:, :L]
    A /= (np.fft.irfft(P*H, nf)[:, :1]+1e-12)[None]; A *= on[None, :, None]
    return A, (np.sqrt(np.clip(lev/np.percentile(lev[on], 60), 0, 1))*on).astype(np.float32), fs, h/fs

def _fit_lfo(A, w, fs, dt, rate_max=3.5):
    """The sine-shaped path through the map with the highest similarity: dict(rate Hz, centre ms, depth ms, contrast to the delays beside the
    path, clear = part of the frames where it stands out, active = seconds with sound)."""
    nd, T, L = A.shape; lo = max(2, int(0.0006*fs)); step = _DRIFT[1]-_DRIFT[0]; t = np.arange(T)*dt; C = np.clip(A, -0.1, 0.35)
    mu = (C*w[None, :, None]).sum(axis=1, keepdims=True)/w.sum(); B = (C-mu)*w[None, :, None]; B[:, :, :lo] = 0; M = B.copy()
    for j, c in ((1, 0.6), (2, 0.2)): M[:, :, :-j] += c*B[:, :, j:]; M[:, :, j:] += c*B[:, :, :-j]
    def path(tt, p):
        """p: rows of rate, phase, centre, depth -> indices (drift, delay) and which are inside the map"""
        a = 2*np.pi*p[:, 0:1]*tt[None]+p[:, 1:2]; d = (p[:, 2:3]+p[:, 3:4]*np.sin(a))*1e-3*fs; dr = p[:, 3:4]*2*np.pi*p[:, 0:1]*np.cos(a)
        return np.clip(np.round((dr-_DRIFT[0])/step).astype(np.int32), 0, nd-1), np.clip(np.round(d).astype(np.int32), 0, L-1), (d >= lo) & (d < L-1)
    # 1. the rate: a pattern that swings with the LFO comes back after every period, so the map resembles itself 1/rate, 2/rate, 3/rate ... later
    nfft = int(2**np.ceil(np.log2(2*T))); S = np.zeros(nfft//2+1)
    for j in range(nd): S += (np.abs(np.fft.rfft(M[j], nfft, axis=0))**2).sum(axis=1)
    S = np.fft.irfft(S, nfft)[:int(0.8*T)]/(T-np.arange(int(0.8*T))); S -= ndimage.median_filter(S, int(1.2/dt) | 1, mode="nearest"); S[:int(0.2/dt)] = 0
    tau = np.arange(len(S))*dt; period = np.exp(np.arange(np.log(1/rate_max), np.log(12.5), 0.0004)); H = np.zeros(len(period)); n = np.minimum(40, tau[-1]/period).astype(int)
    for k in range(1, int(n.max())+1): on = n >= k; H[on] += np.interp(k*period[on], tau, S)
    H /= np.maximum(n, 1)**0.5; cand = []; h = H.copy()
    while len(cand) < 20 and h.max() > 0: i = int(h.argmax()); cand.append(1/float(period[i])); h[np.abs(period/period[i]-1) < 0.03] = 0
    # 2. for these rates: fold the map over one period (notes and hits average out) and look for the sine in it
    NB = 64; th = 2*np.pi*(np.arange(NB)+0.5)/NB; wl = min(T, int(20/dt)); s = int(np.argmax(np.convolve(w, np.ones(wl), "valid"))); seg = M[:, s:s+wl].transpose(1, 0, 2).reshape(wl, -1); tt = t[s:s+wl]
    deps = np.concatenate([np.arange(0.2, 2, 0.15), np.arange(2, 6.1, 0.25)]); pad = int(6.3e-3*fs)+2; found = []; turn = (np.arange(NB)[:, None]+np.arange(NB)[None]) % NB          # [phase, bin]
    for r0 in cand:
        rb = r0+np.arange(-2, 3)*0.002; rb = rb[rb > 0.05]; one = np.zeros((len(rb)*NB, wl), np.float32); ph = np.floor((rb[:, None]*tt[None]) % 1*NB).astype(int)
        one[(np.arange(len(rb))[:, None]*NB+ph).ravel(), np.tile(np.arange(wl), len(rb))] = 1; G = np.pad((one@seg).reshape(len(rb), NB, nd, L), ((0, 0), (0, 0), (0, 0), (pad, pad)))
        for r, g in zip(rb, G):
            view = np.lib.stride_tricks.sliding_window_view(g, L, axis=2)                       # [bin, drift, shift] -> the delays from there on
            for d in deps:
                if d*2*np.pi*r > 33: break
                dr = np.clip(np.round((d*2*np.pi*r*np.cos(th)-_DRIFT[0])/step).astype(int), 0, nd-1); sh = np.round(d*np.sin(th)*1e-3*fs).astype(int)+pad
                v = np.zeros((NB, L), np.float32)
                for q in range(NB): v += view[turn[:, q], dr[q], sh[q]]
                v[:, :max(lo, int((d+0.1)*1e-3*fs))] = 0; v[:, L-int(d*1e-3*fs)-1:] = 0; o, c = np.unravel_index(int(v.argmax()), v.shape); found.append((float(v[o, c]), np.array([r, -2*np.pi*o/NB, c/fs*1e3, d])))
    found.sort(key=lambda f: -f[0]); pick = []
    for f in found:
        if all(abs(f[1][0]-o[1][0]) > 0.02 or abs(f[1][2]-o[1][2]) > 1 for o in pick): pick.append(f)
        if len(pick) == 5: break
    # 3. refine, first on that part, then on the whole excerpt
    def refine(a, b, p, width):
        seg, tt = M[:, a:b], t[a:b]; fr = np.arange(b-a)[None]
        def score(q): j, i, ok = path(tt, q); return (seg[j, fr, i]*ok).sum(axis=1)
        g = np.array(np.meshgrid(*[np.array([-1, -0.5, 0, 0.5, 1])*q for q in width], indexing="ij")).reshape(4, -1).T; v = float(score(p[None])[0])
        for _ in range(3):
            q = p+g; q[:, 1] -= 2*np.pi*g[:, 0]*tt.mean(); q[:, 3] = np.maximum(q[:, 3], 0.1); z = score(q); j = int(z.argmax())
            if z[j] <= v: break
            v, p = float(z[j]), q[j]
        return v, p
    best = None
    for _v, p in pick:
        _v, p = refine(s, s+wl, p, (0.002, 0.08, 0.08, 0.12)); _v, p = refine(s, s+wl, p, (0.001, 0.04, 0.04, 0.05)); v, p = refine(0, T, p, (0.002, 0.08, 0.05, 0.05))
        if best is None or v > best[0]: best = (v, p)
    p = refine(0, T, best[1], (0.0005, 0.03, 0.03, 0.03))[1]
    j, i, ok = path(t, p[None]); on = (w > 0.3) & ok[0]
    if on.sum() < 20: return None
    R = A-mu; fr = np.arange(T); more = R[j[0], fr, i[0]].astype(float)
    for d in (-0.3, -0.2, 0.2, 0.3): a, b, k = path(t, p[None]+[0, 0, d, 0]); more -= np.where(k[0], R[a[0], fr, b[0]], 0)/4             # against the delays right beside the path
    return dict(rate=float(p[0]), centre=float(p[2]), depth=float(p[3]), contrast=float(np.median(more[on])), clear=float(np.mean(more[on] > 0.04)), active=float(on.sum()*dt))

def analyse_modulation(x, sr):
    """Chorus or flanger: rate, depth and centre of the swinging copy, followed through the whole excerpt."""
    if len(x) < 12*sr: return None
    c = int(np.sum(x[:, 1]**2) > 1.05*np.sum(x[:, 0]**2))           # one channel: a stereo chorus moves left and right differently
    A, w, fs, dt = _copy_map(x[:, c], sr)
    r = _fit_lfo(A, w, fs, dt) if w.sum() > 20 else None
    if r is None or r["active"] < 8 or r["active"]*r["rate"] < 1.5: return None             # too little to hear the LFO in
    p = _prob((r["contrast"], r["clear"]), _MODULATION)
    if p < 0.3: return None
    return dict(kind="Flanger" if r["centre"] < 5 else "Chorus", rate_hz=round(r["rate"], 2), depth_ms=round(r["depth"], 2), centre_ms=round(r["centre"], 2), feedback=0.0, confidence=round(p, 2))

# --- Echo: an exact, weaker copy of everything that was played, always at the same distance.
def _echo_band(x, sr):
    q = max(1, int(round(sr/11025))); m = _one_channel(x); m = signal.resample_poly(m, 1, q) if q > 1 else m; fs = sr/q
    return signal.sosfiltfilt(signal.butter(2, [250, min(4800, 0.45*fs)], "bandpass", fs=fs, output="sos"), m), fs

def _lag_curves(b, fs, win=6.0, hi=1.5):
    """Autocorrelation of 6-s windows with a flattened spectrum (a copy stands out as a narrow peak, whatever was played)."""
    W = int(win*fs); nf = int(2**np.ceil(np.log2(2*W))); n = int(hi*fs)+40; lev = np.sqrt(np.mean(b**2)); w = np.hanning(W); k = max(3, int(60/(fs/nf))); f = np.fft.rfftfreq(nf, 1/fs); use = (f > 250) & (f < 4800)
    i = np.arange(len(f)); a, e = np.maximum(0, i-k), np.minimum(len(f), i+k+1); ww = np.fft.irfft(np.abs(np.fft.rfft(w, nf))**2, nf)[:n]; ww = np.maximum(ww/ww[0], 0.2); rows = []
    for s in range(0, len(b)-W+1, W//2):
        seg = b[s:s+W]
        if np.sqrt(np.mean(seg**2)) < 0.1*lev: continue
        P = np.abs(np.fft.rfft(seg*w, nf))**2; c = np.cumsum(np.concatenate([[0], P])); sm = (c[e]-c[a])/(e-a); ac = np.fft.irfft(P/(sm+1e-3*sm.max()+1e-20)*use, nf); rows.append(ac[:n]/ac[0]/ww)
    return np.array(rows)

def _copies(b, fs, d, length=0.06, tol=0.0012):
    """Short frames compared with what follows d samples later: level of the frame, similarity, gain and exact offset of the later one."""
    n = int(length*fs); s = np.arange(0, len(b)-d-2*n, n//2); K = max(1, int(tol*fs)); nf = int(2**np.ceil(np.log2(2*n+2*K)))
    A = b[s[:, None]+np.arange(n)]; C = b[s[:, None]+d-K+np.arange(n+2*K)]; X = np.fft.irfft(np.conj(np.fft.rfft(A, nf))*np.fft.rfft(C, nf), nf)[:, :2*K+1]
    ea = (A**2).sum(axis=1); cs = np.cumsum(np.concatenate([np.zeros((len(s), 1)), C**2], axis=1), axis=1); rho = X/np.sqrt(ea[:, None]*(cs[:, n:n+2*K+1]-cs[:, :2*K+1])+1e-20); j = rho.argmax(axis=1); q = np.arange(len(s))
    return ea, rho[q, j], X[q, j]/(ea+1e-20), j-K

def analyse_delay(x, sr, known=None):
    """Echo time, level and feedback. Candidates are isolated peaks of the autocorrelation (the pitch of a note gives a whole lattice of peaks);
    then every loud moment is compared with what follows one delay later: an echo is never louder than its source, always equally far away and
    equally much weaker – music that repeats itself is not. A step sequencer comes close to that, so a second check looks for what speaks against an
    echo: places where the copy is missing, copies as loud as their source, other intervals that repeat just as well.
    known: (seconds, confidence) of an echo that the AI found."""
    if len(x) < 15*sr: return None
    b, fs = _echo_band(x, sr); rows = _lag_curves(b, fs)
    if len(rows) < 2: return None
    m = rows.mean(axis=0); lo, hi = int(0.05*fs), int(1.5*fs); sd = 1.4826*np.median(np.abs(m[lo:hi]-np.median(m[lo:hi])))+1e-9; sds = 1.4826*np.median(np.abs(rows[:, lo:hi]-np.median(rows[:, lo:hi], axis=1, keepdims=True)), axis=1)+1e-9
    g, r = int(0.004*fs), int(0.03*fs); mx = ndimage.maximum_filter1d(m, r-g); o = (r+g)//2; left = np.concatenate([np.full(o, 9.0), mx[:-o]]); right = np.concatenate([mx[o:], np.full(o, 9.0)]); alone = m/np.maximum(np.maximum(left, right), 1e-4)
    rank = np.where(m > 3*sd, np.minimum(alone, 6)*np.sqrt(np.maximum(m/sd, 0)), 0)[int(0.055*fs):hi]; w = max(1, int(0.0008*fs)); found = []; lags = []
    while len(lags) < 8 and rank.max() > 0: i = int(rank.argmax()); lags.append(i+int(0.055*fs)); rank[max(0, i-g):i+g+1] = 0
    peak = lambda k: float(m[k-w:k+w+1].max()); others = [(k/fs, peak(k)) for k in lags]; csum = np.concatenate([[0], np.cumsum(b**2)])
    if known: lags = [int(round(known[0]*fs))]
    for k in lags:
        T = k/fs; pk = peak(k); near = lambda q: float(m[max(0, int(q)-2*w):int(q)+2*w+1].max()/max(pk, 1e-6)) if int(q)+2*w+1 < len(m) else 0.0
        ea, rho, gain, off = _copies(b, fs, k); on = ea > ea.max()*1e-3; same = on & (rho > 0.75); top = on & (ea > np.percentile(ea[on], 50)); ts = top & (rho > 0.75); db = 20*np.log10(np.abs(gain)+1e-6)
        share = ts.sum()/max(1, top.sum()); med = float(np.median(db[ts])) if ts.any() else -9.0; iqr = float(np.subtract(*np.percentile(db[ts], [75, 25]))) if ts.sum() > 3 else 12.0
        louder = float(np.mean(db[same] > -1)) if same.mean()*len(same) > 0.01*on.sum() else 0.3; few = float(same.sum() < 0.01*on.sum()); jitter = float(np.std(off[same])/fs*1e3) if same.sum() > 3 else 1.5
        iso = np.log(np.clip(alone[k-w:k+w+1].max(), 0.3, 20)); short = max(0.0, np.log(0.14/T)); ls = np.log(np.clip(share, 0.02, 0.6)/0.02); fb = near(2*k)
        feat = (iso, np.log(max(pk/sd, 1)), np.mean(rows[:, k-w:k+w+1].max(axis=1) > 3.5*sds), min(near(k/2), 1.5) if k/2 > lo else 0.0, min(fb, 1), ls, max(0, abs(med+9.5)-5), min(iqr, 8), 1-(float(np.mean(np.abs(db[ts]-med) < 2)) if ts.any() else 0.0), louder, jitter, short, iso*short, few, max(0, np.log(max(pk, 1e-6)/0.15))*(ls < 1.5))
        p = float(np.clip(_linear(feat, _DELAY), -5, 6)); g = 10**(med/20) if ts.any() else 0.3; n = int(0.06*fs); s = np.arange(len(ea))*(n//2)
        later = np.sqrt((csum[s+k+n]-csum[s+k])/(ea+1e-20)); weaker = top & (later < 1.2); enough = weaker.sum() > 3              # level of what follows, compared with the moment itself
        again = [q/max(pk, 1e-6) for t, q in others if all(min(abs(a/c-i)*c for i in (1, 2, 3)) >= 0.006 for a, c in ((t, T), (T, t)))]
        against = (float(np.mean(later[ts] > 0.89)) if ts.any() else 0.0, float(np.mean(later[top] < g/2)) if top.any() else 0.0, float(np.mean(gain[weaker] < g/3)) if enough else 0.2,
                   float(np.clip(np.percentile(gain[weaker]/g, 15), 0, 1)) if enough else 0.5, max(0.0, 20*math.log10(float(np.median(later[ts]))+1e-6)+5) if ts.any() else 0.0,
                   float(np.median(rho[weaker])) if weaker.any() else 0.0, min(max(again+[0.0]), 1.5), float(np.sum(np.array(again+[0.0]) > 0.6)), louder, p, float(ts.sum() < 8))
        found.append((_prob(against, _DELAY_GRID), T, med, pk, bool(ts.any())))
    best = max(found, default=None)
    if best is None or max(best[0], known[1] if known else 0) < 0.3: return None
    p, T, med, pk, seen = best; level = 10**((med+1)/20) if seen else max(pk, 0.0)             # + 1 dB: what filters in the echo take away from the similar part
    if known: T = known[0]; p = max(p, known[1] if p > 0.33 or _repeats(x, sr) < 0.8 else min(known[1], 0.45))          # in programmed parts the AI takes notes for echoes as well
    def height(s): i = int(round(s*fs)); return float(signal.resample_poly(m[i-24:i+25], 4, 1)[60:-60].max()) if i+25 < len(m) else 0.0         # between two samples the peak is higher
    fb = height(2*T)/max(height(T), 1e-6)
    if fb >= 0.8: p = min(p, 0.45)                   # the second echo as loud as the first: rather notes at the same distance
    return dict(time_s=round(T, 4), level=round(float(np.clip(level, 0.05, 0.9)), 2), feedback=round(float(np.clip(fb if fb > 0.06 else 0, 0, 0.8)), 2), confidence=round(float(p), 2))

# --- Reverb: what is left after notes and hits end.
def _falls(x, sr, win=0.16):
    """How far single frequencies fall within 120 and 250 ms (90, 98 and 99.5 % of the loud moments fall less, in dB). A note that is released or
    changes pitch vanishes at once without reverb, however slowly the instrument itself dies away; with reverb its pitch sounds on below the next note."""
    m = _one_channel(x); q = max(1, int(round(sr/11025))); m = signal.resample_poly(m, 1, q) if q > 1 else m; fs = sr/q; hop = int(0.01*fs); W = int(win*fs); out = []
    f, _t, Z = signal.stft(m, fs, window="hann", nperseg=W, noverlap=W-hop, nfft=2*W, boundary=None, padded=False); L = 10*np.log10(np.abs(Z[(f > 150) & (f < 4500)])**2+1e-16); top = np.percentile(L, 99, axis=1, keepdims=True)
    for dt in (0.12, 0.25):
        k = int(round((dt+win-0.08)*fs/hop)); a = L[:, :-k]; on = (a > top-10) & (a > L.max()-45); d = (a-L[:, k:])[on]
        if len(d) < 50: out += [0.0]*3; continue
        o = np.argsort(d); c = np.cumsum(10**(a[on][o]/20)); out += [min(float(d[o][min(len(d)-1, np.searchsorted(c, s*c[-1]))]), 80.0) for s in (0.9, 0.98, 0.995)]
    return out

def _below_tail(x, sr, rt60, wet_db):
    """How many dB quieter than the tail of this reverb does it usually get within 0.3 s after a loud moment? A real tail does not allow that (measured: at most 2)."""
    h = int(0.004*sr); k = int(0.3*sr/h); m = signal.sosfiltfilt(signal.butter(2, 150, "highpass", fs=sr, output="sos"), x, axis=0); n = len(m)//h
    if n < 2*k: return 0.0
    e = 10*np.log10((m[:n*h].reshape(n, h, -1)**2).mean(axis=(1, 2))+1e-13); low = ndimage.minimum_filter1d(e, k, origin=-(k//2))[:n-k]; loud = e[:n-k] > np.percentile(e, 95)-12
    return float(10*np.log10(float(np.mean(m**2))+1e-13)+wet_db-60/rt60*0.3-np.median(low[loud])) if loud.sum() >= 20 else 0.0

def analyse_reverb(x, sr):
    """Decays after note ends, band by band, in two slopes: first the sound itself, then the tail. Decay time and share of the reverb follow from
    the slope and the height of the tail; the two channels of a reverb tail also differ more than those of the sound itself. Strings and keys die
    away on their own as well, so _falls decides whether there is a tail at all."""
    hop = int(0.01*sr); n = len(x)//hop; fs = sr/hop; rt, l0, weight, coh, coha, band = [], [], [], [], [], []; ker = np.ones(3)/3
    if n < 2*fs: return None
    for lo, hi in ((400, 1000), (1000, 2000), (2000, 4000), (4000, 8000)):
        if lo >= 0.4*sr: band.append(None); continue
        b = signal.sosfiltfilt(signal.butter(2, [lo, min(hi, 0.45*sr)], "bandpass", fs=sr, output="sos"), x, axis=0)[:n*hop].reshape(n, hop, 2); ll, rr = [np.convolve((b[:, :, c]**2).mean(axis=1), ker, "same") for c in (0, 1)]; lr = np.convolve((b[:, :, 0]*b[:, :, 1]).mean(axis=1), ker, "same")
        e = 10*np.log10(ll+rr+1e-14); cc = lr/np.sqrt(ll*rr+1e-20); top = np.percentile(e, 97); i = 5; mine = []
        while i < n-int(0.3*fs):
            if e[i] < top-22 or e[i] < e[max(0, i-5):i+6].max()-0.01: i += 1; continue                                # starts at a peak
            seg = e[i:i+int(3*fs)]; up = np.where(seg > np.minimum.accumulate(seg)+2.5)[0]; k = int(up[0]) if len(up) else len(seg); low = seg < top-62
            if low.any(): k = min(k, int(np.argmax(low)))
            if k < int(0.18*fs) or seg[0]-seg[:k].min() < 9: i += max(3, k//2); continue
            t = np.arange(k)/fs; best = None
            for s in range(2, max(3, k-int(0.12*fs)), max(1, k//14)):
                line = np.polyfit(t[s:k], seg[s:k], 1); r = seg[s:k]-np.polyval(line, t[s:k]); r0 = seg[:s+1]-np.interp(t[:s+1], [0, t[s]], [seg[0], np.polyval(line, t[s])]); sse = (r**2).sum()+(r0**2).sum()
                if best is None or sse < best[0]: best = (sse, s, line, np.sqrt((r**2).mean()))
            _sse, s, line, rms = best; drop = -line[0]*(t[k-1]-t[s])
            if line[0] < -4 and drop > 5 and rms < 2.5:
                mine.append(-60/line[0]); l0.append(line[1]-seg[0]); weight.append(min(drop, 30)); coh.append(np.median(cc[i+s:i+k])); coha.append(np.median(cc[max(0, i-3):i+3]))
            i += max(3, k)
        rt += mine; band.append(np.percentile(mine, 30) if len(mine) >= 4 else None)
    if len(rt) < 5: return None
    rt, l0, o = np.array(rt), np.array(l0), np.argsort(rt); cw = np.cumsum(np.array(weight)[o])/np.sum(weight); q20, q25, q30, q50, q75 = [rt[o][min(len(rt)-1, int(np.searchsorted(cw, a)))] for a in (0.2, 0.25, 0.3, 0.5, 0.75)]
    near = np.abs(np.log(rt/q30)) < 0.35; lb = [np.log(b if b else q50) for b in band]
    feat = (np.log(q20), np.log(q50), np.log(q75), np.log(q75/q25), np.clip(np.median(l0), -25, 10), np.clip(np.median(l0[near]), -25, 15), near.mean(), np.median(coha)-np.median(coh), np.median(coh), lb[1], lb[2], np.log(len(rt)), lb[0])
    p = _prob((*feat, *_falls(x, sr)), _REVERB)
    if p < 0.3: return None
    rt60 = float(np.clip(math.exp(_linear(feat, _REVERB_RT)), 0.3, 6)); wet_db = float(np.clip(_linear(feat, _REVERB_DB), -24, -3))
    if _below_tail(x, sr, rt60, wet_db) > 6: return None     # silence between the notes, where the tail would be
    r = dict(rt60_s=round(rt60, 2), wet_db=round(wet_db, 1), confidence=round(p, 2))
    try:                                                    # the same decay time and level with the program's own reverb
        rooms, rts = _rt_table(sr, 0.5); room = float(rooms[int(np.argmin(np.abs(np.log(np.maximum(rts, 0.05)/rt60))))]); own = reverb_wet(x, sr, room, 0.5)
        g = math.sqrt(float(np.mean(x**2))/(1+10**(wet_db/10))/(float(np.mean(own**2))+1e-14))*10**(wet_db/20); return dict(r, wet=round(float(np.clip(g, 0.0, 2.0)), 3), room_size=round(room, 3), damping=0.5, predelay_ms=0.0)
    except ImportError: return dict(r, wet=round(10**(wet_db/20), 3))

def analyse_effects_heuristic(x, sr, log=print, cancel=None, want=FX_KEYS):
    """Effects measured on the signal alone (no AI)."""
    ex = active_excerpt(x, sr); fx = {}
    if np.abs(ex).max(initial=0) < 1e-4: return fx                 # silence
    for key, fn in (("tremolo", analyse_tremolo), ("modulation", analyse_modulation), ("delay", analyse_delay), ("reverb", analyse_reverb)):
        if cancel is not None and cancel.is_set(): raise Cancelled()
        if key not in want: continue
        try:
            r = fn(ex, sr)
            if r: fx[key] = dict(r, method="Messung")
        except Exception as e:
            log("  Effekt-Analyse %s übersprungen: %s" % (key, e))
    swings = [k for k in ("tremolo", "modulation") if k in fx and fx[k]["confidence"] >= 0.5]
    if swings:
        r = _repeats(ex, sr); both = "modulation" in swings and r <= REPEAT_MAX            # a chorus is there and hides the exact repetition
        for k in swings:
            if r > (0.7 if k == "tremolo" and both else REPEAT_MAX): fx[k]["confidence"] = 0.4
        if "modulation" in swings and fx["modulation"]["confidence"] >= 0.5 and _pulse_at(ex, sr, fx["modulation"]["rate_hz"]): fx["modulation"]["confidence"] = 0.4
    return fx

# ---------------------------------------------------------------- AI-assisted effect analysis
# The De-Echo model splits the excerpt into "no echo" + echo. If the echo is an exact later copy of the rest, that is a delay – its time is known,
# level and feedback are measured on the original. Reverb is not taken from the separation: the model puts most of it into the echo, a De-Reverb
# model after it found only a quarter of the known reverbs (the measurement on the original: three quarters).
FX_EXCERPT_S = 40.0; FX_MIN_S = 15             # shorter tracks give too little for delay and modulation

def active_excerpt(x, sr, seconds=FX_EXCERPT_S, start=False):
    """The most active part of a signal (seconds long), so the costly analysis does not run over whole songs.
    start=True also returns its first sample index."""
    n = int(seconds*sr); s0 = 0
    if len(x) > n:
        hop = sr//2; e = (x[:len(x)//hop*hop]**2).reshape(-1, hop, x.shape[1]).mean(axis=(1, 2))
        k = max(1, n//hop); c = np.convolve(e, np.ones(k), mode="valid"); s0 = int(np.argmax(c))*hop
    return (x[s0:s0+n], s0) if start else x[s0:s0+n]

def separate_array(x, sr, model, log=print, cancel=None, progress=None):
    """Runs a separation model on an in-memory signal. Returns dict key -> float64 (n,2) arrays of the same length."""
    tmp = os.path.join(USER_DIR, "stems_tmp"); os.makedirs(tmp, exist_ok=True)
    src = os.path.join(tmp, "fx_%d_%d.wav" % (os.getpid(), int(time.time()*1000))); _ACTIVE_TMP.add(src); sf.write(src, x.astype(np.float32), sr, subtype="FLOAT")
    try:
        outs, work, used = separate(src, model, log=lambda m: None, progress=progress, cancel=cancel, sr=sr)
        try:
            res = {}
            for k, p in outs.items():
                y, s2 = sf.read(p, dtype="float64", always_2d=True)
                if y.shape[1] == 1: y = np.repeat(y, 2, axis=1)
                if s2 != sr: y = signal.resample_poly(y, sr, s2, axis=0)
                y = y[:len(x), :2]
                if len(y) < len(x): y = np.concatenate([y, np.zeros((len(x)-len(y), 2))])
                res[k] = y
            return res
        finally:
            drop_tmp(work)
    finally:
        _ACTIVE_TMP.discard(src)
        try: os.remove(src)
        except OSError: pass

def _pick(outs, keys):
    for k in keys:
        if k in outs: return outs[k]
    return None

def _band(m, sr, lo=150.0, hi=8000.0):
    sos = signal.butter(2, [lo, min(hi, 0.45*sr)], "bandpass", fs=sr, output="sos"); return signal.sosfiltfilt(sos, m, axis=0)

def comb_echo(x, sr, time_s, feedback):
    """Echo part of a feedback delay: x(t−T) + fb·x(t−2T) + fb²·x(t−3T) … (without the dry signal)."""
    T = max(1, int(round(time_s*sr))); n = len(x); e = np.zeros_like(x)
    if T >= n: return e
    e[T:] = x[:n-T]
    fb = float(np.clip(feedback, 0.0, 0.95))
    if fb > 1e-3:
        for s0 in range(2*T, n, T):
            k = min(T, n-s0); e[s0:s0+k] += fb*e[s0-T:s0-T+k]
    return e

def estimate_tempo(x, sr, lo_bpm=60.0, hi_bpm=190.0):
    """Tempo (BPM) of a signal from the autocorrelation of its onset envelope (spectral flux of band envelopes).
    Local: on an excerpt it gives the tempo of that passage, so tempo changes elsewhere in the song do not matter."""
    hop = max(1, int(0.01*sr)); fs = sr/hop; flux = None
    for lo, hi in ((40, 200), (200, 1500), (1500, 6000)):
        if lo >= 0.45*sr: continue
        b = _band(x.mean(axis=1), sr, lo, hi); n = len(b)//hop
        e = np.log1p(1000*np.sqrt((b[:n*hop]**2).reshape(n, hop).mean(axis=1))); d = np.maximum(np.diff(e, prepend=e[0]), 0)
        flux = d if flux is None else flux[:len(d)]+d[:len(flux)]
    if flux is None or len(flux) < 4*fs: return None
    flux = flux-np.convolve(flux, np.ones(int(fs))/int(fs), mode="same")
    ac = signal.correlate(flux, flux, mode="full", method="fft")[len(flux)-1:]; ac /= ac[0]+1e-12
    lags = np.arange(int(fs*60/hi_bpm), int(fs*60/lo_bpm)+1)
    if lags[-1] >= len(ac): return None
    w = np.exp(-0.5*(np.log2(60*fs/lags/120.0)/1.0)**2)          # mild preference around 120 BPM (octave errors)
    k = lags[int(np.argmax(ac[lags]*w))]
    if ac[k] < 0.05: return None
    return float(60*fs/k)

NOTE_VALUES = [("1/16", 0.25), ("1/8 Triole", 1/3), ("1/8", 0.5), ("1/16 punktiert", 0.375), ("1/4 Triole", 2/3), ("1/8 punktiert", 0.75),
               ("1/4", 1.0), ("1/2 Triole", 4/3), ("1/4 punktiert", 1.5), ("1/2", 2.0)]

def note_value(time_s, tempo):
    """Name of the note value that a delay time has at this tempo, or None."""
    d, name = min((abs(time_s*tempo/60/m-1), n) for n, m in NOTE_VALUES) if tempo else (1, None)
    return name if d < 0.015 else None

def _fit_echo(dry, echo, sr):
    """Time (s) and confidence of a delay: echo ≈ a1·dry(t−T) + a2·dry(t−2T), least squares on the waveform."""
    d, e = _band(dry.mean(axis=1), sr), _band(echo.mean(axis=1), sr); Ed, Ee = float(np.sum(d*d))+1e-12, float(np.sum(e*e))+1e-12; lo, hi = int(0.04*sr), min(int(1.6*sr), len(d)//3)
    if hi <= lo+10 or 10*np.log10(Ee/Ed) < -38: return None
    cf = signal.correlate(e, d, mode="full", method="fft")/math.sqrt(Ed*Ee); c = cf[len(d)-1:]; T = lo+int(np.argmax(c[lo:hi]))
    if T == lo or c[T] < 0.08 or cf[len(d)-1-T] > 0.5*c[T]: return None          # as similar backwards in time: the music repeats itself, no echo
    A = np.zeros((len(d), 2)); A[T:, 0] = d[:-T]; A[2*T:, 1] = d[:-2*T]; coef, *_ = np.linalg.lstsq(A, e, rcond=None)
    if coef[0] <= 0.01: return None
    r2 = 1-float(np.sum((e-A@coef)**2))/Ee; return T/sr, float(np.clip(0.3+(r2-0.115)*2.9, 0, 1))          # none of 75 test tracks without echo got beyond r² = 0.18 (0.5)

def reverb_wet(x, sr, room_size, damping, predelay_ms=0.0, width=1.0):
    """Wet signal of the program's reverb (without dry part), optionally pre-delayed."""
    import pedalboard as pb
    pd = int(max(0.0, predelay_ms)/1000*sr)
    src = np.concatenate([np.zeros((pd, x.shape[1])), x[:len(x)-pd]]) if pd else x
    board = pb.Pedalboard([pb.Reverb(room_size=float(room_size), damping=float(damping), wet_level=1.0, dry_level=0.0, width=float(width))])
    return board(np.ascontiguousarray(src.T, dtype=np.float32), sr).T.astype(np.float64)[:len(x)]

def rt60_of(room_size, damping, sr=44100):
    """Reverberation time of the program's reverb, measured on its impulse response (Schroeder, T20 extrapolated)."""
    imp = np.zeros((int(8*sr), 2)); imp[0] = 1.0; h = reverb_wet(imp, sr, room_size, damping).mean(axis=1)
    edc = np.cumsum((h**2)[::-1])[::-1]; edc = 10*np.log10(edc/edc[0]+1e-20)
    i5, i25 = int(np.argmax(edc <= -5)), int(np.argmax(edc <= -25))
    return float(3*(i25-i5)/sr) if i25 > i5 else 0.0

_RT_TABLE = {}
def _rt_table(sr, damping):
    """RT60 of the program's reverb over room size (for one damping), measured once per sample rate."""
    key = (int(sr), round(float(damping), 2))
    if key not in _RT_TABLE:
        rooms = np.linspace(0.05, 0.97, 24); _RT_TABLE[key] = (rooms, np.array([rt60_of(r, damping, sr) for r in rooms]))
    return _RT_TABLE[key]

def fx_ai_available():
    return separation_available()

def effects_from_parts(x, noecho, sr, tempo=None, log=print, cancel=None, want=FX_KEYS):
    """Effects of x, given x without echo from the De-Echo model."""
    fx = analyse_effects_heuristic(x, sr, log=log, cancel=cancel, want=want); ai = _fit_echo(noecho, x-noecho, sr) if "delay" in want else None
    if ai and ai[1] >= 0.3:
        d = analyse_delay(x, sr, known=ai)
        if d: fx["delay"] = dict(d, method="Messung + KI")
    note = note_value(fx["delay"]["time_s"], tempo) if "delay" in fx else None
    if note: fx["delay"].update(note=note, tempo=round(tempo, 1))
    return fx

def analyse_effects(x, sr, log=print, ai=True, cancel=None, progress=None, context=None, want=FX_KEYS):
    """Delay, reverb, tremolo and chorus/flanger of an (instrument) signal, measured in its most active part. With ai=True and installed
    separation the echo is split off as well, which finds more delays. context: the whole song (same length as x), for its tempo.
    want: the effects to look for."""
    if not (ai and "delay" in want and fx_ai_available()): return analyse_effects_heuristic(x, sr, log=log, cancel=cancel, want=want)
    ex, s0 = active_excerpt(x, sr, start=True)
    try: tempo = estimate_tempo(context[s0:s0+len(ex)] if context is not None and len(context) == len(x) else ex, sr)
    except Exception: tempo = None
    try:
        oe = separate_array(ex, sr, "deecho", log=log, cancel=cancel, progress=(lambda f: progress(0.7*f)) if progress else None)
        noecho = _pick(oe, ("no echo", "noecho", "no_echo"))
        if noecho is None: raise RuntimeError("De-Echo lieferte keine Spur (%s)" % ", ".join(oe))
        fx = effects_from_parts(ex, noecho, sr, tempo, log=log, cancel=cancel, want=want)
        if progress: progress(1.0)
        return fx
    except Cancelled:
        raise
    except BaseException as e:
        log("  Echo-Trennung nicht möglich (%s) – Messung ohne KI" % e)
        return analyse_effects_heuristic(x, sr, log=log, cancel=cancel, want=want)

def describe_effect(key, v):
    if key == "tremolo": return "Tremolo %.1f Hz, Tiefe %.1f dB" % (v["rate_hz"], v["depth_db"])
    if key == "modulation": return "%s %.2f Hz, Tiefe %.1f ms, Verzögerung %.1f ms, Feedback %.0f %%" % (v["kind"], v["rate_hz"], v["depth_ms"], v["centre_ms"], v["feedback"]*100)
    if key == "delay": return "Delay %.0f ms%s, Echo %.0f %%, Feedback %.0f %%" % (v["time_s"]*1000, (" (%s bei %.0f BPM)" % (v["note"], v["tempo"])) if v.get("note") else "", v["level"]*100, v["feedback"]*100)
    if key == "reverb":
        extra = (", Raum %.0f %%, Dämpfung %.0f %%, Pre-Delay %.0f ms" % (v["room_size"]*100, v.get("damping", 0.5)*100, v.get("predelay_ms", 0))) if "room_size" in v else ""
        return "Hall RT60 %.1f s, Anteil %.0f %%%s" % (v["rt60_s"], v["wet"]*100, extra)
    return key

def merge_effects(list_of_fx):
    """One setting per effect from several references: an effect counts only if found in at least half of them. Reverb is averaged (median);
    of the others the most certain one is taken, because the mean of two delay times or rates would be neither of them."""
    out = {}; n = len(list_of_fx)
    for key in FX_KEYS:
        found = [f[key] for f in list_of_fx if key in f]
        if not found or len(found) < max(1, n/2): continue
        best = max(found, key=lambda f: f["confidence"]); m = dict(best)
        if key == "reverb": m.update({k: float(np.median([f[k] for f in found if k in f])) for k, v in best.items() if not isinstance(v, str)})
        m["confidence"] = round(float(np.median([f["confidence"] for f in found]))*len(found)/n, 2); out[key] = m
    return out

FX_METHODS = ("Messung", "Messung + KI")          # since 1.2.0
def fx_reliable(v):
    """Sure enough to be applied without listening first? Effects in profiles of older versions ("KI", "Signalanalyse") are not:
    every second delay and reverb in them was wrong or far off."""
    return v.get("method") in FX_METHODS and float(v.get("confidence", 0)) >= 0.5

FX_DEFAULTS = {
    "tremolo": dict(rate_hz=5.0, depth_db=6.0),
    "modulation": dict(kind="Chorus", rate_hz=0.8, depth_ms=2.0, centre_ms=7.0, feedback=0.0),
    "delay": dict(time_s=0.35, level=0.3, feedback=0.3),
    "reverb": dict(rt60_s=1.2, wet=0.2, room_size=0.6, damping=0.5, predelay_ms=10.0),
}

def room_for_rt60(rt60):
    """Room size for profiles that only store a reverberation time (Mastering-Tool 2.x)."""
    return float(np.clip((float(rt60)-0.3)/2.7, 0.1, 0.95))

def apply_effects(x, sr, fx, log=print):
    """fx = {"tremolo": {..., "strength": s}, "modulation": {...}, "delay": {...}, "reverb": {...}}; strength 0 = off.
    Delay and reverb are added to the signal (the dry part stays at 100 %); strength scales the effect level."""
    y = x
    v = fx.get("tremolo", {}); st = float(v.get("strength", 0))
    if st > 0:
        t = np.arange(len(y))/sr; depth = 1-10**(-float(v["depth_db"])*st/20)
        y = y*(1-depth*0.5*(1-np.cos(2*np.pi*float(v["rate_hz"])*t)))[:, None]
    try:
        import pedalboard as pb
    except Exception:
        pb = None
        if any(float(fx.get(k, {}).get("strength", 0)) > 0 for k in ("modulation", "reverb")):
            log("  pedalboard fehlt: Chorus/Hall werden übersprungen (pip install pedalboard)")
    v = fx.get("modulation", {}); st = float(v.get("strength", 0))
    if st > 0 and pb is not None:
        board = pb.Pedalboard([pb.Chorus(rate_hz=float(v["rate_hz"]), depth=float(np.clip(float(v["depth_ms"])/10.0, 0.05, 1.0)), centre_delay_ms=float(max(0.5, float(v["centre_ms"]))),
                                         feedback=float(np.clip(float(v.get("feedback", 0))*st, 0, 0.9)), mix=float(np.clip(0.5*st, 0, 0.9)))])
        y = board(np.ascontiguousarray(y.T, dtype=np.float32), sr).T.astype(np.float64)
    v = fx.get("delay", {}); st = float(v.get("strength", 0))
    if st > 0 and float(v.get("level", 0)) > 0:
        y = y+float(v["level"])*st*comb_echo(y, sr, float(v["time_s"]), float(v.get("feedback", 0)))
    v = fx.get("reverb", {}); st = float(v.get("strength", 0))
    if st > 0 and pb is not None and float(v.get("wet", 0)) > 0:
        room = float(v["room_size"]) if "room_size" in v else room_for_rt60(v.get("rt60_s", 1.2))
        y = y+float(v["wet"])*st*reverb_wet(y, sr, room, float(v.get("damping", 0.5)), float(v.get("predelay_ms", 0.0)))
    return y

_RT60 = {}
def fx_tail(fx):
    """Seconds that delay and reverb go on sounding after the signal has ended (down to −60 dB, at most 15 s)."""
    t = 0.0; v = (fx or {}).get("delay", {}); a = float(v.get("level", 0))*float(v.get("strength", 0))
    if a > 1e-3: fb = float(np.clip(v.get("feedback", 0), 0.0, 0.95)); t += float(v["time_s"])*(1+(math.log(1e-3/a)/math.log(fb) if fb > 1e-3 and a*fb > 1e-3 else 0))
    v = (fx or {}).get("reverb", {})
    if float(v.get("strength", 0)) > 0 and float(v.get("wet", 0)) > 0:
        key = (round(float(v["room_size"]) if "room_size" in v else room_for_rt60(v.get("rt60_s", 1.2)), 2), round(float(v.get("damping", 0.5)), 1))
        if key not in _RT60:
            try: _RT60[key] = rt60_of(*key)
            except Exception: _RT60[key] = 0.0              # no pedalboard, no reverb
        t += _RT60[key]+float(v.get("predelay_ms", 0))/1000
    return min(t, 15.0)

def pad_end(x, n):
    return np.concatenate([x, np.zeros((n, x.shape[1]), x.dtype)]) if n > 0 else x

def sounding_length(signals, n, level=1e-4):
    """Length to keep of padded signals: n samples, more as long as one of them is still above −80 dBFS."""
    for x in signals:
        k = np.flatnonzero(np.abs(x[n:]).max(axis=1) > level) if len(x) > n else ()
        if len(k): n += int(k[-1])+1
    return n

TRACK_DEFAULTS = dict(strength=1.0, max_eq=9.0, eq_lo=40.0, eq_hi=16000.0, dyn_strength=1.0, transient_strength=1.0, saturation=0.0,
                      width_mode="profil", width_db_manual=0.0, target_lufs=None, out_bits=24, fx=None)

def render_track(x, sr, mono, prof, log=print, **kw):
    """Makes a raw instrument track sound like the instrument profile: spectrum, dynamics, transients, width, level."""
    p = {**TRACK_DEFAULTS, **kw}; before_spec = smooth_spectrum(x, sr)
    x = hpf(x, sr, 20)
    # 1. spectrum
    corr = np.clip(p["strength"]*(prof["spec"]-before_spec), -p["max_eq"], p["max_eq"])
    corr = corr*np.clip(np.log2(FL/p["eq_lo"])*3+1, 0, 1)*np.clip(np.log2(p["eq_hi"]/FL)*3+1, 0, 1)
    x = fir_eq(x, sr, corr)
    info = dict(eq_min=float(corr.min()), eq_max=float(corr.max()), ratio=1.0, gr=0.0, transient_change=0.0, eq_curve=corr)
    # 2. transients, then dynamics: in this order both come closest to the profile
    if p["transient_strength"] > 0:
        d = float(np.clip((prof["transient"]-transient_db(x, sr))*p["transient_strength"], -4.0, 6.0)); info["transient_change"] = d
        x = transient_shape_db(x, sr, d)
    # 3. dynamics: lower the crest factor toward the profile (never raises it)
    if p["dyn_strength"] > 0:
        c0 = crest_db(x, sr); g, dyn = match_crest(x, sr, c0-(c0-prof["crest"])*p["dyn_strength"])
        if g is not None: x = x*g[:, None]; info.update(dyn)
    # 4. saturation (taste) and detected effects
    x = saturate(x, p["saturation"]); n = len(x)
    if p.get("fx"):
        x = apply_effects(pad_end(x, int(fx_tail(p["fx"])*sr)), sr, p["fx"], log=log)             # room at the end: echo and reverb ring out
        info["effects"] = ", ".join("%s %.0f %%" % (k, float(v.get("strength", 0))*100) for k, v in p["fx"].items() if float(v.get("strength", 0)) > 0)
    # 5. width
    if not mono:
        wd = 0.0
        if p["width_mode"] == "profil": wd = float(np.clip(prof["width"]-width_db(x, sr), -6, 6))
        elif p["width_mode"] == "manuell": wd = float(p["width_db_manual"])
        if abs(wd) > 0.05: x = widen(x, sr, 200, wd)
        info["width_change"] = wd
    # 6. level, with peak safety
    target = prof["lufs"] if p["target_lufs"] is None else p["target_lufs"]; gain = 10**((target-quiet_lufs(x, sr))/20)
    if true_peak(x, sr)*gain <= 10**(-0.5/20): x = x*gain
    else:
        for _ in range(4):                 # the limiter takes loudness away: make up for it
            y, info["limiter"] = limiter(x*gain, sr, -0.5, osf=4); L = integrated(y, sr)
            if L > target-0.15: break
            gain *= 10**((target-L)/20)
        x = y; log_target(L, target, log)
    return np.clip(x[:sounding_length([x], n)], -1, 1), info

def match_track(path, prof, out_dir, log=print, taken=None, protect=(), **kw):
    p = {**TRACK_DEFAULTS, **kw}; t0 = time.time(); name = os.path.splitext(os.path.basename(path))[0]
    x, sr, mono = load_audio(path, log=log); before = track_features(x, sr)
    log("%s: %.1f LUFS, Crest %.1f dB, Transienten %+.1f dB%s" % (name, before["lufs"], before["crest"], before["transient"], " (mono)" if mono else ""))
    y, info = render_track(x, sr, mono, prof, log=log, **p)
    os.makedirs(out_dir, exist_ok=True); out = output_path(out_dir, path, taken, protect=protect, tag="angeglichen")
    out = write_audio(out, y.mean(axis=1, keepdims=True) if mono else y, sr, p["out_bits"], log=log)     # mean: effects may have made L and R differ
    after = track_features(y, sr)
    log("  → %.1f LUFS, Crest %.1f dB (Ziel %.1f), Transienten %+.1f dB, Breite %s, EQ %+.1f..%+.1f dB, Kompression %s  (%.0f s)" % (
        after["lufs"], after["crest"], prof["crest"], after["transient"], width_text(after["width"]), info["eq_min"], info["eq_max"], describe_dynamics(info), time.time()-t0))
    return dict(name=name, out=out, before=before, after=after, **info)

def run_track_batch(files, prof, out_dir, log=print, progress=None, cancel=None, on_item=None, taken=None, **kw):
    """Matches every track to the instrument profile. on_item(path, state) reports 'run', 'done' or 'error'."""
    rows = []; taken = taken if taken is not None else OutputNames(); state = on_item or (lambda p, k: None); prepare_folder(out_dir)
    for i, p in enumerate(files):
        if cancel is not None and cancel.is_set(): log("Abgebrochen."); break
        state(p, "run")
        try: rows.append(match_track(p, prof, out_dir, log=log, taken=taken, protect=files, **kw)); state(p, "done")
        except Cancelled: log("Abgebrochen."); break
        except Exception as e: log("FEHLER %s: %s" % (os.path.basename(p), e)); state(p, "error")
        if progress: progress(i+1, len(files))
    if rows:
        write_csv_protocol(os.path.join(out_dir, "Spur-Angleich-Protokoll.csv"), ["Spur", "LUFS vorher", "LUFS nachher", "Crest vorher", "Crest nachher", "Crest Profil", "Transienten vorher", "Transienten nachher", "EQ min", "EQ max", "Kompression (x:1)", "Absenkung bis (dB)", "Effekte"],
                           [[r["name"], num(r["before"]["lufs"]), num(r["after"]["lufs"]), num(r["before"]["crest"]), num(r["after"]["crest"]), num(prof["crest"]), num(r["before"]["transient"]), num(r["after"]["transient"]),
                             num(r["eq_min"]), num(r["eq_max"]), num(r["ratio"]), num(r["gr"]), r.get("effects", "")] for r in rows], log, taken)
    return rows

if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--sep-worker":          # started with the Python of the downloaded AI part
    _sep_worker(sys.argv[2])
