"""
Application targets and their scoring rules.

Every application is a set of transparent, tunable criteria. The score (0-100)
is a weighted average of criterion scores in [0, 1], then multiplied by a
stability factor and element penalties. Nothing here is a black box:
the `reasons` list explains each number in the results table.
"""
from __future__ import annotations

from .catalog import CO2_CO_LEVEL, H2_LEVEL, O2_LEVEL


def P(label, default, lo, hi, step, unit=""):
    return {"label": label, "default": default, "min": lo, "max": hi, "step": step, "unit": unit}


APPLICATIONS = {
    "classify": {
        "name": "Electronic classification only", "icon": "◐", "group": "General",
        "desc": "Metal / semiconductor / insulator and band gap for every material. No ranking for a use-case.",
        "params": {},
    },
    "solar": {
        "name": "Solar-cell absorber", "icon": "☀", "group": "Energy",
        "desc": "Single-junction PV absorber. Rewards gaps near the Shockley-Queisser optimum (~1.34 eV).",
        "params": {"gap_min": P("Gap min", 1.0, 0.3, 3, 0.05, "eV"), "gap_max": P("Gap max", 1.7, 0.5, 3.5, 0.05, "eV"),
                   "w_sq": P("Weight of SQ efficiency", 0.4, 0, 1, 0.05)},
    },
    "tandem": {
        "name": "Tandem top cell", "icon": "◒", "group": "Energy",
        "desc": "Wide-gap top cell on silicon (ideal gap 1.6-1.9 eV).",
        "params": {"gap_min": P("Gap min", 1.6, 1, 3, 0.05, "eV"), "gap_max": P("Gap max", 1.9, 1, 3, 0.05, "eV")},
    },
    "photocatalyst_h2": {
        "name": "Photocatalytic water splitting", "icon": "💧", "group": "Catalysis",
        "desc": "Gap in the visible range and band edges that straddle H+/H2 (-4.44 eV) and O2/H2O (-5.67 eV).",
        "params": {"gap_min": P("Gap min", 1.8, 1, 4, 0.05, "eV"), "gap_max": P("Gap max", 3.2, 1.5, 5, 0.05, "eV"),
                   "overpot": P("Required over-potential", 0.2, 0, 1, 0.05, "eV")},
    },
    "co2_reduction": {
        "name": "Photocatalytic CO2 reduction", "icon": "♻", "group": "Catalysis",
        "desc": "Conduction band above CO2/CO (-3.91 eV vs vacuum) with visible-light gap.",
        "params": {"gap_min": P("Gap min", 1.7, 1, 4, 0.05, "eV"), "gap_max": P("Gap max", 3.0, 1.5, 5, 0.05, "eV")},
    },
    "electrocatalyst_oer": {
        "name": "Electrocatalyst (OER)", "icon": "⚡", "group": "Catalysis",
        "desc": "Oxygen-evolution: conductive oxide with active 3d metals (Ni, Co, Fe, Mn) or Ir/Ru. Heuristic.",
        "params": {"max_gap": P("Max gap (conductivity)", 1.0, 0, 3, 0.1, "eV")},
    },
    "electrocatalyst_her": {
        "name": "Electrocatalyst (HER)", "icon": "H₂", "group": "Catalysis",
        "desc": "Hydrogen-evolution: metallic compounds of Pt-group, Ni, Mo, W, Co. Heuristic.",
        "params": {"max_gap": P("Max gap (conductivity)", 0.5, 0, 3, 0.1, "eV")},
    },
    "tco": {
        "name": "Transparent conductor", "icon": "▢", "group": "Optoelectronics",
        "desc": "Transparent in the visible (gap >= 3 eV), typically an oxide that can be doped.",
        "params": {"gap_min": P("Gap min", 3.0, 2.5, 5, 0.1, "eV"), "gap_max": P("Gap max", 4.5, 3, 7, 0.1, "eV")},
    },
    "led": {
        "name": "LED / visible emitter", "icon": "✦", "group": "Optoelectronics",
        "desc": "Gap inside the visible window (1.8-3.1 eV).",
        "params": {"gap_min": P("Gap min", 1.8, 1, 3, 0.05, "eV"), "gap_max": P("Gap max", 3.1, 1.5, 4, 0.05, "eV")},
    },
    "ir_detector": {
        "name": "IR photodetector", "icon": "◉", "group": "Optoelectronics",
        "desc": "Narrow-gap semiconductor (0.2-1.2 eV).",
        "params": {"gap_min": P("Gap min", 0.2, 0.05, 1, 0.05, "eV"), "gap_max": P("Gap max", 1.2, 0.3, 2, 0.05, "eV")},
    },
    "thermoelectric": {
        "name": "Thermoelectric", "icon": "♨", "group": "Energy",
        "desc": "Small gap (0.1-0.8 eV) plus heavy atoms (low lattice thermal conductivity). Heuristic.",
        "params": {"gap_min": P("Gap min", 0.1, 0, 1, 0.05, "eV"), "gap_max": P("Gap max", 0.8, 0.2, 2, 0.05, "eV"),
                   "mass_ref": P("Heavy-atom reference mass", 120, 40, 200, 5, "amu")},
    },
    "dielectric": {
        "name": "Dielectric / gate insulator", "icon": "▤", "group": "Electronics",
        "desc": "Wide-gap insulator (>= 4 eV).",
        "params": {"gap_min": P("Gap min", 4.0, 3, 8, 0.1, "eV")},
    },
    "battery_cathode": {
        "name": "Battery cathode", "icon": "🔋", "group": "Energy",
        "desc": "Contains a mobile ion (Li, Na, K, Mg, Zn) and a redox-active transition metal. Heuristic.",
        "params": {},
    },
    "ferroelectric": {
        "name": "Ferroelectric / piezoelectric", "icon": "⇅", "group": "Electronics",
        "desc": "Insulating perovskite-type oxide with d0 B cation (Ti4+, Nb5+, Zr4+...) or t > 1. Heuristic.",
        "params": {"gap_min": P("Gap min", 2.0, 0.5, 5, 0.1, "eV")},
    },
    "magnetic": {
        "name": "Magnetic / spintronic", "icon": "🧲", "group": "Electronics",
        "desc": "Contains ions with open d or f shells (unpaired spins). Heuristic.",
        "params": {},
    },
    "custom": {
        "name": "Custom target", "icon": "✎", "group": "General",
        "desc": "Your own gap window and element rules.",
        "params": {"gap_min": P("Gap min", 1.0, 0, 10, 0.05, "eV"), "gap_max": P("Gap max", 2.5, 0, 12, 0.05, "eV"),
                   "need_nonmetal": P("Must be non-metal (1 = yes)", 1, 0, 1, 1)},
        "text_params": {"require_any": "Require any of these elements (comma separated)",
                        "forbid": "Forbid these elements (comma separated)"},
    },
}

GLOBAL_PARAMS = {
    "metal_cut": P("Metal if gap below", 0.1, 0, 1, 0.05, "eV"),
    "semi_max": P("Semiconductor up to", 4.0, 2, 6, 0.1, "eV"),
    "stability_weight": P("Weight of stability in score", 0.3, 0, 1, 0.05),
    "penalize_toxic": P("Penalise toxic elements (Pb, Cd, Hg, Tl, As...)", 1, 0, 1, 1),
    "penalize_precious": P("Penalise rare / precious elements", 0, 0, 1, 1),
    "exclude_radioactive": P("Exclude radioactive elements", 1, 0, 1, 1),
}


def window(x, lo, hi, soft=0.35):
    if x is None:
        return 0.0
    if lo <= x <= hi:
        return 1.0
    d = (lo - x) if x < lo else (x - hi)
    return max(0.0, 1.0 - d / soft)


def ramp(x, x0, x1):
    """0 at x0, 1 at x1 (either direction)."""
    if x is None:
        return 0.0
    t = (x - x0) / (x1 - x0)
    return max(0.0, min(1.0, t))


def _param(params, app, key):
    v = (params or {}).get(key)
    if v is None:
        v = APPLICATIONS[app]["params"].get(key, {}).get("default")
    return v


def score(app: str, row: dict, params: dict | None, gparams: dict | None) -> tuple[float | None, list[str]]:
    """Return (score 0-100, reasons). row must hold gap_eV, p_metal, CBM/VBM, flags, stability."""
    if app == "classify":
        return None, []
    g = lambda k: _param(params, app, k)
    gp = {k: (gparams or {}).get(k, v["default"]) for k, v in GLOBAL_PARAMS.items()}
    gap = row.get("gap_eV") or 0.0
    pm = row.get("p_metal", 0.5)
    nonmetal = 1 - pm
    fl = row.get("flags", {})
    cbm, vbm = row.get("CBM_vac_eV"), row.get("VBM_vac_eV")
    why, parts = [], []   # parts = (weight, value)

    if app in ("solar", "tandem", "led", "ir_detector", "tco", "co2_reduction", "photocatalyst_h2", "thermoelectric"):
        w = window(gap, g("gap_min"), g("gap_max"))
        parts.append(((1 - g("w_sq")) if app == "solar" else 1.0, w * nonmetal))
        why.append(f"gap {gap:.2f} eV vs window {g('gap_min')}-{g('gap_max')} eV -> {w:.2f}")
    if app == "solar":
        from .descriptors import sq_efficiency  # numpy only needed in the worker
        sq = sq_efficiency(gap) if nonmetal > 0.5 else 0.0
        parts.append((g("w_sq"), sq / 0.304))
        why.append(f"SQ limit {100 * sq:.1f} %")
    if app == "photocatalyst_h2":
        op = g("overpot")
        cb = ramp(cbm, H2_LEVEL, H2_LEVEL + op + 0.3)
        vb = ramp(vbm, O2_LEVEL, O2_LEVEL - op - 0.3)
        parts += [(0.7, cb), (0.7, vb)]
        why.append(f"CBM {cbm:.2f} eV (needs > {H2_LEVEL + op:.2f}) -> {cb:.2f}; "
                   f"VBM {vbm:.2f} eV (needs < {O2_LEVEL - op:.2f}) -> {vb:.2f}")
    if app == "co2_reduction":
        cb = ramp(cbm, CO2_CO_LEVEL, CO2_CO_LEVEL + 0.4)
        parts.append((0.8, cb))
        why.append(f"CBM {cbm:.2f} eV vs CO2/CO {CO2_CO_LEVEL} eV -> {cb:.2f}")
    if app == "thermoelectric":
        m = ramp(fl.get("mean_atomic_mass", 0), 30, g("mass_ref"))
        parts.append((0.5, m))
        why.append(f"mean atomic mass {fl.get('mean_atomic_mass')} amu -> {m:.2f}")
    if app == "dielectric":
        w = ramp(gap, g("gap_min") - 1.0, g("gap_min")) * nonmetal
        parts.append((1, w)); why.append(f"gap {gap:.2f} eV (>= {g('gap_min')}) -> {w:.2f}")
    if app in ("electrocatalyst_oer", "electrocatalyst_her"):
        cond = max(pm, 1 - ramp(gap, 0, g("max_gap"))) if gap > 0 else max(pm, 0.9)
        act = fl.get("oer_active" if app.endswith("oer") else "her_active", [])
        a = 1.0 if act else 0.0
        parts += [(0.5, cond), (0.5, a)]
        why.append(f"conductivity proxy {cond:.2f}; active elements: {', '.join(act) or 'none'}")
        if app.endswith("oer"):
            o = 1.0 if fl.get("has_oxide") else 0.4
            parts.append((0.25, o)); why.append("oxide (stable under OER)" if o == 1 else "not an oxide")
    if app == "tco":
        o = 1.0 if fl.get("has_oxide") else 0.5
        parts.append((0.3, o))
    if app == "battery_cathode":
        mob, red = fl.get("mobile_ions", []), fl.get("redox_tm", [])
        parts += [(1, 1.0 if mob else 0.0), (1, 1.0 if red else 0.0), (0.3, 1.0 if fl.get("has_oxide") else 0.5)]
        why.append(f"mobile ions: {', '.join(mob) or 'none'}; redox metals: {', '.join(red) or 'none'}")
    if app == "ferroelectric":
        d0 = 1.0 if fl.get("d0_cations") else 0.0
        t = row.get("tolerance_t")
        tt = ramp(t, 0.98, 1.05) if t else 0.0
        ins = ramp(gap, g("gap_min") - 1, g("gap_min")) * nonmetal
        parts += [(0.6, max(d0, tt)), (0.6, ins), (0.3, 1.0 if row.get("family") in ("perovskite", "double_perovskite", "ruddlesden_popper") else 0.2)]
        why.append(f"d0 cations: {', '.join(fl.get('d0_cations', [])) or 'none'}; t = {t}")
    if app == "magnetic":
        mag = fl.get("magnetic_ions", [])
        parts.append((1, 1.0 if mag else 0.0))
        why.append(f"open-shell ions: {', '.join(mag) or 'none'}")
    if app == "custom":
        w = window(gap, g("gap_min"), g("gap_max"))
        if g("need_nonmetal"):
            w *= nonmetal
        parts.append((1, w)); why.append(f"gap window -> {w:.2f}")
        req = [e.strip() for e in str((params or {}).get("require_any", "")).split(",") if e.strip()]
        if req:
            ok = bool(set(req) & set(fl.get("elements", [])))
            parts.append((1, 1.0 if ok else 0.0)); why.append(f"required elements {'found' if ok else 'missing'}")

    tot_w = sum(w for w, _ in parts) or 1.0
    s = sum(w * v for w, v in parts) / tot_w

    # stability factor
    st = row.get("stability_score")
    if st is not None and gp["stability_weight"] > 0:
        s *= (1 - gp["stability_weight"]) + gp["stability_weight"] * st
        why.append(f"stability {st:.2f} (weight {gp['stability_weight']})")
    # element penalties
    if gp["penalize_toxic"] and fl.get("toxic"):
        s *= 0.6; why.append(f"toxic: {', '.join(fl['toxic'])} (x0.6)")
    if gp["penalize_precious"] and fl.get("precious"):
        s *= 0.7; why.append(f"rare/precious: {', '.join(fl['precious'])} (x0.7)")
    if gp["exclude_radioactive"] and fl.get("radioactive"):
        s = 0.0; why.append(f"radioactive: {', '.join(fl['radioactive'])} (excluded)")
    if app == "custom":
        forb = [e.strip() for e in str((params or {}).get("forbid", "")).split(",") if e.strip()]
        if set(forb) & set(fl.get("elements", [])):
            s = 0.0; why.append("contains forbidden element")
    return round(100 * s, 1), why
