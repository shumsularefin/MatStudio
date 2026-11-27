"""MACE foundation-model fine-tuning pipeline, replay mixing, benchmarking, and registry."""

from __future__ import annotations

import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .catalog import MLIP_MODELS

DEFAULT_REGISTRY_PATH = Path.home() / ".matscreen" / "finetuned_models.json"
GATE3_MIN_FORCE_IMPROVEMENT_PCT = 30.0


def prepare_finetune_dataset(
    dft_extxyz: str | Path,
    out_dir: str | Path,
    replay_extxyz: str | Path | None = None,
    val_frac: float = 0.15,
    seed: int = 42,
) -> dict[str, Any]:
    """Split DFT extxyz into train/val sets and optionally mix in replay structures."""
    from ase.io import read as ase_read
    from ase.io import write as ase_write

    if not (0.0 <= val_frac < 1.0):
        raise ValueError(f"val_frac must be in [0.0, 1.0), got {val_frac}")

    dft_path = Path(dft_extxyz)
    if not dft_path.is_file():
        raise FileNotFoundError(f"DFT dataset not found: {dft_path}")

    dft_frames = ase_read(str(dft_path), index=":")
    if not dft_frames:
        raise ValueError(f"No structures found in {dft_path}")

    rng = random.Random(seed)
    indices = list(range(len(dft_frames)))
    rng.shuffle(indices)

    if val_frac == 0.0 or len(dft_frames) < 2:
        n_val = 0
    else:
        n_val = max(1, min(len(dft_frames) - 1, int(round(len(dft_frames) * val_frac))))

    val_frames = [dft_frames[i].copy() for i in indices[:n_val]]
    train_frames = [dft_frames[i].copy() for i in indices[n_val:]]

    n_replay = 0
    if replay_extxyz is not None:
        replay_path = Path(replay_extxyz)
        if not replay_path.is_file():
            raise FileNotFoundError(f"Replay dataset not found: {replay_path}")
        replay_frames = ase_read(str(replay_path), index=":")
        n_replay = len(replay_frames)
        train_frames.extend(frame.copy() for frame in replay_frames)
        rng.shuffle(train_frames)

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    train_path = out_path / "train.extxyz"
    val_path = out_path / "val.extxyz"

    ase_write(str(train_path), train_frames, format="extxyz")
    if val_frames:
        ase_write(str(val_path), val_frames, format="extxyz")
    else:
        val_path.write_text("", encoding="utf-8")

    return {
        "train_path": str(train_path),
        "val_path": str(val_path),
        "n_train": len(train_frames),
        "n_val": len(val_frames),
        "n_replay": n_replay,
    }


def build_mace_finetune_cmd(
    train_path: str | Path,
    val_path: str | Path | None,
    out_dir: str | Path,
    base_model: str = "small",
    max_epochs: int = 20,
    lr: float = 0.005,
    name: str = "custom-mace",
) -> dict[str, Any]:
    """Build the `python -m mace.cli.run_train` CLI command list and config dict."""
    foundation_arg = MLIP_MODELS[base_model]["arg"] if base_model in MLIP_MODELS else str(base_model)
    out_path = Path(out_dir)
    model_dir = out_path / "models"
    log_dir = out_path / "logs"
    checkpoints_dir = out_path / "checkpoints"
    results_dir = out_path / "results"

    config: dict[str, Any] = {
        "name": name,
        "train_file": str(train_path),
        "valid_file": str(val_path) if val_path else None,
        "base_model": base_model,
        "foundation_model": foundation_arg,
        "work_dir": str(out_path),
        "model_dir": str(model_dir),
        "log_dir": str(log_dir),
        "checkpoints_dir": str(checkpoints_dir),
        "results_dir": str(results_dir),
        "max_num_epochs": int(max_epochs),
        "lr": float(lr),
        "multiheads_finetuning": False,
    }

    cmd = [
        sys.executable,
        "-m",
        "mace.cli.run_train",
        "--name",
        name,
        "--train_file",
        str(train_path),
    ]
    if val_path:
        cmd.extend(["--valid_file", str(val_path)])
    cmd.extend([
        "--foundation_model",
        foundation_arg,
        "--work_dir",
        str(out_path),
        "--model_dir",
        str(model_dir),
        "--log_dir",
        str(log_dir),
        "--checkpoints_dir",
        str(checkpoints_dir),
        "--results_dir",
        str(results_dir),
        "--max_num_epochs",
        str(int(max_epochs)),
        "--lr",
        str(float(lr)),
        "--multiheads_finetuning",
        "False",
    ])

    return {"cmd": cmd, "config": config}


def _extract_reference(atoms: Any) -> tuple[float | None, Any]:
    """Extract reference energy (eV) and forces (eV/A) before attaching a new calculator."""
    import numpy as np

    ref_energy: float | None = None
    try:
        ref_energy = float(atoms.get_potential_energy())
    except Exception:
        for key in ("energy", "dft_energy", "REF_energy"):
            if key in atoms.info and atoms.info[key] is not None:
                ref_energy = float(atoms.info[key])
                break

    ref_forces = None
    try:
        raw_forces = atoms.get_forces()
        if raw_forces is not None:
            ref_forces = np.asarray(raw_forces, dtype=float)
    except Exception:
        for key in ("forces", "dft_forces", "REF_forces"):
            if key in atoms.arrays and atoms.arrays[key] is not None:
                ref_forces = np.asarray(atoms.arrays[key], dtype=float)
                break

    return ref_energy, ref_forces


def _evaluate_model_mae(
    references: list[tuple[Any, float | None, Any]],
    calc: Any,
) -> tuple[float | None, float | None]:
    """Evaluate per-atom Energy MAE (eV/atom) and component-wise Force MAE (eV/A)."""
    import numpy as np

    e_errs: list[float] = []
    f_abs_sum = 0.0
    f_count = 0

    for atoms, ref_e, ref_f in references:
        probe = atoms.copy()
        probe.calc = calc
        if ref_e is not None and len(probe) > 0:
            pred_e = float(probe.get_potential_energy())
            e_errs.append(abs(pred_e - ref_e) / len(probe))
        if ref_f is not None and ref_f.size > 0:
            pred_f = np.asarray(probe.get_forces(), dtype=float)
            f_abs_sum += float(np.abs(pred_f - ref_f).sum())
            f_count += int(ref_f.size)

    e_mae = (sum(e_errs) / len(e_errs)) if e_errs else None
    f_mae = (f_abs_sum / f_count) if f_count > 0 else None
    return e_mae, f_mae


def benchmark_vs_base(
    extxyz_path: str | Path,
    base_model_key: str,
    finetuned_model_path: str | Path,
    device: str = "cpu",
    dtype: str = "float32",
) -> dict[str, Any]:
    """Evaluate Energy MAE (eV/atom) and Force MAE (eV/A) of base vs fine-tuned MACE."""
    from ase.io import read as ase_read
    from mace.calculators import MACECalculator

    from .models.mace import load_calc as load_mace_calc

    dataset_path = Path(extxyz_path)
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Benchmark extxyz not found: {dataset_path}")

    frames = ase_read(str(dataset_path), index=":")
    if not frames:
        raise ValueError(f"No structures found in {dataset_path}")

    references = [(atoms, *_extract_reference(atoms)) for atoms in frames]

    base_calc = load_mace_calc(base_model_key, device=device, dtype=dtype)
    ft_calc = MACECalculator(
        model_paths=str(finetuned_model_path),
        device=device,
        default_dtype=dtype,
    )

    base_e_mae, base_f_mae = _evaluate_model_mae(references, base_calc)
    ft_e_mae, ft_f_mae = _evaluate_model_mae(references, ft_calc)

    force_improvement_pct: float | None = None
    if base_f_mae is not None and ft_f_mae is not None:
        if base_f_mae > 0:
            force_improvement_pct = ((base_f_mae - ft_f_mae) / base_f_mae) * 100.0
        else:
            force_improvement_pct = 0.0

    passed_gate = bool(
        force_improvement_pct is not None
        and force_improvement_pct >= GATE3_MIN_FORCE_IMPROVEMENT_PCT
    )

    return {
        "base_E_MAE": base_e_mae,
        "ft_E_MAE": ft_e_mae,
        "base_F_MAE": base_f_mae,
        "ft_F_MAE": ft_f_mae,
        "force_improvement_pct": force_improvement_pct,
        "passed_gate": passed_gate,
    }


def register_finetuned_model(
    name: str,
    model_path: str | Path,
    metrics: dict[str, Any] | None,
    registry_path: str | Path | None = None,
) -> dict[str, Any]:
    """Save fine-tuned model metadata to ~/.matscreen/finetuned_models.json (UTF-8)."""
    if not name or not str(name).strip():
        raise ValueError("Model name must be non-empty")

    reg_path = Path(registry_path) if registry_path is not None else DEFAULT_REGISTRY_PATH
    reg_path.parent.mkdir(parents=True, exist_ok=True)

    registry: dict[str, Any] = {}
    if reg_path.is_file():
        raw = reg_path.read_text(encoding="utf-8").strip()
        if raw:
            loaded = json.loads(raw)
            if isinstance(loaded, dict):
                registry = loaded

    entry = {
        "name": str(name),
        "model_path": str(model_path),
        "metrics": dict(metrics) if metrics is not None else {},
        "registered_at": datetime.now(timezone.utc).isoformat(),
    }
    registry[str(name)] = entry

    reg_path.write_text(json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8")
    return {**entry, "registry_path": str(reg_path)}
