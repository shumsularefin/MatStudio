"""Materials Project REST API online database source."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SOURCE = {
    "id": "mp_api",
    "label": "Materials Project API",
}

MP_API_BASE = "https://api.materialsproject.org"
DEFAULT_LIMIT = 20
DEFAULT_TIMEOUT = 15.0
_DEFAULT_FIELDS = (
    "material_id,formula_pretty,nsites,energy_above_hull,"
    "formation_energy_per_atom,band_gap,symmetry,structure"
)

_STRUCT_CACHE: dict[str, dict] = {}


def _settings_path() -> Path:
    return Path.home() / ".matscreen" / "settings.json"


def _resolve_api_key(query: dict | None = None) -> str:
    if query and query.get("api_key"):
        key = str(query["api_key"]).strip()
        if key:
            return key

    sp = _settings_path()
    if sp.exists():
        try:
            data = json.loads(sp.read_text(encoding="utf-8"))
            key = str(data.get("mp_api_key") or "").strip()
            if key:
                return key
        except (OSError, json.JSONDecodeError):
            pass

    raise ValueError(
        "Materials Project API key not found. Provide 'api_key' in query or set "
        "'mp_api_key' in ~/.matscreen/settings.json."
    )


def _http_get_json(url: str, api_key: str, timeout: float = DEFAULT_TIMEOUT) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "X-API-KEY": api_key,
            "Accept": "application/json",
            "User-Agent": "MatScreenStudio/1.0",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise RuntimeError(
                f"Materials Project API authentication failed (HTTP {exc.code}). Check your mp_api_key."
            ) from exc
        raise RuntimeError(f"Materials Project API HTTP {exc.code}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Materials Project API network error: {exc.reason}") from exc
    except (TimeoutError, OSError) as exc:
        raise RuntimeError(f"Materials Project API request timed out or failed: {exc}") from exc

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Materials Project API returned invalid JSON: {exc}") from exc


def _parse_elements(raw) -> str:
    if not raw:
        return ""
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.replace(";", ",").split(",") if p.strip()]
    else:
        parts = [str(x).strip() for x in raw if str(x).strip()]
    return ",".join(parts)


def _mp_structure_to_atoms(struct_dict: dict):
    from ase import Atoms

    lattice = struct_dict.get("lattice") or {}
    cell = lattice.get("matrix")
    sites = struct_dict.get("sites") or []
    if not cell or not sites:
        raise ValueError("Materials Project structure is missing lattice matrix or sites")

    pbc = lattice.get("pbc", [True, True, True])
    symbols: list[str] = []
    positions: list[list[float]] = []
    scaled: list[list[float]] = []
    use_scaled = False

    for site in sites:
        sp_list = site.get("species") or []
        if not sp_list:
            raise ValueError("Site in Materials Project structure has no species")
        # Pick highest-occupancy species if disordered
        primary = max(sp_list, key=lambda s: float(s.get("occu", 1.0)))
        symbols.append(str(primary["element"]))
        if "xyz" in site and site["xyz"] is not None:
            positions.append([float(v) for v in site["xyz"]])
        elif "abc" in site and site["abc"] is not None:
            use_scaled = True
            scaled.append([float(v) for v in site["abc"]])
        else:
            raise ValueError("Site in Materials Project structure has neither xyz nor abc coordinates")

    if use_scaled and not positions:
        return Atoms(symbols=symbols, scaled_positions=scaled, cell=cell, pbc=pbc)
    return Atoms(symbols=symbols, positions=positions, cell=cell, pbc=pbc)


def search(query: dict) -> list[dict]:
    """Search Materials Project summary endpoint -> list[{id, formula, natoms, meta}]."""
    q = dict(query or {})
    api_key = _resolve_api_key(q)
    timeout = float(q.get("timeout") or DEFAULT_TIMEOUT)
    limit = int(q.get("limit") or DEFAULT_LIMIT)

    params: dict[str, str | int] = {
        "_limit": limit,
        "_fields": str(q.get("fields") or _DEFAULT_FIELDS),
    }
    if q.get("formula"):
        params["formula"] = str(q["formula"]).strip()
    elements = _parse_elements(q.get("elements"))
    if elements:
        params["elements"] = elements
    if q.get("nelements") is not None and q.get("nelements") != "":
        params["num_elements"] = int(q["nelements"])
    if q.get("chemsys"):
        params["chemsys"] = str(q["chemsys"]).strip()
    if q.get("material_ids"):
        mids = q["material_ids"]
        params["material_ids"] = ",".join(mids) if isinstance(mids, (list, tuple)) else str(mids)

    url = f"{MP_API_BASE}/materials/summary/?{urllib.parse.urlencode(params)}"
    payload = _http_get_json(url, api_key=api_key, timeout=timeout)

    hits: list[dict] = []
    for entry in payload.get("data") or []:
        mp_id = str(entry.get("material_id") or "")
        formula = str(entry.get("formula_pretty") or "")
        natoms = entry.get("nsites")
        if natoms is None and isinstance(entry.get("structure"), dict):
            natoms = len(entry["structure"].get("sites") or [])

        sym = entry.get("symmetry") or {}
        meta = {
            "source": "mp_api",
            "energy_above_hull": entry.get("energy_above_hull"),
            "formation_energy_per_atom": entry.get("formation_energy_per_atom"),
            "band_gap": entry.get("band_gap"),
            "spacegroup": sym.get("symbol") if isinstance(sym, dict) else None,
        }
        if isinstance(entry.get("structure"), dict):
            _STRUCT_CACHE[mp_id] = {
                "structure": entry["structure"],
                "formula": formula,
                "meta": meta,
            }
        hits.append({"id": mp_id, "formula": formula, "natoms": natoms, "meta": meta})
    return hits


def fetch(ids, api_key: str | None = None, timeout: float = DEFAULT_TIMEOUT) -> list[tuple[str, object]]:
    """Fetch ASE Atoms objects for Materials Project IDs -> list[(name, Atoms)]."""
    parsed_ids: list[tuple[str, str]] = []
    missing: list[str] = []

    for raw in ids:
        if isinstance(raw, dict):
            mp_id = str(raw["id"])
            formula_hint = str(raw.get("formula") or "")
        else:
            mp_id = str(raw)
            formula_hint = ""
        parsed_ids.append((mp_id, formula_hint))
        if mp_id not in _STRUCT_CACHE:
            missing.append(mp_id)

    if missing:
        key = _resolve_api_key({"api_key": api_key} if api_key else None)
        params = urllib.parse.urlencode(
            {
                "material_ids": ",".join(missing),
                "_fields": "material_id,formula_pretty,structure",
            }
        )
        url = f"{MP_API_BASE}/materials/summary/?{params}"
        payload = _http_get_json(url, api_key=key, timeout=timeout)
        for entry in payload.get("data") or []:
            mp_id = str(entry.get("material_id") or "")
            if mp_id and isinstance(entry.get("structure"), dict):
                _STRUCT_CACHE[mp_id] = {
                    "structure": entry["structure"],
                    "formula": str(entry.get("formula_pretty") or ""),
                    "meta": {"source": "mp_api"},
                }

    out: list[tuple[str, object]] = []
    for mp_id, formula_hint in parsed_ids:
        cached = _STRUCT_CACHE.get(mp_id)
        if not cached or not cached.get("structure"):
            raise KeyError(f"Structure not found in Materials Project response for {mp_id!r}")
        atoms = _mp_structure_to_atoms(cached["structure"])
        formula = cached.get("formula") or formula_hint
        name = f"{formula}_{mp_id}" if formula else mp_id
        out.append((name, atoms))
    return out
