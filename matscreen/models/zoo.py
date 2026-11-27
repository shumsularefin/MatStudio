"""External MLIP model zoo backend (§2.2): SevenNet, MatterSim, Orb, UMA, PET-MAD."""
from __future__ import annotations

from pathlib import Path
from typing import Any

BACKEND: dict[str, Any] = {
    "id": "zoo",
    "label": "External foundation model zoo (SevenNet, MatterSim, Orb, UMA, PET-MAD)",
    "engine": "py312",
    "models": {
        "sevennet-0": {
            "label": "SevenNet-0",
            "arg": "7net-0",
            "size": "S",
            "trained_on": "MPtrj, ~1.58 M PBE/PBE+U structures",
            "params": "~842 K",
            "license": "GPL-3.0",
            "engine": "py312",
            "download": True,
        },
        "mattersim-v1": {
            "label": "MatterSim-v1 (5M)",
            "arg": "MatterSim-v1.0.0-5M",
            "size": "M",
            "trained_on": "MatterSim dataset, ~17 M DFT structures",
            "params": "~4.5 M",
            "license": "MIT",
            "engine": "py312",
            "download": True,
        },
        "orb-v2": {
            "label": "Orb-v2",
            "arg": "orb-v2",
            "size": "L",
            "trained_on": "MPtrj + Alexandria, ~32 M structures",
            "params": "~25 M",
            "license": "Apache-2.0",
            "engine": "py312",
            "download": True,
        },
        "uma-s-1": {
            "label": "UMA-S-1 (fairchem)",
            "arg": "uma-s-1",
            "size": "L",
            "trained_on": "OMat24 + OC20 + ODAC23 + OMC25 + SPICE, ~500 M structures",
            "params": "~150 M (6 M active)",
            "license": "FAIR Chemistry License (academic/non-commercial)",
            "engine": "py312",
            "download": True,
        },
        "pet-mad": {
            "label": "PET-MAD",
            "arg": "latest",
            "size": "M",
            "trained_on": "MAD (Massive Atomic Diversity), ~95 K PBEsol structures",
            "params": "~3.2 M",
            "license": "BSD-3-Clause",
            "engine": "py312",
            "download": True,
        },
        "orb-v3": {
            "label": "Orb-v3 (OMat24)",
            "arg": "orb_v3_conservative_inf_omat",
            "size": "L",
            "trained_on": "OMat24 + MPtrj + Alexandria",
            "params": "~25 M",
            "license": "Apache-2.0",
            "engine": "py312",
            "download": True,
        },
        "grace-2l-omat": {
            "label": "GRACE-2L-OMAT",
            "arg": "GRACE-2L-OMAT",
            "size": "L",
            "trained_on": "OMat24",
            "params": "~14 M",
            "license": "ASL (academic use)",
            "engine": "py312",
            "download": True,
        },
    },
}


def _check_key(model_key: str) -> None:
    if model_key not in BACKEND["models"]:
        raise KeyError(f"Unknown zoo model key: {model_key!r}")


def _load_sevennet(model_key: str, arg: str, device: str, dtype: str):
    try:
        from sevenn.sevennet_calculator import SevenNetCalculator
    except ImportError as exc:
        raise ImportError(
            f"sevenn is not installed; cannot load {model_key!r}. "
            "Install with `pip install sevenn` in the 'py312' engine."
        ) from exc
    return SevenNetCalculator(model=arg, device=device)


def _load_mattersim(model_key: str, arg: str, device: str, dtype: str):
    try:
        from mattersim.forcefield import MatterSimCalculator
    except ImportError as exc:
        raise ImportError(
            f"mattersim is not installed; cannot load {model_key!r}. "
            "Install with `pip install mattersim` in the 'py312' engine."
        ) from exc
    return MatterSimCalculator(load_path=arg, device=device)


def _load_orb(model_key: str, arg: str, device: str, dtype: str):
    try:
        from orb_models.forcefield import pretrained
        from orb_models.forcefield.calculator import ORBCalculator
    except ImportError as exc:
        raise ImportError(
            f"orb_models is not installed; cannot load {model_key!r}. "
            "Install with `pip install orb-models` in the 'py312' engine."
        ) from exc
    orbff = pretrained.orb_v2(device=device)
    return ORBCalculator(orbff, device=device)


def _load_uma(model_key: str, arg: str, device: str, dtype: str):
    try:
        from fairchem.core import FAIRChemCalculator, pretrained_mlip
    except ImportError as exc:
        raise ImportError(
            f"fairchem is not installed; cannot load {model_key!r}. "
            "Install with `pip install fairchem-core` in the 'py312' engine."
        ) from exc
    predictor = pretrained_mlip.get_predict_unit(arg, device=device)
    return FAIRChemCalculator(predictor, task_name="omat")


def _load_pet_mad(model_key: str, arg: str, device: str, dtype: str):
    try:
        from pet_mad.calculator import PETMADCalculator
    except ImportError as exc:
        raise ImportError(
            f"pet_mad is not installed; cannot load {model_key!r}. "
            "Install with `pip install pet-mad` in the 'py312' engine."
        ) from exc
    return PETMADCalculator(version=arg, device=device)


def _load_orb_v3(model_key: str, arg: str, device: str, dtype: str):
    try:
        from orb_models.forcefield import pretrained
        from orb_models.forcefield.calculator import ORBCalculator
    except ImportError as exc:
        raise ImportError(
            f"orb_models is not installed; cannot load {model_key!r}. "
            "Install with `pip install orb-models` in the 'py312' engine."
        ) from exc
    fn = getattr(pretrained, arg, None) or pretrained.orb_v3_conservative_inf_omat
    return ORBCalculator(fn(device=device), device=device)


def _load_grace(model_key: str, arg: str, device: str, dtype: str):
    try:
        from tensorpotential.calculator import grace_fm
    except ImportError as exc:
        raise ImportError(
            f"grace-tensorpotential is not installed; cannot load {model_key!r}. "
            "Install with `pip install grace-tensorpotential` in the 'py312' engine."
        ) from exc
    return grace_fm(arg)


_LOADERS = {
    "sevennet-0": _load_sevennet,
    "mattersim-v1": _load_mattersim,
    "orb-v2": _load_orb,
    "orb-v3": _load_orb_v3,
    "uma-s-1": _load_uma,
    "pet-mad": _load_pet_mad,
    "grace-2l-omat": _load_grace,
}


def load_calc(model_key: str, device: str = "cpu", dtype: str = "float64"):
    """Return an ASE calculator for the requested zoo `model_key`."""
    _check_key(model_key)
    arg = BACKEND["models"][model_key]["arg"]
    return _LOADERS[model_key](model_key, arg, device, dtype)


def capabilities(model_key: str) -> set[str]:
    """Return physical quantities computed by the requested zoo model."""
    _check_key(model_key)
    return {"energy", "forces", "stress"}


def model_cached(model_key: str) -> bool:
    """Return True if `model_key` weights are known to be cached locally."""
    _check_key(model_key)
    return False


def benchmark_model_on_dft(
    model_key: str,
    extxyz_path: str | Path,
    device: str = "cpu",
    dtype: str = "float32",
) -> dict[str, Any]:
    """Evaluate Energy MAE (eV/atom) and Force MAE (eV/A) of `model_key` vs DFT labels."""
    from ase.io import read as ase_read

    from ..finetune import _evaluate_model_mae, _extract_reference
    from . import load_calc as registry_load_calc

    dataset_path = Path(extxyz_path)
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Benchmark extxyz not found: {dataset_path}")

    frames = ase_read(str(dataset_path), index=":")
    if not frames:
        raise ValueError(f"No structures found in {dataset_path}")

    references = [(atoms, *_extract_reference(atoms)) for atoms in frames]

    if model_key in BACKEND["models"]:
        calc = load_calc(model_key, device=device, dtype=dtype)
    else:
        calc = registry_load_calc(model_key, device=device, dtype=dtype)

    e_mae, f_mae = _evaluate_model_mae(references, calc)
    return {
        "model": model_key,
        "n_structures": len(frames),
        "E_MAE_eV_atom": e_mae,
        "F_MAE_eV_A": f_mae,
        "device": device,
        "dtype": dtype,
    }
