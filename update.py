# -*- coding: utf-8 -*-
"""
Mixsmith – Updates aus dem Programm heraus.

Quelle ist die Ablage „Kieselupdate“ (updates.kieselwerk.com, statische Dateien bei Cloudflare), die auch andere Programme von Kieselwerk nutzen:
  <programm>/neueste.json            Version, Neuigkeiten, Größe, Prüfsummen und die Liste der Teile
  <programm>/neueste.json.sig        Ed25519-Signatur genau dieser Datei
  <programm>/<version>/<datei>.001   das Paket in Teilen
Angenommen wird nur eine Beschreibung mit gültiger Signatur zum eingebauten Schlüssel und einer neueren Version. Jeder Teil wird mit SHA-256 geprüft,
das ganze Paket mit SHA-512. Übertragen wird nichts außer den Abrufen.
"""
import base64, hashlib, json, os, platform, re, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.request
import audio_core as mc, ai_setup

SOURCE = os.environ.get("MIXSMITH_UPDATE_SOURCE") or "https://updates.kieselwerk.com"          # another source is no risk: the signature decides
KEY = base64.b64decode("OuyX1njMlDvucs+TwhoLFyJJ7Tjql4TcL/oW+QSvIwA=")
PAGE = "https://github.com/Kieselwerk/Mixsmith/releases/latest"          # for copies that cannot replace themselves; every version appears there
WIN, MAC = ai_setup.WIN, ai_setup.MAC

# ---------------------------------------------------------------- Ed25519 (RFC 8032), only the check of a signature: no secret is involved
_P = 2**255-19; _L = 2**252+27742317777372353535851937790883648493; _D = -121665*pow(121666, _P-2, _P) % _P; _I = pow(2, (_P-1)//4, _P)
def _add(a, b):
    A = (a[1]-a[0])*(b[1]-b[0]) % _P; B = (a[1]+a[0])*(b[1]+b[0]) % _P; c = 2*a[3]*b[3]*_D % _P; d = 2*a[2]*b[2] % _P; e, f, g, h = B-A, d-c, d+c, B+A
    return e*f % _P, g*h % _P, f*g % _P, e*h % _P
def _mul(s, p):
    q = (0, 1, 1, 0)
    while s:
        if s & 1: q = _add(q, p)
        p = _add(p, p); s >>= 1
    return q
def _point(b):
    y = int.from_bytes(b, "little"); sign = y >> 255; y &= (1 << 255)-1
    if y >= _P: return None
    x2 = (y*y-1)*pow(_D*y*y+1, _P-2, _P) % _P; x = pow(x2, (_P+3)//8, _P)
    if (x*x-x2) % _P: x = x*_I % _P
    if (x*x-x2) % _P or (x == 0 and sign): return None
    if x & 1 != sign: x = _P-x
    return x, y, 1, x*y % _P
_B = _point((4*pow(5, _P-2, _P) % _P).to_bytes(32, "little"))
def signed(data, sig, key=None):
    """Is this the signature of the data, made with the private half of the key?"""
    key = key or KEY
    if len(sig) != 64 or len(key) != 32: return False
    a, r = _point(key), _point(sig[:32]); s = int.from_bytes(sig[32:], "little")
    if a is None or r is None or s >= _L: return False
    h = int.from_bytes(hashlib.sha512(sig[:32]+key+data).digest(), "little") % _L; x = _mul(s, _B); y = _add(r, _mul(h, a))
    return not ((x[0]*y[2]-y[0]*x[2]) % _P or (x[1]*y[2]-y[1]*x[2]) % _P)

# ---------------------------------------------------------------- what is there?
def program():
    """Name of the package for this computer in the store."""
    arm = platform.machine().lower() in ("arm64", "aarch64")
    return "mixsmith-windows" if WIN else ("mixsmith-mac-arm" if arm else "mixsmith-mac-intel") if MAC else "mixsmith-linux"

def target():
    """What an update replaces: the folder (Windows), the AppImage or the app. None = this copy cannot replace itself (source code, install script)."""
    if not mc.FROZEN or mc.ai_built_in(): return None          # the full version brings the AI part along, the packages in the store do not
    if WIN: return mc.HERE
    if MAC:
        app = os.path.abspath(os.path.join(mc.HERE, "..", "..")); return app if app.endswith(".app") and "/AppTranslocation/" not in app and os.access(os.path.dirname(app), os.W_OK) else None
    p = os.environ.get("APPIMAGE"); return p if p and os.path.isfile(p) and os.access(os.path.dirname(os.path.abspath(p)), os.W_OK) else None

def number(v): return tuple(int(x) for x in v.split("."))

def _get(name):
    try:
        with urllib.request.urlopen(urllib.request.Request("%s/%s" % (SOURCE.rstrip("/"), name), headers={"User-Agent": "Mixsmith", "Cache-Control": "no-cache"}), timeout=20, context=ai_setup._context()) as r: return r.read(1 << 20)
    except urllib.error.HTTPError as e: raise RuntimeError("Die Seite mit den Updates antwortet nicht richtig (%s). Bitte später noch einmal versuchen." % e.code) from e
    except (OSError, ValueError) as e: raise RuntimeError("Es ließ sich nicht nach Updates suchen. Besteht eine Internetverbindung?") from e

def read(raw, sig, name, key=None):
    """Checks the description of a version: signature first, then every field. Returns it as a dictionary."""
    try: good = signed(raw, base64.b64decode(sig.strip(), validate=True), key)
    except ValueError: good = False
    if not good: raise RuntimeError("Die Signatur des Updates stimmt nicht. Es wird nicht verwendet.")
    whole = lambda n: isinstance(n, int) and not isinstance(n, bool) and n > 0; hexa = lambda s, n: isinstance(s, str) and re.fullmatch("[0-9a-f]{%d}" % n, s)
    try:
        d = json.loads(raw.decode("utf-8")); parts = d["teile"]
        ok = (d["format"] == 1 and d["programm"] == name and re.fullmatch(r"\d+\.\d+\.\d+", d["version"]) and re.fullmatch(r"[\w-][\w.-]*\.(exe|AppImage|dmg)", d["datei"], re.A) and whole(d["groesse"]) and hexa(d["sha512"], 128)
              and 0 < len(parts) < 1000 and all(re.fullmatch(r"\d+\.\d+\.\d+/[\w-][\w.-]*", t["pfad"], re.A) and whole(t["groesse"]) and hexa(t["sha256"], 64) for t in parts)
              and sum(t["groesse"] for t in parts) == d["groesse"] and all(isinstance(n, str) for n in d.get("notizen") or ()))
    except (KeyError, TypeError, ValueError, AttributeError): ok = False
    if not ok: raise RuntimeError("Die Beschreibung des Updates ist unvollständig.")
    return d

def check():
    """Looks for a newer version. Returns its description or None."""
    n = program(); d = read(_get(n+"/neueste.json"), _get(n+"/neueste.json.sig").decode("ascii", "replace"), n)
    return d if number(d["version"]) > number(mc.APP_VERSION) else None

# ---------------------------------------------------------------- download
def folder(): return os.path.join(os.path.dirname(mc.AI_DIR), "update")

def _sum(path):
    h = hashlib.sha512()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

def fetch(d, log=print, progress=None, cancel=None):
    """Downloads and checks the package of this description; goes on where an interrupted download stopped. Returns its path."""
    progress = progress or (lambda f: None); here = os.path.join(folder(), d["version"]); dest = os.path.join(here, d["datei"])
    if os.path.exists(dest) and os.path.getsize(dest) == d["groesse"] and _sum(dest) == d["sha512"]: progress(1.0); return dest
    os.makedirs(here, exist_ok=True)
    if shutil.disk_usage(here).free < 3*d["groesse"]: raise RuntimeError("Zu wenig Platz: Für das Update müssen %s frei sein.\n(%s)" % (ai_setup.gb(3*d["groesse"]), here))
    step = ai_setup._meter(d["groesse"], log, progress); items = [dict(file="teil-%03d" % i, url="%s/%s/%s" % (SOURCE.rstrip("/"), d["programm"], t["pfad"]), size=t["groesse"], sha256=t["sha256"]) for i, t in enumerate(d["teile"], 1)]
    parts = [ai_setup._fetch(i, here, step, cancel) for i in items]
    with open(dest+".neu", "wb") as out:
        for p in parts:
            with open(p, "rb") as fh: shutil.copyfileobj(fh, out, 1 << 20)
    if _sum(dest+".neu") != d["sha512"]: os.remove(dest+".neu"); [os.remove(p) for p in parts]; raise RuntimeError("Das geladene Update ist beschädigt. Bitte noch einmal versuchen.")
    os.replace(dest+".neu", dest); [os.remove(p) for p in parts]; progress(1.0); return dest

def tidy():
    """Removes downloads of versions that are installed by now, and what a replaced app left behind."""
    try: names = os.listdir(folder())
    except OSError: names = []
    for n in names:
        if re.fullmatch(r"\d+\.\d+\.\d+", n) and number(n) <= number(mc.APP_VERSION): shutil.rmtree(os.path.join(folder(), n), ignore_errors=True)
    t = target()
    if MAC and t: shutil.rmtree(_old(t), ignore_errors=True)

# ---------------------------------------------------------------- install
def _old(app): return os.path.join(os.path.dirname(app), "."+os.path.basename(app)+".alt")

def _env():
    """For the new version: nothing of this copy. Without the last entry it would take itself for a part of the running program."""
    return dict({k: v for k, v in mc.worker_env().items() if k not in ("APPIMAGE", "APPDIR", "ARGV0", "OWD")}, PYINSTALLER_RESET_ENVIRONMENT="1")

def _for_all(place):
    """Was this copy installed for all users (Program Files)? Then the setup needs administrator rights."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{806DC58E-2B7C-47B7-9048-6541CD1B72AD}_is1", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k: d = winreg.QueryValueEx(k, "InstallLocation")[0]
    except OSError: return False
    return mc._norm(d.rstrip("\\/")) == mc._norm(place)

def install_windows(setup, place, wait=600):
    """Starts the setup. It asks for permission where the folder needs it, reports when it may begin, waits until the program is closed, and starts the new version. False = refused or failed."""
    ready = setup+".bereit"
    if os.path.exists(ready): os.remove(ready)
    proc = subprocess.Popen([setup, "/SILENT", "/NORESTART", "/UPDATE="+ready, "/DIR="+place, "/ALLUSERS" if _for_all(place) else "/CURRENTUSER"], env=_env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); t = time.time()
    while time.time()-t < wait:
        if os.path.exists(ready): return True
        if proc.poll() is not None: return False
        time.sleep(0.1)
    return False

def install_appimage(new, place):
    tmp = place+".neu"; shutil.copyfile(new, tmp); os.chmod(tmp, os.stat(place).st_mode | 0o755); os.replace(tmp, place)          # the running copy keeps its old file
    return [place]

def install_app(dmg, app):
    """macOS: puts the app from the disk image in the place of the old one. The old one is deleted at the next start, it is still running."""
    run = lambda *a: subprocess.run(a, check=True, capture_output=True, timeout=300); at = tempfile.mkdtemp(prefix="mixsmith-"); new = os.path.join(os.path.dirname(app), "."+os.path.basename(app)+".neu"); old = _old(app)
    for p in (new, old): shutil.rmtree(p, ignore_errors=True)
    run("hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", at, dmg)
    try: run("ditto", os.path.join(at, "Mixsmith.app"), new)
    finally: subprocess.run(["hdiutil", "detach", at, "-force"], capture_output=True)
    os.rename(app, old)
    try: os.rename(new, app)
    except OSError: os.rename(old, app); raise
    return ["open", "-n", app]

RESTART = []          # what the program starts after its window is closed
def install(path):
    """Installs a downloaded package over this copy. True = the program has to close now."""
    t = target()
    if t is None: raise RuntimeError("Diese Fassung von Mixsmith kann sich nicht selbst ersetzen.")
    if WIN: return install_windows(path, t)
    try: RESTART[:] = install_app(path, t) if MAC else install_appimage(path, t)
    except (OSError, subprocess.SubprocessError) as e: raise RuntimeError("Das Update ließ sich nicht einspielen: %s" % e) from e
    return True

def restart():
    """Called after the window is closed."""
    if RESTART: subprocess.Popen(RESTART, env=_env(), start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
