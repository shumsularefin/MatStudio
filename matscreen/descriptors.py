"""
Physics descriptors that need no training:
  * structure-family guess from the formula (perovskite, scheelite, spinel, ...)
  * perovskite tolerance factor t, octahedral factor mu, Bartel tau
  * band-edge positions vs. vacuum (Butler-Ginley / Mulliken electronegativity)
  * Shockley-Queisser detailed-balance efficiency
  * element flags (toxic, radioactive, precious/critical, magnetic)
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from .catalog import CO2_CO_LEVEL, FAMILIES, H2_LEVEL, O2_LEVEL  # noqa: F401
from .features import (ANIONS, CHALCOGENS, HALOGENS, LANTHANIDES, TRANSITION, element_table,
                       oxidation_guess, parse_formula, shell_counts)

TOXIC = {"Pb", "Cd", "Hg", "Tl", "As", "Be", "Se", "Sb"}
RADIOACTIVE = {"Tc", "Pm", "Po", "At", "Rn", "Fr", "Ra", "Ac", "Th", "Pa", "U", "Np", "Pu", "Am", "Cm"}
PRECIOUS = {"Ru", "Rh", "Pd", "Os", "Ir", "Pt", "Au", "Re", "Te", "In", "Sc", "Ge", "Ga", "Hf", "Ta", "Ag"}
OER_ACTIVE = {"Ni", "Co", "Fe", "Mn", "Ir", "Ru", "Cu", "Cr"}
HER_ACTIVE = {"Pt", "Pd", "Ni", "Mo", "W", "Co", "Ru", "Rh", "Ir"}
REDOX_TM = {"Mn", "Fe", "Co", "Ni", "V", "Cr", "Ti", "Mo", "Cu", "Nb"}
MOBILE_IONS = {"Li", "Na", "K", "Mg", "Zn", "Ca"}



# ----------------------------------------------------------------------------- family


def _cations_anions(amt: dict, ox: dict | None):
    if ox:
        cats = [e for e in amt if ox.get(e, 0) > 0]
        ans = [e for e in amt if ox.get(e, 0) < 0]
    else:
        ans = [e for e in amt if e in ANIONS]
        cats = [e for e in amt if e not in ANIONS]
    return cats, ans


def guess_family(formula: str) -> str:
    amt = parse_formula(formula)
    ox = oxidation_guess(formula)
    cats, ans = _cations_anions(amt, ox)
    if not cats or not ans:
        return "other"
    # normalise to smallest integer-like ratios
    n_an = sum(amt[e] for e in ans)
    c = sorted((amt[e] for e in cats), reverse=True)
    r = [x / n_an for x in c]  # cation amounts per anion
    tot_c = sum(c) / n_an
    def close(a, b, tol=0.02):
        return abs(a - b) < tol
    if len(cats) == 1:
        if close(tot_c, 1) and len(ans) == 1:
            return "rocksalt"
        if close(tot_c, 0.5) and ans[0] in CHALCOGENS - {"O"}:
            return "layered"   # MX2 chalcogenides (MoS2, WSe2 ...)
        return "rocksalt" if len(amt) == 2 else "other"
    if len(cats) == 2 and close(r[0] / r[1], 5 / 3, 0.05) and close(tot_c, 8 / 12):
        return "garnet"                                    # A3B5O12 (Y3Al5O12)
    if len(cats) == 3 and close(tot_c, 8 / 12) and "O" in ans and close(r[2], 1 / 6) and close(r[0], 0.25):
        return "garnet"                                    # A3B2C3O12
    if len(cats) == 2 and close(tot_c, 2 / 3) and close(r[0], r[1]):   # ABX3
        return "perovskite"
    if len(cats) == 2 and close(tot_c, 0.5) and close(r[0], r[1]):     # ABX4
        return "scheelite" if "O" in ans else "other"
    if len(cats) == 2 and close(tot_c, 0.75) and close(r[0], 0.5):     # AB2X4 / A2BX4
        return "ruddlesden_popper" if _rp_like(amt, cats, ox) else "spinel"
    if len(cats) == 3 and close(tot_c, 4 / 6):                         # A2BB'X6
        return "double_perovskite"
    if len(cats) == 2 and close(tot_c, 5 / 7) and close(r[0] / r[1], 1.5, 0.05):  # A3B2X7 (RP n=2)
        return "ruddlesden_popper"
    if len(cats) == 1 and close(tot_c, 2 / 3):
        return "rocksalt" if len(amt) == 2 else "other"
    return "other"


def _rp_like(amt, cats, ox):
    # A2BX4: the doubly-present cation is large (alkali/alkaline earth/Ln) -> K2NiF4-type, else spinel
    big = max(cats, key=lambda e: amt[e])
    from .features import ALKALI, ALKALINE
    return big in (ALKALI | ALKALINE | LANTHANIDES | {"Y", "Bi", "Pb"}) and big not in {"Mg", "Be"}


# ----------------------------------------------------------------------------- radii
@lru_cache(maxsize=4096)
def shannon(el: str, q: int, cn: str):
    """Shannon ionic radius (Angstrom) with fall-backs to the nearest available CN."""
    from pymatgen.core import Species
    try:
        sp = Species(el, q)
    except Exception:
        return None
    order = {"XII": ["XII", "XI", "X", "IX", "VIII", "VII", "VI"],
             "VI": ["VI", "V", "VII", "IV", "VIII"],
             "VIII": ["VIII", "IX", "VII", "X", "VI"]}[cn]
    for c in order:
        for spin in ("", "High Spin", "Low Spin"):
            try:
                r = sp.get_shannon_radius(c, spin=spin)
                if r:
                    return float(r)
            except Exception:
                continue
    try:
        return float(sp.ionic_radius) if sp.ionic_radius else None
    except Exception:
        return None


def perovskite_factors(formula: str) -> dict:
    """Goldschmidt t, octahedral factor mu and Bartel tau (Sci. Adv. 5, eaav0693, 2019)."""
    amt = parse_formula(formula)
    ox = oxidation_guess(formula)
    out = {"tolerance_t": None, "octahedral_mu": None, "bartel_tau": None,
           "A_site": None, "B_site": None, "perovskite_prob_tau": None}
    if not ox:
        return out
    cats, ans = _cations_anions(amt, ox)
    if len(cats) != 2 or len(ans) != 1:
        return out
    X = ans[0]
    qx = int(round(ox[X]))
    rX = shannon(X, qx, "VI")
    rad = {e: shannon(e, int(round(ox[e])), "XII") for e in cats}
    radB = {e: shannon(e, int(round(ox[e])), "VI") for e in cats}
    if None in (rX, *rad.values(), *radB.values()):
        return out
    A = max(cats, key=lambda e: rad[e])
    B = [e for e in cats if e != A][0]
    rA, rB = rad[A], radB[B]
    nA = ox[A]
    t = (rA + rX) / (math.sqrt(2) * (rB + rX))
    mu = rB / rX
    tau = None
    if rA > rB:
        tau = rX / rB - nA * (nA - (rA / rB) / math.log(rA / rB))
    out.update(tolerance_t=round(t, 4), octahedral_mu=round(mu, 4),
               bartel_tau=round(tau, 3) if tau is not None else None, A_site=A, B_site=B)
    if tau is not None:
        # Bartel's Platt-scaled probability; tau < 4.18 => perovskite
        out["perovskite_prob_tau"] = round(1 / (1 + math.exp(1.7 * (tau - 4.18))), 3)
    return out


# ----------------------------------------------------------------------------- band edges
def mulliken_chi(formula: str) -> float:
    """Geometric mean of the atoms' Mulliken electronegativities (eV)."""
    tab = element_table()
    amt = parse_formula(formula)
    n = sum(amt.values())
    logsum = sum(a * math.log(max(tab[e]["chi_mull"], 0.1)) for e, a in amt.items())
    return math.exp(logsum / n)


def band_edges(formula: str, gap: float) -> dict:
    chi = mulliken_chi(formula)
    return {"chi_eV": round(chi, 3), "CBM_vac_eV": round(-chi + gap / 2, 3),
            "VBM_vac_eV": round(-chi - gap / 2, 3)}


# ----------------------------------------------------------------------------- SQ limit
@lru_cache(maxsize=1)
def _sq_table():
    """Detailed-balance efficiency vs gap, 5778 K blackbody sun at 1 sun, cell at 300 K."""
    k = 8.617333e-5
    Ts, Tc = 5778.0, 300.0
    f = 2.165e-5  # (R_sun / 1 AU)^2 - dilution of the solar blackbody
    E = np.linspace(0.01, 10, 20000)
    # photon flux per energy (arbitrary common prefactor cancels in efficiency)
    phi_s = f * E ** 2 / np.expm1(E / (k * Ts))
    P_in = np.trapezoid(E * phi_s, E)
    gaps = np.linspace(0.3, 4.0, 371)
    eff = []
    for g in gaps:
        m = E >= g
        Jsc = np.trapezoid(phi_s[m], E[m])
        J0 = np.trapezoid(E[m] ** 2 / np.expm1(E[m] / (k * Tc)), E[m])
        V = np.linspace(0, g, 2000)
        J = Jsc - J0 * np.expm1(V / (k * Tc))
        eff.append(float(np.max(V * J) / P_in))
    return gaps, np.array(eff)


def sq_efficiency(gap: float) -> float:
    if gap is None or gap < 0.3 or gap > 4.0:
        return 0.0
    g, e = _sq_table()
    return float(np.interp(gap, g, e))


# ----------------------------------------------------------------------------- flags
def element_flags(formula: str) -> dict:
    tab = element_table()
    amt = parse_formula(formula)
    els = set(amt)
    ox = oxidation_guess(formula) or {}
    magnetic = []
    d0 = []
    for e in els:
        q = ox.get(e)
        if q is None or q <= 0:
            continue
        sc = shell_counts(e, q)
        if sc is None:
            continue
        d, f = sc
        if 0 < d < 10 or 0 < f < 14:
            magnetic.append(e)
        if e in TRANSITION and d == 0:
            d0.append(e)
    n = sum(amt.values())
    mass = sum(tab[e]["mass"] * a for e, a in amt.items()) / n
    return {
        "toxic": sorted(els & TOXIC), "radioactive": sorted(els & RADIOACTIVE),
        "precious": sorted(els & PRECIOUS), "magnetic_ions": sorted(magnetic), "d0_cations": sorted(d0),
        "oxidation_states": {e: round(float(q), 2) for e, q in ox.items()} if ox else None,
        "mean_atomic_mass": round(mass, 2), "elements": sorted(els),
        "oer_active": sorted(els & OER_ACTIVE), "her_active": sorted(els & HER_ACTIVE),
        "redox_tm": sorted(els & REDOX_TM), "mobile_ions": sorted(els & MOBILE_IONS),
        "has_halide": bool(els & HALOGENS), "has_oxide": "O" in els,
    }


if __name__ == "__main__":
    for f in ["NdCuO3", "SrTiO3", "CsPbI3", "CaWO4", "MgAl2O4", "Sr2RuO4", "Ba2FeMoO6", "MoS2", "NaCl", "Y3Al5O12"]:
        print(f, guess_family(f), perovskite_factors(f))
    for g in [0.8, 1.1, 1.34, 1.6, 2.0, 3.0]:
        print(g, round(sq_efficiency(g) * 100, 1))
    print(band_edges("TiO2", 3.2), band_edges("CdS", 2.4))
