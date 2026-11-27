"""Tests for WP S5-B: Active learning + Gate 5 closed-loop benchmark."""
from __future__ import annotations

import math
import unittest

from matscreen.active_learning import (
    acquisition_scores,
    select_next_dft,
    simulate_closed_loop,
)


class TestAcquisitionAndSelection(unittest.TestCase):
    def test_ei_and_ucb_modes(self) -> None:
        rows = [
            {"id": "A", "score": 80.0, "gap_std_eV": 0.05, "confidence": 0.95},
            {"id": "B", "score": 78.0, "gap_std_eV": 1.50, "confidence": 0.95},
            {"id": "C", "score": 50.0, "gap_std_eV": 0.10, "confidence": 0.90},
        ]
        ei = acquisition_scores(rows, mode="ei", beta=1.0)
        ucb = acquisition_scores(rows, mode="ucb", beta=2.0)
        self.assertEqual(len(ei), 3)
        self.assertEqual(len(ucb), 3)
        # B has high uncertainty and competitive score, so it should beat C
        self.assertGreater(ei[1], ei[2])
        self.assertGreater(ucb[1], ucb[0])

        with self.assertRaises(ValueError):
            acquisition_scores(rows, mode="unknown")

    def test_missing_data_penalized_gracefully(self) -> None:
        rows = [
            {"id": "complete", "score": 75.0, "gap_std_eV": 0.5, "confidence": 0.9},
            {"id": "no_std", "score": 75.0, "gap_std_eV": None, "confidence": 0.9},
            {"id": "low_conf", "score": 75.0, "gap_std_eV": 0.5, "confidence": 0.1},
            {"id": "no_score", "score": None, "gap_std_eV": 0.5, "confidence": 0.9},
            {"id": "nan_score", "score": float("nan"), "gap_std_eV": 0.5},
        ]
        scores = acquisition_scores(rows, mode="ei")
        self.assertEqual(len(scores), 5)
        self.assertTrue(all(math.isfinite(s) for s in scores))
        self.assertGreater(scores[0], scores[1])
        self.assertGreater(scores[0], scores[2])
        self.assertGreater(scores[2], scores[3])
        self.assertEqual(scores[3], scores[4])

    def test_select_next_dft_filters_already_in_dft_and_annotates(self) -> None:
        rows = [
            {"material_id": "mp-1", "score": 90.0, "gap_std_eV": 0.4, "confidence": 0.95},
            {"material_id": "mp-2", "score": 85.0, "gap_std_eV": 0.8, "confidence": 0.90},
            {"material_id": "mp-3", "score": 70.0, "gap_std_eV": 0.6, "confidence": 0.85},
            {"material_id": "mp-4", "score": 60.0, "gap_std_eV": 0.2, "confidence": 0.80},
        ]
        selected = select_next_dft(rows, k=2, already_in_dft={"mp-1"}, mode="ucb", beta=1.5)
        self.assertEqual(len(selected), 2)
        ids = [r["material_id"] for r in selected]
        self.assertNotIn("mp-1", ids)
        self.assertEqual(ids, ["mp-2", "mp-3"])
        for item in selected:
            self.assertIn("acq_score", item)
            self.assertIn("acq_reason", item)
            self.assertIsInstance(item["acq_score"], float)
            self.assertTrue(len(item["acq_reason"]) > 0)


class TestGate5ClosedLoop(unittest.TestCase):
    def test_gate5_active_learning_beats_random(self) -> None:
        # 100-candidate 2D materials-inspired toy landscape with a clear optimum
        candidates = []
        for i in range(100):
            x1 = (i % 10) / 9.0
            x2 = (i // 10) / 9.0
            candidates.append(
                {
                    "id": f"mat-{i}",
                    "x1": x1,
                    "x2": x2,
                }
            )

        def oracle_fn(c: dict) -> float:
            dx = c["x1"] - 0.72
            dy = c["x2"] - 0.68
            return 100.0 * math.exp(-((dx * dx + dy * dy) / 0.08))

        res = simulate_closed_loop(
            candidates,
            oracle_fn=oracle_fn,
            k_per_round=3,
            rounds=6,
            seed=0,
        )
        self.assertSetEqual(
            set(res.keys()),
            {"al_best", "rand_best", "al_calls_to_target", "rand_calls_to_target"},
        )
        self.assertGreaterEqual(res["al_best"], res["rand_best"])
        self.assertLess(res["al_calls_to_target"], res["rand_calls_to_target"])


if __name__ == "__main__":
    unittest.main()
