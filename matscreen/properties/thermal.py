"""Thermal expansion, heat capacity (Cp), and lattice thermal conductivity plugin."""
from __future__ import annotations

from typing import Any

from ..applications import P

PLUGIN = {
    "id": "thermal",
    "label": "Thermal expansion, Cp & thermal conductivity",
    "group": "Thermal",
    "needs": ["relaxed_structure"],
    "after": ["relax", "phonons", "elastic"],
    "cost": lambda natoms, params: 0.08 * natoms + 3.0,
    "params": {
        "T_K": P("Target temperature", 300, 100, 1500, 50, "K"),
    },
    "outputs": {
        "alpha_V_1e5_K": ("Volumetric thermal expansion α_V", "10⁻⁵ K⁻¹"),
        "Cp_J_mol_K": ("Heat capacity Cp (per atom-mol)", "J/(mol·K)"),
        "kappa_L_W_mK": ("Lattice thermal conductivity κ_L (Slack est.)", "W/(m·K)"),
    },
    "default_in_tiers": ["heavy", "ensemble"],
}

_EV_A3_TO_GPA = 160.2176634
_HBAR_OVER_KB = 7.63823258e-12  # K * s
_R_GAS = 8.314462618  # J / (mol * K)
_N_AVO = 6.02214076e23  # 1 / mol
_AMU_TO_KG = 1.6605390666e-27


def _check_vacuum(ctx: Any, at: Any, cfg: dict) -> int | None:
    if hasattr(ctx, "vacuum_axis"):
        return ctx.vacuum_axis
    if cfg.get("auto_2d", True):
        from ..mlip import vacuum_axis
        return vacuum_axis(at)
    return None


def _primitive_natoms(at: Any) -> int:
    """Return number of atoms in the primitive cell (falls back to len(at))."""
    try:
        import spglib

        cell = (at.cell.array, at.get_scaled_positions(), at.get_atomic_numbers())
        prim = spglib.find_primitive(cell, symprec=1e-3)
        if prim is not None:
            return max(1, int(len(prim[2])))
    except Exception:
        pass
    return max(1, len(at))


def _fit_birch_murnaghan(vols: list[float], engs: list[float]) -> tuple[float, float]:
    """Fit 3rd-order Birch-Murnaghan EOS -> (B0_GPa, B0_prime)."""
    import numpy as np
    from ase.eos import EquationOfState
    from scipy.optimize import curve_fit

    v_arr = np.asarray(vols, dtype=float)
    e_arr = np.asarray(engs, dtype=float)
    eos = EquationOfState(v_arr, e_arr, eos="birchmurnaghan")
    v0_init, e0_init, b_init = eos.fit()
    b0_gpa_init = max(1.0, float(b_init) * _EV_A3_TO_GPA)

    def _bm3(v, e0, v0, b0_ev_a3, bp):
        eta = (v0 / v) ** (2.0 / 3.0) - 1.0
        return e0 + (9.0 * v0 * b0_ev_a3 / 16.0) * (
            (eta ** 3) * bp + (eta ** 2) * (6.0 - 4.0 * (v0 / v) ** (2.0 / 3.0))
        )

    try:
        popt, _ = curve_fit(
            _bm3,
            v_arr,
            e_arr,
            p0=[float(e0_init), float(v0_init), float(b_init), 4.0],
            bounds=(
                [-np.inf, 0.5 * float(v0_init), 1e-4, 1.0],
                [np.inf, 1.5 * float(v0_init), 10.0, 10.0],
            ),
            maxfev=5000,
        )
        b0_gpa = float(popt[2]) * _EV_A3_TO_GPA
        bp = float(popt[3])
        return b0_gpa, bp
    except Exception:
        return b0_gpa_init, 4.0


def _quick_eos_points(at: Any, calc: Any, control: Any = None) -> tuple[list[float], list[float]]:
    """Evaluate 5-point isotropic volume-strain curve around relaxed cell."""
    import numpy as np

    vols: list[float] = []
    engs: list[float] = []
    for s in np.linspace(0.96, 1.04, 5):
        if control is not None and getattr(control, "stopped", False):
            break
        c = at.copy()
        c.set_cell(at.cell * (float(s) ** (1.0 / 3.0)), scale_atoms=True)
        c.calc = calc
        vols.append(float(c.get_volume()))
        engs.append(float(c.get_potential_energy()))
    return vols, engs


def _debye_cv(theta_d: float, t_k: float) -> float:
    """Molar Debye heat capacity Cv per atom-mol in J/(mol*K)."""
    import math
    from scipy.integrate import quad

    if theta_d <= 0.0:
        return 3.0 * _R_GAS
    x_d = theta_d / t_k
    if x_d < 1e-4:
        return 3.0 * _R_GAS * (1.0 - (x_d ** 2) / 20.0)

    upper = min(x_d, 100.0)

    def _integrand(x: float) -> float:
        ex = math.exp(x)
        denom = ex - 1.0
        return (x ** 4) * ex / (denom * denom)

    val, _ = quad(_integrand, 1e-8, upper, limit=100)
    return 9.0 * _R_GAS * ((t_k / theta_d) ** 3) * val


def _debye_temp(at: Any, b_gpa: float, g_gpa: float | None = None) -> float:
    """Estimate acoustic Debye temperature (K) from B (and G if available)."""
    import math

    natoms = len(at)
    vol_m3 = float(at.get_volume()) * 1e-30
    mass_kg = float(sum(at.get_masses())) * _AMU_TO_KG
    rho = mass_kg / vol_m3

    b_pa = max(1e6, b_gpa * 1e9)
    if g_gpa is not None and g_gpa > 0.0:
        g_pa = g_gpa * 1e9
    else:
        # Isotropic Poisson ratio nu = 0.25 -> G = 0.6 * B
        g_pa = 0.6 * b_pa

    v_l = math.sqrt((b_pa + (4.0 / 3.0) * g_pa) / rho)
    v_t = math.sqrt(g_pa / rho)
    v_m = ((1.0 / 3.0) * (2.0 / (v_t ** 3) + 1.0 / (v_l ** 3))) ** (-1.0 / 3.0)
    return _HBAR_OVER_KB * ((6.0 * (math.pi ** 2) * natoms / vol_m3) ** (1.0 / 3.0)) * v_m


def _slack_kappa_l(at: Any, theta_d: float, gamma: float, t_k: float) -> float:
    """Estimate lattice thermal conductivity (W/(m*K)) via Slack's equation."""
    import numpy as np

    n_prim = _primitive_natoms(at)
    m_avg = float(np.mean(at.get_masses()))
    delta = float(at.get_volume() / len(at)) ** (1.0 / 3.0)
    theta_a = theta_d / (n_prim ** (1.0 / 3.0))

    a_gamma = 2.43e-6 / (1.0 - 0.514 / gamma + 0.228 / (gamma ** 2))
    return a_gamma * m_avg * (theta_a ** 3) * delta / ((gamma ** 2) * (n_prim ** (2.0 / 3.0)) * t_k)


def _try_phono3py(
    at: Any,
    get_calc: Any,
    t_k: float,
    *,
    model_id: str | None = None,
    max_bte_atoms: int = 4,
    supercell_matrix: tuple[int, int, int] = (2, 2, 2),
    mesh_numbers: tuple[int, int, int] = (7, 7, 7),
    cutoff_pair_distance: float = 4.0,
    distance: float = 0.03,
    control: Any = None,
) -> dict | None:
    """Compute lattice thermal conductivity via phono3py BTE when available and small enough."""
    if at is None or len(at) == 0 or len(at) > int(max_bte_atoms):
        return None
    try:
        import math
        import numpy as np
        from ase import Atoms
        from phono3py import Phono3py
        from phonopy.structure.atoms import PhonopyAtoms
    except ImportError:
        return None

    if get_calc is None:
        return None

    try:
        if callable(get_calc):
            try:
                calc = get_calc(model_id)
            except TypeError:
                calc = get_calc()
        else:
            calc = get_calc
        if calc is None:
            return None

        ph_atoms = PhonopyAtoms(
            symbols=at.get_chemical_symbols(),
            cell=at.cell.array,
            scaled_positions=at.get_scaled_positions(),
        )
        ph3 = Phono3py(
            ph_atoms,
            supercell_matrix=list(supercell_matrix),
            primitive_matrix="auto",
            log_level=0,
        )
        ph3.generate_displacements(
            distance=float(distance),
            cutoff_pair_distance=float(cutoff_pair_distance),
        )
        scells = ph3.supercells_with_displacements
        if not scells:
            return None

        n_sc = len(ph3.supercell)
        forces: list[Any] = []
        for sc in scells:
            if control is not None and getattr(control, "stopped", False):
                return None
            if sc is None:
                forces.append(np.zeros((n_sc, 3), dtype=float))
                continue
            sc_atoms = Atoms(
                symbols=sc.symbols,
                cell=sc.cell,
                scaled_positions=sc.scaled_positions,
                pbc=True,
            )
            sc_atoms.calc = calc
            forces.append(np.asarray(sc_atoms.get_forces(), dtype=float))

        ph3.forces = np.asarray(forces, dtype=float)
        ph3.produce_fc2()
        ph3.produce_fc3()
        ph3.mesh_numbers = list(mesh_numbers)
        ph3.init_phph_interaction()
        ph3.run_thermal_conductivity(temperatures=[max(1.0, float(t_k))])

        tc = getattr(ph3, "thermal_conductivity", None)
        kappa_raw = getattr(tc, "kappa", None) if tc is not None else None
        if kappa_raw is None:
            return None
        kappa_arr = np.asarray(kappa_raw, dtype=float)
        if kappa_arr.size < 6:
            return None
        diag = kappa_arr.reshape(-1, 6)[0, :3]
        finite = diag[np.isfinite(diag) & (diag > 0.0)]
        if finite.size == 0:
            return None
        kappa_l = float(np.mean(finite))
        if not math.isfinite(kappa_l) or kappa_l <= 0.0:
            return None
        return {
            "kappa_L_W_mK": round(kappa_l, 3),
            "kappa_L_source": "phono3py-BTE",
        }
    except Exception:
        return None


def run(ctx) -> dict:
    """Compute alpha_V, Cp, and kappa_L (phono3py BTE when enabled/small, else Slack/Debye)."""
    at = getattr(ctx, "relaxed", None) or getattr(ctx, "atoms", None)
    if at is None:
        return {}

    cfg = getattr(ctx, "cfg", None) or {}
    if _check_vacuum(ctx, at, cfg) is not None:
        return {}

    params = getattr(ctx, "params", None) or {}
    t_k = max(1.0, float(params.get("T_K", cfg.get("T_K", 300.0))))
    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0]
    row = getattr(ctx, "row", None) or {}
    warnings = getattr(ctx, "warnings", None)
    progress = getattr(ctx, "progress", None)
    control = getattr(ctx, "control", None)

    stage = f"{model_id} thermal" if model_id else "thermal"
    if callable(progress):
        progress(0.1, stage)

    calc_fn = getattr(ctx, "calc", None)
    phono3py_bte = params.get("phono3py_bte", cfg.get("phono3py_bte"))
    default_max = 8 if phono3py_bte is True else 4
    max_bte_atoms = int(params.get("max_bte_atoms", cfg.get("max_bte_atoms", default_max)))
    bte_enabled = (
        phono3py_bte is not False
        and (phono3py_bte is True or len(at) <= 4)
        and len(at) <= max_bte_atoms
    )
    ph3 = (
        _try_phono3py(
            at,
            calc_fn,
            t_k,
            model_id=model_id,
            max_bte_atoms=max_bte_atoms,
            control=control,
        )
        if (bte_enabled and callable(calc_fn))
        else None
    )

    b_gpa = row.get("B_GPa") or row.get("B_VRH_GPa") or row.get("elastic_B_GPa")
    g_gpa = row.get("G_GPa") or row.get("G_VRH_GPa") or row.get("elastic_G_GPa")
    theta_d = row.get("debye_T_K") or row.get("theta_D_K") or row.get("debye_temp_K")
    gamma = row.get("gruneisen")

    bp = None
    eos_pts = row.get("eos_points")
    if eos_pts and (b_gpa is None or b_gpa <= 0 or gamma is None):
        vols = [float(p[0]) for p in eos_pts]
        engs = [float(p[1]) for p in eos_pts]
        b_fit, bp = _fit_birch_murnaghan(vols, engs)
        if b_gpa is None or float(b_gpa) <= 0:
            b_gpa = b_fit

    need_eos = b_gpa is None or float(b_gpa) <= 0 or (gamma is None and bp is None)
    if need_eos and callable(calc_fn):
        if callable(progress):
            progress(0.3, stage)
        calc = calc_fn(model_id)
        vols, engs = _quick_eos_points(at, calc, control=control)
        if len(vols) >= 4:
            b_fit, bp = _fit_birch_murnaghan(vols, engs)
            if b_gpa is None or float(b_gpa) <= 0:
                b_gpa = b_fit

    if b_gpa is None or float(b_gpa) <= 0:
        if ph3 is not None:
            if callable(progress):
                progress(1.0, stage)
            return ph3
        if isinstance(warnings, list):
            warnings.append("thermal: could not determine positive bulk modulus")
        return {}
    b_gpa = float(b_gpa)

    if gamma is None:
        # Dugdale-MacDonald relation: gamma = 0.5 * B0' - 0.5
        gamma_raw = 0.5 * (bp if bp is not None else 4.0) - 0.5
        gamma = max(0.3, min(4.0, float(gamma_raw)))
    else:
        gamma = max(0.3, float(gamma))

    if theta_d is None or float(theta_d) <= 0:
        theta_d = _debye_temp(at, b_gpa, float(g_gpa) if g_gpa is not None else None)
    else:
        theta_d = float(theta_d)

    if callable(progress):
        progress(0.8, stage)

    cv = _debye_cv(theta_d, t_k)
    v_mol = (float(at.get_volume()) / len(at)) * 1e-30 * _N_AVO
    alpha_v = (gamma * cv) / (b_gpa * 1e9 * v_mol)
    cp = cv * (1.0 + gamma * alpha_v * t_k)

    if ph3 is not None:
        kappa_l = float(ph3["kappa_L_W_mK"])
        kappa_source = ph3.get("kappa_L_source", "phono3py-BTE")
        if isinstance(warnings, list):
            prefix = f"{model_id}: " if model_id else ""
            warnings.append(f"{prefix}κ_L computed via phono3py-BTE (3rd-order IFCs); α_V/Cp via EOS+Debye")
    else:
        kappa_l = _slack_kappa_l(at, theta_d, gamma, t_k)
        kappa_source = "Slack/Debye"
        if isinstance(warnings, list):
            prefix = f"{model_id}: " if model_id else ""
            warnings.append(f"{prefix}κ_L is a Slack/Debye estimate (not full BTE/phono3py)")

    if callable(progress):
        progress(1.0, stage)

    return {
        "alpha_V_1e5_K": round(alpha_v * 1e5, 3),
        "Cp_J_mol_K": round(cp, 3),
        "kappa_L_W_mK": round(kappa_l, 3),
        "kappa_L_source": kappa_source,
    }
