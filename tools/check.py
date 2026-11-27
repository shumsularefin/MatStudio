"""Quality gate for MatScreen Studio: unit tests + smoke screening vs golden."""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
GOLDEN = ROOT / "tests" / "golden" / "smoke_small.json"


def run_unit_tests() -> bool:
    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / "tests"), pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=2)
    res = runner.run(suite)
    return res.wasSuccessful()


def _close(a, b, tol):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(float(a) - float(b)) <= tol


def compare_golden(actual_path: Path, golden_path: Path) -> list[str]:
    actual = json.loads(actual_path.read_text(encoding="utf-8"))
    golden = json.loads(golden_path.read_text(encoding="utf-8"))
    act_map = {r["name"]: r for r in actual.get("results", [])}
    gld_map = {r["name"]: r for r in golden.get("results", [])}

    errors: list[str] = []
    if set(act_map.keys()) != set(gld_map.keys()):
        errors.append(f"Item mismatch: actual={sorted(act_map)} vs golden={sorted(gld_map)}")
        return errors

    for name, g in gld_map.items():
        a = act_map[name]
        if a.get("status") != g.get("status"):
            errors.append(f"{name}: status {a.get('status')} != {g.get('status')}")
            continue
        for k in ("formula", "e_class", "spacegroup"):
            if a.get(k) != g.get(k):
                errors.append(f"{name}.{k}: {a.get(k)} != {g.get(k)}")
        if not _close(a.get("gap_eV"), g.get("gap_eV"), 1e-6):
            errors.append(f"{name}.gap_eV: {a.get('gap_eV')} != {g.get('gap_eV')}")
        for k in ("a", "b", "c"):
            if not _close(a.get(k), g.get(k), 0.02):
                errors.append(f"{name}.{k}: {a.get(k)} != {g.get(k)}")
        if not _close(a.get("E_atom"), g.get("E_atom"), 0.01):
            errors.append(f"{name}.E_atom: {a.get('E_atom')} != {g.get('E_atom')}")
    return errors


def run_smoke() -> bool:
    if not GOLDEN.exists():
        print(f"ERROR: golden file missing: {GOLDEN}")
        return False
    with tempfile.TemporaryDirectory(prefix="ms_smoke_") as tmp:
        run_dir = Path(tmp)
        cfg = {
            "source": "structures",
            "input_path": str(ROOT / "examples" / "structures"),
            "tier": "small",
            "device": "cpu",
            "dtype": "float32",
            "steps": 50,
            "applications": ["photocatalysis", "pv", "stability"],
        }
        (run_dir / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "matscreen.worker", "run", str(run_dir)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            print("Smoke worker failed:\n", proc.stdout[-1500:], "\n", proc.stderr[-1500:])
            return False
        res_file = run_dir / "results.json"
        if not res_file.exists():
            print("Smoke worker did not produce results.json")
            return False
        errs = compare_golden(res_file, GOLDEN)
        if errs:
            print("Golden comparison FAILED:")
            for e in errs:
                print("  -", e)
            return False
        print("Golden comparison PASSED (7/7 structures within tolerance).")
        return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-smoke", action="store_true", help="Run only unit tests")
    args = ap.parse_args()

    ok_tests = run_unit_tests()
    ok_smoke = True if args.no_smoke else run_smoke()
    if ok_tests and ok_smoke:
        print("\nCHECK PASSED")
        sys.exit(0)
    print("\nCHECK FAILED")
    sys.exit(1)


if __name__ == "__main__":
    main()
