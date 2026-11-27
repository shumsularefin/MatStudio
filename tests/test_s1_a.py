"""Tests for WP S1-A: formation_energy plugin."""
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


class TestFormationEnergyPlugin(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.calc = load_calc("mace-mp-0-small", device="cpu", dtype="float32")
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.refs_dir = Path(cls.tmpdir.name) / "refs"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmpdir.cleanup()

    def _run_on_structure(self, filename: str) -> tuple[dict, list[str]]:
        atoms = read(STRUCTS / filename)
        warnings: list[str] = []
        ctx = PluginContext(
            atoms=atoms,
            relaxed=atoms,
            calc=lambda mid=None: self.calc,
            cfg={
                "models": ["mace-mp-0-small"],
                "fmax": 0.05,
                "steps": 30,
                "refs_dir": str(self.refs_dir),
            },
            params={"fmax": 0.05, "steps": 30},
            progress=lambda frac, stage="": None,
            log=lambda *a, **kw: None,
            control=None,
            out_dir=None,
            warnings=warnings,
            model_id="mace-mp-0-small",
            name=Path(filename).stem,
        )
        run_relax(ctx)
        fe_plug = get_plugin("formation_energy")
        ctx.params = {"relax_refs": 1, "use_mp2020": 1}
        out = fe_plug.run(ctx)
        return out, warnings

    def test_plugin_metadata_and_order(self) -> None:
        plug = get_plugin("formation_energy")
        meta = plug.PLUGIN
        self.assertEqual(meta["id"], "formation_energy")
        self.assertEqual(meta["group"], "Stability")
        self.assertIn("relaxed_structure", meta["needs"])
        self.assertIn("relax", meta["after"])
        self.assertEqual(meta["default_in_tiers"], ["medium", "heavy", "ensemble"])
        for key in ("Ef_eV_atom", "E_hull_eV_atom", "decomposes_to"):
            self.assertIn(key, meta["outputs"])
            self.assertEqual(len(meta["outputs"][key]), 2)
        order = run_order(["formation_energy", "relax"])
        self.assertEqual(order, ["relax", "formation_energy"])

    def test_srtio3_stable_and_cached(self) -> None:
        out, warnings = self._run_on_structure("SrTiO3_cubic.cif")
        self.assertLess(out["Ef_eV_atom"], 0.0)
        self.assertLessEqual(out["E_hull_eV_atom"], 0.1)
        self.assertGreaterEqual(out["E_hull_eV_atom"], 0.0)
        self.assertIsInstance(out["decomposes_to"], str)
        self.assertTrue(len(out["decomposes_to"]) > 0)
        self.assertTrue(any("MLIP-referenced" in w for w in warnings))
        cache_file = self.refs_dir / "mace-mp-0-small.json"
        self.assertTrue(cache_file.exists())

    def test_ndcuo3_non_negative_hull(self) -> None:
        out, warnings = self._run_on_structure("NdCuO3_Pnma_VASP-FM.vasp")
        self.assertGreaterEqual(out["E_hull_eV_atom"], 0.0)
        self.assertIn("Ef_eV_atom", out)
        self.assertTrue(any("MLIP-referenced" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
