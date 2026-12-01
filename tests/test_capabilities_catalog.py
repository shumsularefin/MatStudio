"""Tests for the 8-category, 44-entry Materials AI capabilities catalogue."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class TestCapabilitiesCatalog(unittest.TestCase):
    def test_categories_and_44_entries_complete(self):
        from matscreen.capabilities_catalog import CAPABILITIES_44, CAPABILITY_CATEGORIES

        self.assertEqual([c["id"] for c in CAPABILITY_CATEGORIES], [f"{i:02d}" for i in range(1, 9)])
        self.assertEqual(len(CAPABILITIES_44), 44)
        self.assertEqual([c["num"] for c in CAPABILITIES_44], list(range(1, 45)))
        allowed_kinds = {
            "Pretrained Checkpoint",
            "Neural Architecture / Framework",
            "Property Prediction Collection",
            "Scientific Calculation Package",
            "Workflow / Bridge",
        }
        for c in CAPABILITIES_44:
            self.assertIn(c["kind"], allowed_kinds)
            for key in ("id", "name", "category", "inputs", "outputs", "trained_on", "license", "compute"):
                self.assertTrue(bool(c[key]), f"Missing {key} on #{c['num']} {c['id']}")

    def test_app_meta_exposes_capabilities_without_heavy_imports(self):
        code = (
            "import sys; import matscreen.app as app; "
            "m = app.meta(); "
            "assert len(m['capability_categories']) == 8; "
            "assert len(m['capabilities_44']) == 44; "
            "bad = [k for k in ('numpy','torch','mace','ase','pymatgen','sklearn') if k in sys.modules]; "
            "assert not bad, bad"
        )
        proc = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)


if __name__ == "__main__":
    unittest.main()
