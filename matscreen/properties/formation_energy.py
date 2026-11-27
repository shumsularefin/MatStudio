"""Formation energy and energy above hull plugin (MLIP-referenced + MP2020)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..applications import P

PLUGIN = {
    "id": "formation_energy",
    "label": "Formation energy & hull",
    "group": "Stability",
    "needs": ["relaxed_structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: 2.0 + 0.1 * natoms,
    "params": {
        "relax_refs": P("Relax missing reference phases (1 = yes)", 1, 0, 1, 1),
        "use_mp2020": P("Apply MP2020 anion corrections (1 = yes)", 1, 0, 1, 1),
    },
    "outputs": {
        "Ef_eV_atom": ("Formation energy", "eV/atom"),
        "E_hull_eV_atom": ("Energy above hull", "eV/atom"),
        "decomposes_to": ("Competing phases", ""),
    },
    "default_in_tiers": ["medium", "heavy", "ensemble"],
}

_DIATOMIC_GASES = {"H", "N", "O", "F", "Cl"}
_NOBLE_GASES = {"He", "Ne", "Ar", "Kr", "Xe", "Rn"}

# Offline prototype competing phases: (key, elements_set, spacegroup, lattice_fn_args, species, coords)
# lattice_fn_args: ("cubic", a) | ("tetragonal", a, c) | ("hexagonal", a, c) | ("monoclinic", a, b, c, beta)
_KNOWN_PROTOTYPES: list[tuple[str, tuple[str, ...], str, tuple, list[str], list[list[float]]]] = [
    ("SrO_Fm-3m", ("Sr", "O"), "Fm-3m", ("cubic", 5.16), ["Sr", "O"], [[0.0, 0.0, 0.0], [0.5, 0.5, 0.5]]),
    ("TiO2_P42mnm", ("Ti", "O"), "P4_2/mnm", ("tetragonal", 4.59, 2.96), ["Ti", "O"], [[0.0, 0.0, 0.0], [0.305, 0.305, 0.0]]),
    ("CuO_C2c", ("Cu", "O"), "C2/c", ("monoclinic", 4.69, 3.42, 5.13, 99.5), ["Cu", "O"], [[0.25, 0.25, 0.0], [0.0, 0.418, 0.25]]),
    ("Cu2O_Pn-3m", ("Cu", "O"), "Pn-3m", ("cubic", 4.27), ["Cu", "O"], [[0.0, 0.0, 0.0], [0.25, 0.25, 0.25]]),
    ("Nd2O3_P-3m1", ("Nd", "O"), "P-3m1", ("hexagonal", 3.83, 6.00), ["Nd", "O", "O"], [[1 / 3, 2 / 3, 0.245], [1 / 3, 2 / 3, 0.645], [0.0, 0.0, 0.0]]),
    ("Nd2CuO4_I4mmm", ("Nd", "Cu", "O"), "I4/mmm", ("tetragonal", 3.94, 12.15), ["Nd", "Cu", "O", "O"], [[0.0, 0.0, 0.351], [0.0, 0.0, 0.0], [0.0, 0.5, 0.0], [0.0, 0.5, 0.25]]),
    ("CaO_Fm-3m", ("Ca", "O"), "Fm-3m", ("cubic", 4.81), ["Ca", "O"], [[0.0, 0.0, 0.0], [0.5, 0.5, 0.5]]),
    ("MgO_Fm-3m", ("Mg", "O"), "Fm-3m", ("cubic", 4.21), ["Mg", "O"], [[0.0, 0.0, 0.0], [0.5, 0.5, 0.5]]),
    ("BaO_Fm-3m", ("Ba", "O"), "Fm-3m", ("cubic", 5.54), ["Ba", "O"], [[0.0, 0.0, 0.0], [0.5, 0.5, 0.5]]),
    ("Al2O3_R-3c", ("Al", "O"), "R-3c", ("hexagonal", 4.76, 12.99), ["Al", "O"], [[0.0, 0.0, 0.352], [0.306, 0.0, 0.25]]),
    ("SiO2_P3221", ("Si", "O"), "P3_221", ("hexagonal", 4.91, 5.41), ["Si", "O"], [[0.470, 0.0, 0.0], [0.413, 0.267, 0.119]]),
    ("Fe2O3_R-3c", ("Fe", "O"), "R-3c", ("hexagonal", 5.04, 13.75), ["Fe", "O"], [[0.0, 0.0, 0.355], [0.306, 0.0, 0.25]]),
    ("ZnO_P63mc", ("Zn", "O"), "P6_3mc", ("hexagonal", 3.25, 5.21), ["Zn", "O"], [[1 / 3, 2 / 3, 0.0], [1 / 3, 2 / 3, 0.382]]),
    ("WO3_P21c", ("W", "O"), "P2_1/c", ("monoclinic", 7.30, 7.54, 7.69, 90.9), ["W", "O", "O", "O"], [[0.25, 0.03, 0.28], [0.0, 0.03, 0.28], [0.25, 0.28, 0.28], [0.25, 0.03, 0.03]]),
    ("MoS2_P63mmc", ("Mo", "S"), "P6_3/mmc", ("hexagonal", 3.16, 12.29), ["Mo", "S"], [[1 / 3, 2 / 3, 0.25], [1 / 3, 2 / 3, 0.621]]),
    ("WS2_P63mmc", ("W", "S"), "P6_3/mmc", ("hexagonal", 3.15, 12.32), ["W", "S"], [[1 / 3, 2 / 3, 0.25], [1 / 3, 2 / 3, 0.622]]),
]


def _default_refs_dir() -> Path:
    return Path.home() / ".matscreen" / "refs"


def _cache_path(model_id: str, refs_dir: Path | None = None) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(model_id or "default")).strip("_") or "default"
    return (refs_dir or _default_refs_dir()) / f"{safe}.json"


def _load_cache(path: Path, model_id: str) -> dict[str, Any]:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("model_id", model_id)
                data.setdefault("elements", {})
                data.setdefault("phases", {})
                return data
        except Exception:
            pass
    return {"model_id": model_id, "elements": {}, "phases": {}}


def _save_cache(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


def _apply_mp2020(structure, raw_energy: float) -> float:
    """Apply pymatgen MaterialsProject2020Compatibility anion/GGA corrections."""
    from pymatgen.entries.compatibility import MaterialsProject2020Compatibility
    from pymatgen.entries.computed_entries import ComputedStructureEntry

    entry = ComputedStructureEntry(structure, float(raw_energy), parameters={"run_type": "GGA"})
    compat = MaterialsProject2020Compatibility(check_potcar=False)
    processed = compat.process_entries([entry], clean=True, on_error="ignore")
    if processed:
        return float(processed[0].energy)
    return float(raw_energy)


def _eval_atoms_energy(atoms, calc, relax_ref: bool, relax_cell: bool, keep_symmetry: bool) -> tuple[Any, float]:
    """Evaluate (optionally relaxing) an ASE Atoms object with the active calculator."""
    if relax_ref:
        from ..mlip import relax as mlip_relax

        r = mlip_relax(
            atoms,
            calc,
            fmax=0.05,
            steps=30,
            keep_symmetry=keep_symmetry,
            relax_cell=relax_cell,
        )
        return r["atoms"], float(r["energy"])

    at = atoms.copy()
    at.calc = calc
    return at, float(at.get_potential_energy())


def _build_element_atoms(symbol: str) -> tuple[Any, bool, bool]:
    """Return (ASE Atoms, relax_cell, keep_symmetry) for an elemental reference."""
    import ase.build
    from ase import Atoms

    if symbol in _DIATOMIC_GASES:
        at = ase.build.molecule(f"{symbol}2")
        at.center(vacuum=6.0)
        at.pbc = True
        return at, False, False

    if symbol in _NOBLE_GASES:
        at = Atoms(symbol, positions=[[6.0, 6.0, 6.0]], cell=[12.0, 12.0, 12.0], pbc=True)
        return at, False, False

    try:
        at = ase.build.bulk(symbol)
        return at, True, True
    except Exception:
        from pymatgen.core import Element

        rad = float(Element(symbol).atomic_radius or 1.4)
        a = max(2.8, 2.0 * (2.0 ** 0.5) * rad)
        at = ase.build.bulk(symbol, crystalstructure="fcc", a=a)
        return at, True, True


def _build_prototype_atoms(spec: tuple[str, tuple[str, ...], str, tuple, list[str], list[list[float]]]):
    """Construct ASE Atoms from an offline prototype specification."""
    from pymatgen.core import Lattice, Structure
    from pymatgen.io.ase import AseAtomsAdaptor

    _, _, sg, lat_args, species, coords = spec
    kind = lat_args[0]
    if kind == "cubic":
        lat = Lattice.cubic(lat_args[1])
    elif kind == "tetragonal":
        lat = Lattice.tetragonal(lat_args[1], lat_args[2])
    elif kind == "hexagonal":
        lat = Lattice.hexagonal(lat_args[1], lat_args[2])
    elif kind == "monoclinic":
        lat = Lattice.monoclinic(lat_args[1], lat_args[2], lat_args[3], lat_args[4])
    else:
        raise ValueError(f"Unsupported lattice kind: {kind}")

    st = Structure.from_spacegroup(sg, lat, species, coords)
    return AseAtomsAdaptor.get_atoms(st)


def _compute_and_cache_element(symbol: str, calc, relax_refs: bool) -> dict[str, Any]:
    from pymatgen.io.ase import AseAtomsAdaptor

    at0, relax_cell, keep_sym = _build_element_atoms(symbol)
    do_relax = relax_refs and (symbol not in _NOBLE_GASES)
    at, raw_e = _eval_atoms_energy(at0, calc, do_relax, relax_cell, keep_sym)
    st = AseAtomsAdaptor.get_structure(at)
    corr_e = _apply_mp2020(st, raw_e)
    n = len(at)
    return {
        "formula": symbol,
        "natoms": n,
        "e_raw_per_atom": raw_e / n,
        "e_corr_per_atom": corr_e / n,
    }


def _compute_and_cache_phase(spec, calc, relax_refs: bool) -> dict[str, Any]:
    from pymatgen.io.ase import AseAtomsAdaptor

    at0 = _build_prototype_atoms(spec)
    at, raw_e = _eval_atoms_energy(at0, calc, relax_refs, relax_cell=True, keep_symmetry=True)
    st = AseAtomsAdaptor.get_structure(at)
    corr_e = _apply_mp2020(st, raw_e)
    n = len(at)
    comp_dict = {str(el): float(amt) for el, amt in st.composition.as_dict().items()}
    return {
        "formula": st.composition.reduced_formula,
        "composition": comp_dict,
        "natoms": n,
        "e_raw_per_atom": raw_e / n,
        "e_corr_per_atom": corr_e / n,
    }


def _ensure_references(
    elements: set[str],
    calc,
    model_id: str,
    relax_refs: bool,
    refs_dir: Path | None = None,
) -> dict[str, Any]:
    """Load or compute+cache elemental and competing-phase references for `elements`."""
    path = _cache_path(model_id, refs_dir)
    cache = _load_cache(path, model_id)
    dirty = False

    for el in sorted(elements):
        if el not in cache["elements"]:
            cache["elements"][el] = _compute_and_cache_element(el, calc, relax_refs)
            dirty = True

    for spec in _KNOWN_PROTOTYPES:
        key, phase_els = spec[0], set(spec[1])
        if phase_els.issubset(elements) and key not in cache["phases"]:
            try:
                cache["phases"][key] = _compute_and_cache_phase(spec, calc, relax_refs)
                dirty = True
            except Exception:
                continue

    if dirty:
        _save_cache(path, cache)
    return cache


def _format_decomp(decomp: dict[Any, float], target_formula: str, e_hull: float) -> str:
    if e_hull <= 1e-6 or len(decomp) == 1:
        only_formula = next(iter(decomp)).composition.reduced_formula
        if only_formula == target_formula:
            return target_formula
    parts = [
        f"{frac:.2f} {entry.composition.reduced_formula}" if len(decomp) > 1 else entry.composition.reduced_formula
        for entry, frac in sorted(decomp.items(), key=lambda kv: -kv[1])
    ]
    return " + ".join(parts)


def run(ctx) -> dict:
    """Compute MLIP-referenced formation energy (Ef) and energy above hull (E_hull)."""
    atoms = getattr(ctx, "relaxed", None)
    if atoms is None:
        atoms = getattr(ctx, "atoms", None)
    if atoms is None:
        return {}

    from pymatgen.analysis.phase_diagram import PDEntry, PhaseDiagram
    from pymatgen.core import Composition
    from pymatgen.io.ase import AseAtomsAdaptor

    cfg = getattr(ctx, "cfg", None) or {}
    params = getattr(ctx, "params", None) or {}
    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0] or "default"
    calc = ctx.calc(model_id)

    relax_refs = bool(params.get("relax_refs", True))
    use_mp2020 = bool(params.get("use_mp2020", True))
    refs_dir = Path(cfg["refs_dir"]) if cfg.get("refs_dir") else None

    progress = getattr(ctx, "progress", None)
    if callable(progress):
        progress(0.1, "building phase references")

    st = AseAtomsAdaptor.get_structure(atoms)
    elements = {el.symbol for el in st.composition.elements}
    cache = _ensure_references(elements, calc, str(model_id), relax_refs, refs_dir=refs_dir)

    if callable(progress):
        progress(0.7, "evaluating phase diagram")

    at_eval = atoms.copy()
    at_eval.calc = calc
    raw_energy = float(at_eval.get_potential_energy())
    target_energy = _apply_mp2020(st, raw_energy) if use_mp2020 else raw_energy
    target_entry = PDEntry(st.composition, target_energy)

    energy_key = "e_corr_per_atom" if use_mp2020 else "e_raw_per_atom"
    pd_entries: list[PDEntry] = [target_entry]

    for el in sorted(elements):
        rec = cache["elements"][el]
        pd_entries.append(PDEntry(Composition(el), float(rec[energy_key])))

    for rec in cache["phases"].values():
        comp = Composition(rec["composition"])
        if {e.symbol for e in comp.elements}.issubset(elements):
            pd_entries.append(PDEntry(comp, float(rec[energy_key]) * comp.num_atoms))

    pd = PhaseDiagram(pd_entries)
    ef = float(pd.get_form_energy_per_atom(target_entry))
    decomp, raw_hull = pd.get_decomp_and_e_above_hull(target_entry, allow_negative=True)
    e_hull = max(0.0, float(raw_hull))
    decomp_str = _format_decomp(decomp, st.composition.reduced_formula, e_hull)

    warnings = getattr(ctx, "warnings", None)
    if isinstance(warnings, list):
        warnings.append(
            "Ef and E_hull are MLIP-referenced (approximate, not DFT-accurate; "
            "competing phases use local cached prototypes)"
        )

    if callable(progress):
        progress(1.0, "done")

    return {
        "Ef_eV_atom": round(ef, 4),
        "E_hull_eV_atom": round(e_hull, 4),
        "decomposes_to": decomp_str,
    }
