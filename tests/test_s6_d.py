"""Unit tests for WP S6-D: external MLIP model zoo backend."""
from __future__ import annotations

import builtins
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent

ZOO_MODELS = ("sevennet-0", "mattersim-v1", "orb-v2", "orb-v3", "uma-s-1", "pet-mad", "grace-2l-omat")
MISSING_PKG_HINTS = {
    "sevennet-0": "sevenn",
    "mattersim-v1": "mattersim",
    "orb-v2": "orb_models",
    "orb-v3": "orb_models",
    "uma-s-1": "fairchem",
    "pet-mad": "pet_mad",
    "grace-2l-omat": "tensorpotential",
}


class TestModelZooBackend(unittest.TestCase):
    def test_models_discovery_finds_all_zoo_models(self):
        from matscreen.models import all_models, backend_for_model, list_backends

        backends = {b["id"]: b for b in list_backends(refresh=True)}
        self.assertIn("zoo", backends)
        self.assertEqual(backends["zoo"]["engine"], "py312")

        models = all_models(refresh=True)
        for key in ZOO_MODELS:
            self.assertIn(key, models)
            info = models[key]
            self.assertEqual(info["backend"], "zoo")
            self.assertEqual(info["engine"], "py312")
            self.assertTrue(info["download"])
            self.assertTrue(info["license"])
            self.assertTrue(info["trained_on"])
            self.assertEqual(backend_for_model(key).BACKEND["id"], "zoo")

    def test_capabilities_and_unknown_key_error(self):
        from matscreen.models import capabilities
        from matscreen.models import zoo

        for key in ZOO_MODELS:
            self.assertEqual(capabilities(key), {"energy", "forces", "stress"})
            self.assertEqual(zoo.capabilities(key), {"energy", "forces", "stress"})

        with self.assertRaises(KeyError):
            zoo.capabilities("not-a-model")
        with self.assertRaises(KeyError):
            zoo.load_calc("not-a-model")

    def test_import_safety_no_heavy_imports_at_module_load(self):
        code = (
            "import sys; import matscreen.models.zoo as zoo; "
            "heavy = ('sevenn', 'mattersim', 'orb_models', 'fairchem', 'pet_mad', 'torch', 'numpy', 'ase'); "
            "bad = [m for m in heavy if m in sys.modules]; "
            "assert not bad, f'zoo imported heavy modules at load time: {bad}'; "
            "assert len(zoo.BACKEND['models']) >= 7"
        )
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-c", code],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

    def test_missing_package_importerror_is_clean(self):
        from matscreen.models import zoo

        real_import = builtins.__import__

        for key, pkg in MISSING_PKG_HINTS.items():
            def _blocked_import(name, globals=None, locals=None, fromlist=(), level=0, _pkg=pkg):
                if name == _pkg or name.startswith(f"{_pkg}."):
                    raise ImportError(f"No module named '{name}'")
                return real_import(name, globals, locals, fromlist, level)

            with self.subTest(model=key, pkg=pkg):
                blocked_modules = {
                    m: None
                    for m in list(sys.modules)
                    if m == pkg or m.startswith(f"{pkg}.")
                }
                with mock.patch.dict(sys.modules, blocked_modules):
                    with mock.patch("builtins.__import__", side_effect=_blocked_import):
                        with self.assertRaises(ImportError) as ctx:
                            zoo.load_calc(key, device="cpu", dtype="float32")
                msg = str(ctx.exception)
                self.assertIn(pkg, msg)
                self.assertIn(key, msg)
                self.assertIn("Install", msg)

    def test_benchmark_model_on_dft_computes_mae(self):
        import numpy as np
        from ase import Atoms
        from ase.calculators.calculator import Calculator, all_changes
        from ase.io import write as ase_write
        from matscreen.models import zoo

        class _ConstShiftCalc(Calculator):
            implemented_properties = ["energy", "forces"]

            def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
                super().calculate(atoms, properties, system_changes)
                self.results = {
                    "energy": -10.0 + 0.2 * len(atoms),
                    "forces": np.full((len(atoms), 3), 0.1, dtype=float),
                }

        atoms = Atoms("Si2", positions=[[0.0, 0.0, 0.0], [1.35, 1.35, 1.35]], cell=[5.43, 5.43, 5.43], pbc=True)
        atoms.info["dft_energy"] = -10.0
        atoms.arrays["dft_forces"] = np.zeros((2, 3), dtype=float)

        with tempfile.TemporaryDirectory(prefix="ms_s6d_") as tmp:
            xyz_path = Path(tmp) / "dft_ref.extxyz"
            ase_write(str(xyz_path), [atoms], format="extxyz")

            with mock.patch.object(zoo, "load_calc", return_value=_ConstShiftCalc()):
                res = zoo.benchmark_model_on_dft("sevennet-0", xyz_path, device="cpu", dtype="float32")

        self.assertEqual(res["model"], "sevennet-0")
        self.assertEqual(res["n_structures"], 1)
        self.assertAlmostEqual(res["E_MAE_eV_atom"], 0.2, places=6)
        self.assertAlmostEqual(res["F_MAE_eV_A"], 0.1, places=6)

        with self.assertRaises(FileNotFoundError):
            zoo.benchmark_model_on_dft("sevennet-0", Path(tmp) / "missing.extxyz")


if __name__ == "__main__":
    unittest.main()
