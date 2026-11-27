"""Unit tests for WP S1-B: structure-aware band gap plugin."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


class TestStructureGapPlugin(unittest.TestCase):
    def test_import_safety(self):
        """Importing matscreen.properties must not pull in heavy ML libraries."""
        code = (
            "import sys; import matscreen.properties; "
            "bad = [m for m in ('numpy', 'torch', 'mace', 'ase', 'pymatgen', 'sklearn') if m in sys.modules]; "
            "assert not bad, f'forbidden imports: {bad}'"
        )
        res = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

    def test_plugin_metadata_and_order(self):
        from matscreen.properties import get_plugin, run_order

        mod = get_plugin("structure_gap")
        meta = mod.PLUGIN
        self.assertEqual(meta["id"], "structure_gap")
        self.assertEqual(meta["label"], "Structure-aware band gap")
        self.assertEqual(meta["group"], "Electronic")
        self.assertEqual(meta["needs"], ["relaxed_structure"])
        self.assertEqual(meta["after"], ["relax"])
        self.assertEqual(meta["default_in_tiers"], ["medium", "heavy", "ensemble"])
        self.assertEqual(set(meta["outputs"].keys()), {"struct_gap_eV", "struct_gap_type", "gap_lite_agree"})
        self.assertEqual(meta["outputs"]["struct_gap_eV"][1], "eV")
        self.assertEqual(run_order(["structure_gap", "relax"]), ["relax", "structure_gap"])

    def test_si_diamond_and_srtio3_cubic(self):
        from ase.io import read
        from matscreen.lite_model import predict as lite_predict
        from matscreen.properties import get_plugin
        from matscreen.properties.structure_gap import _model_path

        plug = get_plugin("structure_gap")

        si = read(str(ROOT / "examples" / "structures" / "Si_diamond.cif"))
        si_lite = lite_predict("Si")["gap_eV"]
        si_warnings: list[str] = []
        si_ctx = SimpleNamespace(
            atoms=si,
            relaxed=si,
            row={"gap_eV": si_lite},
            warnings=si_warnings,
            log=lambda *a: None,
        )
        si_res = plug.run(si_ctx)
        self.assertGreater(si_res["struct_gap_eV"], 0.4)
        self.assertLess(si_res["struct_gap_eV"], 2.2)
        self.assertIsInstance(si_res["struct_gap_type"], str)
        self.assertTrue(si_res["struct_gap_type"])
        self.assertIsInstance(si_res["gap_lite_agree"], bool)
        self.assertTrue(si_res["gap_lite_agree"])
        self.assertEqual(si_warnings, [])

        sto = read(str(ROOT / "examples" / "structures" / "SrTiO3_cubic.cif"))
        sto_lite = lite_predict("SrTiO3")["gap_eV"]
        sto_warnings: list[str] = []
        sto_ctx = SimpleNamespace(
            atoms=sto,
            relaxed=sto,
            row={"gap_eV": sto_lite},
            warnings=sto_warnings,
            log=lambda *a: None,
        )
        sto_res = plug.run(sto_ctx)
        self.assertGreater(sto_res["struct_gap_eV"], 2.0)
        self.assertLess(sto_res["struct_gap_eV"], 4.8)
        self.assertIsInstance(sto_res["gap_lite_agree"], bool)
        self.assertTrue(sto_res["gap_lite_agree"])
        self.assertEqual(sto_warnings, [])

        self.assertTrue(_model_path().exists())

    def test_strong_disagreement_warning(self):
        from ase.io import read
        from matscreen.properties import get_plugin

        plug = get_plugin("structure_gap")
        sto = read(str(ROOT / "examples" / "structures" / "SrTiO3_cubic.cif"))
        warnings: list[str] = []
        ctx = SimpleNamespace(
            atoms=sto,
            relaxed=sto,
            row={"gap_eV": 0.0},
            warnings=warnings,
            log=lambda *a: None,
        )
        res = plug.run(ctx)
        self.assertIs(res["gap_lite_agree"], False)
        self.assertEqual(len(warnings), 1)
        self.assertIn("disagrees", warnings[0])


if __name__ == "__main__":
    unittest.main()
