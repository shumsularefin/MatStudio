"""Symmetry-breaking rattle test plugin (local-minimum check via mlip.rattle_test)."""
from __future__ import annotations

from pathlib import Path

from ..applications import P

PLUGIN = {
    "id": "rattle",
    "label": "Symmetry-breaking rattle test",
    "group": "Stability",
    "needs": ["relaxed_structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: 0.016 * natoms * min((params or {}).get("steps", 60), 60) * 1.5,
    "params": {
        "fmax": P("Force tolerance", 0.02, 0.005, 0.1, 0.005, "eV/Å"),
        "steps": P("Max steps", 600, 50, 2000, 50),
        "seed": P("Random rattle seed", 1, 0, 100, 1),
    },
    "outputs": {
        "rattle_sg_before": ("Space group before rattle", ""),
        "rattle_sg_after": ("Space group after rattle", ""),
        "rattle_dE_meV_atom": ("Energy change after rattle", "meV/atom"),
        "rattle_stable": ("Symmetry-breaking stable", ""),
    },
    "default_in_tiers": ["heavy", "ensemble"],
}


def run(ctx) -> dict:
    """Shake the relaxed structure slightly and re-relax without symmetry lock."""
    at = getattr(ctx, "relaxed", None) or getattr(ctx, "atoms", None)
    if at is None:
        return {}

    from ..mlip import rattle_test as mlip_rattle
    from ..export import write_struct

    cfg = getattr(ctx, "cfg", None) or {}
    params = getattr(ctx, "params", None) or {}
    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0]
    calc = ctx.calc(model_id)

    if hasattr(ctx, "vacuum_axis"):
        vac = ctx.vacuum_axis
    elif cfg.get("auto_2d", True):
        from ..mlip import vacuum_axis
        vac = vacuum_axis(at)
    else:
        vac = None

    fmax = max(float(params.get("fmax", cfg.get("fmax", 0.02))), 0.02)
    steps = int(params.get("steps", cfg.get("steps", 600)))
    seed = int(params.get("seed", cfg.get("rattle_seed", 1)))

    progress = getattr(ctx, "progress", None)
    on_opt = getattr(ctx, "on_opt", None)
    stage = f"{model_id} stability test" if model_id else "stability test"

    def cb(lbl, step, fm, energy):
        if callable(progress):
            progress(min(0.95, step / 60), stage)
        if callable(on_opt):
            on_opt(lbl, step, fm, energy, stage=stage)

    rt = mlip_rattle(
        at,
        calc,
        fmax=fmax,
        steps=steps,
        vacuum_ax=vac,
        control=getattr(ctx, "control", None),
        callback=cb,
        seed=seed,
    )
    ra = rt.pop("rattle_atoms")
    if not rt["rattle_stable"]:
        warnings = getattr(ctx, "warnings", None)
        if isinstance(warnings, list):
            warnings.append(
                f"{model_id}: symmetry broke on shaking ({rt['rattle_sg_before']} -> {rt['rattle_sg_after']}, "
                f"dE {rt['rattle_dE_meV_atom']:.1f} meV/atom) - a lower-symmetry structure is preferred"
            )
        out_dir = getattr(ctx, "out_dir", None)
        if out_dir is not None:
            name = getattr(ctx, "name", None) or at.get_chemical_formula(mode="reduce", empirical=False)
            write_struct(ra, Path(out_dir), name, f"{model_id or 'rattle'}_unconstrained")
    return rt
