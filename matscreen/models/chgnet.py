"""CHGNet foundation-model backend (§2.2) with magmom support."""
from __future__ import annotations

BACKEND = {
    "id": "chgnet",
    "label": "CHGNet foundation potential",
    "models": {
        "chgnet-0.3": {
            "label": "CHGNet 0.3.0",
            "arg": "0.3.0",
            "size": "S",
            "trained_on": "MPtrj, 1.5 M PBE/PBE+U structures + magmoms",
            "params": "~412 K",
            "license": "BSD-3-Clause",
            "cache": "chgnet-0.3.0",
            "download": True,
        },
    },
    "engine": "py312",
}


def _check_key(model_key: str) -> None:
    if model_key not in BACKEND["models"]:
        raise KeyError(f"Unknown CHGNet model key: {model_key!r}")


def load_calc(model_key: str, device: str = "cpu", dtype: str = "float64"):
    """Return a CHGNet ASE calculator for `model_key`."""
    _check_key(model_key)
    try:
        from chgnet.model.dynamics import CHGNetCalculator
        from chgnet.model.model import CHGNet
    except ImportError as exc:
        raise ImportError(
            f"chgnet is not installed in this Python environment; cannot load {model_key!r}. "
            "Install chgnet in the 'py312' engine to enable CHGNet."
        ) from exc

    arg = BACKEND["models"][model_key]["arg"]
    model = CHGNet.load(model_name=arg, use_device=device)
    return CHGNetCalculator(model=model, use_device=device)


def capabilities(model_key: str) -> set[str]:
    """Return physical quantities computed by CHGNet."""
    _check_key(model_key)
    return {"energy", "forces", "stress", "magmom"}


def model_cached(model_key: str) -> bool:
    """Return True if the CHGNet checkpoint is known to be cached locally."""
    _check_key(model_key)
    return False
