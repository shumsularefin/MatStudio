"""Category 08 AI Model Studio: training configuration generators for NequIP, Allegro, and DeePMD-kit."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_nequip_config(
    dataset_extxyz: str | Path,
    out_yaml: str | Path,
    chemical_symbols: list[str],
    r_max: float = 5.0,
    num_layers: int = 4,
    l_max: int = 2,
    max_epochs: int = 100,
    seed: int = 42,
) -> Path:
    """Write a clean NequIP YAML training config for an ASE extxyz dataset."""
    out = Path(out_yaml)
    out.parent.mkdir(parents=True, exist_ok=True)
    syms = ", ".join(str(s) for s in chemical_symbols)
    text = (
        f"root: results/nequip\n"
        f"run_name: matscreen_nequip\n"
        f"seed: {int(seed)}\n"
        f"dataset_seed: {int(seed)}\n"
        f"dataset: ase\n"
        f"dataset_file_name: {Path(dataset_extxyz).as_posix()}\n"
        f"chemical_symbols: [{syms}]\n"
        f"r_max: {float(r_max)}\n"
        f"num_layers: {int(num_layers)}\n"
        f"l_max: {int(l_max)}\n"
        f"parity: true\n"
        f"num_features: 32\n"
        f"n_train: 80%\n"
        f"n_val: 20%\n"
        f"batch_size: 4\n"
        f"max_epochs: {int(max_epochs)}\n"
        f"learning_rate: 0.005\n"
        f"loss_coeffs:\n"
        f"  forces: 1.0\n"
        f"  total_energy:\n"
        f"    - 1.0\n"
        f"    - PerAtomMSELoss\n"
    )
    out.write_text(text, encoding="utf-8")
    return out


def write_allegro_config(
    dataset_extxyz: str | Path,
    out_yaml: str | Path,
    chemical_symbols: list[str],
    r_max: float = 5.0,
    num_layers: int = 2,
    l_max: int = 2,
    max_epochs: int = 100,
    seed: int = 42,
) -> Path:
    """Write an Allegro strictly-local equivariant potential YAML training config."""
    out = Path(out_yaml)
    out.parent.mkdir(parents=True, exist_ok=True)
    syms = ", ".join(str(s) for s in chemical_symbols)
    text = (
        f"root: results/allegro\n"
        f"run_name: matscreen_allegro\n"
        f"seed: {int(seed)}\n"
        f"dataset_seed: {int(seed)}\n"
        f"model_builders:\n"
        f"  - allegro.model.Allegro\n"
        f"  - PerSpeciesRescale\n"
        f"  - ForceOutput\n"
        f"dataset: ase\n"
        f"dataset_file_name: {Path(dataset_extxyz).as_posix()}\n"
        f"chemical_symbols: [{syms}]\n"
        f"r_max: {float(r_max)}\n"
        f"num_layers: {int(num_layers)}\n"
        f"l_max: {int(l_max)}\n"
        f"parity: o3_full\n"
        f"env_embed_multiplicity: 32\n"
        f"n_train: 80%\n"
        f"n_val: 20%\n"
        f"batch_size: 4\n"
        f"max_epochs: {int(max_epochs)}\n"
        f"learning_rate: 0.002\n"
    )
    out.write_text(text, encoding="utf-8")
    return out


def write_deepmd_config(
    type_map: list[str],
    training_systems: list[str],
    out_json: str | Path,
    rcut: float = 6.0,
    numb_steps: int = 100000,
    seed: int = 42,
) -> Path:
    """Write a DeePMD-kit `input.json` training configuration."""
    out = Path(out_json)
    out.parent.mkdir(parents=True, exist_ok=True)
    cfg: dict[str, Any] = {
        "model": {
            "type_map": list(type_map),
            "descriptor": {
                "type": "se_e2_a",
                "sel": "auto",
                "rcut_smth": max(0.5, float(rcut) - 0.5),
                "rcut": float(rcut),
                "neuron": [25, 50, 100],
                "axis_neuron": 16,
                "seed": int(seed),
            },
            "fitting_net": {
                "neuron": [240, 240, 240],
                "resnet_dt": True,
                "seed": int(seed),
            },
        },
        "learning_rate": {
            "type": "exp",
            "decay_steps": max(500, int(numb_steps) // 20),
            "start_lr": 0.001,
            "stop_lr": 3.51e-08,
        },
        "loss": {
            "type": "ener",
            "start_pref_e": 0.02,
            "limit_pref_e": 1.0,
            "start_pref_f": 1000.0,
            "limit_pref_f": 1.0,
            "start_pref_v": 0.0,
            "limit_pref_v": 0.0,
        },
        "training": {
            "training_data": {
                "systems": [str(s) for s in training_systems],
                "batch_size": "auto",
            },
            "numb_steps": int(numb_steps),
            "seed": int(seed),
            "disp_file": "lcurve.out",
            "disp_freq": 100,
            "save_freq": 1000,
        },
    }
    out.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return out
