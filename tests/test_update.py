# Update from inside the program: signature, description, download in parts, replacing the program file. Uses a small local server and a key of its own.
from common import *
import threading, subprocess
from store import *
import ai_setup as A
V = [("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "", "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
     ("fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025", "af82", "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a")]
un = bytes.fromhex; check("Signatur: Werte aus RFC 8032", all(U.signed(un(m), un(s), un(k)) and not U.signed(un(m)+b"x", un(s), un(k)) and not U.signed(un(m), un(s)[:-1]+b"\x7f", un(k)) for k, m, s in V))
# --- a store with one version
NAME = U.program(); EXT = {"mixsmith-windows": "exe", "mixsmith-linux": "AppImage"}.get(NAME, "dmg"); BODY = os.urandom(700001); U.SOURCE = serve()
def version(v, **more): return publish(NAME, v, "Mixsmith-%s.%s" % (v, EXT), BODY, **more)
real_sleep = time.sleep; A.time.sleep = lambda s: real_sleep(min(s, 0.001)); mine, U.KEY = U.KEY, PUB
def fails(f):
    try: f(); return ""
    except RuntimeError as e: return str(e)
version("99.1.0"); d = U.check(); check("Neuere Version gefunden", d and d["version"] == "99.1.0" and d["notizen"] == ["Neu: etwas"])
version(mc.APP_VERSION); same = U.check(); version("0.9.0"); check("Gleiche und ältere Version: kein Update", same is None and U.check() is None)
version("99.1.0"); U.KEY = mine; m = fails(U.check); U.KEY = PUB; check("Fremder Schlüssel wird abgelehnt", "Signatur" in m, m)
STORE["/%s/neueste.json" % NAME] = STORE["/%s/neueste.json" % NAME].replace(b"99.1.0", b"99.2.0"); m = fails(U.check); check("Veränderte Beschreibung wird abgelehnt", "Signatur" in m, m)
bad = []
for more in (dict(programm="kieselshop"), dict(version="99"), dict(datei="../x.exe"), dict(datei="x.bat"), dict(groesse=5), dict(teile=[]), dict(teile=[dict(pfad="../../x", groesse=len(BODY), sha256="0"*64)]), dict(sha512="0"), dict(format=2), dict(notizen=[1])):
    version("99.1.0", **more); m = fails(U.check)
    if "unvollständig" not in m: bad.append((more, m))
check("Unpassende Angaben werden abgelehnt, auch mit Signatur", not bad, str(bad))
STORE.clear(); m = fails(U.check); src = U.SOURCE; U.SOURCE = "http://127.0.0.1:9"; n = fails(U.check); U.SOURCE = src; check("Keine Antwort und kein Internet: verständliche Meldung", "404" in m and "Internetverbindung" in n, m+" | "+n)
# --- download
d = version("99.1.0"); SEEN.clear(); DROP[0] = 1; got = []; p = U.fetch(d, log=quiet, progress=got.append); check("In Teilen geladen, trotz Abbruch der Verbindung", open(p, "rb").read() == BODY and got[-1] == 1.0 and os.listdir(os.path.dirname(p)) == [d["datei"]], str(SEEN))
SEEN.clear(); U.fetch(d, log=quiet); check("Schon geladen: kein zweiter Download", not SEEN)
with open(p, "r+b") as f: f.write(b"xx")
U.fetch(d, log=quiet); check("Beschädigte Datei wird neu geladen", open(p, "rb").read() == BODY)
os.remove(p); d2 = dict(d, sha512="0"*128); m = fails(lambda: U.fetch(d2, log=quiet)); check("Falsche Gesamtprüfsumme: nichts bleibt liegen", "beschädigt" in m and not os.listdir(os.path.dirname(p)), m)
ev = threading.Event(); ev.set()
try: U.fetch(d, log=quiet, cancel=ev); ok = False
except mc.Cancelled: ok = True
check("Abbrechen", ok)
os.makedirs(os.path.join(U.folder(), mc.APP_VERSION), exist_ok=True); U.tidy(); check("Alte Downloads werden entfernt, neue bleiben", os.listdir(U.folder()) == ["99.1.0"], str(os.listdir(U.folder())))
# --- replacing
check("Aus dem Quelltext ersetzt sich nichts", U.target() is None and "nicht selbst ersetzen" in fails(lambda: U.install(p)))
old = os.path.join(USER, "Mixsmith.AppImage"); open(old, "wb").write(b"alt"); new = os.path.join(USER, "neu.AppImage"); open(new, "wb").write(b"neu"); keep = open(old, "rb") if os.name != "nt" else None; cmd = U.install_appimage(new, old)
check("AppImage wird ersetzt", open(old, "rb").read() == b"neu" and cmd == [old] and (os.name == "nt" or os.stat(old).st_mode & 0o111) and not os.path.exists(old+".neu"))
mark = os.path.join(USER, "neu_gestartet"); code = """if 1:
    import sys, os; sys.path.insert(0, %r)
    import audio_core as mc, update as U, mixsmith_gui as G
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    U.check = lambda: dict(version="99.1.0", groesse=1, notizen=[]); U.target = lambda: "x"; U.fetch = lambda *a, **k: "paket"; U.WIN = U.MAC = False
    def put(p, t): return [sys.executable, "-c", "open(%%r, 'w').close()" %% %r]
    U.install_appimage = put; G.SPLASH_SECONDS = 0
    def look():
        w = next((w for w in QApplication.topLevelWidgets() if isinstance(w, G.MainWindow)), None)
        if w is None or not w.isVisible(): QTimer.singleShot(100, look); return
        w.look_for_update(True); QTimer.singleShot(1500, lambda: w._upd.b_go.click())
    QTimer.singleShot(0, look) if QApplication.instance() else None; real = QApplication.exec; QApplication.exec = lambda *a: (QTimer.singleShot(0, look), real())[1]
    sys.exit(G.run())
""" % (SRC, mark)
settings(dict(asked_ai=True)); t = time.time(); r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60); [time.sleep(0.1) for _ in range(100) if not os.path.exists(mark)]
check("Im Fenster: laden, Programm schließt, die neue Version startet", r.returncode == 0 and os.path.exists(mark), "%d s, Code %s %s" % (time.time()-t, r.returncode, r.stderr[-400:]))
finish()
