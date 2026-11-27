"""Offline chemical-system hull snapshot builder and importer."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

DEFAULT_SNAPSHOT_PATH = Path.home() / ".matscreen" / "refs" / "hull_snapshot.json"


def _parse_chemsys(chemsys: str | Iterable[str]) -> set[str]:
    """Normalize a chemical system string (e.g. 'Nd-Cu-O') or iterable into element symbols."""
    if isinstance(chemsys, str):
        parts = re.split(r"[-,/\s]+", chemsys.strip())
        return {p for p in parts if p}
    return {str(el).strip() for el in chemsys if str(el).strip()}


def _apply_mp2020(structure: Any, raw_energy: float) -> tuple[float, bool]:
    """Apply pymatgen MaterialsProject2020Compatibility corrections when applicable."""
    from pymatgen.entries.compatibility import MaterialsProject2020Compatibility
    from pymatgen.entries.computed_entries import ComputedStructureEntry

    entry = ComputedStructureEntry(structure, float(raw_energy), parameters={"run_type": "GGA"})
    compat = MaterialsProject2020Compatibility(check_potcar=False)
    processed = compat.process_entries([entry], clean=True, on_error="ignore")
    if processed:
        return float(processed[0].energy), True
    return float(raw_energy), False


def _eval_structure_energy(
    atoms: Any,
    calc: Any,
    relax: bool,
    fmax: float,
    steps: int,
) -> tuple[Any, float]:
    """Compute (optionally relaxing) total energy for an ASE Atoms object."""
    if relax:
        from .mlip import relax as mlip_relax

        res = mlip_relax(
            atoms,
            calc,
            fmax=fmax,
            steps=steps,
            keep_symmetry=True,
            relax_cell=True,
        )
        return res["atoms"], float(res["energy"])

    at = atoms.copy()
    at.calc = calc
    return at, float(at.get_potential_energy())


def _eval_with_calc_fn(atoms: Any, calc_fn: Any) -> float:
    """Evaluate total energy using a callable calc_fn(atoms), factory calc_fn(), or ASE Calculator."""
    if hasattr(calc_fn, "get_potential_energy"):
        at = atoms.copy()
        at.calc = calc_fn
        return float(at.get_potential_energy())

    try:
        result = calc_fn(atoms)
    except TypeError:
        calc = calc_fn()
        at = atoms.copy()
        at.calc = calc
        return float(at.get_potential_energy())

    if hasattr(result, "get_potential_energy"):
        at = atoms.copy()
        at.calc = result
        return float(at.get_potential_energy())
    return float(result)


def build_hull_snapshot_from_structures(
    struct_dir: str | Path,
    model_key: str = "mace-mp-0-small",
    out_path: str | Path | None = None,
    device: str = "cpu",
    dtype: str = "float32",
    relax: bool = True,
    fmax: float = 0.05,
    steps: int = 30,
    use_mp2020: bool = True,
) -> dict[str, Any]:
    """Read structures from a directory, evaluate/relax with MLIP, apply MP2020, and save JSON snapshot."""
    from pymatgen.io.ase import AseAtomsAdaptor

    from .inputs import find_structure_files, read_structure
    from .mlip import load_calc

    files = find_structure_files(str(struct_dir))
    if not files:
        raise FileNotFoundError(f"No structure files found in {struct_dir}")

    calc = load_calc(model_key, device=device, dtype=dtype)
    entries: list[dict[str, Any]] = []

    for path in files:
        atoms0 = read_structure(path)
        at, raw_e = _eval_structure_energy(atoms0, calc, relax=relax, fmax=fmax, steps=steps)
        st = AseAtomsAdaptor.get_structure(at)
        corr_e, mp2020_applied = _apply_mp2020(st, raw_e) if use_mp2020 else (raw_e, False)
        n = len(at)
        comp_dict = {str(el): float(amt) for el, amt in st.composition.as_dict().items()}
        entries.append(
            {
                "name": path.stem,
                "source_file": path.name,
                "formula": st.composition.reduced_formula,
                "composition": comp_dict,
                "elements": sorted(comp_dict.keys()),
                "natoms": n,
                "e_raw_per_atom": raw_e / n,
                "e_corr_per_atom": corr_e / n,
                "mp2020_applied": mp2020_applied,
                "structure": st.as_dict(),
            }
        )

    snapshot: dict[str, Any] = {
        "schema_version": 1,
        "model_key": model_key,
        "device": device,
        "dtype": dtype,
        "relaxed": bool(relax),
        "use_mp2020": bool(use_mp2020),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "entries": entries,
    }

    target = Path(out_path) if out_path is not None else DEFAULT_SNAPSHOT_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(snapshot, indent=2, sort_keys=True), encoding="utf-8")
    return snapshot


def load_hull_snapshot(path: str | Path | None = None) -> dict[str, Any]:
    """Load a previously saved JSON hull snapshot."""
    target = Path(path) if path is not None else DEFAULT_SNAPSHOT_PATH
    if not target.exists():
        raise FileNotFoundError(f"Hull snapshot not found: {target}")
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ValueError(f"Invalid hull snapshot format in {target}")
    return data


def merge_competing_entries(
    chemsys: str | Iterable[str],
    snapshot: dict[str, Any] | str | Path,
    calc_fn: Callable[..., Any] | Any = None,
    use_mp2020: bool = True,
) -> list[Any]:
    """Return PDEntry/ComputedStructureEntry objects from snapshot matching `chemsys`."""
    from pymatgen.analysis.phase_diagram import PDEntry
    from pymatgen.core import Composition, Structure
    from pymatgen.entries.computed_entries import ComputedStructureEntry
    from pymatgen.io.ase import AseAtomsAdaptor

    if isinstance(snapshot, (str, Path)):
        snapshot = load_hull_snapshot(snapshot)

    target_els = _parse_chemsys(chemsys)
    if not target_els:
        return []

    out: list[Any] = []
    for rec in snapshot.get("entries") or []:
        rec_els = set(rec.get("elements") or rec.get("composition", {}).keys())
        if not rec_els or not rec_els.issubset(target_els):
            continue

        st = Structure.from_dict(rec["structure"]) if rec.get("structure") else None
        comp = st.composition if st is not None else Composition(rec["composition"])
        natoms = float(rec.get("natoms") or comp.num_atoms)
        params = {
            "run_type": "GGA",
            "source": "hull_snapshot",
            "name": rec.get("name", rec.get("formula", "")),
            "model_key": snapshot.get("model_key"),
        }

        if calc_fn is not None and st is not None:
            atoms = AseAtomsAdaptor.get_atoms(st)
            raw_e = _eval_with_calc_fn(atoms, calc_fn)
            energy = _apply_mp2020(st, raw_e)[0] if use_mp2020 else raw_e
            out.append(ComputedStructureEntry(st, energy, parameters=params))
            continue

        e_key = "e_corr_per_atom" if (use_mp2020 and "e_corr_per_atom" in rec) else "e_raw_per_atom"
        total_energy = float(rec[e_key]) * natoms
        if st is not None:
            out.append(ComputedStructureEntry(st, total_energy, parameters=params))
        else:
            out.append(PDEntry(comp, total_energy, name=rec.get("name") or rec.get("formula")))

    return out
