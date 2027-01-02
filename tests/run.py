# All tests: python tests/run.py [folder with the program files]
# Each file is a process of its own, up to three run at the same time. The output appears file by file.
import os, sys, subprocess
from concurrent.futures import ThreadPoolExecutor
here = os.path.dirname(os.path.abspath(__file__)); bad = 0; names = sorted(f for f in os.listdir(here) if f.startswith("test_") and f.endswith(".py"))
def run(name): return subprocess.run([sys.executable, os.path.join(here, name)]+sys.argv[1:], env=dict(os.environ, PYTHONIOENCODING="utf-8"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
with ThreadPoolExecutor(min(3, max(1, (os.cpu_count() or 2)-1))) as pool:
    for name, r in zip(names, pool.map(run, names)): print("==", name, flush=True); sys.stdout.buffer.write(r.stdout); sys.stdout.flush(); bad += r.returncode != 0
sys.exit(bad)
