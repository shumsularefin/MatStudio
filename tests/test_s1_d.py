"""Unit tests for WP S1-D: disorder support plugin."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestDisorderPlugin(unittest.TestCase):
    def test_plugin_metadata(self):
        from matscreen.properties import get_plugin

        mod = get_plugin("disorder")
        meta = mod.PLUGIN
        self.assertEqual(meta["id"], "disorder")
        self.assertEqual(meta["label"], "Disordered structure ordering")
        self.assertEqual(meta["group"], "Structure")
        self.assertEqual(meta["needs"], ["structure"])
        self.assertEqual(meta["after"], [])
        self.assertEqual(meta["default_in_tiers"], ["small", "medium", "heavy", "ensemble"])
        self.assertIn("max_orderings", meta["params"])
        self.assertEqual(meta["params"]["max_orderings"]["default"], 8)
        for key in ("disorder_E_spread_eV_atom", "n_orderings_tested", "is_disordered"):
            self.assertIn(key, meta["outputs"])

    def test_ordered_srtio3_returns_not_disordered(self):
        from ase.io import read
        from matscreen.pipeline import PluginContext
        from matscreen.properties import get_plugin

        atoms = read(str(ROOT / "examples" / "structures" / "SrTiO3_cubic.cif"))
        ctx = PluginContext(
            atoms=atoms,
            relaxed=atoms,
            calc=lambda mid=None: None,
            cfg={"models": ["mace-mp-0-small"], "device": "cpu", "dtype": "float32"},
            params={"max_orderings": 4},
            progress=lambda frac, stage="": None,
            log=lambda *a: None,
            control=None,
            out_dir=None,
            warnings=[],
            model_id="mace-mp-0-small",
            name="SrTiO3_cubic.cif",
        )
        res = get_plugin("disorder").run(ctx)
        self.assertFalse(res["is_disordered"])
        self.assertEqual(res["n_orderings_tested"], 0)

    def test_disordered_sr_ti_zr_o3_evaluates_orderings(self):
        from pymatgen.core import Lattice, Structure
        from pymatgen.io.ase import AseAtomsAdaptor
        from matscreen.models import load_calc
        from matscreen.pipeline import PluginContext
        from matscreen.properties import get_plugin

        lat = Lattice.cubic(4.0)
        sd = Structure(
            lat,
            ["Sr", {"Ti": 0.5, "Zr": 0.5}, "O", "O", "O"],
            [[0, 0, 0], [0.5, 0.5, 0.5], [0.5, 0.5, 0], [0.5, 0, 0.5], [0, 0.5, 0.5]],
        )
        # 2x2x1 supercell has 4 B-sites -> 6 distinct Ti2Zr2 orderings
        sd.make_supercell([2, 2, 1])
        self.assertFalse(sd.is_ordered)

        # Dummy ordered Atoms carrying the disordered pymatgen Structure in info
        atoms = AseAtomsAdaptor.get_atoms(
            Structure(
                lat,
                ["Sr", "Ti", "O", "O", "O"],
                [[0, 0, 0], [0.5, 0.5, 0.5], [0.5, 0.5, 0], [0.5, 0, 0.5], [0, 0.5, 0.5]],
            )
        )
        atoms.info["disordered_structure"] = sd

        warnings: list[str] = []
        ctx = PluginContext(
            atoms=atoms,
            relaxed=atoms,
            calc=lambda mid=None: load_calc(mid or "mace-mp-0-small", device="cpu", dtype="float32"),
            cfg={"models": ["mace-mp-0-small"], "device": "cpu", "dtype": "float32"},
            params={"max_orderings": 4},
            progress=lambda frac, stage="": None,
            log=lambda *a: None,
            control=None,
            out_dir=None,
            warnings=warnings,
            model_id="mace-mp-0-small",
            name="SrTi0.5Zr0.5O3",
        )
        res = get_plugin("disorder").run(ctx)
        self.assertTrue(res["is_disordered"])
        self.assertGreaterEqual(res["n_orderings_tested"], 1)
        self.assertLessEqual(res["n_orderings_tested"], 4)
        self.assertGreaterEqual(res["disorder_E_spread_eV_atom"], 0.0)
        self.assertEqual(len(ctx.atoms), 20)
        self.assertTrue(warnings)


if __name__ == "__main__":
    unittest.main()
