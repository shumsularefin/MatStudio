"""Magnetism and spin-ordering property plugin (§2.1)."""
from __future__ import annotations

PLUGIN = {
    "id": "magnetism",
    "label": "Magnetism & spin ordering",
    "group": "Magnetism",
    "needs": ["relaxed_structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: 0.05 * max(1, int(natoms)),
    "params": {},
    "outputs": {
        "total_magmom_muB": ("Total magnetic moment", "μB"),
        "per_site_magmoms": ("Per-site moments", "μB"),
        "magnetic_ground_state": ("Magnetic ground state guess", ""),
    },
    "default_in_tiers": ["medium", "heavy", "ensemble"],
}


def _estimate_site_moments(symbols: list[str], formula: str) -> dict[str, float]:
    """Return estimated local magnetic moment (μB) per magnetic element via open d/f shells."""
    from ..features import (
        ACTINIDES,
        LANTHANIDES,
        TRANSITION,
        element_table,
        oxidation_guess,
        shell_counts,
    )

    ox = oxidation_guess(formula) or {}
    tab = element_table()
    site_mu: dict[str, float] = {}
    for el in set(symbols):
        q = ox.get(el)
        if q is not None and q > 0:
            sc = shell_counts(el, q)
            if sc is None:
                continue
            d, f = sc
            if 0 < d < 10 or 0 < f < 14:
                mu_d = min(d, 10.0 - d) if 0 < d < 10 else 0.0
                mu_f = min(f, 14.0 - f) if 0 < f < 14 else 0.0
                site_mu[el] = round(float(mu_d + mu_f), 3)
        elif not ox and el in (TRANSITION | LANTHANIDES | ACTINIDES):
            info = tab.get(el) or {}
            nd = float(info.get("nd") or 0.0)
            nf = float(info.get("nf") or 0.0)
            if 0 < nd < 10 or 0 < nf < 14:
                mu_d = min(nd, 10.0 - nd) if 0 < nd < 10 else 0.0
                mu_f = min(nf, 14.0 - nf) if 0 < nf < 14 else 0.0
                site_mu[el] = round(float(mu_d + mu_f), 3)
    return site_mu


def _classify_moments(moments: list[float], tol: float = 0.2) -> str:
    """Classify spin ordering from per-site magnetic moments."""
    sig = [m for m in moments if abs(m) > tol]
    if not sig:
        return "unknown"
    has_pos = any(m > 0 for m in sig)
    has_neg = any(m < 0 for m in sig)
    if has_pos and has_neg:
        return "AFM"
    return "FM"


def _calc_supports_magmom(ctx, model_id: str | None) -> tuple[bool, object | None]:
    """Check whether the active model/calculator supports magnetic moments."""
    if model_id:
        try:
            from ..models import capabilities

            return ("magmom" in capabilities(model_id)), None
        except KeyError:
            pass

    calc_fn = getattr(ctx, "calc", None)
    if callable(calc_fn):
        calc = calc_fn(model_id)
        props = set(getattr(calc, "implemented_properties", ()) or ())
        return bool(props & {"magmom", "magmoms"}), calc
    return False, None


def run(ctx) -> dict:
    """Evaluate magnetic ions, moments, and spin-ordering guess."""
    at = getattr(ctx, "relaxed", None) or getattr(ctx, "atoms", None)
    if at is None:
        return {}

    symbols = list(at.get_chemical_symbols())
    formula = at.get_chemical_formula()
    site_mu = _estimate_site_moments(symbols, formula)
    if not site_mu:
        return {
            "total_magmom_muB": 0.0,
            "per_site_magmoms": [],
            "magnetic_ground_state": "non-magnetic",
        }

    cfg = getattr(ctx, "cfg", None) or {}
    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0]
    supports_magmom, calc = _calc_supports_magmom(ctx, model_id)

    if supports_magmom:
        if calc is None and callable(getattr(ctx, "calc", None)):
            calc = ctx.calc(model_id)
        if calc is not None:
            work = at.copy()
            work.calc = calc
            mags = [round(float(m), 4) for m in work.get_magnetic_moments()]
            total = round(float(sum(mags)), 4)
            return {
                "total_magmom_muB": total,
                "per_site_magmoms": mags,
                "magnetic_ground_state": _classify_moments(mags),
            }

    warnings = getattr(ctx, "warnings", None)
    if isinstance(warnings, list):
        label = model_id or "Active calculator"
        warnings.append(
            f"{label} (non-spin-polarized, e.g. MACE) does not compute magmom; "
            "magnetic moments and ground state are heuristic estimates only."
        )

    per_site = [round(float(site_mu.get(sym, 0.0)), 3) for sym in symbols]
    total = round(float(sum(per_site)), 3)

    init_moms = [float(m) for m in at.get_initial_magnetic_moments()]
    if any(abs(m) > 0.2 for m in init_moms):
        ground_state = _classify_moments(init_moms)
    elif sum(1 for m in per_site if m > 0.0) == 1:
        ground_state = "FM"
    else:
        ground_state = "unknown"

    return {
        "total_magmom_muB": total,
        "per_site_magmoms": per_site,
        "magnetic_ground_state": ground_state,
    }
