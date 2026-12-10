"""Generic mutation tester: python tools/mutation_runner.py contracts/X.py tools/mutants_X.py
A mutants file defines MUTANTS = [(name, old_snippet, new_snippet), ...]. For each, the contract is changed in a COPY
of the project and `pytest tests/direct -x -q` must FAIL (KILLED). SURVIVED means a test is missing (or the mutant is
equivalent: analyse it, never ignore it)."""
import importlib.util, os, shutil, subprocess, sys, tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
contract = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("mutants", sys.argv[2]); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
for i, (name, old, new) in enumerate(mod.MUTANTS):
    d = Path(tempfile.mkdtemp(prefix="mut_"))
    shutil.copytree(root, d, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".real-engine", "artifacts", ".git"))
    target = d / contract
    src = target.read_text()
    if old not in src:
        print(f"{i:2d} {name}: PATTERN-NOT-FOUND"); continue
    target.write_text(src.replace(old, new, 1))
    r = subprocess.run([sys.executable, "-m", "pytest", "tests/direct", "-q", "-x", "-p", "no:cacheprovider"], cwd=d, capture_output=True, text=True, timeout=300)
    print(f"{i:2d} {name}: {'KILLED' if r.returncode != 0 else 'SURVIVED'}", flush=True)
    shutil.rmtree(d, ignore_errors=True)
