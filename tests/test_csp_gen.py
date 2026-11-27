"""Tests for matscreen.sources.csp_gen (Generative CSP source)."""
from __future__ import annotations

import subprocess
import sys
import unittest
from unittest import mock

from ase import Atoms
from ase.data import covalent_radii

from matscreen import sources
from matscreen.sources import csp_gen


def _assert_non_overlapping(testcase: unittest.TestCase, atoms: Atoms) -> None:
    dists = atoms.get_all_distances(mic=True)
    nums = atoms.get_atomic_numbers()
    n = len(atoms)
    for i in range(n):
        for j in range(i + 1, n):
            r_sum = float(covalent_radii[nums[i]] + covalent_radii[nums[j]])
            min_allowed = max(0.9, 0.70 * r_sum)
            testcase.assertGreaterEqual(
                float(dists[i, j]),
                min_allowed,
                f"Overlapping atoms {i} ({atoms[i].symbol}) and {j} ({atoms[j].symbol}): "
                f"d={dists[i, j]:.3f} < {min_allowed:.3f} A",
            )


class TestCspGenSource(unittest.TestCase):
    def test_discovery_finds_csp_gen(self):
        all_sources = sources.list_sources(refresh=True)
        ids = {s["id"] for s in all_sources}
        self.assertIn("csp_gen", ids)

        mod = sources.get_source("csp_gen")
        self.assertEqual(mod.SOURCE["id"], "csp_gen")
        self.assertIn("MatterGen", mod.SOURCE["label"])

    def test_import_safety_no_heavy_top_level_imports(self):
        code = (
            "import sys; "
            "import matscreen.sources.csp_gen as m; "
            "bad = [k for k in ('ase', 'pymatgen', 'numpy', 'torch', 'mattergen', 'flowmm') if k in sys.modules]; "
            "assert not bad, f'Heavy top-level imports: {bad}'; "
            "assert m.SOURCE['id'] == 'csp_gen'"
        )
        res = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr or res.stdout)

    def test_search_and_fetch_srtio3_offline(self):
        hits = csp_gen.search({"formula": "SrTiO3", "n_candidates": 2})
        self.assertEqual(len(hits), 2)
        for hit in hits:
            self.assertIn("id", hit)
            self.assertEqual(hit["formula"], "SrTiO3")
            self.assertEqual(hit["natoms"], 5)
            self.assertEqual(hit["meta"]["backend"], "offline")

        fetched = csp_gen.fetch([h["id"] for h in hits])
        self.assertEqual(len(fetched), 2)
        for name, atoms in fetched:
            self.assertIsInstance(name, str)
            self.assertIsInstance(atoms, Atoms)
            self.assertTrue(bool(atoms.pbc.all()))
            self.assertGreater(atoms.get_volume(), 10.0)
            self.assertEqual(atoms.get_chemical_formula(mode="metal"), "SrTiO3")
            _assert_non_overlapping(self, atoms)

    def test_spacegroup_option_and_diverse_formulas(self):
        hits = csp_gen.search(
            {
                "formula": "Fe2O3",
                "n_candidates": 2,
                "spacegroup": 123,
                "backend": "offline",
                "seed": 7,
            }
        )
        self.assertEqual(len(hits), 2)
        for hit in hits:
            self.assertEqual(hit["meta"]["spacegroup_number"], 123)
            self.assertEqual(hit["meta"]["crystal_system"], "tetragonal")

        fetched = csp_gen.fetch(hits)
        for _, atoms in fetched:
            _assert_non_overlapping(self, atoms)

    def test_backend_validation_and_missing_external_backends(self):
        with self.assertRaises(ValueError):
            csp_gen.search({"formula": "SiO2", "backend": "unknown_backend"})

        with mock.patch.object(csp_gen, "_is_mattergen_available", return_value=False):
            with self.assertRaises(RuntimeError):
                csp_gen.search({"formula": "SiO2", "backend": "mattergen"})

        with mock.patch.object(csp_gen, "_is_flowmm_available", return_value=False):
            with self.assertRaises(RuntimeError):
                csp_gen.search({"formula": "SiO2", "backend": "flowmm"})


if __name__ == "__main__":
    unittest.main()
