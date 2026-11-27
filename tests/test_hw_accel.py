"""Unit tests for hardware acceleration helpers (cuequivariance & VRAM-safe routing)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class TestHardwareAcceleration(unittest.TestCase):
    def test_has_cuequivariance_returns_bool(self):
        from matscreen.mlip import has_cuequivariance

        self.assertIsInstance(has_cuequivariance(), bool)

    def test_select_device_vram_guard(self):
        from matscreen import mlip

        fake_props = SimpleNamespace(total_memory=6 * (1024 ** 3))  # 6 GB GTX 1660
        with mock.patch("torch.cuda.is_available", return_value=True), \
             mock.patch("torch.cuda.get_device_properties", return_value=fake_props):
            dev_small, msg_small = mlip.select_device_for_atoms("auto", natoms=32)
            self.assertEqual(dev_small, "cuda")
            self.assertIsNone(msg_small)

            dev_big, msg_big = mlip.select_device_for_atoms("cuda", natoms=500)
            self.assertEqual(dev_big, "cpu")
            self.assertIsNotNone(msg_big)

        dev_cpu, msg_cpu = mlip.select_device_for_atoms("cpu", natoms=500)
        self.assertEqual(dev_cpu, "cpu")
        self.assertIsNone(msg_cpu)

    def test_doctor_reports_hardware_fields(self):
        import io
        from contextlib import redirect_stdout
        from matscreen import worker

        buf = io.StringIO()
        with redirect_stdout(buf):
            worker.doctor()
        data = json.loads(buf.getvalue())
        self.assertIn("cuda", data)
        self.assertIn("cuda_vram_gb", data)
        self.assertIn("cuequivariance", data)
        self.assertIn("cuequivariance_torch", data["packages"])


if __name__ == "__main__":
    unittest.main()
