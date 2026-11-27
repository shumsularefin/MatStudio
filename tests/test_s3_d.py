"""Tests for WP S3-D: MACE fine-tuning dataset prep, CLI builder, benchmark, and registry."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from ase.calculators.singlepoint import SinglePointCalculator
from ase.io import read as ase_read
from ase.io import write as ase_write

from matscreen.catalog import MLIP_MODELS
from matscreen.finetune import (
    benchmark_vs_base,
    build_mace_finetune_cmd,
    prepare_finetune_dataset,
    register_finetuned_model,
)

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples" / "structures"


def _make_si_frames(n_frames: int = 2, seed: int = 0) -> list:
    """Create tiny Si_diamond frames with synthetic reference energies and forces."""
    base = ase_read(str(EXAMPLES_DIR / "Si_diamond.cif"))
    rng = np.random.default_rng(seed)
    frames = []
    for idx in range(n_frames):
        atoms = base.copy()
        atoms.positions = atoms.positions + rng.normal(0.0, 0.02, size=atoms.positions.shape)
        forces = rng.normal(0.0, 0.1, size=(len(atoms), 3))
        energy = -10.8 * len(atoms) + 0.05 * idx
        atoms.calc = SinglePointCalculator(atoms, energy=energy, forces=forces)
        frames.append(atoms)
    return frames


class TestFinetune(unittest.TestCase):
    def test_prepare_finetune_dataset_split_and_replay(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            dft_path = tmp_path / "dft.extxyz"
            replay_path = tmp_path / "replay.extxyz"
            out_dir = tmp_path / "split"

            ase_write(str(dft_path), _make_si_frames(6, seed=1), format="extxyz")
            ase_write(str(replay_path), _make_si_frames(3, seed=2), format="extxyz")

            res = prepare_finetune_dataset(
                dft_extxyz=dft_path,
                out_dir=out_dir,
                replay_extxyz=replay_path,
                val_frac=0.15,
                seed=42,
            )

            self.assertEqual(res["n_val"], 1)
            self.assertEqual(res["n_replay"], 3)
            self.assertEqual(res["n_train"], 5 + 3)
            self.assertTrue(Path(res["train_path"]).is_file())
            self.assertTrue(Path(res["val_path"]).is_file())

            train_frames = ase_read(res["train_path"], index=":")
            val_frames = ase_read(res["val_path"], index=":")
            self.assertEqual(len(train_frames), 8)
            self.assertEqual(len(val_frames), 1)

    def test_build_mace_finetune_cmd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = build_mace_finetune_cmd(
                train_path=Path(tmp) / "train.extxyz",
                val_path=Path(tmp) / "val.extxyz",
                out_dir=Path(tmp) / "run",
                base_model="mace-mp-0-small",
                max_epochs=15,
                lr=0.0025,
                name="ndcuo3-mace",
            )

            cmd = res["cmd"]
            cfg = res["config"]
            self.assertIn("-m", cmd)
            self.assertIn("mace.cli.run_train", cmd)
            self.assertIn("--foundation_model", cmd)
            self.assertEqual(cmd[cmd.index("--foundation_model") + 1], "small")
            self.assertEqual(cmd[cmd.index("--max_num_epochs") + 1], "15")
            self.assertEqual(cmd[cmd.index("--lr") + 1], "0.0025")
            self.assertEqual(cmd[cmd.index("--name") + 1], "ndcuo3-mace")
            self.assertEqual(cfg["foundation_model"], "small")
            self.assertEqual(cfg["max_num_epochs"], 15)

    def test_register_finetuned_model_save_and_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reg_path = Path(tmp) / "finetuned_models.json"
            metrics = {"base_F_MAE": 0.12, "ft_F_MAE": 0.06, "force_improvement_pct": 50.0, "passed_gate": True}

            saved = register_finetuned_model(
                name="si-ft-v1",
                model_path=Path(tmp) / "si-ft.model",
                metrics=metrics,
                registry_path=reg_path,
            )

            self.assertEqual(saved["name"], "si-ft-v1")
            self.assertTrue(reg_path.is_file())

            data = json.loads(reg_path.read_text(encoding="utf-8"))
            self.assertIn("si-ft-v1", data)
            self.assertEqual(data["si-ft-v1"]["metrics"]["passed_gate"], True)

    def test_benchmark_vs_base_real_mace_small(self) -> None:
        cache_name = MLIP_MODELS["mace-mp-0-small"]["cache"]
        cached_model = Path.home() / ".cache" / "mace" / cache_name
        if not cached_model.is_file():
            self.skipTest(f"Cached MACE-MP-0 small model not found at {cached_model}")

        with tempfile.TemporaryDirectory() as tmp:
            extxyz_path = Path(tmp) / "si_bench.extxyz"
            ase_write(str(extxyz_path), _make_si_frames(2, seed=7), format="extxyz")

            res = benchmark_vs_base(
                extxyz_path=extxyz_path,
                base_model_key="mace-mp-0-small",
                finetuned_model_path=cached_model,
                device="cpu",
                dtype="float32",
            )

            for key in (
                "base_E_MAE",
                "ft_E_MAE",
                "base_F_MAE",
                "ft_F_MAE",
                "force_improvement_pct",
                "passed_gate",
            ):
                self.assertIn(key, res)

            self.assertIsNotNone(res["base_E_MAE"])
            self.assertIsNotNone(res["base_F_MAE"])
            self.assertAlmostEqual(res["base_E_MAE"], res["ft_E_MAE"], places=5)
            self.assertAlmostEqual(res["base_F_MAE"], res["ft_F_MAE"], places=5)
            self.assertAlmostEqual(res["force_improvement_pct"], 0.0, places=5)
            self.assertFalse(res["passed_gate"])

    def test_benchmark_gate_passes_on_40pct_force_improvement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            extxyz_path = Path(tmp) / "si_gate.extxyz"
            frames = _make_si_frames(2, seed=3)
            ase_write(str(extxyz_path), frames, format="extxyz")

            class _FakeCalc:
                def __init__(self, scale: float) -> None:
                    self.scale = scale

                def get_potential_energy(self, atoms=None):
                    return -10.8 * len(atoms) + self.scale if atoms is not None else 0.0

                def get_forces(self, atoms=None):
                    return np.zeros((len(atoms), 3), dtype=float) + self.scale

            with (
                patch("matscreen.models.mace.load_calc", return_value=_FakeCalc(1.0)),
                patch("mace.calculators.MACECalculator", return_value=_FakeCalc(0.5)),
            ):
                res = benchmark_vs_base(
                    extxyz_path=extxyz_path,
                    base_model_key="mace-mp-0-small",
                    finetuned_model_path="dummy.model",
                )

            self.assertGreater(res["base_F_MAE"], res["ft_F_MAE"])
            self.assertGreaterEqual(res["force_improvement_pct"], 30.0)
            self.assertTrue(res["passed_gate"])


if __name__ == "__main__":
    unittest.main()
