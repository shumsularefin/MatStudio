"""Tests for WP S6-A: two_stage_relax and batch_single_point."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STRUCTURES = ROOT / "examples" / "structures"


class TestBatchRelax(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ase.io import read

        cls.si = read(str(STRUCTURES / "Si_diamond.cif"))
        cls.sto = read(str(STRUCTURES / "SrTiO3_cubic.cif"))

    def test_two_stage_relax_si_and_sto(self):
        from matscreen.batch_relax import two_stage_relax

        for name, base_atoms in (("Si_diamond", self.si), ("SrTiO3_cubic", self.sto)):
            with self.subTest(structure=name):
                rattled = base_atoms.copy()
                rattled.rattle(stdev=0.04, seed=7)

                res = two_stage_relax(
                    rattled,
                    model_key="mace-mp-0-small",
                    device="cpu",
                    fmax_pre=0.05,
                    fmax_final=0.01,
                    steps_pre=60,
                    steps_final=40,
                    keep_symmetry=False,
                )

                for key in ("atoms", "E_atom", "fmax", "converged", "pre_steps", "final_steps", "total_time_s"):
                    self.assertIn(key, res)
                self.assertEqual(len(res["atoms"]), len(base_atoms))
                self.assertTrue(res["converged"], f"{name} did not converge: fmax={res['fmax']}")
                self.assertLessEqual(res["fmax"], 0.01)
                self.assertLess(res["E_atom"], 0.0)
                self.assertGreaterEqual(res["pre_steps"], 0)
                self.assertGreaterEqual(res["final_steps"], 0)
                self.assertGreater(res["total_time_s"], 0.0)

    def test_batch_single_point(self):
        from matscreen.batch_relax import batch_single_point

        self.assertEqual(batch_single_point([]), [])

        si_r = self.si.copy()
        si_r.rattle(stdev=0.05, seed=11)
        sto_r = self.sto.copy()
        sto_r.rattle(stdev=0.05, seed=13)

        inputs = [self.si, self.sto, si_r, sto_r]
        res = batch_single_point(
            inputs,
            model_key="mace-mp-0-small",
            device="cpu",
            dtype="float32",
            batch_size=2,
        )

        self.assertEqual(len(res), len(inputs))
        for at, item in zip(inputs, res):
            self.assertIsNone(at.calc)
            self.assertIn("energy", item)
            self.assertIn("E_atom", item)
            self.assertIn("forces", item)
            self.assertIn("fmax", item)
            self.assertEqual(item["forces"].shape, (len(at), 3))
            self.assertLess(item["E_atom"], 0.0)
            self.assertGreaterEqual(item["fmax"], 0.0)

        # Rattled structures should have higher energy and larger forces than equilibrium
        self.assertGreater(res[2]["energy"], res[0]["energy"])
        self.assertGreater(res[3]["energy"], res[1]["energy"])
        self.assertGreater(res[2]["fmax"], res[0]["fmax"])
        self.assertGreater(res[3]["fmax"], res[1]["fmax"])


if __name__ == "__main__":
    unittest.main()
