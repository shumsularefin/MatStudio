"""Elastic tensor and mechanical properties plugin (6x6 Voigt Cij via +/- strain)."""
from __future__ import annotations

import math

import numpy as np

from ..applications import P

PLUGIN = {
    "id": "elastic",
    "label": "Elastic tensor & mechanics",
    "group": "Mechanics",
    "needs": ["relaxed_structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: (
        0.016 * natoms * 12 * (15 if (params or {}).get("relax_ions", 1) else 1)
    ),
    "params": {
        "strain_mag": P("Strain magnitude", 0.01, 0.002, 0.03, 0.002),
        "relax_ions": P("Relax ions per strain (1 = yes)", 1, 0, 1, 1),
    },
    "outputs": {
        "C11_GPa": ("Elastic constant C11", "GPa"),
        "C12_GPa": ("Elastic constant C12", "GPa"),
        "C44_GPa": ("Elastic constant C44", "GPa"),
        "B_VRH_GPa": ("Bulk modulus (Voigt-Reuss-Hill)", "GPa"),
        "G_VRH_GPa": ("Shear modulus (Voigt-Reuss-Hill)", "GPa"),
        "E_VRH_GPa": ("Young's modulus (VRH)", "GPa"),
        "poisson_nu": ("Poisson ratio", ""),
        "pugh_ratio": ("Pugh ratio (B/G)", ""),
        "H_chen_GPa": ("Vickers hardness (Chen model)", "GPa"),
        "born_stable": ("Born mechanical stability", ""),
        "debye_T_elastic_K": ("Elastic Debye temperature", "K"),
    },
    "default_in_tiers": ["heavy", "ensemble"],
}

_EV_A3_TO_GPA = 160.2176634
_H_PLANCK = 6.62607015e-34
_K_BOLTZMANN = 1.380649e-23
_AMU_TO_KG = 1.66053906660e-27

# Voigt index -> (i, j) tensor indices; indices 3, 4, 5 use engineering shear strain gamma = 2*eps_ij.
_VOIGT_PAIRS = ((0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1))


def _strain_matrix(voigt_idx: int, mag: float) -> np.ndarray:
    """Return 3x3 symmetric strain tensor for a single Voigt component."""
    eps = np.zeros((3, 3), dtype=float)
    i, j = _VOIGT_PAIRS[voigt_idx]
    if i == j:
        eps[i, j] = mag
    else:
        eps[i, j] = 0.5 * mag
        eps[j, i] = 0.5 * mag
    return eps


def _stressed_atoms(base_atoms, voigt_idx: int, mag: float, calc, relax_ions: bool):
    """Apply Voigt strain `mag` on component `voigt_idx`, optionally relax ions, return stress (GPa)."""
    from ase.optimize import BFGS

    at = base_atoms.copy()
    deform = np.eye(3) + _strain_matrix(voigt_idx, mag)
    new_cell = base_atoms.cell.array @ deform.T
    at.set_cell(new_cell, scale_atoms=True)
    at.calc = calc
    if relax_ions and len(at) > 1:
        opt = BFGS(at, logfile=None)
        opt.run(fmax=0.02, steps=50)
    stress_ev_a3 = np.asarray(at.get_stress(voigt=True), dtype=float)
    return stress_ev_a3 * _EV_A3_TO_GPA


def _vrh_moduli(C: np.ndarray) -> tuple[float, float, float, float]:
    """Compute (B_VRH, G_VRH, E_VRH, poisson_nu) from symmetric 6x6 C in GPa."""
    c11, c22, c33 = C[0, 0], C[1, 1], C[2, 2]
    c12, c23, c13 = C[0, 1], C[1, 2], C[0, 2]
    c44, c55, c66 = C[3, 3], C[4, 4], C[5, 5]

    b_v = ((c11 + c22 + c33) + 2.0 * (c12 + c23 + c13)) / 9.0
    g_v = ((c11 + c22 + c33) - (c12 + c23 + c13) + 3.0 * (c44 + c55 + c66)) / 15.0

    try:
        S = np.linalg.inv(C)
    except np.linalg.LinAlgError:
        S = np.linalg.pinv(C)

    s_diag = S[0, 0] + S[1, 1] + S[2, 2]
    s_off = S[0, 1] + S[1, 2] + S[0, 2]
    s_shear = S[3, 3] + S[4, 4] + S[5, 5]

    b_denom = s_diag + 2.0 * s_off
    g_denom = 4.0 * s_diag - 4.0 * s_off + 3.0 * s_shear
    b_r = 1.0 / b_denom if abs(b_denom) > 1e-12 else b_v
    g_r = 15.0 / g_denom if abs(g_denom) > 1e-12 else g_v

    b_vrh = 0.5 * (b_v + b_r)
    g_vrh = 0.5 * (g_v + g_r)

    denom = 3.0 * b_vrh + g_vrh
    if abs(denom) > 1e-12:
        e_vrh = (9.0 * b_vrh * g_vrh) / denom
        nu = (3.0 * b_vrh - 2.0 * g_vrh) / (2.0 * denom)
    else:
        e_vrh = 0.0
        nu = 0.0
    return float(b_vrh), float(g_vrh), float(e_vrh), float(nu)


def _debye_temperature(atoms, b_gpa: float, g_gpa: float) -> float | None:
    """Compute Anderson isotropic elastic Debye temperature in K."""
    if b_gpa <= 0.0 or g_gpa <= 0.0:
        return None
    vol_m3 = float(atoms.get_volume()) * 1e-30
    mass_kg = float(atoms.get_masses().sum()) * _AMU_TO_KG
    if vol_m3 <= 0.0 or mass_kg <= 0.0:
        return None
    rho = mass_kg / vol_m3
    b_pa = b_gpa * 1e9
    g_pa = g_gpa * 1e9
    l_pa = b_pa + (4.0 / 3.0) * g_pa
    if l_pa <= 0.0:
        return None
    v_t = math.sqrt(g_pa / rho)
    v_l = math.sqrt(l_pa / rho)
    v_m = ((2.0 / (v_t ** 3) + 1.0 / (v_l ** 3)) / 3.0) ** (-1.0 / 3.0)
    prefactor = (3.0 * len(atoms) / (4.0 * math.pi * vol_m3)) ** (1.0 / 3.0)
    return float((_H_PLANCK / _K_BOLTZMANN) * prefactor * v_m)


def run(ctx) -> dict:
    """Compute 6x6 Voigt elastic tensor and derived mechanical properties."""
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

    params = getattr(ctx, "params", None) or {}
    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0]
    calc = ctx.calc(model_id)

    strain_mag = float(params.get("strain_mag", cfg.get("strain_mag", 0.01)))
    relax_ions = bool(params.get("relax_ions", cfg.get("relax_ions", 1)))
    control = getattr(ctx, "control", None)
    progress = getattr(ctx, "progress", None)
    stage = f"{model_id} elastic" if model_id else "elastic"

    C = np.zeros((6, 6), dtype=float)
    step = 0
    for j in range(6):
        if control is not None:
            if hasattr(control, "wait"):
                control.wait()
            if hasattr(control, "stopped") and control.stopped():
                from ..mlip import Cancelled
                raise Cancelled()

        s_plus = _stressed_atoms(at, j, +strain_mag, calc, relax_ions)
        step += 1
        if callable(progress):
            progress(step / 12.0, stage)

        if control is not None:
            if hasattr(control, "wait"):
                control.wait()
            if hasattr(control, "stopped") and control.stopped():
                from ..mlip import Cancelled
                raise Cancelled()

        s_minus = _stressed_atoms(at, j, -strain_mag, calc, relax_ions)
        step += 1
        if callable(progress):
            progress(step / 12.0, stage)

        C[:, j] = (s_plus - s_minus) / (2.0 * strain_mag)

    # Symmetrize Voigt stiffness matrix.
    C = 0.5 * (C + C.T)
    eigs = np.linalg.eigvalsh(C)
    born_stable = bool(np.all(eigs > 0.0))

    b_vrh, g_vrh, e_vrh, nu = _vrh_moduli(C)
    pugh = (b_vrh / g_vrh) if abs(g_vrh) > 1e-12 else None

    if b_vrh > 0.0 and g_vrh > 0.0:
        k = g_vrh / b_vrh
        h_chen = max(0.0, 2.0 * ((k * k * g_vrh) ** 0.585) - 3.0)
    else:
        h_chen = 0.0

    debye_t = _debye_temperature(at, b_vrh, g_vrh)

    warnings = getattr(ctx, "warnings", None)
    if not born_stable and isinstance(warnings, list):
        warnings.append(f"{model_id}: Born mechanical instability detected (negative elastic eigenvalue)")

    return {
        "C11_GPa": round(float(C[0, 0]), 2),
        "C12_GPa": round(float(C[0, 1]), 2),
        "C44_GPa": round(float(C[3, 3]), 2),
        "B_VRH_GPa": round(b_vrh, 2),
        "G_VRH_GPa": round(g_vrh, 2),
        "E_VRH_GPa": round(e_vrh, 2),
        "poisson_nu": round(nu, 4),
        "pugh_ratio": round(pugh, 3) if pugh is not None else None,
        "H_chen_GPa": round(h_chen, 2),
        "born_stable": born_stable,
        "debye_T_elastic_K": round(debye_t, 1) if debye_t is not None else None,
    }
