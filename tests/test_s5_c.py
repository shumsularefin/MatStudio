"""Unit tests for WP S5-C: inverse design (ionic substitution & prototype enumeration)."""
from __future__ import annotations

import unittest

from ase import Atoms

from matscreen.inverse_design import enumerate_prototypes, suggest_substitutions


class TestInverseDesign(unittest.TestCase):
    def test_suggest_substitutions_srtio3_charge_balanced(self):
        cands = suggest_substitutions("SrTiO3", max_candidates=10, charge_balanced=True)
        self.assertGreater(len(cands), 0)
        self.assertLessEqual(len(cands), 10)

        formulas = {c["formula"] for c in cands}
        self.assertNotIn("SrTiO3", formulas)
        # Classic isovalent perovskite substitutions on Sr2+ and Ti4+
        expected_hits = {"BaTiO3", "CaTiO3", "SrZrO3"}
        self.assertTrue(
            len(formulas & expected_hits) >= 2,
            f"Expected at least 2 of {expected_hits} in {formulas}",
        )

        for c in cands:
            self.assertEqual(c["parent"], "SrTiO3")
            self.assertTrue(c["charge_balanced"])
            self.assertIsInstance(c["substitutions"], dict)
            self.assertEqual(len(c["substitutions"]), 1)

    def test_suggest_substitutions_accepts_atoms_and_limit(self):
        from matscreen.mlip import build_perovskite

        atoms = build_perovskite("Sr", "Ti", "O", system="Pm-3m")
        cands = suggest_substitutions(atoms, max_candidates=4, charge_balanced=True)
        self.assertEqual(len(cands), 4)
        self.assertTrue(all(c["parent"] == "SrTiO3" for c in cands))
        self.assertEqual(suggest_substitutions("SrTiO3", max_candidates=0), [])

    def test_enumerate_prototypes_perovskite_rocksalt_spinel(self):
        perov = enumerate_prototypes(
            {"A": ["Sr", "Ba"], "B": ["Ti", "Zr"], "X": ["O"]},
            prototype="perovskite",
            limit=10,
        )
        self.assertEqual(len(perov), 4)
        for item in perov:
            self.assertEqual(item["prototype"], "perovskite")
            self.assertIsInstance(item["atoms"], Atoms)
            self.assertTrue(all(item["atoms"].pbc))
            self.assertEqual(len(item["atoms"]), 40)
            self.assertGreater(item["atoms"].get_volume(), 0.0)

        rock = enumerate_prototypes({"A": ["Mg", "Ca"], "X": ["O"]}, prototype="rocksalt", limit=1)
        self.assertEqual(len(rock), 1)
        self.assertEqual(rock[0]["formula"], "MgO")
        self.assertEqual(len(rock[0]["atoms"]), 8)

        spinel = enumerate_prototypes({"A": ["Mg"], "B": ["Al"], "X": ["O"]}, prototype="spinel", limit=5)
        self.assertEqual(len(spinel), 1)
        self.assertEqual(spinel[0]["formula"], "MgAl2O4")
        self.assertEqual(len(spinel[0]["atoms"]), 56)

    def test_enumerate_prototypes_invalid_prototype_raises(self):
        with self.assertRaises(ValueError):
            enumerate_prototypes({"A": ["Mg"]}, prototype="unknown")


if __name__ == "__main__":
    unittest.main()
