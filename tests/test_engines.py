"""Unit tests for WP S0.5: multi-engine routing, settings, doctor probing, and cross-engine extxyz."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


class TestMultiEngineSupport(unittest.TestCase):
    def test_engine_for_routing_and_missing_engine_error(self):
        from matscreen.models import EngineError, engine_for, load_calc, load_engines_config

        # Default backend ('mace' -> 'default') resolves to configured default or sys.executable
        self.assertEqual(engine_for("mace-mp-0-small", {"default": sys.executable}), sys.executable)
        self.assertEqual(engine_for("mace-mp-0-small", {}), sys.executable)

        # Settings file loading (UTF-8) with default fallback
        with tempfile.TemporaryDirectory(prefix="ms_cfg_") as tmp:
            cfg_file = Path(tmp) / "settings.json"
            cfg_file.write_text(json.dumps({"engines": {"py312": "/fake/py312/python"}}), encoding="utf-8")
            loaded = load_engines_config(cfg_file)
            self.assertEqual(loaded["py312"], "/fake/py312/python")
            self.assertEqual(loaded["default"], sys.executable)

        # Simulated secondary backend tagged with engine='py312'
        fake_mod = SimpleNamespace(
            BACKEND={"id": "fake_py312", "models": {"fake-model": {}}, "engine": "py312"},
            load_calc=lambda *a, **kw: "calc",
            capabilities=lambda *a: {"energy"},
        )
        with mock.patch("matscreen.models._discover", return_value={"fake_py312": fake_mod}):
            self.assertEqual(
                engine_for("fake-model", {"default": sys.executable, "py312": "C:/fake/py312/python.exe"}),
                "C:/fake/py312/python.exe",
            )
            with self.assertRaises(EngineError):
                engine_for("fake-model", {"default": sys.executable})
            with self.assertRaises(EngineError):
                load_calc("fake-model", engines_cfg={"default": sys.executable, "py312": "C:/nonexistent/python.exe"})

    def test_run_in_engine_extxyz_roundtrip(self):
        from ase.io import read
        from matscreen.models import EngineError, run_in_engine

        atoms = read(str(ROOT / "examples" / "structures" / "Si_diamond.cif"))
        out_atoms, res = run_in_engine(
            "mace-mp-0-small",
            atoms,
            device="cpu",
            dtype="float32",
            engines_cfg={"default": sys.executable},
            timeout=120,
        )
        self.assertEqual(len(out_atoms), len(atoms))
        self.assertIn("energy", res)
        self.assertIsInstance(res["energy"], float)
        self.assertIn("forces", res)

        # Missing executable raises EngineError cleanly
        fake_mod = SimpleNamespace(
            BACKEND={"id": "fake_py312", "models": {"fake-model": {}}, "engine": "py312"},
            load_calc=lambda *a, **kw: None,
            capabilities=lambda *a: {"energy"},
        )
        with mock.patch("matscreen.models._discover", return_value={"fake_py312": fake_mod}):
            with self.assertRaises(EngineError):
                run_in_engine("fake-model", atoms, engines_cfg={"py312": "C:/no/such/python.exe"})

    def test_worker_doctor_reports_engines_without_crashing(self):
        with tempfile.TemporaryDirectory(prefix="ms_doc_home_") as fake_home:
            ms_dir = Path(fake_home) / ".matscreen"
            ms_dir.mkdir(parents=True, exist_ok=True)
            (ms_dir / "settings.json").write_text(
                json.dumps(
                    {
                        "engines": {
                            "default": sys.executable,
                            "py312": str(Path(fake_home) / "missing_py312" / "python.exe"),
                        }
                    }
                ),
                encoding="utf-8",
            )
            env = os.environ.copy()
            env["USERPROFILE"] = fake_home
            env["HOME"] = fake_home
            proc = subprocess.run(
                [sys.executable, "-X", "utf8", "-m", "matscreen.worker", "doctor"],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertIn("engines", data)
            self.assertTrue(data["engines"]["default"]["available"])
            self.assertEqual(data["engines"]["default"]["python"], sys.version.split()[0])
            self.assertFalse(data["engines"]["py312"]["available"])
            self.assertIn("error", data["engines"]["py312"])

    def test_app_settings_engines_and_import_safety(self):
        code = (
            "import sys; import matscreen.app as app; "
            "bad = [m for m in ('numpy', 'torch', 'mace', 'ase', 'pymatgen', 'sklearn') if m in sys.modules]; "
            "assert not bad, f'app imported forbidden modules: {bad}'; "
            "assert isinstance(app.SETTINGS.get('engines'), dict) and app.SETTINGS['engines'].get('default')"
        )
        res = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)


if __name__ == "__main__":
    unittest.main()
