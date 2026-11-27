"""Disordered structure ordering property plugin (partial-occupancy -> ordered supercells)."""
from __future__ import annotations

from ..applications import P

PLUGIN = {
    "id": "disorder",
    "label": "Disordered structure ordering",
    "group": "Structure",
    "needs": ["structure"],
    "after": [],
    "cost": lambda natoms, params: 0.2 * natoms * min((params or {}).get("max_orderings", 8), 32) + 1.0,
    "params": {
        "max_orderings": P("Max ordered supercells", 8, 1, 32, 1),
    },
    "outputs": {
        "disorder_E_spread_eV_atom": ("Ordering energy spread", "eV/atom"),
        "n_orderings_tested": ("Orderings evaluated", ""),
        "is_disordered": ("Has partial occupancy", ""),
    },
    "default_in_tiers": ["small", "medium", "heavy", "ensemble"],
}


def _extract_pmg_structure(atoms):
    """Return a pymatgen Structure from ``atoms.info`` if available, else convert ``atoms``."""
    from pymatgen.core import Structure
    from pymatgen.io.ase import AseAtomsAdaptor

    info = getattr(atoms, "info", None) or {}
    for key in ("disordered_structure", "pmg_structure", "structure"):
        val = info.get(key)
        if isinstance(val, Structure):
            return val
        if isinstance(val, dict) and "lattice" in val and "sites" in val:
            return Structure.from_dict(val)
    for key in ("cif_path", "input_file"):
        path = info.get(key)
        if path and str(path).lower().endswith(".cif"):
            try:
                return Structure.from_file(str(path))
            except Exception:
                pass
    return AseAtomsAdaptor.get_structure(atoms)


def _has_oxi_states(struct) -> bool:
    """Return True if all species in ``struct`` carry an oxidation state."""
    for site in struct:
        for sp in site.species:
            if not hasattr(sp, "oxi_state") or sp.oxi_state is None:
                return False
    return True


def _enumerate_orderings(struct, max_orderings: int) -> list:
    """Enumerate up to ``max_orderings`` distinct ordered supercells via pymatgen."""
    from pymatgen.transformations.standard_transformations import OrderDisorderedStructureTransformation

    no_oxi = not _has_oxi_states(struct)
    trafo = OrderDisorderedStructureTransformation(no_oxi_states=no_oxi)

    for sc in ([1, 1, 1], [2, 1, 1], [2, 2, 1], [2, 2, 2]):
        cand = struct if sc == [1, 1, 1] else struct.copy()
        if sc != [1, 1, 1]:
            cand.make_supercell(sc)
        try:
            ranked = trafo.apply_transformation(cand, return_ranked_list=max_orderings)
        except ValueError:
            continue
        if isinstance(ranked, list) and ranked:
            return [r["structure"] for r in ranked[:max_orderings]]
        if ranked is not None and not isinstance(ranked, list):
            return [ranked]
    raise ValueError("Could not find a commensurate supercell to order disordered structure")


def run(ctx) -> dict:
    """Check for partial occupancies; if disordered, evaluate ordered supercells with MLIP."""
    atoms = getattr(ctx, "atoms", None)
    if atoms is None:
        return {}

    from pymatgen.io.ase import AseAtomsAdaptor

    struct = _extract_pmg_structure(atoms)
    info = getattr(atoms, "info", None) or {}
    is_disordered = (not struct.is_ordered) or bool(info.get("is_disordered", False))
    if not is_disordered or struct.is_ordered:
        return {
            "is_disordered": False,
            "n_orderings_tested": 0,
        }

    cfg = getattr(ctx, "cfg", None) or {}
    params = getattr(ctx, "params", None) or {}
    max_orderings = max(1, int(params.get("max_orderings", cfg.get("max_orderings", 8))))

    ordered_structs = _enumerate_orderings(struct, max_orderings)
    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0]
    calc = ctx.calc(model_id)

    log = getattr(ctx, "log", None)
    progress = getattr(ctx, "progress", None)
    name = getattr(ctx, "name", None) or struct.composition.reduced_formula
    if callable(log):
        log(f"  {name}: disordered structure, evaluating {len(ordered_structs)} ordered supercells")

    candidates = []
    energies_per_atom = []
    n_total = len(ordered_structs)
    for idx, s_ord in enumerate(ordered_structs):
        cand_atoms = AseAtomsAdaptor.get_atoms(s_ord)
        cand_atoms.calc = calc
        e_tot = float(cand_atoms.get_potential_energy())
        energies_per_atom.append(e_tot / len(cand_atoms))
        candidates.append(cand_atoms)
        if callable(progress):
            progress((idx + 1) / n_total, f"disorder {idx + 1}/{n_total}")

    best_idx = min(range(n_total), key=lambda i: energies_per_atom[i])
    best_atoms = candidates[best_idx]
    ctx.atoms = best_atoms
    ctx.relaxed = best_atoms

    spread = max(energies_per_atom) - min(energies_per_atom)
    warnings = getattr(ctx, "warnings", None)
    if isinstance(warnings, list):
        warnings.append(
            f"disordered structure: evaluated {n_total} ordered supercells "
            f"(energy spread {spread:.4f} eV/atom)"
        )

    return {
        "is_disordered": True,
        "n_orderings_tested": n_total,
        "disorder_E_spread_eV_atom": round(float(spread), 6),
    }
