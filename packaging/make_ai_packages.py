# -*- coding: utf-8 -*-
"""Writes ai_packages.json: the exact files (address, SHA-256, size) of the AI part that Mixsmith downloads on request, for every system.

  pip install uv
  python packaging/make_ai_packages.py

uv only resolves the versions here; Mixsmith itself (ai_setup.py) downloads the listed files and checks them against the list.
After a change: raise AI_RECIPE in ai_setup.py if installed copies have to be replaced, then run the "build" workflow, which tests the AI part on every system.
"""
import json, os, re, subprocess, sys, tempfile, urllib.request
from urllib.parse import urljoin
from packaging.utils import parse_wheel_filename
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = "3.12"; PBS = "20261215"; PYFULL = "3.12.16"
PYPI = "https://pypi.org/simple"; PT = "https://download.pytorch.org/whl/"
# what audio-separator asks for, but the models of Mixsmith do not need: ONNX conversion (MDX-Net models only) and diffq, which would have to be compiled
SKIP = ["diffq", "diffq-fixed", "onnx-weekly", "onnx2torch-py313", "onnx2torch"]
BASE = ["audio-separator==0.47.0", "audioread==3.1.0", "onnxruntime",          # it imports audioread without asking for it
        "imageio-ffmpeg==0.6.0"]
TESTED = ["numpy==2.2.1", "scipy==1.18.1", "librosa==1.0.0", "numba==0.67.0", "llvmlite==0.49.0", "onnxruntime==1.30.0", "samplerate==0.2.4"]
OLD = ["numpy==1.26.4", "scipy<1.16", "numba<0.63", "librosa<0.12", "onnxruntime==1.23.2", "samplerate==0.2.4"]                # PyTorch for Intel Macs ended with 2.2.2, which needs numpy 1
# flavor: (uv platform, python-build-standalone name, torch, torch index or None = PyPI, constraints, regex for the platform tags of the wheels)
WIN, LIN, ARM = r"win_amd64", r"manylinux.*_x86_64", r"manylinux.*_aarch64"
FLAVORS = {
    "win-cu126":   ("x86_64-pc-windows-msvc", "x86_64-pc-windows-msvc", "2.12.1", "cu126", TESTED, WIN),
    "win-cu128":   ("x86_64-pc-windows-msvc", "x86_64-pc-windows-msvc", "2.11.0", "cu128", TESTED, WIN),
    "win-cpu":     ("x86_64-pc-windows-msvc", "x86_64-pc-windows-msvc", "2.12.1", "cpu", TESTED, WIN),
    "linux-cu126": ("x86_64-manylinux_2_28", "x86_64-unknown-linux-gnu", "2.12.1", "cu126", TESTED, LIN),
    "linux-cu128": ("x86_64-manylinux_2_28", "x86_64-unknown-linux-gnu", "2.11.0", "cu128", TESTED, LIN),
    "linux-cpu":   ("x86_64-manylinux_2_28", "x86_64-unknown-linux-gnu", "2.12.1", "cpu", TESTED, LIN),
    "linux-arm":   ("aarch64-manylinux_2_28", "aarch64-unknown-linux-gnu", "2.12.1", "cpu", TESTED, ARM),
    "mac-arm":     ("aarch64-apple-darwin", "aarch64-apple-darwin", "2.13.0", None, TESTED, r"macosx_(1[0-4])_\d+_(arm64|universal2)"),
    "mac-intel":   ("x86_64-apple-darwin", "x86_64-apple-darwin", "2.2.2", None, OLD, r"macosx_(1[0-3])_\d+_(x86_64|universal2)"),
}

def get(url, method="GET", **head):
    return urllib.request.urlopen(urllib.request.Request(url, method=method, headers=dict({"User-Agent": "Mixsmith-build"}, **head)), timeout=60)

def resolve(name):
    plat, _, torch, idx, cons, _ = FLAVORS[name]
    with tempfile.TemporaryDirectory() as d:
        put = lambda n, lines: open(os.path.join(d, n), "w").write("\n".join(lines)+"\n") and os.path.join(d, n)
        over = [s+" ; sys_platform == 'never'" for s in SKIP]+[c for c in cons if c.startswith("samplerate")]
        if name == "mac-intel": over += ["numpy==1.26.4", "torch==2.2.2"]          # below what audio-separator asks for; the workflow tests it
        cmd = ["uv", "pip", "compile", put("in.txt", BASE+(["msvc-runtime==14.51.36231"] if name.startswith("win") else [])+["torch==%s%s" % (torch, "+"+idx if idx else "")]), "-c", put("c.txt", cons), "--override", put("o.txt", over),
               "--python-platform", plat, "--python-version", PY, "--only-binary", ":all:", "--no-header", "--no-annotate", "--index-strategy", "unsafe-best-match", "--default-index", PYPI, "-q"]
        if idx: cmd += ["--index", PT+idx]
        r = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, MACOSX_DEPLOYMENT_TARGET="13.0" if name == "mac-intel" else "14.0"))          # PyTorch for Apple Silicon needs macOS 14
        if r.returncode: raise SystemExit(name+": "+r.stderr)
    return [l.split(" ;")[0].strip().split("==") for l in r.stdout.splitlines() if "==" in l]

def wheel(pkg, ver, idx, pat):
    """Best wheel of this version for the platform: dict(file, url, sha256, size)."""
    found = []
    for base in [PT+idx+"/"] if "+" in ver else [PYPI+"/"]:          # only PyTorch itself comes from its own index
        try: page = get(base+re.sub(r"[-_.]+", "-", pkg).lower()+"/", Accept="text/html").read().decode()
        except OSError: continue
        for href, file in re.findall(r'<a [^>]*?href="([^"]+)"[^>]*>\s*([^<\s]+\.whl)\s*</a>', page):
            try: _, v, _, tags = parse_wheel_filename(file)
            except Exception: continue
            if str(v) != ver: continue
            for t in tags:
                py = t.interpreter in ("py3", "cp312", "py312") or (t.abi == "abi3" and t.interpreter.startswith("cp3") and int(t.interpreter[3:]) <= 12)
                if py and t.abi in ("none", "abi3", "cp312") and (t.platform == "any" or re.fullmatch(pat, t.platform)):
                    url, _, frag = urljoin(base+pkg+"/", href.replace("&amp;", "&")).partition("#")
                    found.append((t.platform != "any", file, url, frag.replace("sha256=", "")))
        if found: break
    if not found: raise SystemExit("Kein passendes Rad: %s %s (%s)" % (pkg, ver, pat))
    _, file, url, sha = sorted(found)[-1]
    if not re.fullmatch("[0-9a-f]{64}", sha): raise SystemExit("Ohne Prüfsumme: "+file)
    return dict(file=file, url=url, sha256=sha, size=int(get(url, "HEAD").headers["Content-Length"]))

def python(triple):
    file = "cpython-%s+%s-%s-install_only_stripped.tar.gz" % (PYFULL, PBS, triple); base = "https://github.com/astral-sh/python-build-standalone/releases/download/%s/" % PBS
    sums = get(base+"SHA256SUMS").read().decode(); url = base+file.replace("+", "%2B")
    return dict(file=file, url=url, sha256=re.search(r"([0-9a-f]{64})\s+\*?"+re.escape(file), sums).group(1), size=int(get(url, "HEAD").headers["Content-Length"]))

if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor
    def one(name):
        _, triple, _, idx, _, pat = FLAVORS[name]; pk = resolve(name)
        with ThreadPoolExecutor(8) as ex: ws = list(ex.map(lambda p: wheel(p[0], p[1], idx, pat), pk))
        return name, dict(python=python(triple), wheels=ws)
    with ThreadPoolExecutor(5) as ex: out = dict(ex.map(one, FLAVORS))
    with open(os.path.join(ROOT, "ai_packages.json"), "w", encoding="utf-8", newline="\n") as f: json.dump(out, f, indent=1); f.write("\n")
    for n, d in out.items(): print("%-12s %3d Pakete  %6.0f MB" % (n, len(d["wheels"]), (sum(w["size"] for w in d["wheels"])+d["python"]["size"])/1e6))
