"""NVT molecular dynamics thermal stability plugin (via mlip.md_test)."""
from __future__ import annotations

from ..applications import P

PLUGIN = {
    "id": "md",
    "label": "Molecular dynamics stability (NVT)",
    "group": "Stability",
    "needs": ["relaxed_structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: 0.016 * natoms * (params or {}).get("md_steps", 500) * 0.6,
    "params": {
        "md_T": P("Temperature", 300, 100, 1500, 50, "K"),
        "md_steps": P("MD steps", 500, 50, 5000, 50),
        "md_dt_fs": P("Time step", 2.0, 0.5, 5.0, 0.5, "fs"),
    },
    "outputs": {
        "md_T_K": ("Target MD temperature", "K"),
        "md_steps": ("MD steps completed", ""),
        "md_time_ps": ("MD simulation time", "ps"),
        "md_rmsd_A": ("Atomic RMSD", "Å"),
        "md_mean_T": ("Mean MD temperature", "K"),
        "md_stable": ("MD thermally stable", ""),
    },
    "default_in_tiers": ["ensemble"],
}


def run(ctx) -> dict:
    """Run short Langevin NVT MD on the primary model's relaxed structure."""
    if getattr(ctx, "model_index", 0) != 0:
        return {}
    at = getattr(ctx, "relaxed", None) or getattr(ctx, "atoms", None)
    if at is None:
        return {}

    from ..mlip import md_test as mlip_md

    cfg = getattr(ctx, "cfg", None) or {}
    params = getattr(ctx, "params", None) or {}
    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0]
    calc = ctx.calc(model_id)

    t_raw = params.get("md_T", cfg.get("md_T", 300))
    temp_k = int(t_raw) if float(t_raw).is_integer() else float(t_raw)
    steps = int(params.get("md_steps", cfg.get("md_steps", 500)))
    dt_fs = float(params.get("md_dt_fs", cfg.get("md_dt_fs", 2.0)))

    progress = getattr(ctx, "progress", None)
    on_opt = getattr(ctx, "on_opt", None)
    stage = f"{model_id} MD" if model_id else "MD"

    def cb(lbl, step, fm, energy):
        if callable(progress):
            progress(min(1.0, step / max(1, steps)), stage)
        if callable(on_opt):
            on_opt(lbl, step, fm, energy, stage=stage)

    md = mlip_md(
        at,
        calc,
        T=temp_k,
        steps=steps,
        dt_fs=dt_fs,
        control=getattr(ctx, "control", None),
        callback=cb,
    )
    warnings = getattr(ctx, "warnings", None)
    if not md["md_stable"] and isinstance(warnings, list):
        warnings.append(f"MD at {md['md_T_K']} K: large atomic displacement (RMSD {md['md_rmsd_A']:.2f} A)")
    return md
