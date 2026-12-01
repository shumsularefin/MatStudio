"""Tests for Priority 1-2 potential backends and property-prediction adapters."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class TestPriority1And2Adapters(unittest.TestCase):
    def test_potentials_backend_discovered_and_import_safe(self):
        from matscreen.models import all_models, list_backends

        backends = {b["id"] for b in list_backends()}
        self.assertIn("potentials", backends)
        models = all_models()
        for k in ("m3gnet-mp-2021", "alignn-ff", "nequip-custom", "allegro-custom", "deepmd-custom", "tensornet-matpes"):
            self.assertIn(k, models)

        code = (
            "import sys; import matscreen.models.potentials as p; "
            "bad = [m for m in ('torch','matgl','alignn','nequip','deepmd') if m in sys.modules]; "
            "assert not bad, bad"
        )
        proc = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

    def test_potentials_missing_or_installed(self):
        from matscreen.models import potentials

        # Custom models without checkpoint paths must raise ValueError cleanly
        for k in ("nequip-custom", "deepmd-custom"):
            with self.assertRaises((ImportError, ValueError)):
                potentials.load_calc(k)
        # MatGL / ALIGNN-FF return calculator when installed, or raise ImportError
        for k in ("m3gnet-mp-2021", "alignn-ff"):
            try:
                calc = potentials.load_calc(k)
                self.assertIsNotNone(calc)
            except ImportError:
                pass

    def test_property_models_catalog_and_import_safety(self):
        from matscreen.models import property_models

        items = property_models.list_property_models()
        ids = {x["id"] for x in items}
        self.assertIn("alignn_optb88_gap", ids)
        self.assertIn("alignn_mbj_gap", ids)
        self.assertIn("megnet_mp_eform", ids)
        self.assertIn("cgcnn_custom", ids)
        self.assertIn("crabnet_custom", ids)
        with self.assertRaises((ImportError, ValueError)):
            property_models.predict_property("alignn_optb88_gap", "SrTiO3")


if __name__ == "__main__":
    unittest.main()
