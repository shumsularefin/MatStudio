"""Auto-discovering registry for MLIP model backends (§2.2)."""
from __future__ import annotations

import importlib
import pkgutil
from pathlib import Path
from types import ModuleType

_BACKENDS: dict[str, ModuleType] = {}


def _discover(refresh: bool = False) -> dict[str, ModuleType]:
    if _BACKENDS and not refresh:
        return _BACKENDS
    found: dict[str, ModuleType] = {}
    names = {m.name for m in pkgutil.iter_modules(__path__) if not m.name.startswith("_")}
    for p in Path(__file__).parent.glob("*.py"):
        if not p.name.startswith("_"):
            names.add(p.stem)
    for name in sorted(names):
        mod = importlib.import_module(f"{__name__}.{name}")
        meta = getattr(mod, "BACKEND", None)
        if (
            isinstance(meta, dict)
            and meta.get("id")
            and callable(getattr(mod, "load_calc", None))
            and callable(getattr(mod, "capabilities", None))
        ):
            found[meta["id"]] = mod
    _BACKENDS.clear()
    _BACKENDS.update(found)
    return _BACKENDS


def list_backends(refresh: bool = False) -> list[dict]:
    """Return metadata dicts for all discovered model backends."""
    reg = _discover(refresh=refresh)
    return [reg[bid].BACKEND for bid in sorted(reg)]


def get_backend(backend_id: str) -> ModuleType:
    """Return the backend module for `backend_id`."""
    reg = _discover()
    if backend_id not in reg:
        raise KeyError(f"Unknown model backend: {backend_id!r}")
    return reg[backend_id]


def backend_for_model(model_key: str) -> ModuleType:
    """Return the backend module responsible for `model_key`."""
    reg = _discover()
    for mod in reg.values():
        if model_key in (mod.BACKEND.get("models") or {}):
            return mod
    raise KeyError(f"Unknown model key: {model_key!r}")


def all_models(refresh: bool = False) -> dict[str, dict]:
    """Return merged metadata for all models across discovered backends."""
    reg = _discover(refresh=refresh)
    out: dict[str, dict] = {}
    for mod in reg.values():
        meta = mod.BACKEND
        for key, info in (meta.get("models") or {}).items():
            out[key] = {**info, "backend": meta["id"], "engine": meta.get("engine", "default")}
    return out


def load_calc(model_key: str, device: str = "cpu", dtype: str = "float64"):
    """Load an ASE calculator for `model_key` via its registered backend."""
    return backend_for_model(model_key).load_calc(model_key, device, dtype)


def capabilities(model_key: str) -> set[str]:
    """Return supported capabilities for `model_key`."""
    return set(backend_for_model(model_key).capabilities(model_key))


def model_cached(model_key: str) -> bool:
    """Return True if `model_key` weights are cached locally."""
    mod = backend_for_model(model_key)
    fn = getattr(mod, "model_cached", None)
    return bool(fn(model_key)) if callable(fn) else False
