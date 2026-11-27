"""MACE foundation-model backend wrapping matscreen.mlip."""
from __future__ import annotations

from ..catalog import MLIP_MODELS

BACKEND = {
    "id": "mace",
    "label": "MACE foundation potentials",
    "models": {k: dict(v) for k, v in MLIP_MODELS.items() if k.startswith("mace-")},
    "engine": "default",
}


def _check_key(model_key: str) -> None:
    if model_key not in BACKEND["models"]:
        raise KeyError(f"Unknown MACE model key: {model_key!r}")


def load_calc(model_key: str, device: str = "cpu", dtype: str = "float64"):
    """Return a cached MACE ASE calculator for `model_key`."""
    _check_key(model_key)
    from ..mlip import load_calc as _mlip_load_calc

    return _mlip_load_calc(model_key, device=device, dtype=dtype)


def capabilities(model_key: str) -> set[str]:
    """Return physical quantities computed by MACE foundation models."""
    _check_key(model_key)
    return {"energy", "forces", "stress"}


def model_cached(model_key: str) -> bool:
    """Return True if the MACE checkpoint file exists in the local cache."""
    _check_key(model_key)
    from ..mlip import model_cached as _mlip_model_cached

    return _mlip_model_cached(model_key)
