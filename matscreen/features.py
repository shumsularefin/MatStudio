"""
Composition features (Magpie-style statistics of elemental properties).

Works for ANY inorganic formula. Elemental data come from pymatgen and are
cached in data/elements.json so feature generation is fast and offline.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent / "data"
ELEMENTS_JSON = DATA / "elements.json"

PROPS = ["Z", "mass", "row", "group", "X", "radius", "mendeleev", "melt",
         "IE1", "EA", "chi_mull", "ns", "np", "nd", "nf", "nval"]

ANIONS = {"O", "S", "Se", "Te", "F", "Cl", "Br", "I", "N", "P", "As", "Sb", "H", "C", "B"}
CHALCOGENS = {"O", "S", "Se", "Te"}
HALOGENS = {"F", "Cl", "Br", "I"}
TRANSITION = set("Sc Ti V Cr Mn Fe Co Ni Cu Zn Y Zr Nb Mo Tc Ru Rh Pd Ag Cd Hf Ta W Re Os Ir Pt Au Hg".split())
LANTHANIDES = set("La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu".split())
ACTINIDES = set("Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr".split())
ALKALI = set("Li Na K Rb Cs".split())
ALKALINE = set("Be Mg Ca Sr Ba".split())


def _build_table() -> dict:
    from pymatgen.core import Element

    def num(v):
        try:
            v = float(v)
            return v if math.isfinite(v) else None
        except Exception:
            return None

    table = {}
    for z in range(1, 104):
        el = Element.from_Z(z)
        try:
            ies = el.ionization_energies
            ie1 = num(ies[0]) if ies else None
        except Exception:
            ie1 = None
        try:
            ea = num(el.electron_affinity)
        except Exception:
            ea = None
        # valence electron counts (outermost shells)
        ns = npp = nd = nf = 0
        try:
            conf = el.full_electronic_structure
            nmax = max(n for n, _, _ in conf)
            for n, l, occ in conf:
                if l == "s" and n == nmax:
                    ns = occ
                elif l == "p" and n == nmax:
                    npp = occ
                elif l == "d" and n == nmax - 1:
                    nd = occ
                elif l == "f" and n == nmax - 2:
                    nf = occ
        except Exception:
            pass
        chi = (ie1 + ea) / 2 if (ie1 is not None and ea is not None) else None
        try:
            mp = num(el.melting_point)
        except Exception:
            mp = None
        try:
            rad = num(el.atomic_radius)
        except Exception:
            rad = None
        try:
            oxi = list(el.common_oxidation_states)
            alloxi = list(el.oxidation_states)
        except Exception:
            oxi, alloxi = [], []
        table[el.symbol] = {
            "Z": z, "mass": num(el.atomic_mass), "row": el.row, "group": el.group,
            "X": num(el.X), "radius": rad, "mendeleev": num(el.mendeleev_no), "melt": mp,
            "IE1": ie1, "EA": ea, "chi_mull": chi, "ns": ns, "np": npp, "nd": nd, "nf": nf,
            "nval": ns + npp + nd + nf, "is_metal": bool(el.is_metal), "oxi": oxi, "all_oxi": alloxi,
        }
    # fill missing numeric values with column medians so features never contain NaN
    for p in PROPS:
        vals = [d[p] for d in table.values() if d[p] is not None]
        med = float(np.median(vals))
        for d in table.values():
            if d[p] is None:
                d[p] = med
                d.setdefault("_filled", []).append(p)
    return table


@lru_cache(maxsize=1)
def element_table() -> dict:
    if ELEMENTS_JSON.exists():
        return json.loads(ELEMENTS_JSON.read_text(encoding="utf-8"))
    table = _build_table()
    DATA.mkdir(exist_ok=True)
    ELEMENTS_JSON.write_text(json.dumps(table, indent=0), encoding="utf-8")
    return table


def parse_formula(formula: str) -> dict:
    """Return {element: amount} for a formula like 'NdCuO3' or 'Ag0.5Ge1Pb1.75S4'."""
    from pymatgen.core import Composition
    comp = Composition(formula)
    return {str(el): float(amt) for el, amt in comp.get_el_amt_dict().items()}


FEATURE_NAMES: list[str] = (
    [f"{p}_{s}" for p in PROPS for s in ("mean", "dev", "min", "max", "range")]
    + ["n_elements", "frac_TM", "frac_Ln", "frac_alkali", "frac_alkaline", "frac_metal",
       "frac_chalcogen", "frac_halogen", "frac_anion", "max_dX", "ionic_char",
       "frac_s", "frac_p", "frac_d", "frac_f", "charge_balanced",
       "frac_closed_shell_cation", "frac_open_d", "frac_open_f", "mean_cation_oxi", "max_cation_oxi",
       "mean_d_count"]
)


def shell_counts(el: str, q: float):
    """(d electrons, f electrons) of a cation with oxidation state q; None if not a d/f element."""
    tab = element_table()
    z = tab[el]["Z"]
    g = tab[el]["group"]
    if el in TRANSITION:
        return max(0.0, min(10.0, g - q)), 0.0
    if el in LANTHANIDES or el in ACTINIDES:
        base = 54 if el in LANTHANIDES else 86
        return 0.0, max(0.0, min(14.0, z - base - q))
    return None


def oxi_features(formula: str):
    ox = oxidation_guess(formula)
    if not ox:
        return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    amt = parse_formula(formula)
    cats = {e: q for e, q in ox.items() if q > 0}
    if not cats:
        return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    n = sum(amt[e] for e in cats) or 1.0
    closed = open_d = open_f = dsum = 0.0
    for e, q in cats.items():
        sc = shell_counts(e, q)
        w = amt[e] / n
        if sc is None:
            closed += w
            continue
        d, f = sc
        dsum += w * d
        closed += w if (d in (0.0, 10.0) and f in (0.0, 14.0)) else 0.0
        open_d += w if 0 < d < 10 else 0.0
        open_f += w if 0 < f < 14 else 0.0
    qs = [q for q in cats.values()]
    mean_q = sum(amt[e] * q for e, q in cats.items()) / n
    return [closed, open_d, open_f, float(mean_q), float(max(qs)), dsum]


def featurize(formula: str) -> np.ndarray:
    tab = element_table()
    amt = parse_formula(formula)
    els = list(amt)
    w = np.array([amt[e] for e in els], dtype=float)
    w = w / w.sum()
    feats = []
    for p in PROPS:
        v = np.array([tab[e][p] for e in els], dtype=float)
        mean = float(np.dot(w, v))
        dev = float(np.dot(w, np.abs(v - mean)))
        feats += [mean, dev, float(v.min()), float(v.max()), float(v.max() - v.min())]

    def frac(group):
        return float(sum(w[i] for i, e in enumerate(els) if e in group))

    X = np.array([tab[e]["X"] for e in els])
    max_dx = float(X.max() - X.min())
    ionic = 1 - math.exp(-0.25 * max_dx ** 2)  # Pauling ionic character of the most polar bond
    nv = np.array([[tab[e]["ns"], tab[e]["np"], tab[e]["nd"], tab[e]["nf"]] for e in els], float)
    tot = float(np.dot(w, nv.sum(axis=1))) or 1.0
    fs, fp, fd, ff = (float(np.dot(w, nv[:, k])) / tot for k in range(4))
    feats += [len(els), frac(TRANSITION), frac(LANTHANIDES), frac(ALKALI), frac(ALKALINE),
              float(sum(w[i] for i, e in enumerate(els) if tab[e]["is_metal"])),
              frac(CHALCOGENS), frac(HALOGENS), frac(ANIONS), max_dx, ionic,
              fs, fp, fd, ff, 1.0 if charge_balanced(formula) else 0.0] + oxi_features(formula)
    return np.array(feats, dtype=float)


@lru_cache(maxsize=4096)
def oxidation_guess(formula: str):
    """Most probable oxidation states {el: oxi} or None (uses pymatgen ICSD statistics)."""
    from pymatgen.core import Composition
    try:
        comp = Composition(formula)
        if comp.num_atoms > 200:
            comp = comp.reduced_composition
        g = comp.oxi_state_guesses(max_sites=-60)
        return dict(g[0]) if g else None
    except Exception:
        return None


def charge_balanced(formula: str) -> bool:
    return oxidation_guess(formula) is not None


def featurize_many(formulas, progress=None) -> np.ndarray:
    out = []
    n = len(formulas)
    for i, f in enumerate(formulas):
        out.append(featurize(f))
        if progress and (i % 100 == 0 or i == n - 1):
            progress(i + 1, n)
    return np.vstack(out)


if __name__ == "__main__":
    element_table()
    print(len(FEATURE_NAMES), featurize("NdCuO3")[:10])
