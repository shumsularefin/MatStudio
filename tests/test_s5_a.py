"""Tests for WP S5-A: multi-objective ranking, Pareto ranks, and safe formula parser."""

import math
import unittest

from matscreen.ranking import pareto_ranks, safe_eval_formula, weighted_score


class TestParetoRanks(unittest.TestCase):
    def test_empty_and_single(self):
        self.assertEqual(pareto_ranks([], [("gap", "max")]), [])
        self.assertEqual(pareto_ranks([{"gap": 1.5}], [("gap", "max")]), [1])

    def test_multi_objective_fronts(self):
        rows = [
            {"id": "A", "e_hull": 0.0, "gap": 2.0},   # Front 1 (best e_hull, good gap)
            {"id": "B", "e_hull": 0.05, "gap": 3.0},  # Front 1 (worse e_hull, better gap)
            {"id": "C", "e_hull": 0.02, "gap": 1.5},  # Front 2 (dominated by A: 0.02>0.0 & 1.5<2.0)
            {"id": "D", "e_hull": 0.10, "gap": 2.5},  # Front 2 (dominated by B: 0.10>0.05 & 2.5<3.0)
            {"id": "E", "e_hull": 0.15, "gap": 1.0},  # Front 3 (dominated by A, B, C, D)
        ]
        ranks = pareto_ranks(rows, [("e_hull", "min"), ("gap", "max")])
        self.assertEqual(ranks, [1, 1, 2, 2, 3])

    def test_missing_and_non_finite_values(self):
        rows = [
            {"e_hull": 0.0, "gap": 2.0},
            {"e_hull": None, "gap": 5.0},
            {"e_hull": 0.05, "gap": 1.0},
            {"gap": 3.0},
            {"e_hull": float("nan"), "gap": 2.0},
            {"e_hull": 0.01, "gap": float("inf")},
        ]
        ranks = pareto_ranks(rows, [("e_hull", "min"), ("gap", "max")])
        self.assertEqual(ranks[0], 1)
        self.assertEqual(ranks[2], 2)
        for bad_idx in (1, 3, 4, 5):
            self.assertEqual(ranks[bad_idx], 3)

    def test_invalid_direction_raises(self):
        with self.assertRaises(ValueError):
            pareto_ranks([{"a": 1}], [("a", "up")])


class TestWeightedScore(unittest.TestCase):
    def test_minmax_normalization_and_directions(self):
        rows = [
            {"e_hull": 0.0, "gap": 1.0},
            {"e_hull": 0.5, "gap": 2.0},
            {"e_hull": 1.0, "gap": 3.0},
        ]
        scores = weighted_score(rows, {"e_hull": (1.0, "min"), "gap": (1.0, "max")})
        self.assertAlmostEqual(scores[0], 50.0)
        self.assertAlmostEqual(scores[1], 50.0)
        self.assertAlmostEqual(scores[2], 50.0)

        scores_gap_heavy = weighted_score(rows, {"e_hull": (1.0, "min"), "gap": (3.0, "max")})
        self.assertAlmostEqual(scores_gap_heavy[0], 25.0)
        self.assertAlmostEqual(scores_gap_heavy[1], 50.0)
        self.assertAlmostEqual(scores_gap_heavy[2], 75.0)

    def test_missing_values_and_constant_column(self):
        rows = [
            {"a": 10.0, "b": 5.0},
            {"a": 20.0, "b": 5.0},
            {"a": None, "b": 5.0},
        ]
        scores = weighted_score(rows, {"a": (1.0, "max"), "b": (1.0, "min")})
        self.assertAlmostEqual(scores[0], 50.0)   # a=0.0, b=1.0 -> 50
        self.assertAlmostEqual(scores[1], 100.0)  # a=1.0, b=1.0 -> 100
        self.assertAlmostEqual(scores[2], 50.0)   # a missing (0), b=1.0 -> 50

    def test_empty_and_zero_weights(self):
        self.assertEqual(weighted_score([], {"a": (1.0, "max")}), [])
        self.assertEqual(weighted_score([{"a": 1}], {}), [0.0])
        self.assertEqual(weighted_score([{"a": 1}], {"a": (0.0, "max")}), [0.0])


class TestSafeEvalFormula(unittest.TestCase):
    def test_valid_math_and_functions(self):
        v = {"e_hull": 0.02, "gap": 1.4, "neg": -3.0}
        self.assertAlmostEqual(safe_eval_formula("gap * 10 - e_hull * 100", v), 12.0)
        self.assertAlmostEqual(safe_eval_formula("2 ** 3 + abs(neg)", v), 11.0)
        self.assertAlmostEqual(safe_eval_formula("sqrt(16) + min(5, 2) + max(1, 9)", v), 15.0)
        self.assertAlmostEqual(safe_eval_formula("log(exp(2.5))", v), 2.5)
        self.assertAlmostEqual(safe_eval_formula("gap > 1.0 and e_hull <= 0.05", v), 1.0)
        self.assertAlmostEqual(safe_eval_formula("100 if gap >= 1.4 else 0", v), 100.0)

    def test_rejects_unsafe_constructs(self):
        unsafe_exprs = [
            "__import__('os')",
            "__import__('os').system('echo pwned')",
            "open('CLAUDE.md').read()",
            "eval('1+1')",
            "exec('x=1')",
            "(1).__class__.__base__.__subclasses__()",
            "gap.__class__",
            "vars['gap']",
            "[x for x in [1, 2]]",
            "(lambda x: x)(1)",
            "min(*[1, 2])",
            "min(1, 2, key=abs)",
            "unknown_var + 1",
            "1 / 0",
            "2 ** 10000",
            "",
        ]
        for expr in unsafe_exprs:
            with self.subTest(expr=expr):
                with self.assertRaises(ValueError):
                    safe_eval_formula(expr, {"gap": 1.5})


if __name__ == "__main__":
    unittest.main()
