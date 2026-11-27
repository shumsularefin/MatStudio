"""Unit tests for WP S1-E: applicability domain & OOD confidence plugin."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class TestConfidencePlugin(unittest.TestCase):
    def test_import_safety(self):
        code = (
            "import sys; import matscreen.properties; "
            "bad = [m for m in ('numpy', 'torch', 'mace', 'ase', 'pymatgen', 'sklearn') if m in sys.modules]; "
            "assert not bad, f'imported forbidden modules: {bad}'"
        )
        res = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

    def test_plugin_metadata(self):
        from matscreen.properties import get_plugin, run_order

        plug = get_plugin("confidence")
        meta = plug.PLUGIN
        self.assertEqual(meta["id"], "confidence")
        self.assertEqual(meta["label"], "Applicability domain & confidence")
        self.assertEqual(meta["group"], "Trust")
        self.assertEqual(meta["needs"], ["composition"])
        self.assertEqual(meta["after"], ["relax"])
        self.assertEqual(
            meta["default_in_tiers"],
            ["lite", "small", "medium", "heavy", "ensemble"],
        )
        self.assertEqual(
            set(meta["outputs"].keys()),
            {"confidence", "ood_distance", "ood_flag"},
        )
        self.assertGreater(meta["cost"](10, {}), 0)
        self.assertEqual(run_order(["confidence", "relax"]), ["relax", "confidence"])

    def test_in_domain_vs_exotic_composition(self):
        from matscreen.properties import get_plugin

        plug = get_plugin("confidence")
        warn_in: list[str] = []
        ctx_in = SimpleNamespace(row={"reduced_formula": "SrTiO3"}, warnings=warn_in)
        res_in = plug.run(ctx_in)

        warn_ood: list[str] = []
        ctx_ood = SimpleNamespace(row={"reduced_formula": "AcPuO3"}, warnings=warn_ood)
        res_ood = plug.run(ctx_ood)

        for res in (res_in, res_ood):
            self.assertIn("confidence", res)
            self.assertIn("ood_distance", res)
            self.assertIn("ood_flag", res)
            self.assertGreaterEqual(res["confidence"], 0.0)
            self.assertLessEqual(res["confidence"], 1.0)
            self.assertGreaterEqual(res["ood_distance"], 0.0)
            self.assertIsInstance(res["ood_flag"], bool)

        self.assertGreater(res_in["confidence"], res_ood["confidence"])
        self.assertLess(res_in["ood_distance"], res_ood["ood_distance"])
        self.assertFalse(res_in["ood_flag"])
        self.assertEqual(warn_in, [])
        self.assertTrue(res_ood["ood_flag"])
        self.assertTrue(warn_ood)

    def test_mlip_ensemble_spread_lowers_confidence(self):
        from matscreen.properties import get_plugin

        plug = get_plugin("confidence")
        ctx_agree = SimpleNamespace(
            row={
                "reduced_formula": "SrTiO3",
                "mlip": {
                    "mace-a": {"E_atom": -7.50, "fmax": 0.01},
                    "mace-b": {"E_atom": -7.51, "fmax": 0.01},
                },
            },
            warnings=[],
        )
        warn_disagree: list[str] = []
        ctx_disagree = SimpleNamespace(
            row={
                "reduced_formula": "SrTiO3",
                "mlip": {
                    "mace-a": {"E_atom": -7.50, "fmax": 0.01},
                    "mace-b": {"E_atom": -7.00, "fmax": 0.35},
                },
            },
            warnings=warn_disagree,
        )
        res_agree = plug.run(ctx_agree)
        res_disagree = plug.run(ctx_disagree)

        self.assertGreater(res_agree["confidence"], res_disagree["confidence"])
        self.assertTrue(res_disagree["ood_flag"])
        self.assertTrue(warn_disagree)


if __name__ == "__main__":
    unittest.main()
