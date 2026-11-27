"""Two-stage float32 -> float64 relaxation and batched single-point helpers."""
from __future__ import annotations

import time


def two_stage_relax(
    atoms,
    model_key: str = "mace-mp-0-small",
    device: str = "cpu",
    fmax_pre: float = 0.05,
    fmax_final: float = 0.01,
    steps_pre: int = 100,
    steps_final: int = 50,
    keep_symmetry: bool = True,
    relax_cell: bool = True,
    vacuum_ax=None,
    optimizer: str = "BFGS",
    callback=None,
    control=None,
) -> dict:
    """Run fast float32 pre-relaxation followed by float64 polish via mlip.relax."""
    from . import mlip

    t0 = time.time()

    if steps_pre > 0:
        calc_pre = mlip.load_calc(model_key, device=device, dtype="float32")
        res_pre = mlip.relax(
            atoms,
            calc_pre,
            fmax=fmax_pre,
            steps=steps_pre,
            optimizer=optimizer,
            keep_symmetry=keep_symmetry,
            relax_cell=relax_cell,
            vacuum_ax=vacuum_ax,
            callback=callback,
            control=control,
            label="pre_relax",
        )
        pre_atoms = res_pre["atoms"]
        pre_steps = int(res_pre["steps"])
    else:
        pre_atoms = atoms.copy()
        pre_steps = 0

    calc_final = mlip.load_calc(model_key, device=device, dtype="float64")
    res_final = mlip.relax(
        pre_atoms,
        calc_final,
        fmax=fmax_final,
        steps=steps_final,
        optimizer=optimizer,
        keep_symmetry=keep_symmetry,
        relax_cell=relax_cell,
        vacuum_ax=vacuum_ax,
        callback=callback,
        control=control,
        label="final_relax",
    )

    final_atoms = res_final["atoms"]
    n_atoms = len(final_atoms)
    e_atom = float(res_final["energy"]) / n_atoms if n_atoms > 0 else 0.0

    return {
        "atoms": final_atoms,
        "E_atom": e_atom,
        "fmax": float(res_final["fmax"]),
        "converged": bool(res_final["converged"]),
        "pre_steps": pre_steps,
        "final_steps": int(res_final["steps"]),
        "total_time_s": float(time.time() - t0),
    }


def batch_single_point(
    atoms_list,
    model_key: str = "mace-mp-0-small",
    device: str = "cpu",
    dtype: str = "float32",
    batch_size: int = 4,
) -> list[dict]:
    """Evaluate energies and forces across structures reusing one loaded calculator."""
    if not atoms_list:
        return []

    import numpy as np
    from . import mlip

    bs = max(1, int(batch_size))
    calc = mlip.load_calc(model_key, device=device, dtype=dtype)
    results = []

    for start in range(0, len(atoms_list), bs):
        chunk = atoms_list[start : start + bs]
        for at in chunk:
            energy = float(calc.get_potential_energy(at))
            forces = np.asarray(calc.get_forces(at), dtype=float)
            fmax = float(np.sqrt((forces ** 2).sum(axis=1)).max()) if len(forces) > 0 else 0.0
            n_atoms = len(at)
            results.append(
                {
                    "energy": energy,
                    "E_atom": energy / n_atoms if n_atoms > 0 else 0.0,
                    "forces": forces,
                    "fmax": fmax,
                }
            )

    return results
