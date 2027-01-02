# -*- coding: utf-8 -*-
"""
Mixsmith – lädt die KI-Trennung nach (PyTorch, audio-separator, ffmpeg) und entfernt sie wieder.

Die Pakete von Mixsmith enthalten die KI nicht, damit sie klein bleiben. Auf Wunsch lädt das Programm sie in einen eigenen Ordner
des Benutzers (audio_core.AI_DIR): ein eigenes Python und genau die Dateien aus ai_packages.json, jede mit Prüfsumme. Am System ändert das nichts,
Adminrechte sind nicht nötig. Die Trennung läuft danach mit diesem Python in einem eigenen Prozess (audio_core._worker_cmd).
ai_packages.json entsteht mit packaging/make_ai_packages.py.
"""
import hashlib, json, math, os, platform, shutil, subprocess, sys, tarfile, time, urllib.error, urllib.request, zipfile
import audio_core as mc

AI_RECIPE = 1                # raise it when installed copies have to be replaced
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
WIN, MAC = sys.platform == "win32", sys.platform == "darwin"
DIFFQ = '''"""Stand-in for diffq (would have to be compiled). Only models saved with it need it, and Mixsmith has none of them."""
class DiffQuantizer:
    def __init__(self, *a, **k): raise RuntimeError("diffq is not installed")
class UniformQuantizer(DiffQuantizer): pass
def restore_quantized_state(*a, **k): raise RuntimeError("diffq is not installed")
'''

# PyTorch 2.2 is the last version for Macs with an Intel processor. The RoFormer models need two things that came later; on a processor both have no effect
ATTENTION = '''"""Stand-in for torch.nn.attention, written by Mixsmith (PyTorch has it from version 2.3 on)."""
import contextlib, enum, torch
class SDPBackend(enum.Enum): ERROR = -1; MATH = 0; FLASH_ATTENTION = 1; EFFICIENT_ATTENTION = 2; CUDNN_ATTENTION = 3
def sdpa_kernel(*a, **k): return contextlib.nullcontext()
if not hasattr(torch.compiler, "is_compiling"): torch.compiler.is_compiling = lambda: False
'''

def _older_torch(site):
    """Adds what the separation expects from a newer PyTorch. Does nothing when it is already there."""
    nn = os.path.join(site, "torch", "nn")
    if not os.path.isdir(nn) or os.path.exists(os.path.join(nn, "attention")) or os.path.exists(os.path.join(nn, "attention.py")): return False
    with open(os.path.join(nn, "attention.py"), "w", encoding="utf-8") as fh: fh.write(ATTENTION)
    return True

def packages():
    p = mc.res_path("ai_packages.json")
    if not p: raise RuntimeError("Die Datei ai_packages.json fehlt. Bitte Mixsmith neu installieren.")
    with open(p, encoding="utf-8") as fh: return json.load(fh)

def _nvidia():
    """(compute capability, driver version) of the best NVIDIA card, or None. Old drivers do not know the capability: 0."""
    for query in ("compute_cap,driver_version", "driver_version"):
        try: r = subprocess.run(["nvidia-smi", "--query-gpu="+query, "--format=csv,noheader"], capture_output=True, text=True, timeout=8, creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError): return None
        best = None
        for line in r.stdout.splitlines() if r.returncode == 0 else ():
            try: v = [float(".".join(s.strip().split(".")[:2])) for s in line.split(",")]
            except ValueError: continue
            v = tuple(v) if len(v) == 2 else (0.0, v[0]); best = max(best or v, v)
        if best: return best
    return None

def choose():
    """Which version of the AI part fits this computer: (flavor, text for the user)."""
    arch = platform.machine().lower()
    if MAC:
        ver = tuple(int(x) for x in (platform.mac_ver()[0] or "99").split(".")[:1]); arm = arch == "arm64"; need = 14 if arm else 13
        if ver[0] < need: raise RuntimeError("Die KI-Trennung braucht macOS %d oder neuer." % need)
        return ("mac-arm", "Apple Silicon, rechnet mit Metal") if arm else ("mac-intel", "Mac mit Intel-Prozessor, rechnet auf dem Prozessor")
    if not WIN and arch in ("aarch64", "arm64"): return "linux-arm", "rechnet auf dem Prozessor"
    if not WIN and arch not in ("x86_64", "amd64"): raise RuntimeError("Für diesen Prozessor (%s) gibt es die KI-Trennung nicht." % arch)
    pre = "win-" if WIN else "linux-"; nv = _nvidia()
    if nv is None: return pre+"cpu", "keine NVIDIA-Grafikkarte gefunden, rechnet auf dem Prozessor"
    cap, driver = nv; name = mc.gpu_info().get("name") or "NVIDIA-Grafikkarte"
    if 0 < cap < 5: return pre+"cpu", "%s ist für die KI zu alt, rechnet auf dem Prozessor" % name
    if driver < 528: return pre+"cpu", "der NVIDIA-Treiber %g ist zu alt (nötig: 528 oder neuer), rechnet auf dem Prozessor" % driver
    return pre+("cu128" if cap >= 12 else "cu126"), "%s, rechnet auf der Grafikkarte" % name          # RTX 50 and newer need CUDA 12.8

def plan():
    """What would be downloaded: dict(flavor, text, download, disk) – sizes in bytes."""
    flavor, text = choose(); d = packages()[flavor]; size = d["python"]["size"]+sum(w["size"] for w in d["wheels"])
    return dict(flavor=flavor, text=text, download=size, disk=plan_disk(flavor, size))

def gb(n): return ("%.1f GB" % (n/1e9)).replace(".", ",") if n >= 0.95e9 else "%d MB" % round(n/1e6, -1)

def ram_gb():
    """Memory of this computer in GB, 0 = unknown."""
    try:
        if WIN:
            import ctypes
            class S(ctypes.Structure): _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)]+[(k, ctypes.c_ulonglong) for k in "total free page_total page_free virtual_total virtual_free extra".split()]
            s = S(n=ctypes.sizeof(S)); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)); return s.total/2**30
        return os.sysconf("SC_PHYS_PAGES")*os.sysconf("SC_PAGE_SIZE")/2**30
    except Exception: return 0.0

_FLAVOR = {}
def fits(refresh=False):
    """How well each model suits this computer: key -> (level, text). "ok"; "slow" = only the processor can do it, and it needs long; "no" = too little memory."""
    full = mc.ai_built_in(); flavor = mc.ai_info().get("flavor")
    if not full and not flavor:          # not installed yet: the version that would be chosen
        if refresh or not _FLAVOR:
            try: _FLAVOR["f"] = choose()[0]
            except RuntimeError: _FLAVOR["f"] = ""
        flavor = _FLAVOR["f"]
    g = mc.gpu_info(); card = g["ok"] and not mc.FORCE_CPU and (full or "cu12" in flavor or flavor == "mac-arm"); ram = ram_gb(); out = {}
    have = g["total_gb"]*0.5 if MAC else g["total_gb"]-0.6          # the rest is taken by the system
    if mc.VRAM_LIMIT_GB: have = min(have, float(mc.VRAM_LIMIT_GB))
    for k, m in mc.SEP_MODELS.items():
        if card and have >= m["tiers"][-1][2]: out[k] = ("ok", ""); continue
        if 0 < ram < m["ram_gb"]-0.7: out[k] = ("no", "Zu wenig Arbeitsspeicher: %d GB vorhanden, etwa %d GB nötig. Die Trennung kann abbrechen." % (round(ram), m["ram_gb"])); continue          # the system reports a little less than is built in
        why = "Eingestellt ist „Nur CPU“" if mc.FORCE_CPU else "Die Grafikkarte hat zu wenig Speicher (%s GB nutzbar, %s GB nötig)" % tuple(("%.1f" % max(0, v)).replace(".", ",") for v in (have, m["tiers"][-1][2])) if card else "Keine passende Grafikkarte gefunden"
        out[k] = ("slow", "%s. Auf dem Prozessor %s." % (why, m["cpu_speed"])) if m["cpu_speed"].startswith("langsam") else ("ok", "")
    return out

def _context():
    import ssl
    ctx = ssl.create_default_context()
    try: import certifi; ctx.load_verify_locations(certifi.where())          # the packed programs for Linux and macOS find no certificates of the system
    except Exception: pass
    return ctx

def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

def _fetch(item, folder, step, cancel):
    """Downloads one file (continues a broken download) and checks it. step(bytes) reports what has arrived. Returns the path."""
    dest = os.path.join(folder, item["file"]); part = dest+".part"; tries = wrong = 0
    if os.path.exists(dest):
        if _sha(dest) == item["sha256"]: step(item["size"]); return dest
        os.remove(dest)
    have = os.path.getsize(part) if os.path.exists(part) else 0
    if have > item["size"]: os.remove(part); have = 0
    step(have)
    while True:
        try:
            if have < item["size"]:
                head = {"User-Agent": "Mixsmith"}
                if have: head["Range"] = "bytes=%d-" % have
                with urllib.request.urlopen(urllib.request.Request(item["url"], headers=head), timeout=30, context=_context()) as r:
                    if have and r.status != 206: step(-have); have = 0          # the server starts again from the beginning
                    with open(part, "ab" if have else "wb") as fh:
                        while True:
                            if cancel is not None and cancel.is_set(): raise mc.Cancelled()
                            b = r.read(1 << 18)
                            if not b: break
                            fh.write(b); have += len(b); step(len(b)); tries = 0
            if have < item["size"]: raise OSError("Verbindung abgebrochen")
            if _sha(part) != item["sha256"]:
                os.remove(part); step(-have); have = 0; wrong += 1; tries = 99 if wrong > 2 else tries          # not for ever: each attempt may be several GB
                raise OSError("Die Prüfsumme von %s stimmt nicht." % item["file"])
            os.replace(part, dest); return dest
        except mc.Cancelled: raise
        except (OSError, urllib.error.URLError, ValueError) as e:          # also: no connection, time-out
            if getattr(e, "errno", None) == 28: raise RuntimeError("Auf dem Laufwerk ist kein Platz mehr.") from e
            tries += 1
            if tries > 5: raise RuntimeError("Der Download ist nicht gelungen: %s\nBesteht eine Internetverbindung? Was schon geladen ist, bleibt erhalten." % (getattr(e, "reason", None) or e)) from e
            for _ in range(10*min(tries*2, 10)):
                if cancel is not None and cancel.is_set(): raise mc.Cancelled()
                time.sleep(0.1)

def _run(cmd, cancel, what):
    """Runs a program of the AI part; returns its output, raises with its last lines when it fails."""
    log = os.path.join(mc.AI_DIR, "setup.log")
    with open(log, "ab") as out:
        start = out.tell(); proc = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=mc.worker_env(), creationflags=NO_WINDOW); mc._WORKERS.add(proc)
        try:
            while proc.poll() is None:
                if cancel is not None and cancel.is_set(): proc.kill(); proc.wait(); raise mc.Cancelled()
                time.sleep(0.1)
        finally: mc._WORKERS.discard(proc)
    with open(log, encoding="utf-8", errors="replace") as fh: fh.seek(start); text = fh.read()
    if proc.returncode: raise RuntimeError("%s\n%s\n(Einzelheiten: %s)" % (what, "\n".join(text.strip().splitlines()[-4:])[-600:], log))
    return text

def _python():
    return os.path.join(mc.AI_DIR, "python", "python.exe") if WIN else os.path.join(mc.AI_DIR, "python", "bin", "python3")

def _remove(path):
    for i in range(5):
        shutil.rmtree(path, ignore_errors=True)
        if not os.path.exists(path): return
        time.sleep(0.4)
    raise RuntimeError("Der Ordner lässt sich nicht löschen, wahrscheinlich läuft noch eine Trennung:\n%s" % path)

def _meter(total, log, progress, what="", share=1.0):
    """Returns step(bytes): counts what has arrived and reports it at most every 0.4 s."""
    st = dict(got=0, base=None, said=0.0)
    def step(n):
        st["got"] += n; now = time.time()
        if st["base"] is None: st["base"] = (now, st["got"])
        if now-st["said"] < 0.4 and st["got"] < total: return
        st["said"] = now; t0, g0 = st["base"]; rate = (st["got"]-g0)/max(now-t0, 1e-3); left = (total-st["got"])/rate if rate > 0 and now-t0 > 3 else None
        progress(share*min(1.0, st["got"]/total))
        log("Lade %s%s von %s%s" % (what, gb(st["got"]), gb(total), "" if left is None else " · noch etwa %d min" % math.ceil(left/60) if left > 75 else " · gleich geladen"))
    return step

def models_size(keys):
    """Bytes that are still to be downloaded for these models."""
    return sum(f["size"] for k in keys if not mc.model_present(k) for f in mc.MODEL_FILES[k])

def fetch_models(keys, log=print, progress=None, cancel=None, on_model=None):
    """Downloads models into the folder of the user, each file with its checksum. Goes on where an interrupted download stopped. on_model(key, 0..1) reports each model."""
    keys = [k for k in keys if not mc.model_present(k)]; total = models_size(keys); progress = progress or (lambda f: None); on_model = on_model or (lambda k, f: None)
    if not keys: progress(1.0); return
    folder = os.path.join(mc.USER_DIR, "models"); os.makedirs(folder, exist_ok=True); free = shutil.disk_usage(folder).free
    there = sum(os.path.getsize(p) for k in keys for f in mc.MODEL_FILES[k] for p in (os.path.join(folder, f["file"]), os.path.join(folder, f["file"]+".part")) if os.path.exists(p)); need = total-there+2*10**8
    if free < need: raise RuntimeError("Zu wenig Platz: Für die KI-Modelle müssen %s frei sein, auf dem Laufwerk sind es %s.\n(%s)" % (gb(need), gb(free), folder))
    step = _meter(total, log, progress, "KI-Modelle: ")
    for k in keys:
        size = sum(f["size"] for f in mc.MODEL_FILES[k]); got = [0]; on_model(k, 0.0)
        def arrived(n): got[0] += n; on_model(k, min(1.0, got[0]/size)); step(n)
        with mc._model_lock(folder, mc.SEP_MODELS[k]["file"], cancel):          # a separation that loads the same model meanwhile waits, and the other way round
            if mc.model_present(k): arrived(size); continue
            for f in mc.MODEL_COMMON:
                if not os.path.exists(os.path.join(folder, f["file"])): _fetch(f, folder, lambda n: None, cancel)
            for f in mc.MODEL_FILES[k]: _fetch(f, folder, arrived, cancel)
    progress(1.0)

def install(log=print, progress=None, cancel=None, flavor=None):
    """Downloads and sets up the AI part. log(text) = what is going on, progress(0..1). Can be cancelled; the next call goes on where it stopped."""
    flavor = flavor or choose()[0]; todo = packages()[flavor]; items = [todo["python"]]+todo["wheels"]; total = sum(i["size"] for i in items)
    down = os.path.join(mc.AI_DIR, "download"); progress = progress or (lambda f: None)
    try: os.makedirs(down, exist_ok=True)
    except OSError as e: raise RuntimeError("Der Ordner für die KI-Trennung lässt sich nicht anlegen:\n%s\n%s" % (mc.AI_DIR, e)) from e
    lock = mc._model_lock(mc.AI_DIR, "setup")
    if os.path.exists(lock.p) and lock._left_behind():
        try: os.remove(lock.p)
        except OSError: pass
    if os.path.exists(lock.p): raise RuntimeError("Ein anderes Mixsmith lädt die KI-Trennung gerade.")
    with lock:
        ready = os.path.join(mc.AI_DIR, "ready.json"); py_dir = os.path.join(mc.AI_DIR, "python")
        if os.path.exists(ready): os.remove(ready)
        mc.ai_info(refresh=True)
        if os.path.exists(py_dir): _remove(py_dir)          # an older or unfinished copy; the downloads stay
        keep = {i["file"] for i in items} | {i["file"]+".part" for i in items}
        for f in os.listdir(down):
            if f not in keep: os.remove(os.path.join(down, f))
        there = sum(os.path.getsize(os.path.join(down, f)) for f in os.listdir(down)); need = total-there+plan_disk(flavor, total)
        free = shutil.disk_usage(mc.AI_DIR).free
        if free < need: raise RuntimeError("Zu wenig Platz: Für die KI-Trennung müssen %s frei sein, auf dem Laufwerk sind es %s.\n(%s)" % (gb(need), gb(free), mc.AI_DIR))
        step = _meter(total, log, progress, share=0.88)
        files = [_fetch(i, down, step, cancel) for i in items]
        log("Wird eingerichtet, das dauert ein bis drei Minuten …"); progress(0.89)
        with tarfile.open(files[0]) as tf:
            tf.extractall(mc.AI_DIR, **(dict(filter="tar") if hasattr(tarfile, "tar_filter") else {}))          # contains the folder "python"
        if cancel is not None and cancel.is_set(): raise mc.Cancelled()
        wheels = files[1:]; ff = next(w for w in wheels if "imageio_ffmpeg" in os.path.basename(w)); big = next(w for w in wheels if os.path.basename(w).startswith("torch-"))
        bindir = os.path.join(mc.AI_DIR, "bin"); os.makedirs(bindir, exist_ok=True); exe = os.path.join(bindir, "ffmpeg.exe" if WIN else "ffmpeg")
        with zipfile.ZipFile(ff) as zf:
            name = next(n for n in zf.namelist() if n.startswith("imageio_ffmpeg/binaries/ffmpeg-"))
            with zf.open(name) as a, open(exe, "wb") as b: shutil.copyfileobj(a, b, 1 << 20)
        os.chmod(exe, 0o755)
        vc = [w for w in wheels if os.path.basename(w).startswith("msvc_runtime")]          # Windows: PyTorch needs the Visual C++ runtime, which is not on every computer. Only the files of Microsoft are taken
        for w in vc:
            with zipfile.ZipFile(w) as zf:
                for n in zf.namelist():
                    a = n.split("/"); t = os.path.join(py_dir, a[-1])
                    if len(a) == 3 and a[1] == "data" and a[2].endswith(".dll") and not os.path.exists(t):
                        with open(t, "wb") as b: b.write(zf.read(n))
        pip = [_python(), "-I", "-m", "pip", "install", "--no-index", "--no-deps", "--no-cache-dir", "--disable-pip-version-check", "--no-warn-script-location", "--root-user-action=ignore"]
        fail = "Die KI-Trennung ließ sich nicht einrichten."
        _run(pip+[w for w in wheels if w not in (ff, big, *vc)], cancel, fail); progress(0.93)
        log("PyTorch wird eingerichtet …"); _run(pip+[big], cancel, fail); progress(0.97)
        site = _run([_python(), "-I", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"], cancel, fail).strip().splitlines()[-1]
        with open(os.path.join(site, "diffq.py"), "w", encoding="utf-8") as fh: fh.write(DIFFQ)
        _older_torch(site); log("Wird geprüft …")
        out = _run([_python(), "-I", "-c", "import torch, audio_separator.separator.separator as s, audio_separator.separator.architectures.mdxc_separator, audio_separator.separator.architectures.demucs_separator, "
                    "audio_separator.separator.architectures.vr_separator, audio_separator.separator.uvr_lib_v5.roformer.bs_roformer; print('TORCH', torch.__version__, torch.cuda.is_available())"], cancel, "Die KI-Trennung startet nicht.")
        found = out.rsplit("TORCH", 1)[1].split()
        if "cu12" in flavor and found[1] != "True": log("Die Grafikkarte lässt sich nicht ansprechen, die Trennung rechnet auf dem Prozessor.")
        mc.write_json(ready, dict(recipe=AI_RECIPE, flavor=flavor, torch=found[0], gpu=found[1] == "True", version=mc.APP_VERSION)); mc.ai_info(refresh=True)
        shutil.rmtree(down, ignore_errors=True)
    progress(1.0); log("Fertig. Die KI-Trennung ist einsatzbereit."); return flavor

def started():
    """Was a download stopped halfway? It goes on from there."""
    try: return not mc.ai_info() and bool(os.listdir(os.path.join(mc.AI_DIR, "download")))
    except OSError: return False

def plan_disk(flavor, size):
    """Space that the unpacked files need (measured: see plan)."""
    return int(size*(1.82 if "cu12" in flavor else 4.0))

def remove():
    """Deletes the downloaded AI part. Models, profiles and settings stay."""
    ready = os.path.join(mc.AI_DIR, "ready.json")
    if os.path.exists(ready): os.remove(ready)
    mc.ai_info(refresh=True); _remove(mc.AI_DIR)
