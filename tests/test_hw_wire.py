"""Unit tests for WP HW-WIRE: pool thread pinning & pipeline VRAM-safe device routing."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class TestPoolThreadPinning(unittest.TestCase):
    def test_worker_thread_env_and_apply(self):
        from matscreen import pool

        env = pool.worker_thread_env(3)
        self.assertEqual(env["OMP_NUM_THREADS"], "3")
        self.assertEqual(env["MKL_NUM_THREADS"], "3")
        self.assertEqual(pool.worker_thread_env(0)["OMP_NUM_THREADS"], "1")

        with mock.patch.dict(os.environ, {}, clear=False):
            pool.apply_thread_limits(2)
            self.assertEqual(os.environ["OMP_NUM_THREADS"], "2")
            self.assertEqual(os.environ["MKL_NUM_THREADS"], "2")

    def test_run_parallel_pins_worker_threads(self):
        from matscreen import pool

        with mock.patch.dict(os.environ, {}, clear=False), \
             mock.patch("matscreen.pool.os.cpu_count", return_value=12):
            seen = pool.run_parallel(
                [1, 2, 3],
                lambda x: (x, os.environ.get("OMP_NUM_THREADS"), os.environ.get("MKL_NUM_THREADS")),
                n_workers=3,
                use_processes=False,
            )
        self.assertEqual(seen, [(1, "4", "4"), (2, "4", "4"), (3, "4", "4")])


class TestPipelineDeviceRouting(unittest.TestCase):
    def _dummy_atoms(self, n: int):
        from ase import Atoms

        return Atoms("Si" * n, positions=[[i * 2.0, 0.0, 0.0] for i in range(n)], cell=[100, 10, 10], pbc=True)

    def test_auto_device_fallback_logs_and_warns(self):
        from matscreen import pipeline

        atoms = self._dummy_atoms(4)
        row = {"name": "Si4", "family": "other", "warnings": []}
        item = {"name": "Si4", "atoms": atoms}
        cfg = {"models": ["mace-mp-0-small"], "device": "auto", "dtype": "float32", "plugins": ["relax"]}
        logged = []
        prog = SimpleNamespace(stage=lambda *a, **kw: None)

        fake_plug = SimpleNamespace(
            PLUGIN={"id": "relax", "needs": ("structure",), "params": {}},
            run=lambda ctx: (ctx.calc(), {"E_atom": -5.0, "spacegroup": "P1"})[1],
        )
        warn_text = "Using CPU fallback (4 atoms exceeds ~2-atom safe limit for 6.0 GB VRAM)."

        with mock.patch("matscreen.mlip.select_device_for_atoms", return_value=("cpu", warn_text)) as sel_mock, \
             mock.patch("matscreen.mlip.space_group", return_value=("P1", 1)), \
             mock.patch("matscreen.models.load_calc", return_value=object()) as load_mock, \
             mock.patch("matscreen.properties.get_plugin", return_value=fake_plug):
            pipeline._run_structure_plugins(
                item, row, atoms, cfg, lambda m, lvl="info": logged.append((m, lvl)), prog, None, None, lambda *a, **kw: None
            )

        sel_mock.assert_called_once_with("auto", 4)
        load_mock.assert_called_once_with("mace-mp-0-small", "cpu", "float32")
        self.assertIn(warn_text, row["warnings"])
        self.assertIn((warn_text, "warn"), logged)

    def test_cuda_device_selected_without_warning(self):
        from matscreen import pipeline

        atoms = self._dummy_atoms(2)
        row = {"name": "Si2", "family": "other", "warnings": []}
        item = {"name": "Si2", "atoms": atoms}
        cfg = {"models": ["mace-mp-0-small"], "device": "cuda", "dtype": "float32", "plugins": ["relax"]}
        logged = []
        prog = SimpleNamespace(stage=lambda *a, **kw: None)

        fake_plug = SimpleNamespace(
            PLUGIN={"id": "relax", "needs": ("structure",), "params": {}},
            run=lambda ctx: (ctx.calc(), {"E_atom": -5.0, "spacegroup": "P1"})[1],
        )

        with mock.patch("matscreen.mlip.select_device_for_atoms", return_value=("cuda", None)) as sel_mock, \
             mock.patch("matscreen.mlip.space_group", return_value=("P1", 1)), \
             mock.patch("matscreen.models.load_calc", return_value=object()) as load_mock, \
             mock.patch("matscreen.properties.get_plugin", return_value=fake_plug):
            pipeline._run_structure_plugins(
                item, row, atoms, cfg, lambda m, lvl="info": logged.append((m, lvl)), prog, None, None, lambda *a, **kw: None
            )

        sel_mock.assert_called_once_with("cuda", 2)
        load_mock.assert_called_once_with("mace-mp-0-small", "cuda", "float32")
        self.assertEqual(row["warnings"], [])
        self.assertEqual(logged, [])


if __name__ == "__main__":
    unittest.main()
