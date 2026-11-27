"""Auto-discovering registry for property calculation plugins (§2.1)."""
from __future__ import annotations

import heapq
import importlib
import pkgutil
from pathlib import Path
from types import ModuleType
from typing import Iterable

_PLUGINS: dict[str, ModuleType] = {}


def _discover(refresh: bool = False) -> dict[str, ModuleType]:
    if _PLUGINS and not refresh:
        return _PLUGINS
    found: dict[str, ModuleType] = {}
    names = {m.name for m in pkgutil.iter_modules(__path__) if not m.name.startswith("_")}
    for p in Path(__file__).parent.glob("*.py"):
        if not p.name.startswith("_"):
            names.add(p.stem)
    for name in sorted(names):
        mod = importlib.import_module(f"{__name__}.{name}")
        meta = getattr(mod, "PLUGIN", None)
        run_fn = getattr(mod, "run", None)
        if isinstance(meta, dict) and meta.get("id") and callable(run_fn):
            found[meta["id"]] = mod
    _PLUGINS.clear()
    _PLUGINS.update(found)
    return _PLUGINS


def get_plugin(plugin_id: str) -> ModuleType:
    """Return the plugin module for `plugin_id` (exposes `.PLUGIN` and `.run(ctx)`)."""
    reg = _discover()
    if plugin_id not in reg:
        raise KeyError(f"Unknown property plugin: {plugin_id!r}")
    return reg[plugin_id]


def run_order(ids: Iterable[str]) -> list[str]:
    """Return selected plugin IDs sorted in valid dependency order."""
    reg = _discover()
    selected: list[str] = []
    seen: set[str] = set()
    for pid in ids:
        if pid not in reg:
            raise KeyError(f"Unknown property plugin: {pid!r}")
        if pid not in seen:
            seen.add(pid)
            selected.append(pid)

    pos = {pid: idx for idx, pid in enumerate(selected)}
    indeg = {pid: 0 for pid in selected}
    adj: dict[str, list[str]] = {pid: [] for pid in selected}

    for pid in selected:
        meta = reg[pid].PLUGIN
        deps = list(meta.get("after") or ())
        if "relaxed_structure" in (meta.get("needs") or ()) and "relax" in seen and pid != "relax":
            deps.append("relax")
        for dep in dict.fromkeys(deps):
            if dep in seen and dep != pid:
                adj[dep].append(pid)
                indeg[pid] += 1

    heap = [(pos[pid], pid) for pid in selected if indeg[pid] == 0]
    heapq.heapify(heap)
    order: list[str] = []
    while heap:
        _, pid = heapq.heappop(heap)
        order.append(pid)
        for nxt in adj[pid]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                heapq.heappush(heap, (pos[nxt], nxt))

    if len(order) != len(selected):
        rem = [pid for pid in selected if pid not in order]
        raise ValueError(f"Cyclic dependency among plugins: {rem}")
    return order


def list_plugins(refresh: bool = False) -> list[dict]:
    """Return all discovered plugin metadata dicts in dependency order."""
    reg = _discover(refresh=refresh)
    return [reg[pid].PLUGIN for pid in run_order(reg.keys())]
