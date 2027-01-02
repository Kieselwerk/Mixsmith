# Shared by the tests of the window: runs offscreen without sound, message boxes are recorded in BOX and answered with PRESS[0]. settings() has to be called before.
from common import *
import threading, traceback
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
import re; points = lambda m: "font-size: %.2fpt" % (float(m.group(1))*72/96)          # a Mac screen has 72 points per inch, the one without a window 96: without this the texts are a third larger than on a real Mac
if G.MAC: G.QSS = re.sub(r"font-size:\s*([0-9.]+)pt", points, G.QSS)          # the dialogs use it, too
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
OUT = os.path.join(D, "aus")
for p in (mix, ma, tr, st): p.out.dir.setText(OUT)
wavs = lambda d=OUT: sorted(n for n in os.listdir(d) if n.endswith(".wav")) if os.path.isdir(d) else []
run = lambda p: (p.start(), wait(lambda: not p.out.running), spin(0.1))
