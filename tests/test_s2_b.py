"""Tests for WP S2-B: elastic tensor and mechanical properties plugin."""
from __future__ import annotations

import unittest
from pathlib import Path

from ase.io import read

from matscreen.models.mace import load_calc
from matscreen.pipeline import PluginContext
from matscreen.properties import get_plugin, run_order
from matscreen.properties.relax import run as run_relax

STRUCTS = Path(__file__).resolve().parent.parent / "examples" / "structures"


class TestElasticPlugin(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.calc = load_calc("mace-mp-0-small", device="cpu", dtype="float32")

    def test_plugin_metadata_and_order(self) -> None:
        plug = get_plugin("elastic")
        meta = plug.PLUGIN
        self.assertEqual(meta["id"], "elastic")
        self.assertEqual(meta["label"], "Elastic tensor & mechanics")
        self.assertEqual(meta["group"], "Mechanics")
        self.assertIn("relaxed_structure", meta["needs"])
        self.assertIn("relax", meta["after"])
        self.assertEqual(meta["default_in_tiers"], ["heavy", "ensemble"])
        for key in (
            "C11_GPa", "C12_GPa", "C44_GPa", "B_VRH_GPa", "G_VRH_GPa",
            "E_VRH_GPa", "poisson_nu", "pugh_ratio", "H_chen_GPa",
            "born_stable", "debye_T_elastic_K",
        ):
            self.assertIn(key, meta["outputs"])
            self.assertEqual(len(meta["outputs"][key]), 2)
        self.assertEqual(run_order(["elastic", "relax"]), ["relax", "elastic"])

    def test_si_diamond_elastic_properties(self) -> None:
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
        plug = get_plugin("elastic")
        ctx.params = {"strain_mag": 0.01, "relax_ions": 0}
        out = plug.run(ctx)

        self.assertIs(out["born_stable"], True)
        self.assertGreaterEqual(out["C11_GPa"], 120.0)
        self.assertLessEqual(out["C11_GPa"], 200.0)
        self.assertGreaterEqual(out["B_VRH_GPa"], 65.0)
        self.assertLessEqual(out["B_VRH_GPa"], 120.0)
        self.assertGreater(out["G_VRH_GPa"], 0.0)
        self.assertGreater(out["E_VRH_GPa"], 0.0)
        self.assertGreater(out["poisson_nu"], 0.0)
        self.assertLess(out["poisson_nu"], 0.5)
        self.assertGreater(out["pugh_ratio"], 0.0)
        self.assertGreaterEqual(out["H_chen_GPa"], 0.0)
        self.assertGreater(out["debye_T_elastic_K"], 300.0)
        self.assertEqual(warnings, [])


if __name__ == "__main__":
    unittest.main()
