"""VASP and Quantum ESPRESSO input-set generator (WP S3-B)."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

# Default initial magnetic moments (mu_B) for open-shell 3d/4f/5f ions.
_DEFAULT_MAGMOM: dict[str, float] = {
    "V": 3.0,
    "Cr": 4.0,
    "Mn": 5.0,
    "Fe": 5.0,
    "Co": 3.0,
    "Ni": 2.0,
    "Cu": 1.0,
    "Ce": 1.0,
    "Pr": 2.0,
    "Nd": 3.0,
    "Sm": 5.0,
    "Eu": 7.0,
    "Gd": 7.0,
    "Tb": 6.0,
    "Dy": 5.0,
    "Ho": 4.0,
    "Er": 3.0,
    "Tm": 2.0,
    "Yb": 1.0,
    "U": 3.0,
    "Np": 4.0,
    "Pu": 5.0,
}

# Materials Project-style GGA+U (Dudarev, LDAUTYPE=2) U_eff (eV) for 3d TM oxides/fluorides.
_MP_LDAU_U: dict[str, float] = {
    "V": 3.25,
    "Cr": 3.7,
    "Mn": 3.9,
    "Fe": 5.3,
    "Co": 3.32,
    "Ni": 6.2,
    "Cu": 4.0,
    "Mo": 4.38,
    "W": 6.2,
}

_F_ELEMENTS: set[str] = {
    "La", "Ce", "Pr", "Nd", "Pm", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu",
    "Ac", "Th", "Pa", "U", "Np", "Pu", "Am", "Cm",
}

_NONMETALS: set[str] = {
    "H", "He", "B", "C", "N", "O", "F", "Ne", "Si", "P", "S", "Cl", "Ar",
    "Ge", "As", "Se", "Br", "Kr", "Sb", "Te", "I", "Xe", "At", "Rn",
}

# Recommended PAW_PBE pseudopotential variants (Materials Project PBE_54 style).
_MP_POTCAR_RECOMMENDED: dict[str, str] = {
    "H": "H", "He": "He", "Li": "Li_sv", "Be": "Be_sv", "B": "B", "C": "C",
    "N": "N", "O": "O", "F": "F", "Ne": "Ne", "Na": "Na_pv", "Mg": "Mg_pv",
    "Al": "Al", "Si": "Si", "P": "P", "S": "S", "Cl": "Cl", "Ar": "Ar",
    "K": "K_sv", "Ca": "Ca_sv", "Sc": "Sc_sv", "Ti": "Ti_sv", "V": "V_pv",
    "Cr": "Cr_pv", "Mn": "Mn_pv", "Fe": "Fe_pv", "Co": "Co", "Ni": "Ni_pv",
    "Cu": "Cu_pv", "Zn": "Zn", "Ga": "Ga_d", "Ge": "Ge_d", "As": "As",
    "Se": "Se", "Br": "Br", "Kr": "Kr", "Rb": "Rb_sv", "Sr": "Sr_sv",
    "Y": "Y_sv", "Zr": "Zr_sv", "Nb": "Nb_sv", "Mo": "Mo_pv", "Tc": "Tc_pv",
    "Ru": "Ru_pv", "Rh": "Rh_pv", "Pd": "Pd", "Ag": "Ag", "Cd": "Cd",
    "In": "In_d", "Sn": "Sn_d", "Sb": "Sb", "Te": "Te", "I": "I", "Xe": "Xe",
    "Cs": "Cs_sv", "Ba": "Ba_sv", "La": "La", "Ce": "Ce", "Pr": "Pr_3",
    "Nd": "Nd_3", "Pm": "Pm_3", "Sm": "Sm_3", "Eu": "Eu", "Gd": "Gd",
    "Tb": "Tb_3", "Dy": "Dy_3", "Ho": "Ho_3", "Er": "Er_3", "Tm": "Tm_3",
    "Yb": "Yb_2", "Lu": "Lu_3", "Hf": "Hf_pv", "Ta": "Ta_pv", "W": "W_sv",
    "Re": "Re_pv", "Os": "Os_pv", "Ir": "Ir", "Pt": "Pt", "Au": "Au",
    "Hg": "Hg", "Tl": "Tl_d", "Pb": "Pb_d", "Bi": "Bi", "Th": "Th",
    "Pa": "Pa", "U": "U", "Np": "Np", "Pu": "Pu",
}


def _to_ase_atoms(atoms: Any):
    """Ensure input is an ASE Atoms object (accepts ASE Atoms or pymatgen Structure)."""
    from ase import Atoms

    if isinstance(atoms, Atoms):
        return atoms.copy()
    if hasattr(atoms, "lattice") and hasattr(atoms, "sites"):
        from pymatgen.io.ase import AseAtomsAdaptor

        return AseAtomsAdaptor.get_atoms(atoms)
    raise TypeError(f"Expected ase.Atoms or pymatgen.Structure, got {type(atoms).__name__}")


def _sort_atoms_by_symbol(atoms):
    """Return a copy of `atoms` sorted by chemical symbol and `(species_list, counts)`."""
    symbols = atoms.get_chemical_symbols()
    order = sorted(range(len(atoms)), key=lambda i: symbols[i])
    sorted_atoms = atoms[order]
    sorted_syms = sorted_atoms.get_chemical_symbols()
    species: list[str] = []
    counts: list[int] = []
    for sym in sorted_syms:
        if species and species[-1] == sym:
            counts[-1] += 1
        else:
            species.append(sym)
            counts.append(1)
    return sorted_atoms, order, species, counts


def _infer_is_metal(species: list[str], row: dict | None, is_metal: bool | None) -> bool:
    """Determine metallicity from explicit flag, screening `row`, or composition."""
    if is_metal is not None:
        return bool(is_metal)
    if row:
        if row.get("is_metal") is not None:
            return bool(row["is_metal"])
        e_class = str(row.get("e_class") or "").lower()
        if e_class == "metal":
            return True
        if e_class in {"insulator", "semiconductor", "non-metal"}:
            return False
        gap = row.get("gap_eV")
        if gap is not None:
            try:
                return float(gap) < 0.05
            except (TypeError, ValueError):
                pass
        p_metal = row.get("p_metal")
        if p_metal is not None:
            try:
                return float(p_metal) >= 0.5
            except (TypeError, ValueError):
                pass
    return all(el not in _NONMETALS for el in species)


def _compute_kmesh(atoms, kppra: int = 1000) -> tuple[int, int, int]:
    """Compute Gamma-centered k-mesh `(nk1, nk2, nk3)` from reciprocal lattice lengths and `kppra`."""
    import numpy as np

    natoms = max(1, len(atoms))
    target_nk = max(1.0, float(kppra) / natoms)
    recip = atoms.cell.reciprocal()  # rows are reciprocal lattice vectors (1/Angstrom)
    b_lengths = np.linalg.norm(recip, axis=1)
    b_lengths = np.where(b_lengths > 1e-8, b_lengths, 1.0)
    prod = float(np.prod(b_lengths))
    scale = (target_nk / prod) ** (1.0 / 3.0)
    mesh = [max(1, int(math.ceil(scale * float(b) - 1e-6))) for b in b_lengths]
    return mesh[0], mesh[1], mesh[2]


def _run_length_encode(values: list[float]) -> str:
    """Compact VASP MAGMOM run-length encoding, e.g. `4*1.0 4*3.0 12*0.0`."""
    if not values:
        return ""
    parts: list[str] = []
    cur = round(float(values[0]), 3)
    cnt = 1
    for v in values[1:]:
        rv = round(float(v), 3)
        if abs(rv - cur) < 1e-6:
            cnt += 1
        else:
            parts.append(f"{cnt}*{cur:g}" if cnt > 1 else f"{cur:g}")
            cur = rv
            cnt = 1
    parts.append(f"{cnt}*{cur:g}" if cnt > 1 else f"{cur:g}")
    return " ".join(parts)


def _resolve_magmoms(
    sorted_atoms,
    order: list[int],
    species: list[str],
    row: dict | None,
) -> tuple[bool, list[float]]:
    """Determine `(is_magnetic, per_site_magmoms)` in `sorted_atoms` order."""
    syms = sorted_atoms.get_chemical_symbols()

    # 1. Explicit site moments from `row`
    if row:
        site_m = row.get("site_magmoms") or row.get("magmoms")
        if isinstance(site_m, (list, tuple)) and len(site_m) == len(sorted_atoms):
            reordered = [float(site_m[i]) for i in order]
            if any(abs(m) > 0.05 for m in reordered):
                return True, reordered

    # 2. Initial magnetic moments on the ASE Atoms object
    try:
        init_m = sorted_atoms.get_initial_magnetic_moments()
        if init_m is not None and any(abs(float(m)) > 0.05 for m in init_m):
            return True, [float(m) for m in init_m]
    except Exception:
        pass

    # 3. Element-based or row-flag check
    row_mag = False
    if row:
        if row.get("flags", {}).get("magnetic_ions"):
            row_mag = True
        elif row.get("total_magmom_muB") is not None:
            try:
                row_mag = abs(float(row["total_magmom_muB"])) > 0.1
            except (TypeError, ValueError):
                pass

    has_mag_el = any(el in _DEFAULT_MAGMOM for el in species)
    if not (has_mag_el or row_mag):
        return False, [0.0] * len(sorted_atoms)

    magmoms = [_DEFAULT_MAGMOM.get(el, 0.0) for el in syms]
    if all(abs(m) < 1e-6 for m in magmoms):
        magmoms = [0.6 if el not in _NONMETALS else 0.0 for el in syms]
    return True, magmoms


def _potcar_symbol(el: str) -> str:
    """Return recommended MP PAW_PBE pseudopotential name for element `el`."""
    return _MP_POTCAR_RECOMMENDED.get(el, el)


def _build_incar(
    formula: str,
    species: list[str],
    task: str,
    kmesh: tuple[int, int, int],
    metal: bool,
    is_mag: bool,
    magmoms: list[float],
    encut: int,
) -> str:
    """Format an MP-style VASP INCAR string."""
    t = task.lower().strip()
    n_kpts = kmesh[0] * kmesh[1] * kmesh[2]

    lines = [
        f"SYSTEM = {formula} ({t})",
        "PREC = Accurate",
        "ALGO = Fast",
        f"ENCUT = {encut}",
        "EDIFF = 1e-5",
        "NELM = 100",
        "LASPH = .TRUE.",
        "LREAL = Auto",
        "LORBIT = 11",
    ]

    if t in {"static", "scf"}:
        lines += ["IBRION = -1", "NSW = 0", "LWAVE = .FALSE.", "LCHARG = .TRUE."]
    elif t == "dos":
        lines += ["IBRION = -1", "NSW = 0", "NEDOS = 2001", "LWAVE = .FALSE.", "LCHARG = .FALSE."]
    elif t in {"ionic_relax", "relax_ions"}:
        lines += ["IBRION = 2", "ISIF = 2", "NSW = 99", "EDIFFG = -0.02", "LWAVE = .FALSE.", "LCHARG = .FALSE."]
    else:  # default: full cell + ion relax
        lines += ["IBRION = 2", "ISIF = 3", "NSW = 99", "EDIFFG = -0.02", "LWAVE = .FALSE.", "LCHARG = .FALSE."]

    # Smearing: tetrahedron (-5) needs >= 4 k-points and non-metal; otherwise Gaussian (0) or MP (1)
    if metal:
        lines += ["ISMEAR = 1", "SIGMA = 0.2"]
    elif n_kpts >= 4:
        lines += ["ISMEAR = -5", "SIGMA = 0.05"]
    else:
        lines += ["ISMEAR = 0", "SIGMA = 0.05"]

    # Spin polarization
    if is_mag:
        lines += [
            "ISPIN = 2",
            f"MAGMOM = {_run_length_encode(magmoms)}",
        ]
    else:
        lines += ["ISPIN = 1"]

    # DFT+U for standard MP 3d TM oxides/fluorides
    is_oxide_or_halide = any(el in {"O", "F"} for el in species)
    if is_oxide_or_halide and any(el in _MP_LDAU_U for el in species):
        ldaul = " ".join("2" if el in _MP_LDAU_U else "-1" for el in species)
        ldauu = " ".join(f"{_MP_LDAU_U[el]:g}" if el in _MP_LDAU_U else "0" for el in species)
        ldauj = " ".join("0" for _ in species)
        lmaxmix = 6 if any(el in _F_ELEMENTS for el in species) else 4
        lines += [
            "LDAU = .TRUE.",
            "LDAUTYPE = 2",
            f"LDAUL = {ldaul}",
            f"LDAUU = {ldauu}",
            f"LDAUJ = {ldauj}",
            "LDAUPRINT = 1",
            f"LMAXMIX = {lmaxmix}",
        ]

    return "\n".join(lines) + "\n"


def write_vasp_inputs(
    atoms: Any,
    out_dir: str | Path,
    task: str = "relax",
    row: dict | None = None,
    kppra: int = 1000,
    is_metal: bool | None = None,
) -> dict[str, Path]:
    """Write VASP `POSCAR`, `INCAR`, `KPOINTS`, `POTCAR.spec`, and `README.txt` to `out_dir`.

    Never fabricates proprietary `POTCAR` files; `POTCAR.spec` lists recommended
    `PAW_PBE` pseudopotential names and `ENCUT` suggestions instead.
    """
    from ase.io import write

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    at = _to_ase_atoms(atoms)
    sorted_at, order, species, counts = _sort_atoms_by_symbol(at)
    formula = sorted_at.get_chemical_formula()
    metal = _infer_is_metal(species, row, is_metal)
    kmesh = _compute_kmesh(sorted_at, kppra=kppra)
    is_mag, magmoms = _resolve_magmoms(sorted_at, order, species, row)
    encut = 520

    # 1. POSCAR
    poscar_path = out / "POSCAR"
    write(str(poscar_path), sorted_at, format="vasp", direct=True, sort=False)

    # 2. INCAR
    incar_path = out / "INCAR"
    incar_text = _build_incar(formula, species, task, kmesh, metal, is_mag, magmoms, encut)
    incar_path.write_text(incar_text, encoding="utf-8")

    # 3. KPOINTS
    kpoints_path = out / "KPOINTS"
    kpoints_text = (
        f"Automatic Gamma-centered mesh (kppra={kppra})\n"
        "0\n"
        "Gamma\n"
        f"{kmesh[0]} {kmesh[1]} {kmesh[2]}\n"
        "0 0 0\n"
    )
    kpoints_path.write_text(kpoints_text, encoding="utf-8")

    # 4. POTCAR.spec (never fakes proprietary POTCARs)
    pot_syms = [_potcar_symbol(el) for el in species]
    pot_spec_path = out / "POTCAR.spec"
    pot_lines = [
        "# Recommended VASP PAW_PBE pseudopotentials (Materials Project style)",
        "# NOTE: Proprietary VASP POTCAR files are NOT bundled or fabricated.",
        f"# Species order (matches POSCAR): {' '.join(species)}",
        f"# Suggested ENCUT: {encut} eV",
        "",
    ]
    for el, cnt, psym in zip(species, counts, pot_syms):
        pot_lines.append(f"{el:4s}  count={cnt:4d}  PAW_PBE={psym}")
    pot_lines += [
        "",
        "# Example assembly command (adjust $VASP_PP_PATH to your PAW_PBE library):",
        "# cat " + " ".join(f"$VASP_PP_PATH/{p}/POTCAR" for p in pot_syms) + " > POTCAR",
    ]
    pot_spec_path.write_text("\n".join(pot_lines) + "\n", encoding="utf-8")

    # 5. README.txt
    readme_path = out / "README.txt"
    name = (row or {}).get("name") or formula
    sg = (row or {}).get("spacegroup") or "unknown"
    score = (row or {}).get("score")
    ehull = (row or {}).get("E_hull_eV_atom")
    readme_lines = [
        f"MatScreen Studio — VASP DFT Input Set ({task})",
        f"Structure: {name} ({formula}), spacegroup: {sg}",
        f"Metallicity: {'metal' if metal else 'non-metal'} | Spin: {'ISPIN=2' if is_mag else 'ISPIN=1'}",
        f"K-mesh: {kmesh[0]}x{kmesh[1]}x{kmesh[2]} Gamma-centered (kppra={kppra})",
        f"POTCARs (in POSCAR order): {' '.join(pot_syms)}",
    ]
    if score is not None:
        readme_lines.append(f"ML screening score: {score}")
    if ehull is not None:
        readme_lines.append(f"ML E_hull: {ehull} eV/atom (approximate; verify with DFT)")
    readme_lines += [
        "",
        "Before running VASP:",
        "1. Concatenate your licensed PAW_PBE POTCAR files per POTCAR.spec.",
        "2. Review MAGMOM, LDAU, and ENCUT for your specific science target.",
    ]
    readme_path.write_text("\n".join(readme_lines) + "\n", encoding="utf-8")

    return {
        "POSCAR": poscar_path,
        "INCAR": incar_path,
        "KPOINTS": kpoints_path,
        "POTCAR.spec": pot_spec_path,
        "README.txt": readme_path,
    }


def write_qe_input(
    atoms: Any,
    out_dir: str | Path,
    task: str = "vc-relax",
    row: dict | None = None,
    kppra: int = 1000,
    is_metal: bool | None = None,
    ecutwfc: float = 60.0,
    ecutrho: float = 480.0,
) -> Path:
    """Write a Quantum ESPRESSO `pw.in` input template (`scf`, `relax`, or `vc-relax`) to `out_dir`."""
    from ase.data import atomic_masses, atomic_numbers

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    at = _to_ase_atoms(atoms)
    sorted_at, order, species, _ = _sort_atoms_by_symbol(at)
    formula = sorted_at.get_chemical_formula()
    metal = _infer_is_metal(species, row, is_metal)
    kmesh = _compute_kmesh(sorted_at, kppra=kppra)
    is_mag, _ = _resolve_magmoms(sorted_at, order, species, row)

    calc = task.lower().strip()
    if calc not in {"scf", "relax", "vc-relax"}:
        calc = "vc-relax"

    lines = [
        "&CONTROL",
        f"  calculation = '{calc}'",
        f"  prefix = '{formula}'",
        "  outdir = './tmp'",
        "  pseudo_dir = './pseudo'",
        "  tprnfor = .true.",
        "  tstress = .true.",
        "/",
        "&SYSTEM",
        "  ibrav = 0",
        f"  nat = {len(sorted_at)}",
        f"  ntyp = {len(species)}",
        f"  ecutwfc = {ecutwfc:g}",
        f"  ecutrho = {ecutrho:g}",
    ]

    if is_mag:
        lines.append("  nspin = 2")
        for idx, el in enumerate(species, start=1):
            m = _DEFAULT_MAGMOM.get(el, 0.0)
            if abs(m) > 1e-6:
                lines.append(f"  starting_magnetization({idx}) = {min(0.8, m / 5.0):.2f}")

    if metal or is_mag:
        lines += [
            "  occupations = 'smearing'",
            "  smearing = 'mv'",
            "  degauss = 0.02",
        ]
    else:
        lines.append("  occupations = 'fixed'")

    lines += [
        "/",
        "&ELECTRONS",
        "  conv_thr = 1.0d-8",
        "  mixing_beta = 0.4",
        "/",
    ]
    if calc in {"relax", "vc-relax"}:
        lines += ["&IONS", "/", "&CELL", "/"] if calc == "vc-relax" else ["&IONS", "/"]

    lines.append("ATOMIC_SPECIES")
    for el in species:
        mass = atomic_masses[atomic_numbers[el]]
        lines.append(f"  {el:4s}  {mass:8.4f}  {el}.pbe.UPF")

    lines.append("CELL_PARAMETERS (angstrom)")
    for vec in sorted_at.cell:
        lines.append(f"  {vec[0]:14.8f}  {vec[1]:14.8f}  {vec[2]:14.8f}")

    lines.append("ATOMIC_POSITIONS (crystal)")
    scaled = sorted_at.get_scaled_positions()
    for sym, pos in zip(sorted_at.get_chemical_symbols(), scaled):
        lines.append(f"  {sym:4s}  {pos[0]:14.8f}  {pos[1]:14.8f}  {pos[2]:14.8f}")

    lines += [
        "K_POINTS (automatic)",
        f"  {kmesh[0]} {kmesh[1]} {kmesh[2]} 0 0 0",
    ]

    pw_path = out / "pw.in"
    pw_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return pw_path
