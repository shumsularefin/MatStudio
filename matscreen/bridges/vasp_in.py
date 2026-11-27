"""VASP bridge in: import vasprun.xml / OUTCAR folders -> DFT columns, parity, and extxyz export."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

_EV_A3_TO_GPA = 160.21766208
_KBAR_TO_GPA = 0.1


def _voigt_from_3x3(mat: Any) -> list[float]:
    """Convert a 3x3 stress tensor to 6-component Voigt [xx, yy, zz, yz, xz, xy]."""
    return [
        float(mat[0][0]),
        float(mat[1][1]),
        float(mat[2][2]),
        float(mat[1][2]),
        float(mat[0][2]),
        float(mat[0][1]),
    ]


def _fmax_from_forces(forces: Any) -> float | None:
    """Compute max atomic force magnitude (eV/A) from an (N, 3) array."""
    import numpy as np

    if forces is None:
        return None
    arr = np.asarray(forces, dtype=float)
    if arr.size == 0:
        return None
    return float(np.sqrt((arr ** 2).sum(axis=1)).max())


def _parse_vasprun(vasprun_path: Path, folder: Path) -> dict[str, Any]:
    """Parse a VASP run from vasprun.xml using pymatgen (with ASE fallback)."""
    try:
        from pymatgen.io.vasp import Vasprun

        try:
            vr = Vasprun(str(vasprun_path), parse_dos=False, parse_eigen=True)
        except Exception:
            vr = Vasprun(str(vasprun_path), parse_dos=False, parse_eigen=False)

        structure = vr.final_structure
        natoms = len(structure)
        formula = structure.composition.reduced_formula
        energy = float(vr.final_energy) if vr.final_energy is not None else None
        e_atom = (energy / natoms) if (energy is not None and natoms > 0) else None

        last_step = vr.ionic_steps[-1] if vr.ionic_steps else {}
        raw_forces = last_step.get("forces")
        forces = [[float(x) for x in row] for row in raw_forces] if raw_forces is not None else None
        fmax = _fmax_from_forces(forces)

        raw_stress = last_step.get("stress")
        stress_gpa = None
        if raw_stress is not None:
            if len(raw_stress) == 3 and hasattr(raw_stress[0], "__len__"):
                stress_gpa = [v * _KBAR_TO_GPA for v in _voigt_from_3x3(raw_stress)]
            elif len(raw_stress) == 6:
                stress_gpa = [float(v) * _KBAR_TO_GPA for v in raw_stress]

        band_gap = None
        try:
            bg_info = vr.eigenvalue_band_properties
            if bg_info and bg_info[0] is not None:
                band_gap = float(bg_info[0])
        except Exception:
            band_gap = None

        magmom = None
        try:
            tot_mag = getattr(vr, "total_magnetization", None)
            if tot_mag is not None:
                magmom = float(tot_mag)
            elif structure.site_properties.get("magmom") is not None:
                magmom = float(sum(structure.site_properties["magmom"]))
        except Exception:
            magmom = None

        return {
            "formula": formula,
            "natoms": natoms,
            "dft_energy_eV": energy,
            "dft_E_atom_eV": e_atom,
            "dft_fmax_eV_A": fmax,
            "dft_forces": forces,
            "dft_stress_GPa": stress_gpa,
            "dft_band_gap_eV": band_gap,
            "dft_magmom_muB": magmom,
            "dft_converged": bool(getattr(vr, "converged", True)),
            "path": str(folder),
        }
    except Exception:
        return _parse_with_ase(vasprun_path, folder, is_outcar=False)


def _check_outcar_converged(outcar_path: Path, atoms: Any) -> bool:
    """Determine convergence from atoms.info or OUTCAR text."""
    if "converged" in getattr(atoms, "info", {}):
        return bool(atoms.info["converged"])
    try:
        text = outcar_path.read_text(encoding="utf-8", errors="ignore")
        if "General timing" in text:
            return "reached required accuracy" in text
    except OSError:
        pass
    return True


def _parse_with_ase(file_path: Path, folder: Path, is_outcar: bool) -> dict[str, Any]:
    """Parse a VASP vasprun.xml or OUTCAR via ase.io.read."""
    from ase.io import read as ase_read

    atoms = ase_read(str(file_path), index=-1)
    natoms = len(atoms)
    formula = atoms.get_chemical_formula()

    energy = None
    try:
        energy = float(atoms.get_potential_energy())
    except Exception:
        energy = None

    e_atom = (energy / natoms) if (energy is not None and natoms > 0) else None

    forces = None
    fmax = None
    try:
        raw_forces = atoms.get_forces()
        if raw_forces is not None:
            forces = [[float(x) for x in row] for row in raw_forces]
            fmax = _fmax_from_forces(raw_forces)
    except Exception:
        forces = None

    stress_gpa = None
    try:
        raw_stress = atoms.get_stress()
        if raw_stress is not None:
            if len(raw_stress) == 6:
                stress_gpa = [float(v) * _EV_A3_TO_GPA for v in raw_stress]
            elif len(raw_stress) == 3 and hasattr(raw_stress[0], "__len__"):
                stress_gpa = [v * _EV_A3_TO_GPA for v in _voigt_from_3x3(raw_stress)]
    except Exception:
        stress_gpa = None

    magmom = None
    try:
        magmom = float(atoms.get_magnetic_moment())
    except Exception:
        try:
            init_mags = atoms.get_initial_magnetic_moments()
            if init_mags is not None and any(abs(m) > 0 for m in init_mags):
                magmom = float(sum(init_mags))
        except Exception:
            magmom = None

    band_gap = atoms.info.get("band_gap") if hasattr(atoms, "info") else None
    if band_gap is not None:
        band_gap = float(band_gap)

    converged = _check_outcar_converged(file_path, atoms) if is_outcar else bool(
        getattr(atoms, "info", {}).get("converged", True)
    )

    return {
        "formula": formula,
        "natoms": natoms,
        "dft_energy_eV": energy,
        "dft_E_atom_eV": e_atom,
        "dft_fmax_eV_A": fmax,
        "dft_forces": forces,
        "dft_stress_GPa": stress_gpa,
        "dft_band_gap_eV": band_gap,
        "dft_magmom_muB": magmom,
        "dft_converged": converged,
        "path": str(folder),
    }


def parse_vasp_folder(folder: str | Path) -> dict[str, Any]:
    """Parse a VASP run folder (preferring vasprun.xml, falling back to OUTCAR)."""
    folder_path = Path(folder)
    vasprun_path = folder_path / "vasprun.xml"
    outcar_path = folder_path / "OUTCAR"

    if vasprun_path.is_file():
        return _parse_vasprun(vasprun_path, folder_path)
    if outcar_path.is_file():
        return _parse_with_ase(outcar_path, folder_path, is_outcar=True)
    raise FileNotFoundError(f"No vasprun.xml or OUTCAR found in {folder_path}")


def _extract_ml_values(row: dict[str, Any]) -> tuple[float | None, float | None]:
    """Extract (E_atom_eV, fmax_eV_A) from a MatScreen ML result row."""
    e_atom = None
    for key in ("ml_E_atom_eV", "E_atom", "e_atom"):
        if row.get(key) is not None:
            e_atom = float(row[key])
            break

    fmax = None
    for key in ("ml_fmax_eV_A", "fmax_eV_A", "fmax"):
        if row.get(key) is not None:
            fmax = float(row[key])
            break

    if (e_atom is None or fmax is None) and isinstance(row.get("mlip"), dict):
        for model_data in row["mlip"].values():
            if not isinstance(model_data, dict):
                continue
            if e_atom is None:
                for key in ("E_atom", "e_atom"):
                    if model_data.get(key) is not None:
                        e_atom = float(model_data[key])
                        break
            if fmax is None:
                for key in ("fmax", "fmax_eV_A"):
                    if model_data.get(key) is not None:
                        fmax = float(model_data[key])
                        break
            if e_atom is not None and fmax is not None:
                break

    return e_atom, fmax


def _match_ml_row(
    run: dict[str, Any],
    by_name: dict[str, dict[str, Any]],
    by_formula: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    """Match a parsed DFT run to an ML result row by folder name or formula."""
    run_name = Path(run["path"]).name
    if run_name in by_name:
        return by_name[run_name]
    formula = run.get("formula")
    if formula and formula in by_formula:
        return by_formula[formula]
    return None


def import_vasp_runs(
    root_dir: str | Path,
    ml_results: list[dict[str, Any]] | dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Recursively find VASP run folders, parse them, and compute ML-vs-DFT parity."""
    root = Path(root_dir)
    run_dirs: set[Path] = set()
    for fname in ("vasprun.xml", "OUTCAR"):
        for match in root.rglob(fname):
            if match.is_file():
                run_dirs.add(match.parent)

    parsed_runs: list[dict[str, Any]] = []
    for folder in sorted(run_dirs):
        try:
            parsed_runs.append(parse_vasp_folder(folder))
        except Exception:
            continue

    by_name: dict[str, dict[str, Any]] = {}
    by_formula: dict[str, dict[str, Any]] = {}
    if isinstance(ml_results, dict):
        for key, row in ml_results.items():
            if isinstance(row, dict):
                by_name[str(key)] = row
                if row.get("formula"):
                    by_formula.setdefault(str(row["formula"]), row)
    elif isinstance(ml_results, list):
        for row in ml_results:
            if not isinstance(row, dict):
                continue
            for key in ("name", "id", "structure_name"):
                if row.get(key):
                    by_name[str(row[key])] = row
            for key in ("formula", "reduced_formula"):
                if row.get(key):
                    by_formula.setdefault(str(row[key]), row)

    pairs: list[dict[str, Any]] = []
    e_errs: list[float] = []
    f_errs: list[float] = []

    for run in parsed_runs:
        row = _match_ml_row(run, by_name, by_formula) if ml_results else None
        if row is None:
            continue
        ml_e, ml_f = _extract_ml_values(row)
        dft_e = run.get("dft_E_atom_eV")
        dft_f = run.get("dft_fmax_eV_A")
        if dft_e is not None and ml_e is not None:
            e_errs.append(ml_e - dft_e)
        if dft_f is not None and ml_f is not None:
            f_errs.append(ml_f - dft_f)
        pairs.append({
            "name": Path(run["path"]).name,
            "formula": run.get("formula"),
            "path": run["path"],
            "dft_E_atom_eV": dft_e,
            "ml_E_atom_eV": ml_e,
            "dft_fmax_eV_A": dft_f,
            "ml_fmax_eV_A": ml_f,
        })

    e_mae = sum(abs(x) for x in e_errs) / len(e_errs) if e_errs else None
    e_rmse = math.sqrt(sum(x * x for x in e_errs) / len(e_errs)) if e_errs else None
    f_mae = sum(abs(x) for x in f_errs) / len(f_errs) if f_errs else None

    return {
        "runs": parsed_runs,
        "E_atom_MAE_eV": e_mae,
        "E_atom_RMSE_eV": e_rmse,
        "fmax_MAE_eV_A": f_mae,
        "n_matched": len(pairs),
        "pairs": pairs,
    }


def _load_atoms_for_export(entry: dict[str, Any]) -> Any:
    """Load an ASE Atoms object from an entry or its VASP run folder."""
    from ase.io import read as ase_read

    if entry.get("atoms") is not None:
        return entry["atoms"].copy()

    folder = Path(entry["path"])
    for fname in ("vasprun.xml", "OUTCAR", "CONTCAR", "POSCAR"):
        candidate = folder / fname
        if candidate.is_file():
            return ase_read(str(candidate), index=-1)
    raise FileNotFoundError(f"Cannot load structure for export from {folder}")


def export_dft_dataset(parsed_list: list[dict[str, Any]], out_extxyz: str | Path) -> str:
    """Write parsed DFT structures with energy, forces, and stress to an ASE extxyz file."""
    import numpy as np
    from ase.calculators.singlepoint import SinglePointCalculator
    from ase.io import write as ase_write

    out_path = Path(out_extxyz)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    frames = []
    for entry in parsed_list:
        atoms = _load_atoms_for_export(entry)
        calc_kwargs: dict[str, Any] = {}
        if entry.get("dft_energy_eV") is not None:
            calc_kwargs["energy"] = float(entry["dft_energy_eV"])
        if entry.get("dft_forces") is not None:
            calc_kwargs["forces"] = np.asarray(entry["dft_forces"], dtype=float)
        if entry.get("dft_stress_GPa") is not None:
            calc_kwargs["stress"] = np.asarray(entry["dft_stress_GPa"], dtype=float) / _EV_A3_TO_GPA

        if calc_kwargs:
            atoms.calc = SinglePointCalculator(atoms, **calc_kwargs)
        frames.append(atoms)

    ase_write(str(out_path), frames, format="extxyz")
    return str(out_path)
