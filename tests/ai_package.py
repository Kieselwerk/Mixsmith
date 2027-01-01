# Checks a finished package: it downloads the AI part (needs internet, 0.3 to 4 GB) and takes a short song apart with it.
#   python tests/ai_package.py <Mixsmith.exe | AppImage | Mixsmith.app/Contents/MacOS/Mixsmith>
# Not part of run.py. The "build" workflow runs it on every system before anything is published.
import os, sys, subprocess, tempfile, time
exe = os.path.abspath(sys.argv[1]); U = tempfile.mkdtemp(prefix="mixsmith-ai-")
os.environ.update(APPDATA=U, XDG_DATA_HOME=U, MIXSMITH_AI_DIR=os.path.join(U, "ki"), PYTHONIOENCODING="utf-8")
if sys.platform == "darwin": os.environ["HOME"] = U
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
for s in (sys.stdout, sys.stderr): s.reconfigure(encoding="utf-8", errors="replace")
import numpy as np, soundfile as sf
bad = []
def check(name, ok, info=""): print("OK    " if ok else "FEHLER", name, info, flush=True); ok or bad.append(name)
def run(*args):
    t = time.time(); log = os.path.join(U, "lauf.txt")
    with open(log, "wb") as f: code = subprocess.run([exe, *args], stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=1500).returncode
    text = open(log, encoding="utf-8", errors="replace").read(); print("> %s  (%d s, Code %s)\n%s" % (" ".join(args), time.time()-t, code, text[-2500:]), flush=True); return code, text
n = 44100*8; t = np.arange(n)/44100; b = (np.arange(n) % 22050)/44100; r = np.random.default_rng(1)
x = (0.5*np.exp(-b*18)*np.sin(2*np.pi*55*b)+0.2*np.sin(2*np.pi*220*t)*(0.5+0.5*np.sin(t*3)))[:, None]+0.02*r.standard_normal((n, 2)); song = os.path.join(U, "Probe.wav"); sf.write(song, x, 44100, subtype="FLOAT")
code, text = run("--extract-stems", "--out", os.path.join(U, "vorher"), song); check("Ohne KI: Hinweis statt Absturz", code == 1 and not os.path.exists(os.path.join(U, "vorher", "Probe")))
code, text = run("--install-ai"); check("KI geladen und eingerichtet", code == 0 and os.path.exists(os.path.join(U, "ki", "ready.json")))
if code == 0:
    print(open(os.path.join(U, "ki", "ready.json")).read()); size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(os.path.join(U, "ki")) for f in fs if not os.path.islink(os.path.join(d, f))); print("belegt %.2f GB" % (size/1e9))
    run("--extract-stems", "--model", "htdemucs_6s", "--groups", "guitar,no_guitar,bass", "--out", os.path.join(U, "aus"), song); d = os.path.join(U, "aus", "Probe"); got = sorted(os.listdir(d)) if os.path.isdir(d) else []
    check("Das Paket zerlegt einen Song", got == ["Probe - Bass.wav", "Probe - Gitarre.wav", "Probe - Ohne Gitarre.wav"], str(got))
    if len(got) == 3: a, c = (sf.read(os.path.join(d, got[i]))[0] for i in (1, 2)); check("Gitarre + Ohne Gitarre = Original", np.abs(a+c-x).max() < 1e-4, "%.1e" % np.abs(a+c-x).max())
    import audio_core as mc          # the other kinds of models, started from the source
    mc.ai_built_in = lambda: False
    for model in ("bs_roformer_sw", "deecho"):
        try: outs, work, used = mc.separate(song, model, fallback=model); y = sum(sf.read(p)[0] for p in outs.values()); k = min(len(y), n); e = 10*np.log10(np.mean((y[:k]-x[:k])**2)/np.mean(x**2)); check("Modell %s" % model, used == model and len(outs) >= 2 and e < -6, "%d Spuren, Summe weicht %.0f dB ab" % (len(outs), e))
        except Exception as e: check("Modell %s" % model, False, str(e))
    code, text = run("--remove-ai"); check("Entfernen", code == 0 and not os.path.exists(os.path.join(U, "ki")))
print("%d Fehler" % len(bad)); sys.exit(bool(bad))
