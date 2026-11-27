"""Phonon and dynamical stability plugin (phonopy with ASE Phonons fallback)."""
from __future__ import annotations

import importlib.util
import tempfile
from pathlib import Path

from ..applications import P

PLUGIN = {
    "id": "phonons",
    "label": "Phonons (dynamical stability)",
    "group": "Stability",
    "needs": ["relaxed_structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: 5 * natoms * (max(1, int((params or {}).get("supercell", 2))) ** 3),
    "params": {
        "supercell": P("Supercell size", 2, 1, 4, 1),
        "displacement_A": P("Finite displacement", 0.02, 0.005, 0.05, 0.005, "Å"),
    },
    "outputs": {
        "min_freq_THz": ("Lowest phonon frequency", "THz"),
        "dyn_stable": ("Dynamically stable", ""),
        "debye_T_K": ("Phonon Debye temperature", "K"),
        "F_vib_300K_eV_atom": ("Vibrational free energy (300 K)", "eV/atom"),
    },
    "default_in_tiers": ["heavy", "ensemble"],
}


def _compute_thermo_and_dos(
    freqs_thz,
    weights,
    n_atoms: int,
    temp_k: float = 300.0,
) -> tuple[float, float, "np.ndarray", "np.ndarray"]:
    """Compute Debye temperature (K), F_vib(T) (eV/atom), and broadened DOS grid."""
    import numpy as np
    from ase import units

    freqs = np.asarray(freqs_thz, dtype=float).ravel()
    wts = np.asarray(weights, dtype=float).ravel()

    thz_to_ev = units._hplanck / units._e * 1e12
    pos_mask = freqs > 1e-3
    if np.any(pos_mask) and np.sum(wts[pos_mask]) > 0:
        f_pos = freqs[pos_mask]
        w_pos = wts[pos_mask]
        e_pos = f_pos * thz_to_ev
        w_norm = w_pos * (3.0 * n_atoms / float(np.sum(w_pos)))
        kbt = units.kB * temp_k
        f_vib = float(np.sum(w_norm * (0.5 * e_pos + kbt * np.log1p(-np.exp(-e_pos / kbt)))) / n_atoms)
        e2_mean = float(np.sum(w_norm * (e_pos ** 2)) / np.sum(w_norm))
        debye_t = float(np.sqrt(5.0 / 3.0 * e2_mean) / units.kB)
    else:
        f_vib = 0.0
        debye_t = 0.0

    f_min = min(0.0, float(np.min(freqs))) - 0.5 if freqs.size else -0.5
    f_max = max(1.0, float(np.max(freqs))) + 0.5 if freqs.size else 1.0
    grid = np.arange(f_min, f_max + 0.05, 0.05)
    sigma = 0.15
    if freqs.size:
        diff = (grid[:, None] - freqs[None, :]) / sigma
        dos_vals = np.sum(wts[None, :] * np.exp(-0.5 * diff ** 2), axis=1) / (sigma * np.sqrt(2.0 * np.pi))
    else:
        dos_vals = np.zeros_like(grid)
    return debye_t, f_vib, grid, dos_vals


def _high_symm_qpath(at) -> list | None:
    """Return high-symmetry q-point path if pymatgen cell matches `at`, else None."""
    try:
        import numpy as np
        from pymatgen.io.ase import AseAtomsAdaptor
        from pymatgen.symmetry.bandstructure import HighSymmKpath

        struct = AseAtomsAdaptor.get_structure(at)
        kpath = HighSymmKpath(struct)
        if len(kpath.prim) != len(at):
            return None
        if not np.allclose(kpath.prim.lattice.matrix, at.cell[:], atol=1e-2):
            return None
        kpts_line, _ = kpath.get_kpoints(line_density=10)
        return kpts_line
    except Exception:
        return None


def _run_phonopy(at, calc, sc: int, delta: float, progress, control):
    """Compute phonon properties using phonopy (+ seekpath if available)."""
    import numpy as np
    from ase import Atoms, units
    from phonopy import Phonopy
    from phonopy.structure.atoms import PhonopyAtoms

    ph_atoms = PhonopyAtoms(
        symbols=at.get_chemical_symbols(),
        cell=at.get_cell()[:],
        scaled_positions=at.get_scaled_positions(),
    )
    ph = Phonopy(ph_atoms, supercell_matrix=[[sc, 0, 0], [0, sc, 0], [0, 0, sc]])
    ph.generate_displacements(distance=delta)
    scells = ph.supercells_with_displacements

    forces_list = []
    n_sc = len(scells)
    for idx, scell in enumerate(scells):
        if control is not None and hasattr(control, "check"):
            control.check()
        if callable(progress):
            progress(0.1 + 0.7 * (idx / max(1, n_sc)), f"phonons ({idx + 1}/{n_sc})")
        ase_sc = Atoms(
            symbols=scell.symbols,
            cell=scell.cell,
            scaled_positions=scell.scaled_positions,
            pbc=True,
        )
        ase_sc.calc = calc
        forces_list.append(ase_sc.get_forces())

    ph.forces = forces_list
    ph.produce_force_constants()
    ph.symmetrize_force_constants()

    ph.run_mesh([9, 9, 9])
    mesh = ph.get_mesh_dict()
    freqs = np.asarray(mesh["frequencies"], dtype=float)
    wts = np.asarray(mesh["weights"], dtype=float)
    wts_2d = np.broadcast_to(wts[:, None], freqs.shape)
    wts_norm = wts_2d * (3.0 * len(at) / float(np.sum(wts_2d)))

    min_freq = float(np.min(freqs))
    if importlib.util.find_spec("seekpath") is not None:
        try:
            ph.auto_band_structure()
            bs = ph.get_band_structure_dict()
            for seg in bs.get("frequencies", []):
                min_freq = min(min_freq, float(np.min(seg)))
        except Exception:
            pass
    else:
        qpts = _high_symm_qpath(at)
        if qpts is not None:
            try:
                ph.run_band_structure([qpts])
                bs = ph.get_band_structure_dict()
                for seg in bs.get("frequencies", []):
                    min_freq = min(min_freq, float(np.min(seg)))
            except Exception:
                pass

    debye_t, _, grid, dos_vals = _compute_thermo_and_dos(freqs, wts_norm, len(at), temp_k=300.0)
    ph.run_thermal_properties(t_min=300.0, t_max=300.0, t_step=10.0)
    tp = ph.get_thermal_properties_dict()
    kj_mol_to_ev = 1000.0 / (units._Nav * units._e)
    f_vib = float(tp["free_energy"][0]) * kj_mol_to_ev / len(at)
    return min_freq, debye_t, f_vib, grid, dos_vals


def _run_ase_phonons(at, calc, sc: int, delta: float, progress, control):
    """Fallback phonon calculation using ase.phonons.Phonons."""
    import numpy as np
    from ase import units
    from ase.phonons import Phonons

    if callable(progress):
        progress(0.15, "phonons (ASE)")
    with tempfile.TemporaryDirectory() as tmp:
        ph = Phonons(
            at,
            calc,
            supercell=(sc, sc, sc),
            name=str(Path(tmp) / "phonon"),
            delta=delta,
        )
        ph.run()
        if control is not None and hasattr(control, "check"):
            control.check()
        ph.read(acoustic=True)

        if callable(progress):
            progress(0.85, "phonon DOS")
        dos = ph.get_dos(kpts=(9, 9, 9), verbose=False)
        e_ev = np.asarray(dos.get_energies(), dtype=float)
        weights = np.asarray(dos.get_weights(), dtype=float)
        ev_to_thz = units._e / units._hplanck * 1e-12
        freqs_thz = e_ev * ev_to_thz
        min_freq = float(np.min(freqs_thz))

        qpts = _high_symm_qpath(at)
        if qpts is not None:
            try:
                path_ev = ph.band_structure(qpts, verbose=False)
                min_freq = min(min_freq, float(np.min(path_ev) * ev_to_thz))
            except Exception:
                pass

    debye_t, f_vib, grid, dos_vals = _compute_thermo_and_dos(freqs_thz, weights, len(at), temp_k=300.0)
    return min_freq, debye_t, f_vib, grid, dos_vals


def _write_phonon_dos(out_dir: Path, grid, dos_vals) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = ["# freq_THz\tdos_states_per_THz_cell\n"]
    for f, d in zip(grid, dos_vals):
        lines.append(f"{float(f):.4f}\t{float(d):.6f}\n")
    (out_dir / "phonon_dos.dat").write_text("".join(lines), encoding="utf-8")


def run(ctx) -> dict:
    """Compute harmonic phonon frequencies, dynamical stability, Debye T, and F_vib(300 K)."""
    at = getattr(ctx, "relaxed", None) or getattr(ctx, "atoms", None)
    if at is None:
        return {}

    cfg = getattr(ctx, "cfg", None) or {}
    params = getattr(ctx, "params", None) or {}
    model_id = getattr(ctx, "model_id", None) or (cfg.get("models") or [None])[0]
    calc = ctx.calc(model_id)

    sc = max(1, int(params.get("supercell", cfg.get("supercell", 2))))
    delta = float(params.get("displacement_A", cfg.get("displacement_A", 0.02)))

    progress = getattr(ctx, "progress", None)
    control = getattr(ctx, "control", None)
    log = getattr(ctx, "log", None)
    name = getattr(ctx, "name", None) or at.get_chemical_formula(mode="reduce", empirical=False)
    if callable(log):
        log(f"  {name}: phonons ({sc}x{sc}x{sc} supercell, delta={delta:.3f} A)")

    work_at = at.copy()
    if importlib.util.find_spec("phonopy") is not None:
        min_freq, debye_t, f_vib, grid, dos_vals = _run_phonopy(work_at, calc, sc, delta, progress, control)
    else:
        min_freq, debye_t, f_vib, grid, dos_vals = _run_ase_phonons(work_at, calc, sc, delta, progress, control)

    dyn_stable = bool(min_freq > -0.15)
    warnings = getattr(ctx, "warnings", None)
    if not dyn_stable and isinstance(warnings, list):
        warnings.append(f"{model_id}: dynamically unstable (min phonon frequency {min_freq:.2f} THz)")

    out_dir = getattr(ctx, "out_dir", None)
    if out_dir is not None:
        _write_phonon_dos(Path(out_dir), grid, dos_vals)

    if callable(progress):
        progress(1.0, "phonons")

    return {
        "min_freq_THz": round(min_freq, 4),
        "dyn_stable": dyn_stable,
        "debye_T_K": round(debye_t, 2),
        "F_vib_300K_eV_atom": round(f_vib, 5),
    }
