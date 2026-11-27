"""
Inverse design helpers:
  * suggest_substitutions(): chemically plausible ionic substitutions
    using pymatgen SubstitutionProbability, oxidation states, and Shannon radii
  * enumerate_prototypes(): build prototype crystal structures (perovskite,
    rocksalt, spinel) as ASE Atoms ready for MLIP screening
"""
from __future__ import annotations

import itertools
import math
from functools import lru_cache

from .descriptors import shannon
from .features import charge_balanced as is_charge_balanced
from .features import element_table, oxidation_guess, parse_formula


@lru_cache(maxsize=1)
def _sub_prob():
    """Cached pymatgen SubstitutionProbability model."""
    from pymatgen.analysis.structure_prediction.substitution_probability import SubstitutionProbability

    return SubstitutionProbability()


def _extract_formula(formula_or_atoms) -> str:
    """Normalize a formula string, ASE Atoms, or pymatgen Structure/Composition."""
    from pymatgen.core import Composition

    if isinstance(formula_or_atoms, str):
        return Composition(formula_or_atoms.strip()).reduced_formula
    if hasattr(formula_or_atoms, "get_chemical_formula"):
        return Composition(formula_or_atoms.get_chemical_formula()).reduced_formula
    if hasattr(formula_or_atoms, "composition"):
        return formula_or_atoms.composition.reduced_formula
    if hasattr(formula_or_atoms, "reduced_formula"):
        return formula_or_atoms.reduced_formula
    raise TypeError(f"Unsupported formula_or_atoms type: {type(formula_or_atoms).__name__}")


def _format_formula(counts: dict[str, float]) -> str:
    """Format an element-amount mapping into a reduced chemical formula string."""
    from pymatgen.core import Composition

    return Composition(counts).reduced_formula


def _ionic_radius_score(el_old: str, q_old: int, el_new: str, q_new: int) -> float:
    """Gaussian similarity in Shannon ionic radius (1.0 when identical, ~0.5 at 0.21 A diff)."""
    r_old = shannon(el_old, q_old, "VI")
    r_new = shannon(el_new, q_new, "VI")
    if r_old is None or r_new is None:
        return 0.5
    return math.exp(-((r_new - r_old) / 0.25) ** 2)


def _group_similarity(tab: dict, el_old: str, el_new: str) -> float:
    """Heuristic periodic-table similarity in [0, 1]."""
    d_old, d_new = tab.get(el_old, {}), tab.get(el_new, {})
    if not d_old or not d_new:
        return 0.0
    score = 0.0
    if d_old.get("group") == d_new.get("group"):
        score += 0.6
    if abs((d_old.get("row") or 0) - (d_new.get("row") or 0)) <= 1:
        score += 0.2
    x_old, x_new = d_old.get("X"), d_new.get("X")
    if x_old is not None and x_new is not None:
        score += 0.2 * math.exp(-((x_new - x_old) / 0.5) ** 2)
    return score


def _candidate_species_for_site(el_old: str, q_old: int | None, charge_balanced: bool):
    """Yield (el_new, q_new, cond_prob) pairs for substituting el_old."""
    from pymatgen.core import Species

    sp_model = _sub_prob()
    if q_old is not None:
        sp_old = Species(el_old, q_old)
        for sp_new in sp_model.species:
            el_new = sp_new.element.symbol
            if el_new == el_old:
                continue
            q_new = int(round(sp_new.oxi_state))
            if charge_balanced and q_new != q_old:
                continue
            if not charge_balanced and (q_new * q_old) <= 0:
                continue
            try:
                prob = float(sp_model.cond_prob(sp_new, sp_old))
            except Exception:
                prob = 0.0
            yield el_new, q_new, prob
        return

    # Fallback when oxidation states could not be determined
    tab = element_table()
    g_old = tab.get(el_old, {}).get("group")
    for el_new, info in tab.items():
        if el_new == el_old:
            continue
        if g_old is not None and info.get("group") == g_old:
            yield el_new, None, 0.1


def suggest_substitutions(
    formula_or_atoms,
    max_candidates: int = 10,
    charge_balanced: bool = True,
) -> list[dict]:
    """Suggest chemically plausible ionic substitutions for a parent formula or Atoms.

    Returns a list of dicts:
      ``[{"formula", "parent", "substitutions", "charge_balanced", "score"}, ...]``
    """
    if max_candidates <= 0:
        return []

    parent = _extract_formula(formula_or_atoms)
    amt = parse_formula(parent)
    ox = oxidation_guess(parent)
    tab = element_table()

    if ox is None and charge_balanced:
        return []

    ranked: list[tuple[float, dict]] = []
    seen_formulas = {parent}

    for el_old in amt:
        q_old = int(round(ox[el_old])) if ox and el_old in ox else None
        for el_new, q_new, prob in _candidate_species_for_site(el_old, q_old, charge_balanced):
            if el_new in amt:
                continue
            new_counts = {el_new if k == el_old else k: v for k, v in amt.items()}
            new_formula = _format_formula(new_counts)
            if new_formula in seen_formulas:
                continue

            if q_old is not None and q_new is not None:
                r_sim = _ionic_radius_score(el_old, q_old, el_new, q_new)
                balanced = (q_new == q_old) or is_charge_balanced(new_formula)
            else:
                r_sim = 0.5
                balanced = is_charge_balanced(new_formula)

            if charge_balanced and not balanced:
                continue

            g_sim = _group_similarity(tab, el_old, el_new)
            # Combine ICSD substitution probability, Shannon radius match, and periodic similarity
            score = 0.55 * min(prob * 10.0, 1.0) + 0.30 * r_sim + 0.15 * g_sim
            seen_formulas.add(new_formula)
            ranked.append((
                score,
                {
                    "formula": new_formula,
                    "parent": parent,
                    "substitutions": {el_old: el_new},
                    "charge_balanced": bool(balanced),
                    "score": round(float(score), 4),
                },
            ))

    ranked.sort(key=lambda item: item[0], reverse=True)
    return [entry for _, entry in ranked[:max_candidates]]


# ----------------------------------------------------------------------------- prototype enumeration
def _norm_site_list(val) -> list[str]:
    if isinstance(val, str):
        return [val]
    return [str(x) for x in val]


def _guess_bond_length(cat: str, an: str, q_cat: int, q_an: int = -2, fallback: float = 2.1) -> float:
    r_cat = shannon(cat, q_cat, "VI")
    r_an = shannon(an, q_an, "VI")
    if r_cat is not None and r_an is not None:
        return r_cat + r_an
    return fallback


def _build_rocksalt(A: str, X: str):
    from ase import Atoms

    a = 2.0 * _guess_bond_length(A, X, q_cat=2, q_an=-2, fallback=2.1)
    scaled = [
        (0.0, 0.0, 0.0),
        (0.0, 0.5, 0.5),
        (0.5, 0.0, 0.5),
        (0.5, 0.5, 0.0),
        (0.5, 0.0, 0.0),
        (0.0, 0.5, 0.0),
        (0.0, 0.0, 0.5),
        (0.5, 0.5, 0.5),
    ]
    symbols = [A] * 4 + [X] * 4
    return Atoms(symbols=symbols, scaled_positions=scaled, cell=[a, a, a], pbc=True)


def _build_spinel(A: str, B: str, X: str):
    from ase.spacegroup import crystal

    d_ax = _guess_bond_length(A, X, q_cat=2, q_an=-2, fallback=1.95)
    d_bx = _guess_bond_length(B, X, q_cat=3, q_an=-2, fallback=1.95)
    # Ideal Fd-3m spinel lattice constant from tetrahedral + octahedral bond lengths
    a = 4.0 * (d_ax + d_bx) / math.sqrt(3.0) * 0.90
    a = max(a, 7.2)
    return crystal(
        [A, B, X],
        [(0.0, 0.0, 0.0), (0.625, 0.625, 0.625), (0.387, 0.387, 0.387)],
        spacegroup=227,
        cellpar=[a, a, a, 90, 90, 90],
    )


def enumerate_prototypes(
    elements_by_site: dict[str, list[str] | str],
    prototype: str = "perovskite",
    limit: int = 20,
) -> list[dict]:
    """Build prototype crystal structures ready for MLIP screening.

    Supported prototypes:
      - ``"perovskite"`` (ABX3): requires sites ``A``, ``B``, optional ``X`` (default ``["O"]``)
      - ``"rocksalt"`` (AX): requires site ``A``, optional ``X`` (default ``["O"]``)
      - ``"spinel"`` (AB2X4): requires sites ``A``, ``B``, optional ``X`` (default ``["O"]``)

    Returns a list of dicts: ``[{"formula", "prototype", "sites", "atoms"}, ...]``.
    """
    if limit <= 0:
        return []

    proto = prototype.strip().lower()
    if proto not in {"perovskite", "rocksalt", "spinel"}:
        raise ValueError(f"Unsupported prototype {prototype!r}; expected 'perovskite', 'rocksalt', or 'spinel'.")

    sites_norm = {k.upper(): _norm_site_list(v) for k, v in elements_by_site.items()}
    x_list = sites_norm.get("X") or ["O"]

    results: list[dict] = []
    if proto == "rocksalt":
        a_list = sites_norm.get("A") or []
        for a_el, x_el in itertools.product(a_list, x_list):
            if a_el == x_el:
                continue
            atoms = _build_rocksalt(a_el, x_el)
            results.append({
                "formula": _extract_formula(atoms),
                "prototype": proto,
                "sites": {"A": a_el, "X": x_el},
                "atoms": atoms,
            })
            if len(results) >= limit:
                break
        return results

    a_list = sites_norm.get("A") or []
    b_list = sites_norm.get("B") or []
    from .mlip import build_perovskite

    for a_el, b_el, x_el in itertools.product(a_list, b_list, x_list):
        if a_el == x_el or b_el == x_el:
            continue
        if proto == "perovskite" and a_el == b_el:
            continue
        if proto == "perovskite":
            atoms = build_perovskite(a_el, b_el, X=x_el, system="Pm-3m")
        else:
            atoms = _build_spinel(a_el, b_el, x_el)
        results.append({
            "formula": _extract_formula(atoms),
            "prototype": proto,
            "sites": {"A": a_el, "B": b_el, "X": x_el},
            "atoms": atoms,
        })
        if len(results) >= limit:
            break

    return results
