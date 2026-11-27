"""Tests for WP S2-F: thermal properties plugin."""
from __future__ import annotations

import unittest
from pathlib import Path

from ase.io import read

from matscreen.models.mace import load_calc
from matscreen.pipeline import PluginContext
from matscreen.properties import get_plugin, run_order
from matscreen.properties.relax import run as run_relax

STRUCTS = Path(__file__).resolve().parent.parent / "examples" / "structures"


class TestThermalPlugin(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.calc = load_calc("mace-mp-0-small", device="cpu", dtype="float32")

    def test_plugin_metadata_and_order(self) -> None:
        plug = get_plugin("thermal")
        meta = plug.PLUGIN
        self.assertEqual(meta["id"], "thermal")
        self.assertEqual(meta["group"], "Thermal")
        self.assertIn("relaxed_structure", meta["needs"])
        for dep in ("relax", "phonons", "elastic"):
            self.assertIn(dep, meta["after"])
        self.assertEqual(meta["default_in_tiers"], ["heavy", "ensemble"])
        self.assertIn("T_K", meta["params"])
        for key in ("alpha_V_1e5_K", "Cp_J_mol_K", "kappa_L_W_mK"):
            self.assertIn(key, meta["outputs"])
            self.assertEqual(len(meta["outputs"][key]), 2)
        self.assertEqual(run_order(["thermal", "relax"]), ["relax", "thermal"])

    def test_si_diamond_thermal_properties(self) -> None:
        atoms = read(STRUCTS / "Si_diamond.cif")
        warnings: list[str] = []
        ctx = PluginContext(
            atoms=atoms,
            relaxed=atoms,
            calc=lambda mid=None: self.calc,
            cfg={"models": ["mace-mp-0-small"], "fmax": 0.05, "steps": 30},
            params={"fmax": 0.05, "steps": 30},
            progress=lambda frac, stage="": None,
            log=lambda *a, **kw: None,
            control=None,
            out_dir=None,
            warnings=warnings,
            model_id="mace-mp-0-small",
            name="Si_diamond",
        )
        run_relax(ctx)
        thermal_plug = get_plugin("thermal")
        ctx.params = {"T_K": 300}
        out = thermal_plug.run(ctx)

        self.assertGreaterEqual(out["Cp_J_mol_K"], 10.0)
        self.assertLessEqual(out["Cp_J_mol_K"], 30.0)
        self.assertGreater(out["kappa_L_W_mK"], 0.0)
        self.assertGreater(out["alpha_V_1e5_K"], 0.0)
        self.assertTrue(any("Slack/Debye" in w or "phono3py" in w for w in warnings))

    def test_uses_ctx_row_bulk_modulus_without_calc(self) -> None:
        atoms = read(STRUCTS / "Si_diamond.cif")
        warnings: list[str] = []
        ctx = PluginContext(
            atoms=atoms,
            relaxed=atoms,
            calc=lambda mid=None: (_ for _ in ()).throw(AssertionError("calc should not be called")),
            cfg={"models": ["mace-mp-0-small"]},
            params={"T_K": 300},
            progress=lambda frac, stage="": None,
            log=lambda *a, **kw: None,
            control=None,
            out_dir=None,
            warnings=warnings,
            model_id="mace-mp-0-small",
            name="Si_diamond",
        )
        ctx.row = {"B_GPa": 98.0, "G_GPa": 68.0, "gruneisen": 1.0}
        out = get_plugin("thermal").run(ctx)
        self.assertGreaterEqual(out["Cp_J_mol_K"], 10.0)
        self.assertLessEqual(out["Cp_J_mol_K"], 30.0)
        self.assertGreater(out["kappa_L_W_mK"], 0.0)
        self.assertGreater(out["alpha_V_1e5_K"], 0.0)


if __name__ == "__main__":
    unittest.main()
