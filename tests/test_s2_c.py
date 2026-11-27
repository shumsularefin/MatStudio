"""Tests for WP S2-C: catalysis (surfaces & adsorption) plugin."""
from __future__ import annotations

import math
import unittest
from pathlib import Path

from ase.io import read

from matscreen.models.mace import load_calc
from matscreen.pipeline import PluginContext
from matscreen.properties import get_plugin, run_order
from matscreen.properties.relax import run as run_relax

STRUCTS = Path(__file__).resolve().parent.parent / "examples" / "structures"


class TestCatalysisPlugin(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.calc = load_calc("mace-mp-0-small", device="cpu", dtype="float32")

    def test_plugin_metadata_and_order(self) -> None:
        plug = get_plugin("catalysis")
        meta = plug.PLUGIN
        self.assertEqual(meta["id"], "catalysis")
        self.assertEqual(meta["group"], "Catalysis")
        self.assertIn("relaxed_structure", meta["needs"])
        self.assertIn("relax", meta["after"])
        self.assertEqual(meta["default_in_tiers"], ["heavy", "ensemble"])
        for key in ("surface_energy_J_m2", "dG_H_eV", "oer_overpotential_V", "catalysis_facet"):
            self.assertIn(key, meta["outputs"])
            self.assertEqual(len(meta["outputs"][key]), 2)
        self.assertEqual(run_order(["catalysis", "relax"]), ["relax", "catalysis"])

    def test_cu_fcc_surface_and_adsorption(self) -> None:
        atoms = read(STRUCTS / "Cu_fcc.cif")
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
            name="Cu_fcc",
        )
        run_relax(ctx)
        cat_plug = get_plugin("catalysis")
        ctx.params = {"miller_max": 1, "vacuum_A": 10.0, "adsorb_steps": 30}
        out = cat_plug.run(ctx)

        self.assertGreater(out["surface_energy_J_m2"], 0.0)
        self.assertTrue(math.isfinite(out["dG_H_eV"]))
        self.assertTrue(math.isfinite(out["oer_overpotential_V"]))
        self.assertGreaterEqual(out["oer_overpotential_V"], 0.0)
        self.assertEqual(out["catalysis_facet"], "(111)")
        self.assertTrue(any("approximate" in w.lower() for w in warnings))


if __name__ == "__main__":
    unittest.main()
