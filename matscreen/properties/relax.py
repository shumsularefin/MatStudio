"""Structure relaxation property plugin (positions + cell via mlip.relax)."""
from __future__ import annotations

from pathlib import Path

from ..applications import P

PLUGIN = {
    "id": "relax",
    "label": "Structure relaxation (positions + cell)",
    "group": "Structure",
    "needs": ["structure"],
    "after": [],
    "cost": lambda natoms, params: 0.016 * natoms * min((params or {}).get("steps", 60), 60) + 6.0,
    "params": {
        "fmax": P("Force tolerance", 0.02, 0.001, 0.2, 0.005, "eV/Å"),
        "steps": P("Max steps", 500, 10, 2000, 50),
        "keep_symmetry": P("Keep symmetry (1 = yes)", 1, 0, 1, 1),
        "relax_cell": P("Relax cell (1 = yes)", 1, 0, 1, 1),
    },
    "outputs": {
        "E_atom": ("Energy per atom", "eV/atom"),
        "converged": ("Relaxation converged", ""),
        "steps": ("Relaxation steps", ""),
        "fmax": ("Residual max force", "eV/Å"),
        "pressure_GPa": ("Hydrostatic pressure", "GPa"),
        "relax_time_s": ("Relaxation wall time", "s"),
        "a": ("Lattice parameter a", "Å"),
        "b": ("Lattice parameter b", "Å"),
        "c": ("Lattice parameter c", "Å"),
        "alpha": ("Lattice angle alpha", "deg"),
        "beta": ("Lattice angle beta", "deg"),
        "gamma": ("Lattice angle gamma", "deg"),
        "V_atom": ("Volume per atom", "Å³/atom"),
        "density": ("Mass density", "g/cm³"),
        "spacegroup": ("Space group", ""),
        "sg_number": ("Space group number", ""),
        "cif": ("Relaxed CIF path", ""),
    },
    "default_in_tiers": ["small", "medium", "heavy", "ensemble"],
}


def flatten_atoms_info(prefix: str, at) -> dict:
    """Extract conventional cell parameters, volume/atom, density, and space group."""
    from ..mlip import density, space_group, standard_cell, vacuum_axis

    sg = space_group(at)
    # Report conventional standard cell for 3D bulk; keep input cell for slabs with vacuum.
    std = at if vacuum_axis(at) is not None else standard_cell(at)
    a, b, c = std.cell.lengths()
    al, be, ga = std.cell.angles()
    return {
        f"{prefix}a": round(float(a), 4),
        f"{prefix}b": round(float(b), 4),
        f"{prefix}c": round(float(c), 4),
        f"{prefix}alpha": round(float(al), 2),
        f"{prefix}beta": round(float(be), 2),
        f"{prefix}gamma": round(float(ga), 2),
        f"{prefix}V_atom": round(float(at.get_volume() / len(at)), 4),
        f"{prefix}density": round(density(at), 4),
        f"{prefix}spacegroup": sg[0],
        f"{prefix}sg_number": sg[1],
    }


def _resolve_vac(ctx, atoms, cfg):
    if hasattr(ctx, "vacuum_axis"):
        return ctx.vacuum_axis
    if cfg.get("auto_2d", True):
        from ..mlip import vacuum_axis
        return vacuum_axis(atoms)
    return None


def run(ctx) -> dict:
    """Relax structure positions and cell using the active MLIP calculator."""
    atoms = getattr(ctx, "atoms", None)
    if atoms is None:
        return {}

    from ..mlip import relax as mlip_relax
    from ..models import all_models
    from ..export import write_struct

    cfg = getattr(ctx, "cfg", None) or {}
    params = getattr(ctx, "params", None) or {}
    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0]
    calc = ctx.calc(model_id)

    fmax = float(params.get("fmax", cfg.get("fmax", 0.02)))
    steps = int(params.get("steps", cfg.get("steps", 500)))
    optimizer = cfg.get("optimizer", "BFGS")
    keep_symmetry = bool(params.get("keep_symmetry", cfg.get("keep_symmetry", True)))
    relax_cell = bool(params.get("relax_cell", cfg.get("relax_cell", True)))
    vac = _resolve_vac(ctx, atoms, cfg)

    name = getattr(ctx, "name", None) or atoms.get_chemical_formula(mode="reduce", empirical=False)
    model_label = all_models().get(model_id, {}).get("label", model_id or "MLIP")
    log = getattr(ctx, "log", None)
    if callable(log):
        log(f"  {name}: {model_label} relaxation ({len(atoms)} atoms)")

    progress = getattr(ctx, "progress", None)
    on_opt = getattr(ctx, "on_opt", None)
    stage = f"{model_id} relax" if model_id else "relax"

    def cb(lbl, step, fm, energy):
        if callable(progress):
            progress(min(0.95, step / 60), stage)
        if callable(on_opt):
            on_opt(lbl, step, fm, energy, stage=stage)

    r = mlip_relax(
        atoms,
        calc,
        fmax=fmax,
        steps=steps,
        optimizer=optimizer,
        keep_symmetry=keep_symmetry,
        relax_cell=relax_cell,
        vacuum_ax=vac,
        control=getattr(ctx, "control", None),
        callback=cb,
        label=str(model_id or "relax"),
    )
    at = r["atoms"]
    ctx.relaxed = at

    res = {
        "E_atom": round(r["energy"] / len(at), 5),
        "converged": r["converged"],
        "steps": r["steps"],
        "fmax": round(r["fmax"], 5),
        "pressure_GPa": round(r["pressure_GPa"], 3),
        "relax_time_s": round(r["time_s"], 2),
    }
    res.update(flatten_atoms_info("", at))

    warnings = getattr(ctx, "warnings", None)
    if not r["converged"] and isinstance(warnings, list):
        warnings.append(f"{model_id}: relaxation not converged in {steps} steps (fmax {r['fmax']:.3f} eV/A)")

    out_dir = getattr(ctx, "out_dir", None)
    if out_dir is not None:
        res["cif"] = write_struct(at, Path(out_dir), name, model_id or "relax")
    return res
