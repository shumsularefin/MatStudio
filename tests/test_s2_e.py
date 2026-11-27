"""Tests for WP S2-E: defects (vacancy formation energy) plugin."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ase.io import read

from matscreen.models.mace import load_calc
from matscreen.pipeline import PluginContext
from matscreen.properties import get_plugin, run_order
from matscreen.properties.relax import run as run_relax

STRUCTS = Path(__file__).resolve().parent.parent / "examples" / "structures"


class TestDefectsPlugin(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.calc = load_calc("mace-mp-0-small", device="cpu", dtype="float32")
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.refs_dir = Path(cls.tmpdir.name) / "refs"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmpdir.cleanup()

    def test_plugin_metadata_and_order(self) -> None:
        plug = get_plugin("defects")
        meta = plug.PLUGIN
        self.assertEqual(meta["id"], "defects")
        self.assertEqual(meta["label"], "Point defects (vacancy formation)")
        self.assertEqual(meta["group"], "Stability")
        self.assertIn("relaxed_structure", meta["needs"])
        self.assertIn("relax", meta["after"])
        self.assertEqual(meta["default_in_tiers"], ["heavy", "ensemble"])
        for key in ("supercell_min_A", "relax_defect", "steps"):
            self.assertIn(key, meta["params"])
        for key in ("min_E_vac_eV", "O_vac_eV", "reducibility_index", "E_vac_by_species"):
            self.assertIn(key, meta["outputs"])
            self.assertEqual(len(meta["outputs"][key]), 2)
        self.assertEqual(run_order(["defects", "relax"]), ["relax", "defects"])

    def test_srtio3_vacancies(self) -> None:
        atoms = read(STRUCTS / "SrTiO3_cubic.cif")
        warnings: list[str] = []
        ctx = PluginContext(
            atoms=atoms,
            relaxed=atoms,
            calc=lambda mid=None: self.calc,
            cfg={
                "models": ["mace-mp-0-small"],
                "fmax": 0.05,
                "steps": 10,
                "refs_dir": str(self.refs_dir),
            },
            params={"fmax": 0.05, "steps": 10},
            progress=lambda frac, stage="": None,
            log=lambda *a, **kw: None,
            control=None,
            out_dir=None,
            warnings=warnings,
            model_id="mace-mp-0-small",
            name="SrTiO3_cubic",
        )
        run_relax(ctx)

        defects_plug = get_plugin("defects")
        ctx.params = {"supercell_min_A": 6.0, "relax_defect": 1, "steps": 10}
        out = defects_plug.run(ctx)

        self.assertIsInstance(out["E_vac_by_species"], dict)
        self.assertEqual(set(out["E_vac_by_species"].keys()), {"Sr", "Ti", "O"})
        self.assertGreater(out["O_vac_eV"], 0.0)
        self.assertGreater(out["min_E_vac_eV"], 0.0)
        self.assertLessEqual(out["min_E_vac_eV"], out["O_vac_eV"])
        self.assertIsNotNone(out["reducibility_index"])
        self.assertGreaterEqual(out["reducibility_index"], 0.0)
        self.assertLessEqual(out["reducibility_index"], 1.0)
        self.assertTrue(any("not DFT-accurate" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
