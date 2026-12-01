"""Category 05 bridge: Phonopy, Phono3py, hiphive, and ALAMODE input/workflow helpers."""
from __future__ import annotations

from pathlib import Path
from typing import Any


def export_phonopy_conf(atoms, out_dir: str | Path, supercell: tuple[int, int, int] = (2, 2, 2)) -> Path:
    """Write phonopy `band.conf` / `mesh.conf` templates for external DFT or MLIP runs."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    dim = f"{int(supercell[0])} {int(supercell[1])} {int(supercell[2])}"
    conf = (
        f"DIM = {dim}\n"
        f"MP = 21 21 21\n"
        f"BAND = AUTO\n"
        f"BAND_POINTS = 101\n"
        f"TMIN = 0\n"
        f"TMAX = 1000\n"
        f"TSTEP = 10\n"
    )
    p = out / "phonopy.conf"
    p.write_text(conf, encoding="utf-8")
    return p


def export_alamode_in(atoms, out_dir: str | Path, prefix: str = "matscreen", mode: str = "suggest") -> Path:
    """Write an ALAMODE `alm.in` input file for anharmonic IFC extraction."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    symbols = list(dict.fromkeys(atoms.get_chemical_symbols()))
    cell = atoms.get_cell()
    scaled = atoms.get_scaled_positions()
    lines = [
        "&general",
        f"  PREFIX = {prefix}",
        f"  MODE = {mode}",
        f"  NAT = {len(atoms)}",
        f"  NKD = {len(symbols)}",
        f"  KD = {' '.join(symbols)}",
        "/",
        "&interaction",
        "  NORDER = 2",
        "/",
        "&cell",
        "  1.88972612456506  # Angstrom -> Bohr",
    ]
    for row in cell:
        lines.append(f"  {row[0]:.8f} {row[1]:.8f} {row[2]:.8f}")
    lines += ["/", "&cutoff", "  *-* None", "/", "&position"]
    sym_idx = {s: i + 1 for i, s in enumerate(symbols)}
    for s, pos in zip(atoms.get_chemical_symbols(), scaled):
        lines.append(f"  {sym_idx[s]} {pos[0]:.8f} {pos[1]:.8f} {pos[2]:.8f}")
    lines.append("/")
    p = out / "alm.in"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def fit_hiphive_fcp(rattled_frames: list[Any], ideal_atoms, cutoffs: list[float] | None = None) -> dict[str, Any]:
    """Fit 2nd/3rd-order force-constant potential via `hiphive` when installed."""
    try:
        from hiphive import ClusterSpace, ForceConstantPotential, StructureContainer
        from hiphive.cutoffs import Cutoffs
    except ImportError as exc:
        raise ImportError(
            "hiphive is not installed; install with `pip install hiphive` to fit anharmonic force constants."
        ) from exc
    if not rattled_frames:
        raise ValueError("fit_hiphive_fcp requires at least one displaced/rattled Atoms structure.")
    cutoffs = cutoffs or [5.0, 3.5]
    cs = ClusterSpace(ideal_atoms, Cutoffs([cutoffs]))
    sc = StructureContainer(cs)
    for frame in rattled_frames:
        sc.add_structure(frame)
    params = sc.get_fit_data()
    if params is None:
        raise ValueError("hiphive StructureContainer.get_fit_data() returned no fit matrices.")
    import numpy as np

    coef, *_ = np.linalg.lstsq(params[0], params[1], rcond=None)
    fcp = ForceConstantPotential(cs, coef)
    return {"fcp": fcp, "n_structures": len(rattled_frames), "n_parameters": len(coef)}
