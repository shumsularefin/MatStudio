"""MatScreen Studio — Projects, tags, notes, favourites, and comparison helpers.

Stdlib-only (no numpy/torch) so the GUI server can import it safely.
Persists workspace metadata to ``~/.matscreen/projects.json`` (UTF-8).
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

DEFAULT_STORE_PATH = Path.home() / ".matscreen" / "projects.json"

# Curated comparison properties: (key, label, unit)
COMPARE_PROPS: list[tuple[str, str, str]] = [
    ("formula", "Formula", ""),
    ("reduced_formula", "Reduced formula", ""),
    ("e_class", "Electronic class", ""),
    ("gap_eV", "Band gap", "eV"),
    ("gap_std_eV", "Gap uncertainty", "eV"),
    ("p_metal", "P(metal)", ""),
    ("family_label", "Crystal family", ""),
    ("spacegroup", "Space group", ""),
    ("a", "Lattice a", "Å"),
    ("b", "Lattice b", "Å"),
    ("c", "Lattice c", "Å"),
    ("density", "Density", "g/cm³"),
    ("B_GPa", "Bulk modulus B", "GPa"),
    ("Ef_eV_atom", "Formation energy Ef", "eV/atom"),
    ("E_hull_eV_atom", "Energy above hull", "eV/atom"),
    ("stability_score", "Stability score", ""),
    ("SQ_efficiency_pct", "SQ limit", "%"),
    ("tolerance_t", "Tolerance factor t", ""),
    ("CBM_vac_eV", "CBM (vs vac)", "eV"),
    ("VBM_vac_eV", "VBM (vs vac)", "eV"),
    ("confidence", "Confidence", ""),
    ("time_s", "Compute time", "s"),
]

_RUN_DIFF_NUM_KEYS = (
    "gap_eV",
    "p_metal",
    "a",
    "b",
    "c",
    "density",
    "B_GPa",
    "Ef_eV_atom",
    "E_hull_eV_atom",
    "stability_score",
    "SQ_efficiency_pct",
    "confidence",
)

_RUN_DIFF_STR_KEYS = ("e_class", "spacegroup", "status")


def _now() -> float:
    return round(time.time(), 3)


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").strip().lower()).strip("-")
    return s[:32] or "project"


def _empty_state() -> dict[str, Any]:
    return {"version": 1, "projects": {}, "materials": {}}


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


class ProjectStore:
    """Persistent store for projects, material tags, notes, and favourites."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else DEFAULT_STORE_PATH

    def load(self) -> dict[str, Any]:
        """Load the JSON store from disk, returning an empty state if absent."""
        if not self.path.exists():
            return _empty_state()
        with self.path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            return _empty_state()
        data.setdefault("version", 1)
        data.setdefault("projects", {})
        data.setdefault("materials", {})
        return data

    def save(self, data: dict[str, Any]) -> None:
        """Atomically write the JSON store to disk using UTF-8."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_name(f".{self.path.name}.{uuid.uuid4().hex[:8]}.tmp")
        with tmp_path.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        os.replace(tmp_path, self.path)

    def export_state(self) -> dict[str, Any]:
        """Return the full workspace state dictionary."""
        return self.load()

    # ------------------------------------------------------------------ Projects
    def list_projects(self) -> list[dict[str, Any]]:
        """Return all projects sorted by most recently updated first."""
        data = self.load()
        projects = list(data["projects"].values())
        projects.sort(key=lambda p: p.get("updated_at", 0), reverse=True)
        return projects

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        """Return a single project by id, or None if not found."""
        return self.load()["projects"].get(project_id)

    def create_project(self, name: str, description: str = "") -> dict[str, Any]:
        """Create and persist a new project folder."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Project name cannot be empty")
        data = self.load()
        pid = f"{_slug(clean_name)}-{uuid.uuid4().hex[:6]}"
        ts = _now()
        proj = {
            "id": pid,
            "name": clean_name,
            "description": (description or "").strip(),
            "runs": [],
            "materials": [],
            "created_at": ts,
            "updated_at": ts,
        }
        data["projects"][pid] = proj
        self.save(data)
        return proj

    def update_project(
        self,
        project_id: str,
        name: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Update project name and/or description."""
        data = self.load()
        proj = data["projects"].get(project_id)
        if proj is None:
            raise KeyError(f"Unknown project: {project_id}")
        if name is not None:
            clean_name = name.strip()
            if not clean_name:
                raise ValueError("Project name cannot be empty")
            proj["name"] = clean_name
        if description is not None:
            proj["description"] = description.strip()
        proj["updated_at"] = _now()
        self.save(data)
        return proj

    def delete_project(self, project_id: str) -> bool:
        """Delete a project by id. Returns True if it existed."""
        data = self.load()
        if project_id not in data["projects"]:
            return False
        del data["projects"][project_id]
        self.save(data)
        return True

    def add_run_to_project(self, project_id: str, run_path: str, label: str = "") -> dict[str, Any]:
        """Attach a screening run directory to a project."""
        data = self.load()
        proj = data["projects"].get(project_id)
        if proj is None:
            raise KeyError(f"Unknown project: {project_id}")
        norm = str(run_path).strip()
        if not norm:
            raise ValueError("run_path cannot be empty")
        runs = proj.setdefault("runs", [])
        if not any(r.get("path") == norm for r in runs):
            runs.append({"path": norm, "label": label.strip() or Path(norm).name, "added_at": _now()})
        proj["updated_at"] = _now()
        self.save(data)
        return proj

    def remove_run_from_project(self, project_id: str, run_path: str) -> dict[str, Any]:
        """Detach a screening run directory from a project."""
        data = self.load()
        proj = data["projects"].get(project_id)
        if proj is None:
            raise KeyError(f"Unknown project: {project_id}")
        norm = str(run_path).strip()
        proj["runs"] = [r for r in proj.get("runs", []) if r.get("path") != norm]
        proj["updated_at"] = _now()
        self.save(data)
        return proj

    def add_material_to_project(self, project_id: str, material_key: str) -> dict[str, Any]:
        """Assign a material key to a project folder."""
        data = self.load()
        proj = data["projects"].get(project_id)
        if proj is None:
            raise KeyError(f"Unknown project: {project_id}")
        key = str(material_key).strip()
        if not key:
            raise ValueError("material_key cannot be empty")
        mats = proj.setdefault("materials", [])
        if key not in mats:
            mats.append(key)
        proj["updated_at"] = _now()
        self.save(data)
        return proj

    def remove_material_from_project(self, project_id: str, material_key: str) -> dict[str, Any]:
        """Remove a material key from a project folder."""
        data = self.load()
        proj = data["projects"].get(project_id)
        if proj is None:
            raise KeyError(f"Unknown project: {project_id}")
        key = str(material_key).strip()
        proj["materials"] = [m for m in proj.get("materials", []) if m != key]
        proj["updated_at"] = _now()
        self.save(data)
        return proj

    # ------------------------------------------------------------------ Material metadata
    def _ensure_mat(self, data: dict[str, Any], material_key: str) -> dict[str, Any]:
        key = str(material_key).strip()
        if not key:
            raise ValueError("material_key cannot be empty")
        entry = data["materials"].setdefault(
            key, {"tags": [], "note": "", "favourite": False, "updated_at": _now()}
        )
        entry.setdefault("tags", [])
        entry.setdefault("note", "")
        entry.setdefault("favourite", False)
        return entry

    def _prune_mat_if_empty(self, data: dict[str, Any], material_key: str) -> None:
        entry = data["materials"].get(material_key)
        if entry and not entry.get("tags") and not entry.get("note") and not entry.get("favourite"):
            del data["materials"][material_key]

    def get_material_meta(self, material_key: str) -> dict[str, Any]:
        """Return tags, note, and favourite status for a material."""
        entry = self.load()["materials"].get(str(material_key).strip())
        if not entry:
            return {"tags": [], "note": "", "favourite": False}
        return {
            "tags": list(entry.get("tags", [])),
            "note": entry.get("note", ""),
            "favourite": bool(entry.get("favourite", False)),
        }

    # Tags
    def get_tags(self, material_key: str) -> list[str]:
        return self.get_material_meta(material_key)["tags"]

    def add_tag(self, material_key: str, tag: str) -> list[str]:
        clean = (tag or "").strip()
        if not clean:
            raise ValueError("Tag cannot be empty")
        data = self.load()
        entry = self._ensure_mat(data, material_key)
        if clean not in entry["tags"]:
            entry["tags"].append(clean)
        entry["updated_at"] = _now()
        self.save(data)
        return list(entry["tags"])

    def remove_tag(self, material_key: str, tag: str) -> list[str]:
        clean = (tag or "").strip()
        data = self.load()
        key = str(material_key).strip()
        entry = data["materials"].get(key)
        if not entry:
            return []
        entry["tags"] = [t for t in entry.get("tags", []) if t != clean]
        entry["updated_at"] = _now()
        self._prune_mat_if_empty(data, key)
        self.save(data)
        return list(entry.get("tags", []))

    def set_tags(self, material_key: str, tags: list[str]) -> list[str]:
        data = self.load()
        key = str(material_key).strip()
        entry = self._ensure_mat(data, key)
        seen: list[str] = []
        for t in tags:
            clean = str(t).strip()
            if clean and clean not in seen:
                seen.append(clean)
        entry["tags"] = seen
        entry["updated_at"] = _now()
        self._prune_mat_if_empty(data, key)
        self.save(data)
        return seen

    def find_by_tag(self, tag: str) -> list[str]:
        clean = (tag or "").strip()
        if not clean:
            return []
        data = self.load()
        return sorted(k for k, v in data["materials"].items() if clean in v.get("tags", []))

    # Notes
    def get_note(self, material_key: str) -> str:
        return self.get_material_meta(material_key)["note"]

    def set_note(self, material_key: str, note: str | None) -> str:
        data = self.load()
        key = str(material_key).strip()
        text = (note or "").strip()
        if not text and key not in data["materials"]:
            return ""
        entry = self._ensure_mat(data, key)
        entry["note"] = text
        entry["updated_at"] = _now()
        self._prune_mat_if_empty(data, key)
        self.save(data)
        return text

    # Favourites
    def is_favourite(self, material_key: str) -> bool:
        return self.get_material_meta(material_key)["favourite"]

    def set_favourite(self, material_key: str, flag: bool = True) -> bool:
        data = self.load()
        key = str(material_key).strip()
        if not flag and key not in data["materials"]:
            return False
        entry = self._ensure_mat(data, key)
        entry["favourite"] = bool(flag)
        entry["updated_at"] = _now()
        self._prune_mat_if_empty(data, key)
        self.save(data)
        return bool(flag)

    def toggle_favourite(self, material_key: str) -> bool:
        current = self.is_favourite(material_key)
        return self.set_favourite(material_key, not current)

    def list_favourites(self) -> list[str]:
        data = self.load()
        return sorted(k for k, v in data["materials"].items() if v.get("favourite"))


# ------------------------------------------------------------------ Comparison helpers
def _row_key(row: dict[str, Any], key_field: str = "name") -> str:
    val = row.get(key_field) or row.get("name") or row.get("formula") or ""
    return str(val)


def compare_materials(
    rows: list[dict[str, Any]],
    keys: list[str] | None = None,
) -> dict[str, Any]:
    """Build a side-by-side comparison table for 2–4 (or more) material result rows.

    Returns ``{"materials": [...], "properties": [...]}``, where each property entry has
    ``key``, ``label``, ``unit``, ``values``, ``numeric``, ``min``, ``max``, ``spread``, and ``same``.
    """
    if not rows:
        return {"materials": [], "properties": []}

    materials = [
        {
            "key": _row_key(r),
            "name": r.get("name", ""),
            "formula": r.get("reduced_formula") or r.get("formula") or "",
        }
        for r in rows
    ]

    if keys is not None:
        prop_specs = [(k, k, "") for k in keys]
    else:
        prop_specs = list(COMPARE_PROPS)
        known = {k for k, _, _ in prop_specs}
        for r in rows:
            for k, v in r.items():
                if k in known or k in ("name", "scores", "mlip", "flags", "warnings", "status"):
                    continue
                if _is_number(v) or isinstance(v, (str, bool)):
                    prop_specs.append((k, k, ""))
                    known.add(k)

    properties: list[dict[str, Any]] = []
    for key, label, unit in prop_specs:
        values = [r.get(key) for r in rows]
        if all(v is None or v == "" for v in values):
            continue
        nums = [float(v) for v in values if _is_number(v)]
        numeric = len(nums) > 0 and all(v is None or _is_number(v) for v in values)
        non_null = [v for v in values if v is not None and v != ""]
        same = len({repr(v) for v in non_null}) <= 1 if non_null else True
        properties.append(
            {
                "key": key,
                "label": label,
                "unit": unit,
                "values": values,
                "numeric": numeric,
                "min": min(nums) if numeric and nums else None,
                "max": max(nums) if numeric and nums else None,
                "spread": round(max(nums) - min(nums), 6) if numeric and len(nums) >= 2 else None,
                "same": same,
            }
        )

    return {"materials": materials, "properties": properties}


def _load_run_rows(run: list[dict[str, Any]] | dict[str, Any] | str | Path) -> list[dict[str, Any]]:
    if isinstance(run, list):
        return run
    if isinstance(run, dict):
        return list(run.get("rows", []))
    p = Path(run)
    if p.is_dir():
        p = p / "results.json"
    with p.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    if isinstance(payload, list):
        return payload
    return list(payload.get("rows", []))


def compare_runs(
    run_a: list[dict[str, Any]] | dict[str, Any] | str | Path,
    run_b: list[dict[str, Any]] | dict[str, Any] | str | Path,
    key_field: str = "name",
) -> dict[str, Any]:
    """Compare two screening runs and return added, removed, and per-material deltas."""
    rows_a = _load_run_rows(run_a)
    rows_b = _load_run_rows(run_b)

    map_a = {_row_key(r, key_field): r for r in rows_a if _row_key(r, key_field)}
    map_b = {_row_key(r, key_field): r for r in rows_b if _row_key(r, key_field)}

    keys_a = set(map_a)
    keys_b = set(map_b)
    common_keys = sorted(keys_a & keys_b)
    only_in_a = sorted(keys_a - keys_b)
    only_in_b = sorted(keys_b - keys_a)

    diffs: list[dict[str, Any]] = []
    for k in common_keys:
        ra, rb = map_a[k], map_b[k]
        changes: dict[str, dict[str, Any]] = {}
        for field in _RUN_DIFF_NUM_KEYS:
            va, vb = ra.get(field), rb.get(field)
            if _is_number(va) and _is_number(vb):
                delta = round(float(vb) - float(va), 6)
                changes[field] = {"a": va, "b": vb, "delta": delta, "changed": delta != 0.0}
            elif va is not None or vb is not None:
                changes[field] = {"a": va, "b": vb, "delta": None, "changed": va != vb}
        for field in _RUN_DIFF_STR_KEYS:
            va, vb = ra.get(field), rb.get(field)
            if va is not None or vb is not None:
                changes[field] = {"a": va, "b": vb, "changed": va != vb}

        # Application score deltas if present
        apps = sorted(set((ra.get("scores") or {}).keys()) | set((rb.get("scores") or {}).keys()))
        for app in apps:
            sa = (ra.get("scores") or {}).get(app, {}).get("score")
            sb = (rb.get("scores") or {}).get(app, {}).get("score")
            if _is_number(sa) and _is_number(sb):
                delta = round(float(sb) - float(sa), 6)
                changes[f"score:{app}"] = {"a": sa, "b": sb, "delta": delta, "changed": delta != 0.0}

        diffs.append(
            {
                "key": k,
                "formula": rb.get("reduced_formula") or rb.get("formula") or ra.get("formula") or "",
                "changes": changes,
                "any_changed": any(c.get("changed") for c in changes.values()),
            }
        )

    return {
        "only_in_a": only_in_a,
        "only_in_b": only_in_b,
        "common": common_keys,
        "diffs": diffs,
        "summary": {
            "count_a": len(rows_a),
            "count_b": len(rows_b),
            "common": len(common_keys),
            "only_in_a": len(only_in_a),
            "only_in_b": len(only_in_b),
            "changed": sum(1 for d in diffs if d["any_changed"]),
        },
    }
