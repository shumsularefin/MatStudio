"""van der Waals / D3 dispersion energy plugin (torch-dftd, dftd3, or offline Grimme-D2)."""
from __future__ import annotations

import math
from typing import Any

from ..applications import P

PLUGIN: dict[str, Any] = {
    "id": "dispersion",
    "label": "van der Waals / D3 dispersion",
    "group": "Stability",
    "needs": ["relaxed_structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: 0.01 * natoms + 0.2,
    "params": {
        "rcut_A": P("Dispersion cutoff", 12.0, 6.0, 20.0, 1.0, "Å"),
    },
    "outputs": {
        "E_disp_eV_atom": ("Dispersion energy per atom", "eV/atom"),
        "E_disp_total_eV": ("Total dispersion energy", "eV"),
        "disp_method": ("Dispersion method", ""),
        "vdw_significant": ("Significant vdW contribution", ""),
    },
    "default_in_tiers": ["heavy", "ensemble"],
}

# Representative Grimme-D2 C6 (J*nm^6/mol) and R0 (Å) for common elements;
# other elements fall back smoothly by atomic number / covalent radius.
_D2_C6: dict[str, float] = {
    "H": 0.14, "He": 0.08, "Li": 1.61, "Be": 1.61, "B": 3.13, "C": 1.75, "N": 1.23, "O": 0.70,
    "F": 0.75, "Ne": 0.63, "Na": 5.71, "Mg": 5.71, "Al": 10.79, "Si": 9.23, "P": 7.84, "S": 5.57,
    "Cl": 5.07, "Ar": 4.61, "K": 10.80, "Ca": 10.80, "Sc": 10.80, "Ti": 10.80, "V": 10.80,
    "Cr": 10.80, "Mn": 10.80, "Fe": 10.80, "Co": 10.80, "Ni": 10.80, "Cu": 10.80, "Zn": 10.80,
    "Ga": 16.99, "Ge": 17.10, "As": 16.37, "Se": 12.64, "Br": 12.47, "Kr": 12.01,
    "Mo": 24.67, "W": 24.67, "Sr": 24.67, "Nd": 24.67,
}
_D2_R0: dict[str, float] = {
    "H": 1.001, "C": 1.452, "N": 1.397, "O": 1.342, "F": 1.287, "Si": 1.716, "P": 1.705,
    "S": 1.683, "Cl": 1.639, "Ti": 1.562, "Fe": 1.562, "Co": 1.562, "Ni": 1.562, "Cu": 1.562,
    "Mo": 1.639, "W": 1.639, "Sr": 1.760, "Nd": 1.760,
}
_J_NM6_MOL_TO_EV_A6 = 10.36427  # 1 J*nm^6/mol in eV*Å^6


def _grimme_d2_fallback(atoms, rcut_A: float) -> float:
    """Compute pairwise PBE-D2 dispersion energy (eV) using ASE neighbor_list."""
    from ase.data import covalent_radii
    from ase.neighborlist import neighbor_list

    syms = atoms.get_chemical_symbols()
    nums = atoms.get_atomic_numbers()
    i_idx, j_idx, dists = neighbor_list("ijd", atoms, rcut_A)
    s6 = 0.75  # PBE scaling
    d_damp = 20.0
    e_total = 0.0
    for a, b, r in zip(i_idx, j_idx, dists):
        if r < 0.4:
            continue
        sa, sb = syms[a], syms[b]
        c6_a = _D2_C6.get(sa, max(0.5, 0.4 * nums[a])) * _J_NM6_MOL_TO_EV_A6
        c6_b = _D2_C6.get(sb, max(0.5, 0.4 * nums[b])) * _J_NM6_MOL_TO_EV_A6
        r0_a = _D2_R0.get(sa, max(1.1, float(covalent_radii[nums[a]]) * 1.25))
        r0_b = _D2_R0.get(sb, max(1.1, float(covalent_radii[nums[b]]) * 1.25))
        c6_ab = math.sqrt(c6_a * c6_b)
        r0_ab = r0_a + r0_b
        f_damp = 1.0 / (1.0 + math.exp(-d_damp * (r / r0_ab - 1.0)))
        e_total -= 0.5 * s6 * f_damp * c6_ab / (r ** 6)
    return float(e_total)


def run(ctx) -> dict:
    """Evaluate van der Waals / D3 dispersion energy for a structure."""
    at = getattr(ctx, "relaxed", None) or getattr(ctx, "atoms", None)
    if at is None:
        return {}
    params = getattr(ctx, "params", None) or getattr(ctx, "cfg", None) or {}
    rcut = float(params.get("rcut_A", 12.0))
    natoms = max(len(at), 1)

    e_disp = None
    method = "Grimme-D2 (offline)"
    try:
        from torch_dftd.torch_dftd3_calculator import TorchDFTD3Calculator

        calc = TorchDFTD3Calculator(xc="pbe", damping="bj", cutoff=rcut * 1.889726)
        tmp = at.copy()
        tmp.calc = calc
        e_disp = float(tmp.get_potential_energy())
        method = "torch-dftd3 (PBE-D3BJ)"
    except Exception:
        try:
            from dftd3.ase import DFTD3

            calc = DFTD3(method="PBE", damping="d3bj")
            tmp = at.copy()
            tmp.calc = calc
            e_disp = float(tmp.get_potential_energy())
            method = "dftd3 (PBE-D3BJ)"
        except Exception:
            e_disp = _grimme_d2_fallback(at, rcut)
            warnings_list = getattr(ctx, "warnings", None)
            if isinstance(warnings_list, list):
                warnings_list.append(
                    "Dispersion estimated with pairwise Grimme-D2 fallback "
                    "(install torch-dftd or dftd3 for full PBE-D3BJ)."
                )

    e_per_atom = round(e_disp / natoms, 5)
    dim = (getattr(ctx, "row", None) or {}).get("dimensionality")
    vdw_sig = bool(abs(e_per_atom) >= 0.05 or dim in ("2D", "1D", "0D", "layered"))
    return {
        "E_disp_eV_atom": e_per_atom,
        "E_disp_total_eV": round(e_disp, 5),
        "disp_method": method,
        "vdw_significant": vdw_sig,
    }
