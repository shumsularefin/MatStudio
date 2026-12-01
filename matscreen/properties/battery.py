"""Battery intercalation voltage, capacity, volume change & ion-hop barrier plugin."""
from __future__ import annotations

from typing import Any

from ..applications import P

_MOBILE_IONS: dict[str, int] = {
    "Li": 1,
    "Na": 1,
    "K": 1,
    "Mg": 2,
    "Zn": 2,
}
_ION_ORDER = ("Li", "Na", "K", "Mg", "Zn")
_FARADAY_C_MOL = 96485.33212

# Per-(model_id, ion) cache of relaxed bulk metal energy per atom (eV/atom).
_METAL_REF_CACHE: dict[tuple[str, str], float] = {}

PLUGIN = {
    "id": "battery",
    "label": "Battery voltage, capacity & diffusion",
    "group": "Energy",
    "needs": ["relaxed_structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: 8.0 + 0.5 * natoms * int((params or {}).get("neb_images", 5)),
    "params": {
        "working_ion": {
            "label": "Working ion",
            "default": "auto",
            "options": ["auto", "Li", "Na", "K", "Mg", "Zn"],
        },
        "neb_images": P("NEB images", 5, 3, 9, 2),
    },
    "outputs": {
        "battery_active": ("Battery active (mobile ion present)", ""),
        "working_ion": ("Working ion", ""),
        "avg_voltage_V": ("Average voltage", "V"),
        "capacity_mAh_g": ("Theoretical capacity", "mAh/g"),
        "vol_change_pct": ("Volume change", "%"),
        "hop_barrier_eV": ("Ion migration barrier", "eV"),
    },
    "default_in_tiers": ["heavy", "ensemble"],
}


def _select_working_ion(symbols: list[str], requested: str | None) -> str | None:
    """Return the active mobile ion symbol, or None if not present."""
    counts: dict[str, int] = {}
    for s in symbols:
        if s in _MOBILE_IONS:
            counts[s] = counts.get(s, 0) + 1
    if not counts:
        return None
    req = (requested or "auto").strip()
    if req and req.lower() != "auto":
        return req if req in counts else None
    # Pick most abundant mobile ion, breaking ties by _ION_ORDER.
    return max(_ION_ORDER, key=lambda ion: (counts.get(ion, 0), -_ION_ORDER.index(ion))) if counts else None


def _metal_ref_energy_per_atom(ion: str, calc: Any, model_id: str | None) -> float:
    """Compute (and cache per model) bulk metal reference energy in eV/atom."""
    cache_key = (str(model_id or id(calc)), ion)
    if model_id and cache_key in _METAL_REF_CACHE:
        return _METAL_REF_CACHE[cache_key]

    import ase.build
    from ..mlip import relax as mlip_relax

    metal = ase.build.bulk(ion)
    r = mlip_relax(
        metal,
        calc,
        fmax=0.05,
        steps=20,
        keep_symmetry=True,
        relax_cell=True,
    )
    e_per_atom = float(r["energy"]) / len(r["atoms"])
    if model_id:
        _METAL_REF_CACHE[cache_key] = e_per_atom
    return e_per_atom


def _eval_energy(atoms: Any, calc: Any) -> float:
    """Evaluate single-point potential energy of an ASE Atoms object."""
    at = atoms.copy()
    at.calc = calc
    return float(at.get_potential_energy())


def _nearest_ion_pair(atoms: Any, ion_indices: list[int]) -> tuple[int, int]:
    """Return the pair of mobile-ion indices with minimum MIC distance."""
    best_pair = (ion_indices[0], ion_indices[1])
    best_d = float("inf")
    for i_pos, idx_a in enumerate(ion_indices[:-1]):
        for idx_b in ion_indices[i_pos + 1:]:
            d = float(atoms.get_distance(idx_a, idx_b, mic=True))
            if d < best_d:
                best_d = d
                best_pair = (idx_a, idx_b)
    return best_pair


def _estimate_hop_barrier(
    at_inter: Any,
    ion: str,
    calc: Any,
    n_images: int,
    neb_steps: int,
    control: Any = None,
) -> float:
    """Estimate ion-hop migration barrier (eV) via ASE NEB between nearest sites."""
    from ase.mep import NEB
    from ase.optimize import BFGS
    from ..mlip import relax as mlip_relax

    work = at_inter.copy()
    ion_indices = [i for i, s in enumerate(work.get_chemical_symbols()) if s == ion]

    # If only 1 mobile-ion site exists in the cell, replicate along shortest axis if small,
    # otherwise fall back to single-vacancy/interstitial midpoint hop estimate.
    if len(ion_indices) < 2:
        if len(work) <= 12:
            lengths = work.cell.lengths()
            min_ax = int(min(range(3), key=lambda k: lengths[k]))
            rep = [1, 1, 1]
            rep[min_ax] = 2
            work = work.repeat(rep)
            ion_indices = [i for i, s in enumerate(work.get_chemical_symbols()) if s == ion]

    if len(ion_indices) < 2:
        # Single-vacancy hop estimate across half the shortest lattice vector.
        idx = ion_indices[0]
        e0 = _eval_energy(work, calc)
        mid = work.copy()
        vec = 0.5 * work.cell[int(min(range(3), key=lambda k: work.cell.lengths()[k]))]
        mid.positions[idx] = mid.positions[idx] + vec
        e_mid = _eval_energy(mid, calc)
        return round(max(0.0, e_mid - e0), 4)

    idx_a, idx_b = _nearest_ion_pair(work, ion_indices)
    hop_vec = work.get_distance(idx_a, idx_b, mic=True, vector=True)

    # Create vacancy at idx_b for initial state; hop idx_a -> idx_b for final state.
    initial = work.copy()
    del initial[idx_b]
    new_a = idx_a if idx_a < idx_b else idx_a - 1

    # Quick fixed-cell relaxation of initial endpoint.
    initial = mlip_relax(
        initial,
        calc,
        fmax=0.08,
        steps=15,
        keep_symmetry=False,
        relax_cell=False,
        control=control,
    )["atoms"]

    final = initial.copy()
    final.positions[new_a] = final.positions[new_a] + hop_vec
    final = mlip_relax(
        final,
        calc,
        fmax=0.08,
        steps=15,
        keep_symmetry=False,
        relax_cell=False,
        control=control,
    )["atoms"]

    n_total = max(3, int(n_images))
    images = [initial.copy()] + [initial.copy() for _ in range(n_total - 2)] + [final.copy()]
    for img in images:
        img.calc = calc

    neb = NEB(images, climb=False, allow_shared_calculator=True)
    try:
        neb.interpolate(method="idpp", mic=True)
    except Exception:
        neb.interpolate(mic=True)

    # Two-stage VTST CI-NEB: pre-relax band with climb=False, then refine saddle with climb=True.
    total_steps = max(5, int(neb_steps))
    pre_steps = max(2, total_steps // 2)
    ci_steps = max(3, total_steps - pre_steps)

    if control is not None and hasattr(control, "check"):
        control.check()
    opt = BFGS(neb, logfile=None)
    opt.run(fmax=0.20, steps=pre_steps)

    if control is not None and hasattr(control, "check"):
        control.check()
    ci_neb = NEB(images, climb=True, allow_shared_calculator=True)
    ci_opt = BFGS(ci_neb, logfile=None)
    ci_opt.run(fmax=0.10, steps=ci_steps)

    energies = [float(img.get_potential_energy()) for img in images]
    e_base = min(energies[0], energies[-1])
    barrier = max(0.0, max(energies) - e_base)
    return round(float(barrier), 4)


def run(ctx) -> dict:
    """Compute topotactic voltage, capacity, volume change, and NEB hop barrier."""
    at = getattr(ctx, "relaxed", None) or getattr(ctx, "atoms", None)
    if at is None:
        return {}

    cfg = getattr(ctx, "cfg", None) or {}
    params = getattr(ctx, "params", None) or {}
    requested_ion = params.get("working_ion", cfg.get("working_ion", "auto"))
    ion = _select_working_ion(at.get_chemical_symbols(), requested_ion)

    if ion is None:
        return {
            "battery_active": False,
            "working_ion": "",
            "avg_voltage_V": None,
            "capacity_mAh_g": None,
            "vol_change_pct": None,
            "hop_barrier_eV": None,
        }

    ion_indices = [i for i, s in enumerate(at.get_chemical_symbols()) if s == ion]
    n_ions = len(ion_indices)
    if n_ions == len(at):
        # Pure elemental metal cannot be de-intercalated into a host framework.
        return {
            "battery_active": False,
            "working_ion": ion,
            "avg_voltage_V": None,
            "capacity_mAh_g": None,
            "vol_change_pct": None,
            "hop_barrier_eV": None,
        }

    from ..mlip import relax as mlip_relax

    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0]
    calc = ctx.calc(model_id)
    control = getattr(ctx, "control", None)
    progress = getattr(ctx, "progress", None)
    log = getattr(ctx, "log", None)
    name = getattr(ctx, "name", None) or at.get_chemical_formula(mode="reduce", empirical=False)

    if callable(log):
        log(f"  {name}: battery screening ({ion}, {n_ions} mobile ions)")
    if callable(progress):
        progress(0.1, "battery: metal ref")

    z = _MOBILE_IONS[ion]
    e_metal = _metal_ref_energy_per_atom(ion, calc, model_id)
    e_inter = _eval_energy(at, calc)

    # Topotactic de-intercalation: remove all working ions and relax host.
    at_deinter = at.copy()
    del at_deinter[[i for i, s in enumerate(at_deinter.get_chemical_symbols()) if s == ion]]

    if callable(progress):
        progress(0.3, "battery: de-intercalated relax")

    relax_steps = int(params.get("battery_relax_steps", cfg.get("battery_relax_steps", 25)))
    r_deinter = mlip_relax(
        at_deinter,
        calc,
        fmax=0.05,
        steps=relax_steps,
        keep_symmetry=True,
        relax_cell=True,
        control=control,
    )
    e_deinter = float(r_deinter["energy"])
    v_inter = float(at.get_volume())
    v_deinter = float(r_deinter["atoms"].get_volume())

    avg_voltage = -(e_inter - e_deinter - n_ions * e_metal) / (n_ions * z)
    total_mass_g_mol = float(sum(at.get_masses()))
    capacity = (n_ions * z * _FARADAY_C_MOL) / (3.6 * total_mass_g_mol)
    # Volume change upon de-intercalation (%).
    vol_change = 100.0 * (v_deinter - v_inter) / v_inter if v_inter > 0 else 0.0

    if callable(progress):
        progress(0.6, "battery: ion-hop NEB")

    neb_images = int(params.get("neb_images", cfg.get("neb_images", 5)))
    neb_steps = int(params.get("neb_steps", cfg.get("neb_steps", 15)))
    hop_barrier = _estimate_hop_barrier(
        at,
        ion=ion,
        calc=calc,
        n_images=neb_images,
        neb_steps=neb_steps,
        control=control,
    )

    if callable(progress):
        progress(1.0, "battery: done")

    warnings = getattr(ctx, "warnings", None)
    if isinstance(warnings, list):
        warnings.append(
            f"{model_id or 'MLIP'}: battery voltage/barrier are MLIP topotactic estimates (no electrolyte/SEI)"
        )

    return {
        "battery_active": True,
        "working_ion": ion,
        "avg_voltage_V": round(float(avg_voltage), 3),
        "capacity_mAh_g": round(float(capacity), 2),
        "vol_change_pct": round(float(vol_change), 2),
        "hop_barrier_eV": hop_barrier,
    }
