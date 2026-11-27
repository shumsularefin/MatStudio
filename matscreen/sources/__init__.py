"""Auto-discovering registry for input data sources (§2.3)."""
from __future__ import annotations

import importlib
import pkgutil
from pathlib import Path
from types import ModuleType

_SOURCES: dict[str, ModuleType] = {}


def _discover(refresh: bool = False) -> dict[str, ModuleType]:
    if _SOURCES and not refresh:
        return _SOURCES
    found: dict[str, ModuleType] = {}
    names = {m.name for m in pkgutil.iter_modules(__path__) if not m.name.startswith("_")}
    for p in Path(__file__).parent.glob("*.py"):
        if not p.name.startswith("_"):
            names.add(p.stem)
    for name in sorted(names):
        mod = importlib.import_module(f"{__name__}.{name}")
        if callable(getattr(mod, "search", None)) and callable(getattr(mod, "fetch", None)):
            meta = getattr(mod, "SOURCE", None)
            sid = meta.get("id") if isinstance(meta, dict) and meta.get("id") else name
            found[sid] = mod
    _SOURCES.clear()
    _SOURCES.update(found)
    return _SOURCES


def list_sources(refresh: bool = False) -> list[dict]:
    """Return metadata dicts for all discovered data sources."""
    reg = _discover(refresh=refresh)
    out: list[dict] = []
    for sid in sorted(reg):
        meta = getattr(reg[sid], "SOURCE", None)
        out.append(dict(meta) if isinstance(meta, dict) else {"id": sid, "label": sid})
    return out


def get_source(source_id: str) -> ModuleType:
    """Return the data-source module for `source_id`."""
    reg = _discover()
    if source_id not in reg:
        raise KeyError(f"Unknown data source: {source_id!r}")
    return reg[source_id]
