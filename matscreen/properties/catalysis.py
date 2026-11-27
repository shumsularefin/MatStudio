"""Surfaces & adsorption (HER/OER) property plugin via pymatgen SlabGenerator + MLIP."""
from __future__ import annotations

from typing import Any

from ..applications import P

PLUGIN = {
    "id": "catalysis",
    "label": "Surfaces & adsorption (HER/OER)",
    "group": "Catalysis",
    "needs": ["relaxed_structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: 0.05 * natoms * (params or {}).get("adsorb_steps", 30) + 15.0,
    "params": {
        "miller_max": P("Max Miller index", 1, 1, 2, 1),
        "vacuum_A": P("Slab vacuum", 10.0, 8.0, 15.0, 1.0, "Å"),
        "adsorb_steps": P("Adsorbate relax steps", 30, 10, 100, 10),
    },
    "outputs": {
        "surface_energy_J_m2": ("Surface energy", "J/m²"),
        "dG_H_eV": ("Hydrogen adsorption free energy ΔG_H*", "eV"),
        "oer_overpotential_V": ("OER overpotential η (Nørskov)", "V"),
        "catalysis_facet": ("Evaluated surface facet", ""),
    },
    "default_in_tiers": ["heavy", "ensemble"],
}

_EV_A2_TO_J_M2 = 16.02176634
_REF_CACHE: dict[str, tuple[float, float]] = {}


def _check_control(control: Any) -> None:
    if control is not None and hasattr(control, "check"):
        control.check()


def _gas_references(calc: Any, cache_key: str, control: Any = None) -> tuple[float, float]:
    """Compute (or return cached) H2 and H2O gas-phase reference energies in a 10 Å box."""
    if cache_key in _REF_CACHE:
        return _REF_CACHE[cache_key]

    from ase.build import molecule
    from ase.optimize import BFGS

    energies = []
    for name in ("H2", "H2O"):
        _check_control(control)
        mol = molecule(name, cell=[10.0, 10.0, 10.0], pbc=True)
        mol.center()
        mol.calc = calc
        BFGS(mol, logfile=None).run(fmax=0.05, steps=30)
        energies.append(float(mol.get_potential_energy()))

    refs = (energies[0], energies[1])
    _REF_CACHE[cache_key] = refs
    return refs


def _generate_slab(at: Any, miller_max: int, vacuum_A: float) -> tuple[Any, tuple[int, int, int], bool]:
    """Generate a low-index (preferably symmetric) slab via pymatgen SlabGenerator."""
    from pymatgen.core.surface import SlabGenerator
    from pymatgen.io.ase import AseAtomsAdaptor

    struct = AseAtomsAdaptor.get_structure(at)
    candidates = [(1, 1, 1), (1, 0, 0), (1, 1, 0), (0, 0, 1), (0, 1, 0)]
    if miller_max >= 2:
        candidates.extend([(2, 1, 1), (2, 1, 0), (2, 0, 1)])
    candidates = [hkl for hkl in candidates if max(abs(x) for x in hkl) <= miller_max]

    fallback = None
    for hkl in candidates:
        try:
            sg = SlabGenerator(
                struct,
                hkl,
                min_slab_size=6.0,
                min_vacuum_size=vacuum_A,
                lll_reduce=True,
                center_slab=True,
                primitive=True,
            )
            slabs = sg.get_slabs()
        except Exception:
            continue
        if not slabs:
            continue
        sym_slabs = [s for s in slabs if s.is_symmetric()]
        if sym_slabs:
            slab = AseAtomsAdaptor.get_atoms(sym_slabs[0])
            return slab, hkl, True
        if fallback is None:
            fallback = (AseAtomsAdaptor.get_atoms(slabs[0]), hkl, False)

    if fallback is not None:
        return fallback
    raise RuntimeError("No valid surface slab could be generated for this structure.")


def _expand_lateral(slab: Any) -> Any:
    """Repeat slab laterally if lattice vectors are < 4.5 Å to reduce adsorbate self-interaction."""
    a, b, _ = slab.cell.lengths()
    nx = 2 if a < 4.5 else 1
    ny = 2 if b < 4.5 else 1
    if (nx > 1 or ny > 1) and len(slab) * nx * ny <= 48:
        return slab.repeat((nx, ny, 1))
    return slab


def _relax_adsorbate(slab: Any, ads_atoms: Any, fix_mask: Any, calc: Any, steps: int, control: Any = None) -> float:
    """Place adsorbate on slab, freeze bottom layers, relax, and return total energy."""
    import numpy as np
    from ase.constraints import FixAtoms
    from ase.optimize import BFGS

    _check_control(control)
    combined = slab.copy() + ads_atoms
    full_mask = np.concatenate([fix_mask, np.zeros(len(ads_atoms), dtype=bool)])
    combined.set_constraint(FixAtoms(mask=full_mask))
    combined.calc = calc
    BFGS(combined, logfile=None).run(fmax=0.05, steps=steps)
    return float(combined.get_potential_energy())


def run(ctx) -> dict:
    """Evaluate surface energy, HER ΔG_H*, and Nørskov OER overpotential on a low-index slab."""
    at = getattr(ctx, "relaxed", None) or getattr(ctx, "atoms", None)
    if at is None or len(at) == 0:
        return {}

    cfg = getattr(ctx, "cfg", None) or {}
    if hasattr(ctx, "vacuum_axis"):
        vac = ctx.vacuum_axis
    elif cfg.get("auto_2d", True):
        from ..mlip import vacuum_axis
        vac = vacuum_axis(at)
    else:
        vac = None
    if vac is not None:
        return {}

    import numpy as np
    from ase import Atoms
    from ase.optimize import BFGS

    params = getattr(ctx, "params", None) or {}
    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0]
    calc = ctx.calc(model_id)
    control = getattr(ctx, "control", None)
    progress = getattr(ctx, "progress", None)
    log = getattr(ctx, "log", None)
    warnings = getattr(ctx, "warnings", None)

    miller_max = int(params.get("miller_max", cfg.get("miller_max", 1)))
    vacuum_A = float(params.get("vacuum_A", cfg.get("vacuum_A", 10.0)))
    adsorb_steps = int(params.get("adsorb_steps", cfg.get("adsorb_steps", 30)))

    stage = f"{model_id} catalysis" if model_id else "catalysis"
    if callable(progress):
        progress(0.05, stage)

    bulk = at.copy()
    bulk.calc = calc
    e_bulk_atom = float(bulk.get_potential_energy()) / len(bulk)

    cache_key = str(model_id or id(calc))
    e_h2, e_h2o = _gas_references(calc, cache_key, control=control)

    slab, hkl, is_sym = _generate_slab(at, miller_max=miller_max, vacuum_A=vacuum_A)
    slab = _expand_lateral(slab)
    facet_str = f"({hkl[0]}{hkl[1]}{hkl[2]})"

    if callable(log):
        name = getattr(ctx, "name", None) or at.get_chemical_formula(mode="reduce", empirical=False)
        log(f"  {name}: {facet_str} slab ({len(slab)} atoms) for HER/OER")

    _check_control(control)
    slab.calc = calc
    BFGS(slab, logfile=None).run(fmax=0.05, steps=adsorb_steps)
    e_slab = float(slab.get_potential_energy())

    area = float(np.linalg.norm(np.cross(slab.cell[0], slab.cell[1])))
    gamma = ((e_slab - len(slab) * e_bulk_atom) / (2.0 * area) * _EV_A2_TO_J_M2) if area > 0 else 0.0

    if callable(progress):
        progress(0.30, stage)

    z = slab.positions[:, 2]
    top_pos = slab.positions[int(np.argmax(z))]
    z_min, z_max = float(z.min()), float(z.max())
    fix_mask = z < (z_min + 0.5 * (z_max - z_min))

    e_h = _relax_adsorbate(
        slab,
        Atoms("H", positions=[top_pos + np.array([0.0, 0.0, 1.55])]),
        fix_mask,
        calc,
        adsorb_steps,
        control=control,
    )
    dE_H = e_h - e_slab - 0.5 * e_h2
    dG_H = dE_H + 0.24

    if callable(progress):
        progress(0.55, stage)

    e_oh = _relax_adsorbate(
        slab,
        Atoms("OH", positions=[top_pos + np.array([0.0, 0.0, 1.85]), top_pos + np.array([0.0, 0.0, 2.82])]),
        fix_mask,
        calc,
        adsorb_steps,
        control=control,
    )
    dE_OH = e_oh - e_slab - (e_h2o - 0.5 * e_h2)
    dG_OH = dE_OH + 0.35

    if callable(progress):
        progress(0.80, stage)

    e_o = _relax_adsorbate(
        slab,
        Atoms("O", positions=[top_pos + np.array([0.0, 0.0, 1.75])]),
        fix_mask,
        calc,
        adsorb_steps,
        control=control,
    )
    dE_O = e_o - e_slab - (e_h2o - e_h2)
    dG_O = dE_O + 0.05

    # Nørskov universal scaling relation: ΔG_OOH* = ΔG_OH* + 3.20 eV (Man et al., ChemCatChem 2011)
    dG_OOH = dG_OH + 3.20
    dG_steps = (dG_OH, dG_O - dG_OH, dG_OOH - dG_O, 4.92 - dG_OOH)
    oer_eta = max(dG_steps) - 1.23

    if callable(progress):
        progress(1.0, stage)

    if isinstance(warnings, list):
        warnings.append(
            f"{model_id or 'MLIP'}: slab/adsorption energies (ΔG_H*, OER η) are approximate MLIP estimates without solvation or DFT."
        )
        if not is_sym:
            warnings.append(
                f"{model_id or 'MLIP'}: {facet_str} slab is non-symmetric; surface energy may include dipole error."
            )

    return {
        "surface_energy_J_m2": round(float(gamma), 4),
        "dG_H_eV": round(float(dG_H), 4),
        "oer_overpotential_V": round(float(oer_eta), 4),
        "catalysis_facet": facet_str,
    }
