"""Point defects (neutral vacancy formation energy) property plugin (§2.1)."""
from __future__ import annotations

import math
from pathlib import Path

from ..applications import P

PLUGIN = {
    "id": "defects",
    "label": "Point defects (vacancy formation)",
    "group": "Stability",
    "needs": ["relaxed_structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: (
        0.02 * min(32, max(1, int(natoms)) * 4) * min((params or {}).get("steps", 30), 100) + 4.0
    ),
    "params": {
        "supercell_min_A": P("Min supercell size", 6.0, 4.0, 12.0, 1.0, "Å"),
        "relax_defect": P("Relax defect cell (1 = yes)", 1, 0, 1, 1),
        "steps": P("Max defect relax steps", 30, 10, 100, 10),
    },
    "outputs": {
        "min_E_vac_eV": ("Lowest neutral vacancy energy", "eV"),
        "O_vac_eV": ("Oxygen vacancy energy", "eV"),
        "reducibility_index": ("Oxide reducibility index", ""),
        "E_vac_by_species": ("Vacancy energy by element", "eV"),
    },
    "default_in_tiers": ["heavy", "ensemble"],
}


def _resolve_vac(ctx, atoms, cfg: dict) -> int | None:
    if hasattr(ctx, "vacuum_axis"):
        return ctx.vacuum_axis
    if cfg.get("auto_2d", True):
        from ..mlip import vacuum_axis
        return vacuum_axis(atoms)
    return None


def _build_supercell(atoms, min_len_A: float, max_atoms: int = 32, vac_axis: int | None = None):
    """Build a compact supercell >= ``min_len_A`` Å (or 2x2x2), capped at <= ``max_atoms``."""
    lengths = list(atoms.cell.lengths())
    n: list[int] = []
    for i, length in enumerate(lengths):
        if vac_axis is not None and i == vac_axis:
            n.append(1)
        else:
            rep = max(1, math.ceil(min_len_A / max(float(length), 1e-3)))
            if length < min_len_A:
                rep = max(2, rep)
            n.append(rep)

    nat = len(atoms)
    while nat * n[0] * n[1] * n[2] > max_atoms and max(n) > 1:
        idx = max((i for i in range(3) if n[i] > 1), key=lambda i: n[i] * lengths[i])
        n[idx] -= 1
    return atoms.repeat(tuple(n)), tuple(n)


def _get_chemical_potentials(elements: list[str], calc, model_id: str, refs_dir: Path | None) -> dict[str, float]:
    """Return raw MLIP per-atom reference energy (mu) for each element via the shared refs cache."""
    from .formation_energy import (
        _cache_path,
        _compute_and_cache_element,
        _load_cache,
        _save_cache,
    )

    path = _cache_path(model_id, refs_dir)
    cache = _load_cache(path, model_id)
    dirty = False
    mu: dict[str, float] = {}
    for el in elements:
        rec = cache["elements"].get(el)
        if rec is None or "e_raw_per_atom" not in rec:
            rec = _compute_and_cache_element(el, calc, relax_refs=True)
            cache["elements"][el] = rec
            dirty = True
        mu[el] = float(rec["e_raw_per_atom"])
    if dirty:
        _save_cache(path, cache)
    return mu


def _reducibility_index(o_vac_eV: float | None) -> float | None:
    """Map oxygen vacancy formation energy (eV) to a [0, 1] reducibility index (higher = more reducible)."""
    if o_vac_eV is None:
        return None
    return round(max(0.0, min(1.0, 1.0 - float(o_vac_eV) / 6.0)), 3)


def _enumerate_vacancy_sites(supercell, ordered_els: list[str]) -> tuple[list[tuple[str, int]], str]:
    """Enumerate symmetry-inequivalent vacancy sites per species using VacancyGenerator when available."""
    symbols = supercell.get_chemical_symbols()
    try:
        from pymatgen.analysis.defects.generators import VacancyGenerator
        from pymatgen.io.ase import AseAtomsAdaptor

        st = AseAtomsAdaptor.get_structure(supercell)
        gen = VacancyGenerator()
        by_el: dict[str, list[int]] = {el: [] for el in ordered_els}
        seen_idx: set[int] = set()
        for vac in gen.generate(st):
            el = vac.site.specie.symbol
            idx = getattr(vac, "defect_site_index", None)
            if idx is None:
                continue
            idx_int = int(idx)
            if not (0 <= idx_int < len(symbols)) or symbols[idx_int] != el:
                continue
            if idx_int not in seen_idx and el in by_el:
                seen_idx.add(idx_int)
                by_el[el].append(idx_int)

        sites: list[tuple[str, int]] = []
        for el in ordered_els:
            el_sites = by_el.get(el) or [symbols.index(el)]
            for idx_int in el_sites:
                sites.append((el, idx_int))
        if sites:
            return sites, "pymatgen.analysis.defects.VacancyGenerator"
    except Exception:
        pass

    return [(el, symbols.index(el)) for el in ordered_els], "species-first-site-fallback"


def run(ctx) -> dict:
    """Compute neutral vacancy formation energies across symmetry-inequivalent sites per element."""
    atoms = getattr(ctx, "relaxed", None)
    if atoms is None:
        atoms = getattr(ctx, "atoms", None)
    if atoms is None:
        return {}

    from ..mlip import relax as mlip_relax

    cfg = getattr(ctx, "cfg", None) or {}
    params = getattr(ctx, "params", None) or {}
    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0] or "default"
    calc = ctx.calc(model_id)

    supercell_min_A = float(params.get("supercell_min_A", 6.0))
    relax_defect = bool(params.get("relax_defect", 1))
    steps = int(params.get("steps", 30))
    refs_dir = Path(cfg["refs_dir"]) if cfg.get("refs_dir") else None
    vac_axis = _resolve_vac(ctx, atoms, cfg)

    progress = getattr(ctx, "progress", None)
    control = getattr(ctx, "control", None)
    stage = f"{model_id} defects" if model_id else "defects"
    if callable(progress):
        progress(0.05, stage)

    supercell, _ = _build_supercell(atoms, min_len_A=supercell_min_A, max_atoms=32, vac_axis=vac_axis)
    sc_eval = supercell.copy()
    sc_eval.calc = calc
    e_pristine = float(sc_eval.get_potential_energy())

    symbols = supercell.get_chemical_symbols()
    unique_els = sorted(set(symbols))
    if "O" in unique_els:
        ordered_els = ["O"] + [el for el in unique_els if el != "O"]
    else:
        ordered_els = unique_els

    mu_map = _get_chemical_potentials(ordered_els, calc, str(model_id), refs_dir)
    sites, defect_source = _enumerate_vacancy_sites(supercell, ordered_els)

    e_vac_by_species: dict[str, float] = {}
    n_sites = max(1, len(sites))
    for i, (el, site_idx) in enumerate(sites):
        if control:
            control.check()
        defect = supercell.copy()
        del defect[site_idx]

        if relax_defect:
            r = mlip_relax(
                defect,
                calc,
                fmax=0.05,
                steps=steps,
                keep_symmetry=False,
                relax_cell=False,
                control=control,
                label=f"{stage}:{el}",
            )
            e_defect = float(r["energy"])
        else:
            defect.calc = calc
            e_defect = float(defect.get_potential_energy())

        e_vac = round(float(e_defect - e_pristine + mu_map[el]), 3)
        if el not in e_vac_by_species or e_vac < e_vac_by_species[el]:
            e_vac_by_species[el] = e_vac
        if callable(progress):
            progress(0.15 + 0.85 * ((i + 1) / n_sites), stage)

    min_e_vac = round(min(e_vac_by_species.values()), 3) if e_vac_by_species else None
    o_vac = e_vac_by_species.get("O")
    red_idx = _reducibility_index(o_vac)

    warnings = getattr(ctx, "warnings", None)
    if isinstance(warnings, list):
        warnings.append(
            "Vacancy formation energies are neutral MLIP estimates "
            "(compact supercell, not DFT-accurate)"
        )

    return {
        "min_E_vac_eV": min_e_vac,
        "O_vac_eV": o_vac,
        "reducibility_index": red_idx,
        "E_vac_by_species": e_vac_by_species,
        "n_inequivalent_vacancies": len(sites),
        "defect_source": defect_source,
    }
