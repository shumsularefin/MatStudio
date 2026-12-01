"""Additional Category 01 MLIP backends (§2.2): M3GNet, ALIGNN-FF, NequIP, Allegro, DeePMD, TensorNet."""
from __future__ import annotations

from typing import Any

BACKEND: dict[str, Any] = {
    "id": "potentials",
    "label": "Additional MLIP checkpoints & custom-trained potential runtimes",
    "engine": "py312",
    "models": {
        "m3gnet-mp-2021": {
            "label": "M3GNet-MP-2021.2.8",
            "arg": "M3GNet-MP-2021.2.8-PES",
            "size": "S",
            "trained_on": "MPF.2021.2.8 (~187 K PBE/PBE+U steps)",
            "params": "~227 K",
            "license": "BSD-3-Clause",
            "engine": "py312",
            "kind": "Pretrained Checkpoint",
            "download": True,
        },
        "alignn-ff": {
            "label": "ALIGNN-FF",
            "arg": "alignnff_wt10",
            "size": "M",
            "trained_on": "JARVIS-DFT (~307 K structures)",
            "params": "~4 M",
            "license": "NIST / MIT",
            "engine": "py312",
            "kind": "Pretrained Checkpoint",
            "download": True,
        },
        "tensornet-matpes": {
            "label": "TensorNet (MatGL)",
            "arg": "TensorNet-MatPES-PBE-v2025.1-PES",
            "size": "M",
            "trained_on": "MatPES PBE / custom DFT",
            "params": "~1 M",
            "license": "BSD-3-Clause",
            "engine": "py312",
            "kind": "Neural Architecture / Framework",
            "download": True,
        },
        "nequip-custom": {
            "label": "NequIP (custom checkpoint)",
            "arg": "",
            "size": "custom",
            "trained_on": "User-supplied DFT dataset",
            "params": "varies",
            "license": "MIT",
            "engine": "default",
            "kind": "Neural Architecture / Framework",
            "download": False,
        },
        "allegro-custom": {
            "label": "Allegro (custom checkpoint)",
            "arg": "",
            "size": "custom",
            "trained_on": "User-supplied DFT dataset",
            "params": "varies",
            "license": "MIT",
            "engine": "default",
            "kind": "Neural Architecture / Framework",
            "download": False,
        },
        "deepmd-custom": {
            "label": "DeePMD-kit (frozen graph)",
            "arg": "",
            "size": "custom",
            "trained_on": "User-supplied DFT dataset",
            "params": "varies",
            "license": "LGPL-3.0",
            "engine": "py312",
            "kind": "Neural Architecture / Framework",
            "download": False,
        },
    },
}


def _check_key(model_key: str) -> None:
    if model_key not in BACKEND["models"]:
        raise KeyError(f"Unknown potentials model {model_key!r}; expected one of {list(BACKEND['models'])}")


def load_calc(model_key: str, device: str = "cpu", dtype: str = "float64", checkpoint_path: str = ""):
    """Return an ASE calculator for M3GNet, ALIGNN-FF, TensorNet, NequIP, Allegro, or DeePMD."""
    _check_key(model_key)
    arg = checkpoint_path or BACKEND["models"][model_key]["arg"]

    if model_key in ("m3gnet-mp-2021", "tensornet-matpes"):
        try:
            import matgl
            from matgl.ext.ase import PESCalculator
        except ImportError as exc:
            raise ImportError(
                f"matgl is not installed; cannot load {model_key!r}. "
                "Install with `pip install matgl` in your py312 engine."
            ) from exc
        pot = matgl.load_model(arg)
        return PESCalculator(pot)

    if model_key == "alignn-ff":
        try:
            from alignn.ff.ff import AlignnAtomwiseCalculator, default_path
        except ImportError as exc:
            raise ImportError(
                "alignn is not installed; cannot load 'alignn-ff'. "
                "Install with `pip install alignn` in your py312 engine."
            ) from exc
        return AlignnAtomwiseCalculator(path=arg or default_path())

    if model_key in ("nequip-custom", "allegro-custom"):
        try:
            from nequip.ase import NequIPCalculator
        except ImportError as exc:
            raise ImportError(
                f"nequip is not installed; cannot load {model_key!r}. "
                "Install with `pip install nequip` (and `allegro` for Allegro)."
            ) from exc
        if not arg:
            raise ValueError(f"{model_key} requires a compiled .pth/.nequip.zip checkpoint path.")
        return NequIPCalculator.from_deployed_model(model_path=arg, device=device)

    if model_key == "deepmd-custom":
        try:
            from deepmd.calculator import DP
        except ImportError as exc:
            raise ImportError(
                "deepmd-kit is not installed; cannot load 'deepmd-custom'. "
                "Install with `pip install deepmd-kit`."
            ) from exc
        if not arg:
            raise ValueError("deepmd-custom requires a frozen .pb or .pt model path.")
        return DP(model=arg)

    raise KeyError(model_key)


def capabilities(model_key: str) -> set[str]:
    """Return physical quantities computed by the requested potential."""
    _check_key(model_key)
    return {"energy", "forces", "stress"}


def model_cached(model_key: str) -> bool:
    """Return True if weights are cached locally (custom checkpoints require user path)."""
    _check_key(model_key)
    return False
