"""Unit tests for WP S1-C: CHGNet backend and magnetism property plugin."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestS1CMagnetism(unittest.TestCase):
    def test_import_safety(self):
        """Importing chgnet backend and magnetism plugin must not pull heavy ML libs."""
        for mod in (
            "matscreen.models",
            "matscreen.models.chgnet",
            "matscreen.properties",
            "matscreen.properties.magnetism",
        ):
            code = (
                f"import sys; import {mod}; "
                "bad = [m for m in ('numpy', 'torch', 'mace', 'ase', 'pymatgen', 'sklearn', 'chgnet') if m in sys.modules]; "
                f"assert not bad, f'{mod} imported forbidden modules: {{bad}}'"
            )
            res = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

    def test_chgnet_backend_discovery_without_chgnet(self):
        from matscreen.models import all_models, backend_for_model, capabilities, get_backend, list_backends
        from matscreen.models import chgnet as chgnet_mod

        backends = {b["id"]: b for b in list_backends(refresh=True)}
        self.assertIn("chgnet", backends)
        self.assertEqual(backends["chgnet"]["engine"], "py312")

        mod = get_backend("chgnet")
        self.assertIs(mod, chgnet_mod)
        self.assertIs(backend_for_model("chgnet-0.3"), chgnet_mod)
        self.assertIn("chgnet-0.3", all_models(refresh=True))
        self.assertEqual(capabilities("chgnet-0.3"), {"energy", "forces", "stress", "magmom"})

        with self.assertRaises(KeyError):
            capabilities("chgnet-unknown")
        with self.assertRaises(ImportError):
            chgnet_mod.load_calc("chgnet-0.3")

    def test_magnetism_plugin_contract(self):
        from matscreen.properties import get_plugin, list_plugins, run_order

        plugins = {p["id"]: p for p in list_plugins(refresh=True)}
        self.assertIn("magnetism", plugins)
        meta = plugins["magnetism"]
        self.assertEqual(meta["group"], "Magnetism")
        self.assertEqual(meta["needs"], ["relaxed_structure"])
        self.assertEqual(meta["after"], ["relax"])
        self.assertEqual(meta["default_in_tiers"], ["medium", "heavy", "ensemble"])
        self.assertGreater(meta["cost"](10, {}), 0)
        self.assertEqual(
            set(meta["outputs"].keys()),
            {"total_magmom_muB", "per_site_magmoms", "magnetic_ground_state"},
        )
        self.assertEqual(run_order(["magnetism", "relax"]), ["relax", "magnetism"])
        self.assertTrue(callable(get_plugin("magnetism").run))

    def test_si_diamond_non_magnetic(self):
        from ase.io import read
        from matscreen.pipeline import PluginContext
        from matscreen.properties import get_plugin

        atoms = read(str(ROOT / "examples" / "structures" / "Si_diamond.cif"))
        warnings: list[str] = []
        ctx = PluginContext(
            atoms=atoms,
            relaxed=atoms,
            calc=lambda mid=None: None,
            cfg={"models": ["mace-mp-0-small"]},
            params={},
            progress=lambda frac, stage: None,
            log=lambda *a: None,
            control=None,
            out_dir=None,
            warnings=warnings,
            model_id="mace-mp-0-small",
            name="Si_diamond.cif",
        )
        res = get_plugin("magnetism").run(ctx)
        self.assertEqual(res["total_magmom_muB"], 0.0)
        self.assertEqual(res["per_site_magmoms"], [])
        self.assertEqual(res["magnetic_ground_state"], "non-magnetic")
        self.assertEqual(warnings, [])

    def test_ndcuo3_mace_heuristic_and_warning(self):
        from ase.io import read
        from matscreen.pipeline import PluginContext
        from matscreen.properties import get_plugin

        atoms = read(str(ROOT / "examples" / "structures" / "NdCuO3_Pnma_VASP-FM.vasp"))
        warnings: list[str] = []
        ctx = PluginContext(
            atoms=atoms,
            relaxed=atoms,
            calc=lambda mid=None: None,
            cfg={"models": ["mace-mp-0-small"]},
            params={},
            progress=lambda frac, stage: None,
            log=lambda *a: None,
            control=None,
            out_dir=None,
            warnings=warnings,
            model_id="mace-mp-0-small",
            name="NdCuO3_Pnma_VASP-FM.vasp",
        )
        res = get_plugin("magnetism").run(ctx)
        self.assertGreater(res["total_magmom_muB"], 0.0)
        self.assertEqual(len(res["per_site_magmoms"]), len(atoms))
        self.assertIn(res["magnetic_ground_state"], {"FM", "AFM", "unknown"})
        self.assertTrue(any("mace" in w.lower() and "spin" in w.lower() for w in warnings), warnings)

    def test_mock_magmom_calculator_fm_and_afm(self):
        from ase.calculators.calculator import Calculator
        from ase.io import read
        from matscreen.pipeline import PluginContext
        from matscreen.properties import get_plugin

        atoms = read(str(ROOT / "examples" / "structures" / "NdCuO3_Pnma_VASP-FM.vasp"))
        n_atoms = len(atoms)

        class MockMagmomCalc(Calculator):
            implemented_properties = ["energy", "magmoms"]

            def __init__(self, moments):
                super().__init__()
                self._moments = moments

            def calculate(self, atoms=None, properties=("energy", "magmoms"), system_changes=()):
                super().calculate(atoms, properties, system_changes)
                self.results = {"energy": -10.0, "magmoms": list(self._moments)}

        fm_moms = [2.0 if s in ("Nd", "Cu") else 0.0 for s in atoms.get_chemical_symbols()]
        afm_moms = []
        toggle = 1.0
        for s in atoms.get_chemical_symbols():
            if s in ("Nd", "Cu"):
                afm_moms.append(2.0 * toggle)
                toggle *= -1.0
            else:
                afm_moms.append(0.0)

        for label, moms in (("FM", fm_moms), ("AFM", afm_moms)):
            warnings: list[str] = []
            ctx = PluginContext(
                atoms=atoms,
                relaxed=atoms,
                calc=lambda mid=None, m=moms: MockMagmomCalc(m),
                cfg={},
                params={},
                progress=lambda frac, stage: None,
                log=lambda *a: None,
                control=None,
                out_dir=None,
                warnings=warnings,
                model_id=None,
                name="NdCuO3_Pnma_VASP-FM.vasp",
            )
            res = get_plugin("magnetism").run(ctx)
            self.assertEqual(len(res["per_site_magmoms"]), n_atoms)
            self.assertEqual(res["magnetic_ground_state"], label)
            self.assertEqual(warnings, [])


if __name__ == "__main__":
    unittest.main()
