# Checks the update of a finished package: an installed older version fetches the new package from a store on this computer, replaces itself and starts again.
#   python tests/update_package.py <installed older program> <new package> <file that has to be there afterwards>
#     Windows: ...\Mixsmith.exe    Mixsmith-<ver>-Windows-Setup.exe    the Mixsmith.exe of the new version
#     Linux:   ...AppImage         Mixsmith-<ver>-Linux-x86_64.AppImage   the same file
#     macOS:   ...Mixsmith.app/Contents/MacOS/Mixsmith   Mixsmith-<ver>-macOS-<arch>.dmg   the program file of the new version
# The older version has to be built with the key of tests/store.py (--key prints it). Not part of run.py, the "build" workflow runs it on every system.
import os, sys, subprocess, tempfile, time
U_ = tempfile.mkdtemp(prefix="mixsmith-update-"); ENV = dict(os.environ, MIXSMITH_AI_DIR=os.path.join(U_, "ki"), PYTHONIOENCODING="utf-8", MT_NO_SPLASH="1")
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import store, audio_core as mc, update as U
if sys.argv[1] == "--key": print(store.base64.b64encode(store.PUB).decode()); sys.exit()
for s in (sys.stdout, sys.stderr): s.reconfigure(encoding="utf-8", errors="replace")
old, package, wanted = map(os.path.abspath, sys.argv[1:4]); bad = []
def check(name, ok, info=""): print("OK    " if ok else "FEHLER", name, info, flush=True); ok or bad.append(name)
def same(a, b):
    try: return os.path.getsize(a) == os.path.getsize(b) and open(a, "rb").read() == open(b, "rb").read()
    except OSError: return False          # is being replaced right now
def running():
    """Processes of the program that are running now."""
    if os.name == "nt": return [l.split(",")[1].strip('"') for l in subprocess.run(["tasklist", "/FO", "CSV", "/NH", "/FI", "IMAGENAME eq Mixsmith.exe"], capture_output=True, text=True).stdout.splitlines() if l.startswith('"Mixsmith')]
    out = subprocess.run(["ps", "-axo", "pid=,stat=,command="], capture_output=True, text=True).stdout.splitlines(); return [l.split()[0] for l in out if l.split()[2].endswith("/Mixsmith") and l.split()[1][0] != "Z"]
if sys.platform.startswith("linux"): ENV["QT_QPA_PLATFORM"] = "offscreen"
if os.name != "nt": ENV.update(XDG_DATA_HOME=U_)
ENV["MIXSMITH_UPDATE_SOURCE"] = store.serve()
def start(*args):
    log = os.path.join(U_, "lauf.txt")
    with open(log, "wb") as f: code = subprocess.run([old, *args], stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=ENV, timeout=300).returncode
    text = open(log, encoding="utf-8", errors="replace").read(); print("> %s (Code %s)\n%s" % (" ".join(args), code, text[-2000:]), flush=True); return code
check("Vorher ist die ältere Version da", os.path.exists(old) and not same(old, wanted)); data = open(package, "rb").read()
store.publish(U.program(), "0.9.0", os.path.basename(package), data, size=20 << 20); code = start("--update"); check("Keine neuere Version: nichts geschieht", code == 0 and not same(old, wanted) and not running())
store.publish(U.program(), mc.APP_VERSION, os.path.basename(package), data, size=20 << 20); raw = "/%s/neueste.json" % U.program(); real = store.STORE[raw]; store.STORE[raw] = real.replace(b"Neu", b"Alt"); code = start("--update"); check("Veränderte Beschreibung: wird abgelehnt", code != 0 and not same(old, wanted)); store.STORE[raw] = real
t = time.time(); code = start("--update"); check("Update geladen und angenommen", code == 0, "%d s" % (time.time()-t))
while time.time()-t < 400 and not (same(old, wanted) and running()): time.sleep(1)
check("Die neue Version ist an ihrem Platz", same(old, wanted), "%d s" % (time.time()-t)); time.sleep(12); there = running(); check("Die neue Version läuft", bool(there), str(there))
here = os.path.dirname(old) if not old.endswith("/Contents/MacOS/Mixsmith") else os.path.dirname(old.split("/Contents/")[0]); left = [n for n in os.listdir(here) if n.endswith((".neu", ".part"))]; check("Nichts Halbes bleibt liegen", not left, str(left))
for p in there: subprocess.run(["taskkill", "/F", "/PID", p] if os.name == "nt" else ["kill", p], capture_output=True)
print("%d Fehler" % len(bad)); sys.exit(bool(bad))
