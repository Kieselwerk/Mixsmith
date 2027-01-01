# All tests: python tests/run.py [folder with the program files]
import os, sys, subprocess
here = os.path.dirname(os.path.abspath(__file__)); bad = 0
for name in sorted(f for f in os.listdir(here) if f.startswith("test_") and f.endswith(".py")):
    print("==", name, flush=True); bad += subprocess.run([sys.executable, os.path.join(here, name)]+sys.argv[1:], env=dict(os.environ, PYTHONIOENCODING="utf-8")).returncode != 0
sys.exit(bad)
