"""Equation-of-state bulk modulus plugin (Birch-Murnaghan fit via mlip.eos)."""
from __future__ import annotations

from ..applications import P

PLUGIN = {
    "id": "eos",
    "label": "Equation of state (bulk modulus)",
    "group": "Mechanics",
    "needs": ["relaxed_structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: (
        0.016 * natoms * (params or {}).get("eos_points", 7) * (40 if (params or {}).get("eos_relax", False) else 1)
    ),
    "params": {
        "eos_points": P("E-V curve points", 7, 5, 15, 2),
        "eos_strain": P("Max volume strain", 0.06, 0.02, 0.15, 0.01),
        "eos_relax": P("Relax ions at each volume (1 = yes)", 0, 0, 1, 1),
    },
    "outputs": {
        "B_GPa": ("Bulk modulus (Birch-Murnaghan)", "GPa"),
        "eos_points": ("E-V curve data points", "Å³, eV"),
    },
    "default_in_tiers": ["medium", "heavy", "ensemble"],
}


def run(ctx) -> dict:
    """Compute Birch-Murnaghan bulk modulus for a 3D bulk relaxed structure."""
    at = getattr(ctx, "relaxed", None) or getattr(ctx, "atoms", None)
    if at is None:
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

    from ..mlip import eos as mlip_eos

    params = getattr(ctx, "params", None) or {}
    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0]
    calc = ctx.calc(model_id)

    n = int(params.get("eos_points", cfg.get("eos_points", 7)))
    strain = float(params.get("eos_strain", cfg.get("eos_strain", 0.06)))
    relax_ions = bool(params.get("eos_relax", cfg.get("eos_relax", False)))

    progress = getattr(ctx, "progress", None)
    on_opt = getattr(ctx, "on_opt", None)
    stage = f"{model_id} E-V curve" if model_id else "E-V curve"
    if callable(progress):
        progress(0.0, stage)

    def cb(lbl, step, fm, energy):
        if callable(progress):
            progress(min(1.0, step / max(1, n)), stage)
        if callable(on_opt):
            on_opt(lbl, step, fm, energy, stage=stage)

    e = mlip_eos(
        at,
        calc,
        n=n,
        strain=strain,
        relax_ions=relax_ions,
        control=getattr(ctx, "control", None),
        callback=cb,
    )
    res = {
        "B_GPa": round(e["B_GPa"], 2) if e.get("B_GPa") is not None else None,
        "eos_points": e.get("eos_points"),
    }
    warnings = getattr(ctx, "warnings", None)
    if res["B_GPa"] is not None and res["B_GPa"] <= 0 and isinstance(warnings, list):
        warnings.append(f"{model_id}: negative bulk modulus - mechanically unstable")
    return res
