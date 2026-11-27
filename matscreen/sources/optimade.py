"""OPTIMADE online database source (MP, OQMD, Alexandria, JARVIS, COD, NOMAD)."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

SOURCE = {
    "id": "optimade",
    "label": "OPTIMADE (MP, OQMD, Alexandria, JARVIS, COD, NOMAD)",
}

PROVIDERS: dict[str, str] = {
    "mp": "https://optimade.materialsproject.org/v1",
    "oqmd": "https://oqmd.org/optimade/v1",
    "alexandria": "https://alexandria.icams.rub.de/pbe/v1",
    "jarvis": "https://jarvis.nist.gov/optimade/jarvisdft/v1",
    "cod": "https://www.crystallography.net/cod/optimade/v1",
    "nomad": "https://nomad-lab.eu/prod/rae/optimade/v1",
}

DEFAULT_PROVIDER = "mp"
DEFAULT_LIMIT = 20
DEFAULT_TIMEOUT = 15.0

_STRUCT_CACHE: dict[str, dict] = {}


def _resolve_base_url(provider: str | None) -> tuple[str, str]:
    prov = (provider or DEFAULT_PROVIDER).strip()
    if prov.startswith("http://") or prov.startswith("https://"):
        return prov, prov.rstrip("/")
    key = prov.lower()
    if key not in PROVIDERS:
        raise ValueError(
            f"Unknown OPTIMADE provider {provider!r}. Available: {', '.join(sorted(PROVIDERS))}"
        )
    return key, PROVIDERS[key].rstrip("/")


def _parse_elements(raw) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.replace(";", ",").split(",")]
        return [p for p in parts if p]
    return [str(x).strip() for x in raw if str(x).strip()]


def _build_filter(query: dict) -> str:
    if query.get("filter"):
        return str(query["filter"]).strip()

    clauses: list[str] = []
    elements = _parse_elements(query.get("elements"))
    if elements:
        quoted = ",".join(f'"{el}"' for el in elements)
        clauses.append(f"elements HAS ALL {quoted}")

    formula = (query.get("formula") or "").strip()
    if formula:
        clauses.append(f'chemical_formula_reduced="{formula}"')

    nelements = query.get("nelements")
    if nelements is not None and nelements != "":
        clauses.append(f"nelements={int(nelements)}")

    return " AND ".join(clauses)


def _http_get_json(url: str, timeout: float = DEFAULT_TIMEOUT) -> dict:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.api+json, application/json", "User-Agent": "MatScreenStudio/1.0"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"OPTIMADE HTTP {exc.code} from {url}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"OPTIMADE network error for {url}: {exc.reason}") from exc
    except (TimeoutError, OSError) as exc:
        raise RuntimeError(f"OPTIMADE request timed out or failed for {url}: {exc}") from exc

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"OPTIMADE returned invalid JSON from {url}: {exc}") from exc


def _species_map(attrs: dict) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for sp in attrs.get("species") or []:
        name = sp.get("name")
        syms = sp.get("chemical_symbols") or []
        if name and syms:
            mapping[str(name)] = str(syms[0])
    return mapping


def _attrs_to_atoms(attrs: dict):
    from ase import Atoms

    lattice = attrs.get("lattice_vectors")
    positions = attrs.get("cartesian_site_positions")
    site_species = attrs.get("species_at_sites") or []
    if not positions or not site_species:
        raise ValueError("OPTIMADE structure is missing site positions or species_at_sites")

    sp_map = _species_map(attrs)
    symbols = [sp_map.get(str(s), str(s)) for s in site_species]

    dim_types = attrs.get("dimension_types")
    if isinstance(dim_types, (list, tuple)) and len(dim_types) == 3:
        pbc = [bool(d) for d in dim_types]
    else:
        pbc = bool(lattice)

    kwargs: dict = {"symbols": symbols, "positions": positions, "pbc": pbc}
    if lattice:
        kwargs["cell"] = lattice
    return Atoms(**kwargs)


def search(query: dict) -> list[dict]:
    """Search an OPTIMADE provider -> list[{id, formula, natoms, meta}]."""
    q = dict(query or {})
    prov_key, base_url = _resolve_base_url(q.get("provider"))
    limit = int(q.get("limit") or DEFAULT_LIMIT)
    timeout = float(q.get("timeout") or DEFAULT_TIMEOUT)

    params: dict[str, str | int] = {"page_limit": limit}
    flt = _build_filter(q)
    if flt:
        params["filter"] = flt

    url = f"{base_url}/structures?{urllib.parse.urlencode(params)}"
    payload = _http_get_json(url, timeout=timeout)

    hits: list[dict] = []
    for entry in payload.get("data") or []:
        raw_id = str(entry.get("id") or "")
        attrs = entry.get("attributes") or {}
        formula = (
            attrs.get("chemical_formula_reduced")
            or attrs.get("chemical_formula_descriptive")
            or attrs.get("chemical_formula_anonymous")
            or ""
        )
        natoms = attrs.get("nsites")
        if natoms is None and attrs.get("species_at_sites"):
            natoms = len(attrs["species_at_sites"])

        full_id = f"{prov_key}:{raw_id}" if not prov_key.startswith("http") else raw_id
        meta = {
            "source": "optimade",
            "provider": prov_key,
            "base_url": base_url,
            "raw_id": raw_id,
            "formula_descriptive": attrs.get("chemical_formula_descriptive"),
            "nelements": attrs.get("nelements"),
        }
        _STRUCT_CACHE[full_id] = {"attrs": attrs, "meta": meta, "formula": formula}
        _STRUCT_CACHE[raw_id] = _STRUCT_CACHE[full_id]
        hits.append({"id": full_id, "formula": formula, "natoms": natoms, "meta": meta})
    return hits


def _split_id(item_id: str, meta: dict | None = None) -> tuple[str, str, str]:
    if meta and meta.get("base_url") and meta.get("raw_id"):
        return str(meta.get("provider", DEFAULT_PROVIDER)), str(meta["base_url"]), str(meta["raw_id"])
    if ":" in item_id:
        prefix, rest = item_id.split(":", 1)
        if prefix.lower() in PROVIDERS:
            prov_key, base_url = _resolve_base_url(prefix)
            return prov_key, base_url, rest
    prov_key, base_url = _resolve_base_url(DEFAULT_PROVIDER)
    return prov_key, base_url, item_id


def fetch(ids, timeout: float = DEFAULT_TIMEOUT) -> list[tuple[str, object]]:
    """Fetch ASE Atoms objects for OPTIMADE structure IDs -> list[(name, Atoms)]."""
    out: list[tuple[str, object]] = []
    for raw in ids:
        if isinstance(raw, dict):
            item_id = str(raw["id"])
            meta = raw.get("meta") or {}
            formula_hint = raw.get("formula") or ""
        else:
            item_id = str(raw)
            meta = {}
            formula_hint = ""

        cached = _STRUCT_CACHE.get(item_id)
        if cached and cached.get("attrs"):
            attrs = cached["attrs"]
            raw_id = cached["meta"].get("raw_id", item_id)
            formula = cached.get("formula") or formula_hint
        else:
            _, base_url, raw_id = _split_id(item_id, meta=meta)
            url = f"{base_url}/structures/{urllib.parse.quote(raw_id, safe='')}"
            payload = _http_get_json(url, timeout=timeout)
            data = payload.get("data") or {}
            attrs = data.get("attributes") or {}
            formula = (
                attrs.get("chemical_formula_reduced")
                or attrs.get("chemical_formula_descriptive")
                or formula_hint
            )

        atoms = _attrs_to_atoms(attrs)
        name = f"{formula}_{raw_id}" if formula else raw_id
        out.append((name, atoms))
    return out
