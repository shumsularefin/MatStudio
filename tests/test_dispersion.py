"""Unit tests for the van der Waals / D3 dispersion property plugin."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class TestDispersionPlugin(unittest.TestCase):
    def test_plugin_metadata_and_discovery(self):
        from matscreen.properties import get_plugin

        mod = get_plugin("dispersion")
        self.assertIsNotNone(mod)
        self.assertEqual(mod.PLUGIN["id"], "dispersion")
        self.assertIn("E_disp_eV_atom", mod.PLUGIN["outputs"])

    def test_mos2_monolayer_and_heterostructure(self):
        from ase.io import read
        from matscreen.properties import dispersion

        at = read(str(ROOT / "examples" / "structures" / "MoS2-WS2_heterostructure.cif"))
        ctx = SimpleNamespace(
            atoms=at,
            relaxed=at,
            params={"rcut_A": 12.0},
            row={"dimensionality": "2D"},
            warnings=[],
        )
        out = dispersion.run(ctx)
        self.assertLess(out["E_disp_eV_atom"], 0.0)
        self.assertLess(out["E_disp_total_eV"], 0.0)
        self.assertTrue(out["vdw_significant"])
        self.assertTrue(bool(out["disp_method"]))


if __name__ == "__main__":
    unittest.main()
