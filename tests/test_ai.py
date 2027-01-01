# Download of the AI part: continues after an interruption, checks every file, can be cancelled, chooses the right version. Uses a small local server, no internet.
from common import *
os.environ["MIXSMITH_AI_DIR"] = mc.AI_DIR = os.path.join(USER, "ki")
import ai_setup as A, hashlib, threading, http.server, collections
mc.ai_info(refresh=True)
FILES = {"eins.whl": os.urandom(900000), "zwei.whl": os.urandom(300000)}; BROKEN = [0]; WRONG = [0]; SEEN = []; RANGES = [True]
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        d = FILES[self.path[1:]]; r = self.headers.get("Range"); SEEN.append(r); a = int(r[6:-1]) if r and RANGES[0] else 0; part = d[a:]
        if WRONG[0]: WRONG[0] -= 1; part = bytes(len(part))
        self.send_response(206 if a else 200); self.send_header("Content-Length", str(len(part))); self.end_headers()
        if BROKEN[0]: BROKEN[0] -= 1; part = part[:len(part)//2]
        self.wfile.write(part)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
item = lambda n: dict(file=n, url="http://127.0.0.1:%d/%s" % (srv.server_port, n), sha256=hashlib.sha256(FILES[n]).hexdigest(), size=len(FILES[n]))
real_sleep = time.sleep; A.time.sleep = lambda s: real_sleep(min(s, 0.001))
down = os.path.join(USER, "dl"); os.makedirs(down); got = []
p = A._fetch(item("eins.whl"), down, got.append, None); check("Datei geladen und geprüft", open(p, "rb").read() == FILES["eins.whl"] and sum(got) == 900000 and not os.path.exists(p+".part"))
SEEN.clear(); got.clear(); A._fetch(item("eins.whl"), down, got.append, None); check("Schon geladen: kein zweiter Download", not SEEN and sum(got) == 900000)
os.remove(p); BROKEN[0] = 2; SEEN.clear(); got.clear(); A._fetch(item("eins.whl"), down, got.append, None); check("Verbindung bricht ab: macht an der Stelle weiter", open(p, "rb").read() == FILES["eins.whl"] and len(SEEN) == 3 and SEEN[1] and sum(got) == 900000, str(SEEN))
os.remove(p); WRONG[0] = 1; got.clear(); A._fetch(item("eins.whl"), down, got.append, None); check("Falsche Prüfsumme: lädt neu", open(p, "rb").read() == FILES["eins.whl"] and sum(got) == 900000)
os.remove(p); BROKEN[0] = 1; RANGES[0] = False; got.clear(); A._fetch(item("eins.whl"), down, got.append, None); RANGES[0] = True; check("Server kann nicht fortsetzen: fängt von vorn an", open(p, "rb").read() == FILES["eins.whl"] and sum(got) == 900000)
os.remove(p); WRONG[0] = 99
try: A._fetch(item("eins.whl"), down, got.append, None); msg = ""
except RuntimeError as e: msg = str(e)
WRONG[0] = 0; check("Dauerhaft falsche Datei wird abgelehnt", "Prüfsumme" in msg and not os.path.exists(p), msg)
try: A._fetch(dict(item("eins.whl"), url="http://127.0.0.1:9/x"), down, got.append, None); msg = ""
except RuntimeError as e: msg = str(e)
check("Ohne Verbindung: verständliche Meldung", "Internetverbindung" in msg, msg)
ev = threading.Event(); ev.set()
try: A._fetch(item("zwei.whl"), down, got.append, ev); ok = False
except mc.Cancelled: ok = True
check("Abbrechen", ok)
# --- choice of the version
A.platform = collections.namedtuple("P", "machine mac_ver")(lambda: "AMD64", lambda: ("", None, None)); A.MAC = False; mc.gpu_info = lambda refresh=False: dict(ok=True, name="Testkarte", total_gb=8, free_gb=8)
def pick(nv, win=True): A.WIN = win; A._nvidia = lambda: nv; return A.choose()[0]
check("Auswahl nach Grafikkarte", [pick(None), pick((8.6, 560.0)), pick((12.0, 572.0)), pick((3.5, 470.0)), pick((7.5, 472.0)), pick((0.0, 560.0)), pick((8.9, 560.0), False), pick(None, False)] ==
      ["win-cpu", "win-cu126", "win-cu128", "win-cpu", "win-cpu", "win-cu126", "linux-cu126", "linux-cpu"])
A.MAC = True; mac = lambda m, v: (setattr(A, "platform", collections.namedtuple("P", "machine mac_ver")(lambda: m, lambda: (v, None, None))), A.choose()[0])[1]
check("Auswahl am Mac", mac("arm64", "15.1") == "mac-arm" and mac("x86_64", "13.7") == "mac-intel")
try: mac("arm64", "13.2"); msg = ""
except RuntimeError as e: msg = str(e)
check("Zu altes macOS: Meldung", "macOS 14" in msg, msg)
# --- package list
d = A.packages(); names = lambda f: [w["file"].split("-")[0].lower() for w in d[f]["wheels"]]
check("Paketliste ist vollständig", all(len(w["sha256"]) == 64 and w["size"] > 0 and w["url"].startswith("https://") for f in d.values() for w in f["wheels"]+[f["python"]]) and all({"torch", "audio_separator", "imageio_ffmpeg", "onnxruntime", "numpy"} <= set(names(f)) for f in d))
check("Jedes Paket nur einmal", all(len(set(names(f))) == len(names(f)) for f in d))
# --- older PyTorch (Macs with an Intel processor): the missing module is added once, a newer PyTorch stays as it is
site = os.path.join(mc.USER_DIR, "site"); nn = os.path.join(site, "torch", "nn"); os.makedirs(nn)
first = A._older_torch(site); mod = os.path.join(nn, "attention.py"); compile(open(mod, encoding="utf-8").read(), mod, "exec"); second = A._older_torch(site)
os.remove(mod); os.makedirs(os.path.join(nn, "attention")); check("Ältere PyTorch-Fassung wird ergänzt", first and not second and not A._older_torch(site) and not os.path.exists(mod))
# --- too little space; nothing half-installed counts as installed
use = A.shutil.disk_usage; A.shutil.disk_usage = lambda p: collections.namedtuple("U", "total used free")(10, 9, 10**8)
try: A.install(log=quiet, flavor="win-cpu"); msg = ""
except RuntimeError as e: msg = str(e)
A.shutil.disk_usage = use; check("Zu wenig Platz: Meldung vor dem Laden", "Zu wenig Platz" in msg and not mc.ai_info(), msg.replace("\n", " "))
py = os.path.join(mc.AI_DIR, "python", *(("python.exe",) if sys.platform == "win32" else ("bin", "python3"))); os.makedirs(os.path.dirname(py), exist_ok=True); open(py, "w").close()
mc.ai_info(refresh=True); check("Ohne Abschluss gilt die KI nicht als installiert", not mc.ai_info())
mc.write_json(os.path.join(mc.AI_DIR, "ready.json"), dict(flavor="win-cpu", torch="2")); mc.ai_info(refresh=True); mc.ai_built_in = lambda: False
cmd = mc._worker_cmd(); check("Trennung startet mit dem eigenen Python", mc.separation_available() and cmd[0] == py and cmd[-1].endswith("audio_core.py") and os.path.exists(cmd[-1]), str(cmd))
check("Fassung für den Prozessor: plant ohne Grafikkarte", mc.sep_plan("auto")["device"] == "cpu")
A.remove(); check("Entfernen", not mc.separation_available() and not os.path.exists(mc.AI_DIR))
finish()
