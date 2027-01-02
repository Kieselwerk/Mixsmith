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
# --- models: each with its checksum, only what is missing, half a file does not count as a model
base = "http://127.0.0.1:%d/" % srv.server_port; one, two = list(mc.SEP_MODELS)[:2]; files_, common_ = mc.MODEL_FILES, mc.MODEL_COMMON; whole = all(len(f["sha256"]) == 64 and f["size"] > 0 and f["url"].startswith("https://") for k in mc.SEP_MODELS for f in files_[k]) and all(len(f["sha256"]) == 64 and f["url"].startswith("https://") for f in common_)
check("Jedes Modell hat Adresse, Größe und Prüfsumme", whole and set(files_) == set(mc.SEP_MODELS))
for n in ("m1.ckpt", "m1.yaml", "m2.th", "liste.json"): FILES[n] = os.urandom(200000 if n[-1] != "n" else 300)
mc.MODEL_COMMON = [item("liste.json")]; mc.MODEL_FILES = {k: [item("m1.ckpt"), item("m1.yaml")] if k == one else [item("m2.th")] for k in files_}; mods = os.path.join(mc.USER_DIR, "models"); mc.model_dir = mods if isinstance(getattr(mc, "model_dir", None), str) else getattr(mc, "model_dir", None)
before = mc.model_present(one), A.models_size([one, two]); seen_ = []; logs = []; BROKEN[0] = 1; A.fetch_models([one, two], log=logs.append, progress=seen_.append, on_model=lambda k, f: seen_.append((k, f)))
check("Modelle laden, trotz Abbruch der Verbindung", before == (False, 600000) and mc.model_present(one) and mc.model_present(two) and open(os.path.join(mods, "m1.ckpt"), "rb").read() == FILES["m1.ckpt"] and os.path.exists(os.path.join(mods, "liste.json")) and (one, 1.0) in seen_ and (two, 1.0) in seen_ and seen_[-1] == 1.0 and A.models_size([one, two]) == 0, str(before))
SEEN.clear(); A.fetch_models([one, two], log=quiet); check("Vorhandene Modelle werden nicht noch einmal geladen", not SEEN)
with open(os.path.join(mods, "m1.ckpt"), "r+b") as f: f.truncate(1000)
half = mc.model_present(one); SEEN.clear(); A.fetch_models([one, two], log=quiet); check("Halbes Modell zählt nicht als vorhanden und wird ersetzt", not half and mc.model_present(one) and len([s_ for s_ in SEEN]) == 1, str(len(SEEN)))
ev = threading.Event(); ev.set(); os.remove(os.path.join(mods, "m2.th"))
try: A.fetch_models([two], log=quiet, cancel=ev); ok = False
except mc.Cancelled: ok = True
check("Modell laden abbrechen", ok and not mc.model_present(two)); use = A.shutil.disk_usage; A.shutil.disk_usage = lambda p: collections.namedtuple("U", "total used free")(10, 9, 10**5)
try: A.fetch_models([two], log=quiet); msg = ""
except RuntimeError as e: msg = str(e)
A.shutil.disk_usage = use; check("Modelle: zu wenig Platz wird vorher gemeldet", "Zu wenig Platz" in msg, msg.replace("\n", " ")); mc.MODEL_FILES, mc.MODEL_COMMON = files_, common_
# --- does this computer suit the models?
keep_ = A.ram_gb, mc.gpu_info, mc.ai_info, mc.ai_built_in; info_ = dict(ok=True, name="T", total_gb=12, free_gb=11); mc.gpu_info = lambda refresh=False: info_; mc.ai_built_in = lambda: False; mc.ai_info = lambda refresh=False: dict(flavor=flavor_[0]); flavor_ = ["win-cu128"]; lv = lambda: {v[0] for v in A.fits().values()}; ram_ = [32.0]; A.ram_gb = lambda: ram_[0]
big = lv(); info_ = dict(ok=False, name="", total_gb=0, free_gb=0); flavor_[0] = "win-cpu"; cpu_ = A.fits(); ram_[0] = 3.9; small = A.fits(); ram_[0] = 5.9; six = {k for k, v in A.fits().items() if v[0] == "no"}; ram_[0] = 7.8; eight = lv(); mc.FORCE_CPU = True; forced = A.fits(); mc.FORCE_CPU = False
check("Jedes Modell hat seinen eigenen Speicherbedarf", six == {"htdemucs_ft"} and "etwa 5 GB" in small["drumsep"][1] and "etwa 6 GB" in small["htdemucs_6s"][1], str(six)); check("Warnungen passen zum Rechner", big == {"ok"} and cpu_["htdemucs_6s"][0] == "ok" and cpu_["bs_roformer_sw"][0] == "slow" and {v[0] for v in small.values()} == {"no"} and "4 GB vorhanden" in small["htdemucs_6s"][1] and "no" not in eight and "Nur CPU" in forced["bs_roformer_sw"][1], str((big, cpu_["bs_roformer_sw"], small["htdemucs_6s"], eight)))
A.ram_gb, mc.gpu_info, mc.ai_info, mc.ai_built_in = keep_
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
