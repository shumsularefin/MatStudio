"""Local data source wrapping matscreen.inputs (structure files, formulas, generator)."""
from __future__ import annotations

from pathlib import Path

SOURCE = {
    "id": "local",
    "label": "Local structure files, formula lists & generator",
    "kinds": ["structures", "formulas", "generator"],
}

_META_CACHE: dict[str, dict] = {}


def _normalize_query(query: dict) -> dict:
    q = dict(query or {})
    src = q.get("source")
    if src in ("structures", "formulas", "generator"):
        return q
    if q.get("mode") in ("structures", "formulas", "generator"):
        q["source"] = q["mode"]
    elif q.get("template") or q.get("sites"):
        q["source"] = "generator"
    elif q.get("formula_text") or q.get("formula_column"):
        q["source"] = "formulas"
    else:
        q["source"] = "structures"
    return q


def collect(cfg: dict, log=print) -> list[dict]:
    """Collect lazy input item descriptors via matscreen.inputs."""
    from .. import inputs

    return inputs.collect(_normalize_query(cfg), log=log)


def read_structure(path: Path):
    """Read a structure file into an ASE Atoms object."""
    from .. import inputs

    return inputs.read_structure(Path(path))


def search(query: dict) -> list[dict]:
    """Search local files, formula inputs, or generator templates -> [{id, formula, natoms, meta}]."""
    items = collect(query, log=lambda *a: None)
    limit = int((query or {}).get("limit") or 0)
    if limit:
        items = items[:limit]

    hits: list[dict] = []
    for it in items:
        if it["kind"] == "structure":
            formula, natoms, err = None, None, None
            try:
                at = read_structure(Path(it["path"]))
                formula = at.get_chemical_formula(mode="reduce", empirical=False)
                natoms = len(at)
            except Exception as e:
                err = str(e)
            meta = {"name": it["name"], "path": it["path"], "kind": "structure"}
            if err:
                meta["error"] = err
            _META_CACHE[it["path"]] = meta
            hits.append({"id": it["path"], "formula": formula, "natoms": natoms, "meta": meta})
        else:
            meta = {"name": it["name"], "kind": "formula"}
            if "sites" in it:
                meta["sites"] = it["sites"]
            hits.append({"id": f"formula:{it['formula']}", "formula": it["formula"], "natoms": None, "meta": meta})
    return hits


def fetch(ids) -> list[tuple[str, object]]:
    """Load ASE Atoms objects for a sequence of local structure IDs."""
    out: list[tuple[str, object]] = []
    for raw in ids:
        if isinstance(raw, dict):
            item_id = raw["id"]
            hint_name = (raw.get("meta") or {}).get("name")
        else:
            item_id = str(raw)
            hint_name = (_META_CACHE.get(item_id) or {}).get("name")
        if item_id.startswith("formula:"):
            raise ValueError(f"Cannot fetch 3D Atoms for formula-only item: {item_id}")
        p = Path(item_id)
        at = read_structure(p)
        out.append((hint_name or p.name, at))
    return out
