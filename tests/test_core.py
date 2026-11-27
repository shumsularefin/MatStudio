"""Core unit tests for MatScreen Studio (fast, offline, no heavy downloads)."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestCoreModules(unittest.TestCase):
    def test_gui_import_safety(self):
        """app.py must not import numpy or torch at import time."""
        code = (
            "import sys; import matscreen.app; "
            "bad = [m for m in ('numpy', 'torch', 'mace', 'ase', 'pymatgen', 'sklearn') if m in sys.modules]; "
            "assert not bad, f'GUI imported forbidden modules: {bad}'"
        )
        res = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

    def test_catalog_and_applications(self):
        from matscreen import catalog, applications

        self.assertIn("mace-mp-0-small", catalog.MLIP_MODELS)
        self.assertIn("small", catalog.TIERS)
        self.assertIn("photocatalyst_h2", applications.APPLICATIONS)

        row = {
            "formula": "SrTiO3",
            "e_class": "Insulator",
            "gap_eV": 3.2,
            "CBM_vac_eV": -3.5,
            "VBM_vac_eV": -6.7,
            "tolerance_t": 1.0,
            "bartel_tau": 3.5,
            "density": 5.1,
            "flags": {"toxic": [], "radioactive": [], "precious": []},
        }
        sc, why = applications.score("photocatalyst_h2", row, {}, {})
        self.assertGreaterEqual(sc, 0)
        self.assertLessEqual(sc, 100)
        self.assertIsInstance(why, list)

    def test_features_and_descriptors(self):
        from matscreen import features, descriptors

        tbl = features.element_table()
        self.assertIn("Sr", tbl)
        vec = features.featurize("SrTiO3")
        self.assertEqual(len(vec), 102)
        ox = features.oxidation_guess("SrTiO3")
        self.assertIsInstance(ox, dict)
        fam = descriptors.guess_family("SrTiO3")
        self.assertEqual(fam, "perovskite")

    def test_inputs_scan_examples(self):
        from matscreen import inputs

        files = inputs.find_structure_files(str(ROOT / "examples" / "structures"))
        self.assertEqual(len(files), 7)
        at = inputs.read_structure(files[0])
        self.assertGreater(len(at), 0)

    def test_lite_model_predict(self):
        from matscreen import lite_model

        lite_model.load(log=lambda *a: None)
        res = lite_model.predict("SrTiO3")
        self.assertIn("gap_eV", res)
        self.assertIn("p_metal", res)
        self.assertGreater(res["gap_eV"], 1.5)


if __name__ == "__main__":
    unittest.main()
