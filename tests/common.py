# Shared by all tests: own settings folder, no windows, no sound. A test file prints one line per check and ends with "n/m".
import os, sys, json, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(HERE)
USER = tempfile.mkdtemp(prefix="mixsmith-test-"); D = os.path.join(USER, "daten"); os.makedirs(D)
os.environ.update(APPDATA=USER, MIXSMITH_AI_DIR=os.path.join(USER, "ki"), XDG_CONFIG_HOME=USER, XDG_DATA_HOME=USER, QT_QPA_PLATFORM="offscreen", MT_NO_SPLASH="1", MIXSMITH_UPDATE_SOURCE="http://127.0.0.1:9")          # nothing may reach the real store
if sys.platform == "win32": os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
else: os.environ["HOME"] = USER                      # macOS keeps the settings below the home folder
sys.path.insert(0, SRC)
import numpy as np, soundfile as sf
import audio_core as mc, mix_core as mx
SR = 44100; RES = []; quiet = lambda *a: None
def check(name, ok, info=""):
    RES.append(bool(ok)); print("OK    " if ok else "FEHLER", name, info if info != "" else "", flush=True)
def finish():
    print("%d/%d" % (sum(RES), len(RES)), flush=True); sys.stdout.flush(); code = 0 if all(RES) else 1
    if sys.platform == "win32": import ctypes; k = ctypes.WinDLL("kernel32"); k.GetCurrentProcess.restype = ctypes.c_void_p; k.TerminateProcess(ctypes.c_void_p(k.GetCurrentProcess()), code)      # os._exit() still unloads the libraries, and Qt can crash in that while the window is open
    os._exit(code)
def music(sec=6.0, seed=0, peak=0.5, sr=SR):
    """Something like music: moving tones, a kick and noise, in stereo."""
    n = int(sr*sec); t = np.arange(n)/sr; r = np.random.default_rng(seed); x = np.zeros((n, 2))
    for _ in range(10):
        f = 80*2**(r.integers(0, 60)/12); s = r.random()*(0.5+0.5*np.sin(2*np.pi*(0.5+r.random()*2)*t+r.random()*6))*np.sin(2*np.pi*f*t); p = r.random(); x += s[:, None]*[p, 1-p]
    b = (np.arange(n) % int(sr*0.5))/sr; x += (2*np.exp(-b*18)*np.sin(2*np.pi*55*b))[:, None]+0.05*r.standard_normal((n, 2)); return x/np.abs(x).max()*peak
def tone(f, sec=6.0, a=0.3, sr=SR):
    t = np.arange(int(sec*sr))/sr; s = a*np.sin(2*np.pi*f*t)*(0.6+0.4*np.sin(2*np.pi*1.3*t)); r = np.random.default_rng(int(f)); return np.stack([s, 0.8*s], 1)+0.002*r.standard_normal((len(t), 2))
def put(name, x, sr=SR, subtype="FLOAT"):
    p = os.path.join(D, *name.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True); sf.write(p, x, sr, subtype=subtype); return p
def read(p): return sf.read(p, always_2d=True)[0]
def settings(d): 
    m = mc.USER_DIR; assert m.startswith(USER), m; os.makedirs(m, exist_ok=True); open(os.path.join(m, ".migrated"), "w").close()
    with open(os.path.join(m, "settings.json"), "w", encoding="utf-8") as f: f.write(d if isinstance(d, str) else json.dumps(dict(dict(tutorial_offered=True, asked_shortcut=True), **d)))
def cut_off(top):
    """Texts below this widget that do not fit into their place: [(what, text, has, needs)]. Scrolled areas may hide something, squeezed ones may not."""
    from PySide6.QtWidgets import QLabel, QAbstractButton, QComboBox, QPushButton, QScrollArea, QAbstractScrollArea, QWidget, QStyle, QStyleOptionComboBox
    bad = []
    for w in top.findChildren(QWidget):
        if not w.isVisible() or w.width() < 1: continue
        t = w.text() if isinstance(w, (QLabel, QAbstractButton)) else w.currentText() if isinstance(w, QComboBox) else ""
        if not t.strip(): continue
        name = type(w).__name__; fm = w.fontMetrics()
        if isinstance(w, QLabel):
            if w.wordWrap():
                if w.height()+1 < w.heightForWidth(w.width()): bad.append((name+" Höhe", t[:60], w.height(), w.heightForWidth(w.width())))
            elif w.width()+1 < w.sizeHint().width() or w.height()+1 < w.sizeHint().height(): bad.append((name, t[:60], (w.width(), w.height()), w.sizeHint().toTuple()))
        elif isinstance(w, QComboBox):
            o = QStyleOptionComboBox(); w.initStyleOption(o); have = w.style().subControlRect(QStyle.CC_ComboBox, o, QStyle.SC_ComboBoxEditField, w).width()
            if have+1 < fm.horizontalAdvance(t): bad.append((name, t[:60], have, fm.horizontalAdvance(t)))
        elif w.width()+1 < w.sizeHint().width() or w.height()+2 < w.sizeHint().height(): bad.append((name, t[:60], (w.width(), w.height()), w.sizeHint().toTuple()))
        p = w.parentWidget()          # the place itself can stick out of its frame
        while p is not None and p is not top.parentWidget():
            if isinstance(p.parentWidget(), QAbstractScrollArea): break
            a = w.mapTo(p, w.rect().topLeft()); b = w.mapTo(p, w.rect().bottomRight())
            if a.x() < -1 or a.y() < -1 or b.x() > p.width() or b.y() > p.height(): bad.append((name+" ragt heraus", t[:60], (a.toTuple(), b.toTuple()), (type(p).__name__, p.width(), p.height()))); break
            if p is top: break
            p = p.parentWidget()
    return bad
