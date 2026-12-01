"""Additional Category 01 MLIP backends (§2.2): M3GNet, ALIGNN-FF, NequIP, Allegro, DeePMD, TensorNet."""
from __future__ import annotations

from typing import Any

BACKEND: dict[str, Any] = {
    "id": "potentials",
    "label": "Additional MLIP checkpoints & custom-trained potential runtimes",
    "engine": "default",
    "models": {
        "m3gnet-mp-2021": {
            "label": "M3GNet (MatGL PES)",
            "arg": "M3GNet-PES-MatPES-PBE-2025.2",
            "fallback_arg": "M3GNet-MP-2021.2.8-PES",
            "size": "S",
            "trained_on": "MatPES PBE / MPF (~187 K–400 K DFT structures)",
            "params": "~227 K",
            "license": "BSD-3-Clause",
            "engine": "default",
            "kind": "Pretrained Checkpoint",
            "download": True,
        },
        "alignn-ff": {
            "label": "ALIGNN-FF",
            "arg": "alignn_ff_mptrj",
            "fallback_arg": "alignn_ff_matpes_pbe",
            "size": "M",
            "trained_on": "MPtrj / JARVIS-DFT (~1.58 M structures)",
            "params": "~4 M",
            "license": "NIST / MIT",
            "engine": "default",
            "kind": "Pretrained Checkpoint",
            "download": True,
        },
        "tensornet-matpes": {
            "label": "TensorNet (MatGL)",
            "arg": "TensorNet-PES-MatPES-PBE-2025.2",
            "fallback_arg": "TensorNet-MatPES-PBE-v2025.1-PES",
            "size": "M",
            "trained_on": "MatPES PBE / custom DFT",
            "params": "~1 M",
            "license": "BSD-3-Clause",
            "engine": "default",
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
            "engine": "py312",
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
            "engine": "py312",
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
            "engine": "default",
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
    spec = BACKEND["models"][model_key]
    arg = checkpoint_path or spec["arg"]

    if model_key in ("m3gnet-mp-2021", "tensornet-matpes"):
        try:
            import matgl
            from matgl.ext.ase import PESCalculator
        except ImportError as exc:
            raise ImportError(
                f"matgl is not installed; cannot load {model_key!r}. "
                "Install with `pip install matgl` in your py312 engine."
            ) from exc
        candidates = [arg]
        if not checkpoint_path and spec.get("fallback_arg"):
            candidates.append(spec["fallback_arg"])
        pot = None
        last_err: Exception | None = None
        for cand in candidates:
            try:
                pot = matgl.load_model(cand)
                break
            except Exception as exc:
                last_err = exc
        if pot is None:
            raise last_err or RuntimeError(f"Failed to load MatGL model {candidates!r}")
        return PESCalculator(pot)

    if model_key == "alignn-ff":
        from pathlib import Path
        try:
            from alignn.ff.ff import AlignnAtomwiseCalculator, default_path, get_figshare_model_ff
        except ImportError as exc:
            raise ImportError(
                "alignn is not installed; cannot load 'alignn-ff'. "
                "Install with `pip install alignn` in your py312 engine."
            ) from exc
        if checkpoint_path and Path(checkpoint_path).exists():
            ff_path = str(checkpoint_path)
        elif arg and Path(arg).exists():
            ff_path = str(arg)
        else:
            cached_mptrj = Path.home() / ".cache" / "atomgptlab" / "alignn_ff" / (arg or "alignn_ff_mptrj")
            if (cached_mptrj / "best_model.pt").is_file() and (cached_mptrj / "config.json").is_file():
                ff_path = str(cached_mptrj)
            else:
                try:
                    ff_path = get_figshare_model_ff(model_name=arg) if arg else default_path()
                except Exception:
                    ff_path = default_path()
        return AlignnAtomwiseCalculator(path=ff_path)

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
    """Return True if pretrained weights are cached locally on disk."""
    from pathlib import Path

    _check_key(model_key)
    spec = BACKEND["models"][model_key]
    home = Path.home()
    if model_key in ("m3gnet-mp-2021", "tensornet-matpes"):
        matgl_dir = home / ".cache" / "matgl"
        for name in (spec.get("arg", ""), spec.get("fallback_arg", "")):
            if name and ((matgl_dir / name).exists() or (matgl_dir / f"models--materialyze--{name}").exists()):
                return True
        return False
    if model_key == "alignn-ff":
        cache_root = home / ".cache" / "atomgptlab" / "alignn_ff"
        return any(cache_root.glob("**/best_model.pt")) if cache_root.exists() else False
    return False
