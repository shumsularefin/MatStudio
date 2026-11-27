"""Unit tests for WP S4-D: crash-safe run cache and RunQueue."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from matscreen.run_cache import RunQueue, cache_key, load_cached, save_cached


class TestRunCacheAndQueue(unittest.TestCase):
    def test_cache_key_determinism_and_sensitivity(self):
        with tempfile.TemporaryDirectory() as tmp:
            cif = Path(tmp) / "SrTiO3.cif"
            cif.write_text("data_SrTiO3\n_cell_length_a 3.905\n", encoding="utf-8")

            item = {"kind": "structure", "formula": "SrTiO3", "name": "SrTiO3", "path": str(cif)}
            cfg_a = {
                "models": ["mace-mp-0-medium", "mace-mp-0-small"],
                "plugins": ["eos", "relax"],
                "tier": "small",
                "fmax": 0.05,
                "max_steps": 100,
            }
            cfg_b = {
                "models": ["mace-mp-0-small", "mace-mp-0-medium"],
                "plugins": ["relax", "eos"],
                "tier": "small",
                "fmax": 0.05,
                "max_steps": 100,
            }
            k1 = cache_key(item, cfg_a)
            k2 = cache_key(item, cfg_b)
            self.assertEqual(len(k1), 64)
            self.assertEqual(k1, k2)

            cfg_changed = dict(cfg_a, fmax=0.01)
            self.assertNotEqual(k1, cache_key(item, cfg_changed))

            cif.write_text("data_SrTiO3\n_cell_length_a 3.950\n", encoding="utf-8")
            self.assertNotEqual(k1, cache_key(item, cfg_a))

    def test_save_and_load_cached_roundtrip_and_corrupt(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = cache_key({"kind": "formula", "formula": "NdCuO3"}, {"models": ["mace-mp-0-small"], "plugins": ["relax"]})
            row = {
                "formula": "NdCuO3",
                "E_atom": -6.42,
                "converged": True,
                "warnings": ["DFT-like units: eV/atom"],
                "mlip": {"mace-mp-0-small": {"E_atom": -6.42}},
            }
            saved_path = save_cached(tmp, key, row)
            self.assertTrue(Path(saved_path).is_file())

            loaded = load_cached(tmp, key)
            self.assertEqual(loaded, row)
            self.assertIsNone(load_cached(tmp, "0" * 64))

            # Corrupt cache file must return None rather than crashing
            Path(saved_path).write_text("{corrupt-json", encoding="utf-8")
            self.assertIsNone(load_cached(tmp, key))

    def test_run_queue_enqueue_pop_list_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            qfile = Path(tmp) / "queue.json"
            q = RunQueue(qfile)
            self.assertEqual(len(q), 0)
            self.assertIsNone(q.pop())

            j1 = q.enqueue({"name": "Batch 1", "tier": "small", "models": ["mace-mp-0-small"]})
            j2 = q.enqueue({"id": "custom-2", "name": "Batch 2", "tier": "medium"})
            self.assertEqual(len(q), 2)
            self.assertEqual([x["name"] for x in q.list()], ["Batch 1", "Batch 2"])

            # Reload from disk to verify crash-safe persistence
            q_reloaded = RunQueue(qfile)
            self.assertEqual(len(q_reloaded), 2)
            self.assertEqual(q_reloaded.peek()["id"], j1["id"])

            popped = q_reloaded.pop()
            self.assertEqual(popped["id"], j1["id"])
            self.assertEqual([x["id"] for x in q_reloaded.list()], [j2["id"]])
            self.assertTrue(q_reloaded.remove("custom-2"))
            self.assertFalse(q_reloaded.remove("missing"))
            self.assertEqual(len(q_reloaded), 0)

            # Verify UTF-8 JSON file on disk
            self.assertEqual(json.loads(qfile.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
