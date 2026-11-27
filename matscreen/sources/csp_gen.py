"""Generative Crystal Structure Prediction (CSP) data source.

Supports MatterGen, FlowMM, and an offline symmetry-aware minimum-distance
crystal generator using ASE + pymatgen Lattice + covalent-radius placement.
All heavy scientific imports are deferred inside functions for GUI import-safety.
"""
from __future__ import annotations

import importlib.util
import math
import random
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

SOURCE = {
    "id": "csp_gen",
    "label": "Generative CSP (MatterGen / FlowMM / offline Wyckoff)",
}

SUPPORTED_BACKENDS = ("auto", "mattergen", "flowmm", "offline")

# In-memory cache mapping candidate id -> (display_name, ase.Atoms)
_CANDIDATE_CACHE: dict[str, tuple[str, Any]] = {}

_DEFAULT_SPACEGROUPS = (
    221,  # Pm-3m (cubic)
    123,  # P4/mmm (tetragonal)
    47,   # Pmmm (orthorhombic)
    191,  # P6/mmm (hexagonal)
    10,   # P2/m (monoclinic)
    1,    # P1 (triclinic)
)


def _is_mattergen_available() -> bool:
    return (
        importlib.util.find_spec("mattergen") is not None
        or shutil.which("mattergen-generate") is not None
    )


def _is_flowmm_available() -> bool:
    return (
        importlib.util.find_spec("flowmm") is not None
        or shutil.which("flowmm") is not None
    )


def _resolve_backend(requested: str | None) -> str:
    backend = (requested or "auto").strip().lower()
    if backend not in SUPPORTED_BACKENDS:
        raise ValueError(
            f"Unsupported backend {requested!r}. Must be one of {SUPPORTED_BACKENDS}."
        )
    if backend == "auto":
        if _is_mattergen_available():
            return "mattergen"
        if _is_flowmm_available():
            return "flowmm"
        return "offline"
    return backend


def _read_generated_cifs(out_dir: Path, limit: int) -> list[Any]:
    from ase.io import read as ase_read

    structures: list[Any] = []
    for pattern in ("*.cif", "*.extxyz", "*.xyz", "*.poscar", "POSCAR*"):
        for path in sorted(out_dir.rglob(pattern)):
            try:
                loaded = ase_read(str(path), index=":")
                if isinstance(loaded, list):
                    structures.extend(loaded)
                else:
                    structures.append(loaded)
            except Exception:
                continue
            if len(structures) >= limit:
                return structures[:limit]
    return structures[:limit]


def _invoke_mattergen(
    formula: str,
    n_candidates: int,
    spacegroup: int | str | None,
    seed: int,
    query: dict,
) -> list[Any]:
    """Invoke MatterGen cleanly via CLI or Python API without top-level imports."""
    if not _is_mattergen_available():
        raise RuntimeError(
            "MatterGen backend was requested, but 'mattergen' is not installed."
        )

    cli = shutil.which("mattergen-generate")
    if cli:
        with tempfile.TemporaryDirectory(prefix="matscreen_mattergen_") as tmpdir:
            out_dir = Path(tmpdir)
            cmd = [
                cli,
                str(out_dir),
                "--batch_size",
                str(n_candidates),
                "--num_batches",
                "1",
                "--chemical_system",
                formula,
            ]
            if spacegroup is not None:
                cmd.extend(["--space_group", str(spacegroup)])
            if query.get("model_name"):
                cmd.extend(["--pretrained-name", str(query["model_name"])])
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=int(query.get("timeout", 300)),
                check=False,
            )
            if res.returncode != 0:
                raise RuntimeError(
                    f"mattergen-generate failed (exit {res.returncode}): {res.stderr.strip()}"
                )
            structs = _read_generated_cifs(out_dir, n_candidates)
            if structs:
                return structs
            raise RuntimeError("mattergen-generate produced no readable structures.")

    import mattergen  # type: ignore  # noqa: F401

    if hasattr(mattergen, "generate"):
        structs = mattergen.generate(
            formula=formula,
            n_candidates=n_candidates,
            spacegroup=spacegroup,
            seed=seed,
        )
        return list(structs)[:n_candidates]

    raise RuntimeError(
        "MatterGen package is installed but neither 'mattergen-generate' CLI nor 'mattergen.generate' is available."
    )


def _invoke_flowmm(
    formula: str,
    n_candidates: int,
    spacegroup: int | str | None,
    seed: int,
    query: dict,
) -> list[Any]:
    """Invoke FlowMM cleanly via CLI or Python API without top-level imports."""
    if not _is_flowmm_available():
        raise RuntimeError(
            "FlowMM backend was requested, but 'flowmm' is not installed."
        )

    cli = shutil.which("flowmm")
    if cli:
        with tempfile.TemporaryDirectory(prefix="matscreen_flowmm_") as tmpdir:
            out_dir = Path(tmpdir)
            cmd = [
                cli,
                "generate",
                "--formula",
                formula,
                "--num-samples",
                str(n_candidates),
                "--output-dir",
                str(out_dir),
                "--seed",
                str(seed),
            ]
            if spacegroup is not None:
                cmd.extend(["--spacegroup", str(spacegroup)])
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=int(query.get("timeout", 300)),
                check=False,
            )
            if res.returncode != 0:
                raise RuntimeError(
                    f"flowmm failed (exit {res.returncode}): {res.stderr.strip()}"
                )
            structs = _read_generated_cifs(out_dir, n_candidates)
            if structs:
                return structs
            raise RuntimeError("flowmm produced no readable structures.")

    import flowmm  # type: ignore  # noqa: F401

    if hasattr(flowmm, "generate"):
        structs = flowmm.generate(
            formula=formula,
            n_candidates=n_candidates,
            spacegroup=spacegroup,
            seed=seed,
        )
        return list(structs)[:n_candidates]

    raise RuntimeError(
        "FlowMM package is installed but neither 'flowmm' CLI nor 'flowmm.generate' is available."
    )


def _parse_formula_species(formula: str) -> tuple[str, list[str]]:
    """Parse chemical formula into canonical reduced formula and expanded species list."""
    from pymatgen.core import Composition

    comp = Composition(formula)
    if not comp.elements:
        raise ValueError(f"Empty or invalid formula: {formula!r}")

    reduced_comp, _ = comp.get_integer_formula_and_factor()
    int_comp = Composition(reduced_comp)
    el_amt = int_comp.get_el_amt_dict()

    species: list[str] = []
    for el in sorted(el_amt):
        count = max(1, int(round(el_amt[el])))
        species.extend([el] * count)

    return int_comp.reduced_formula, species


def _resolve_spacegroup(spacegroup: int | str | None, idx: int):
    """Return a pymatgen SpaceGroup object for an int/str or a diverse default."""
    from pymatgen.symmetry.groups import SpaceGroup

    if spacegroup is None or str(spacegroup).strip() == "":
        sg_num = _DEFAULT_SPACEGROUPS[idx % len(_DEFAULT_SPACEGROUPS)]
        return SpaceGroup.from_int_number(sg_num)

    if isinstance(spacegroup, int) or str(spacegroup).strip().isdigit():
        return SpaceGroup.from_int_number(int(spacegroup))
    return SpaceGroup(str(spacegroup).strip())


def _build_lattice_for_crystal_system(
    crystal_system: str,
    target_volume: float,
    rng: random.Random,
):
    """Construct a pymatgen Lattice matching the crystal system and target volume."""
    from pymatgen.core import Lattice

    cs = crystal_system.lower()
    if cs == "cubic":
        a = target_volume ** (1.0 / 3.0)
        return Lattice.cubic(a)
    if cs == "tetragonal":
        c_over_a = rng.uniform(0.82, 1.48)
        a = (target_volume / c_over_a) ** (1.0 / 3.0)
        return Lattice.tetragonal(a, a * c_over_a)
    if cs == "orthorhombic":
        r_b = rng.uniform(0.82, 1.32)
        r_c = rng.uniform(0.82, 1.38)
        a = (target_volume / (r_b * r_c)) ** (1.0 / 3.0)
        return Lattice.orthorhombic(a, a * r_b, a * r_c)
    if cs in ("hexagonal", "trigonal"):
        c_over_a = rng.uniform(1.12, 1.75)
        a = (target_volume / (c_over_a * math.sqrt(3.0) / 2.0)) ** (1.0 / 3.0)
        return Lattice.hexagonal(a, a * c_over_a)
    if cs == "monoclinic":
        beta = rng.uniform(95.0, 114.0)
        r_b = rng.uniform(0.82, 1.32)
        r_c = rng.uniform(0.82, 1.32)
        sin_beta = math.sin(math.radians(beta))
        a = (target_volume / (r_b * r_c * sin_beta)) ** (1.0 / 3.0)
        return Lattice.monoclinic(a, a * r_b, a * r_c, beta)

    # triclinic
    alpha = rng.uniform(76.0, 104.0)
    beta = rng.uniform(76.0, 104.0)
    gamma = rng.uniform(76.0, 104.0)
    r_b = rng.uniform(0.85, 1.25)
    r_c = rng.uniform(0.85, 1.25)
    lat = Lattice.from_parameters(1.0, r_b, r_c, alpha, beta, gamma)
    return lat.scale(target_volume)


def _covalent_radius(symbol: str) -> float:
    from ase.data import atomic_numbers, covalent_radii

    z = atomic_numbers.get(symbol, 0)
    r = float(covalent_radii[z]) if z > 0 else 0.0
    return r if r > 0.1 else 1.2


def _min_allowed_distance(sym_a: str, sym_b: str, scale: float = 0.78) -> float:
    return max(0.95, scale * (_covalent_radius(sym_a) + _covalent_radius(sym_b)))


def _is_non_overlapping(
    cand_frac: Any,
    cand_sym: str,
    placed_fracs: list[Any],
    placed_syms: list[str],
    lattice: Any,
) -> bool:
    """Check PBC minimum-image distance against all already-placed atoms."""
    import numpy as np

    if not placed_fracs:
        return True

    cand_cart = lattice.get_cartesian_coords(cand_frac)
    for prev_frac, prev_sym in zip(placed_fracs, placed_syms):
        # Compute minimum-image distance via pymatgen Lattice
        dist, _ = lattice.get_distance_and_image(cand_frac, prev_frac)
        if not np.isfinite(dist) or dist < _min_allowed_distance(cand_sym, prev_sym):
            return False
    return True


def _generate_offline_candidate(
    species: list[str],
    spacegroup: int | str | None,
    idx: int,
    seed: int,
) -> tuple[Any, dict]:
    """Generate a single symmetry-aware, non-overlapping 3D ASE Atoms structure."""
    import numpy as np
    from ase import Atoms

    rng = random.Random(seed + idx * 997)
    sg = _resolve_spacegroup(spacegroup, idx)
    crystal_system = sg.crystal_system

    # Estimate realistic volume from sum of covalent spheres
    sphere_vol = sum((4.0 / 3.0) * math.pi * (_covalent_radius(s) ** 3) for s in species)
    packing_factor = rng.uniform(2.2, 2.8)
    base_volume = max(12.0 * len(species), sphere_vol * packing_factor)

    # High-symmetry fractional anchor seeds for Wyckoff-like placement
    wyckoff_anchors = [
        (0.0, 0.0, 0.0),
        (0.5, 0.5, 0.5),
        (0.5, 0.5, 0.0),
        (0.5, 0.0, 0.5),
        (0.0, 0.5, 0.5),
        (0.5, 0.0, 0.0),
        (0.0, 0.5, 0.0),
        (0.0, 0.0, 0.5),
        (0.25, 0.25, 0.25),
        (0.75, 0.75, 0.75),
    ]

    for vol_attempt in range(6):
        target_vol = base_volume * (1.15 ** vol_attempt)
        lattice = _build_lattice_for_crystal_system(crystal_system, target_vol, rng)

        placed_fracs: list[np.ndarray] = []
        placed_syms: list[str] = []
        failed = False

        # Shuffle anchor order per candidate for structural diversity
        anchors = list(wyckoff_anchors)
        rng.shuffle(anchors)
        anchor_idx = 0

        for sym in species:
            placed = False
            # Try Wyckoff-like anchors first (on first few atoms), then random fractional coords
            for trial in range(250):
                if trial < 4 and anchor_idx < len(anchors):
                    cand = np.array(anchors[anchor_idx], dtype=float)
                    anchor_idx += 1
                else:
                    cand = np.array(
                        [rng.random(), rng.random(), rng.random()], dtype=float
                    )
                cand = np.mod(cand, 1.0)
                if _is_non_overlapping(cand, sym, placed_fracs, placed_syms, lattice):
                    placed_fracs.append(cand)
                    placed_syms.append(sym)
                    placed = True
                    break
            if not placed:
                failed = True
                break

        if not failed:
            atoms = Atoms(
                symbols=placed_syms,
                scaled_positions=np.array(placed_fracs, dtype=float),
                cell=np.array(lattice.matrix, dtype=float),
                pbc=True,
            )
            atoms.wrap()
            meta = {
                "backend": "offline",
                "spacegroup": sg.symbol,
                "spacegroup_number": int(sg.int_number),
                "crystal_system": crystal_system,
                "volume_A3": round(float(atoms.get_volume()), 3),
            }
            return atoms, meta

    raise RuntimeError(
        f"Failed to place non-overlapping atoms for species {species} after volume expansion."
    )


def search(query: dict) -> list[dict]:
    """Generate CSP candidates for a formula -> [{id, formula, natoms, meta}]."""
    q = dict(query or {})
    formula_raw = (q.get("formula") or "").strip()
    if not formula_raw:
        raise ValueError("query['formula'] is required for csp_gen search.")

    n_candidates = int(q.get("n_candidates") if q.get("n_candidates") is not None else 3)
    if n_candidates < 1:
        raise ValueError("n_candidates must be >= 1.")

    spacegroup = q.get("spacegroup")
    seed = int(q.get("seed") if q.get("seed") is not None else 42)
    backend = _resolve_backend(q.get("backend"))

    reduced_formula, species = _parse_formula_species(formula_raw)

    hits: list[dict] = []
    if backend == "mattergen":
        structs = _invoke_mattergen(reduced_formula, n_candidates, spacegroup, seed, q)
        gen_items = [
            (at, {"backend": "mattergen", "spacegroup": spacegroup}) for at in structs
        ]
    elif backend == "flowmm":
        structs = _invoke_flowmm(reduced_formula, n_candidates, spacegroup, seed, q)
        gen_items = [
            (at, {"backend": "flowmm", "spacegroup": spacegroup}) for at in structs
        ]
    else:
        gen_items = [
            _generate_offline_candidate(species, spacegroup, idx, seed)
            for idx in range(n_candidates)
        ]

    for idx, (atoms, extra_meta) in enumerate(gen_items):
        token = uuid.uuid4().hex[:8]
        cand_id = f"csp_gen:{backend}:{reduced_formula}:{idx + 1}:{token}"
        name = f"{reduced_formula}_csp_{idx + 1}"
        _CANDIDATE_CACHE[cand_id] = (name, atoms)

        cand_formula = reduced_formula
        meta = {
            "name": name,
            "kind": "csp_candidate",
            "candidate_index": idx + 1,
            **extra_meta,
        }
        hits.append(
            {
                "id": cand_id,
                "formula": cand_formula,
                "natoms": len(atoms),
                "meta": meta,
            }
        )

    return hits


def fetch(ids) -> list[tuple[str, Any]]:
    """Return [(name, Atoms), ...] for candidate IDs returned by search()."""
    out: list[tuple[str, Any]] = []
    for raw in ids:
        if isinstance(raw, dict):
            item_id = raw["id"]
        else:
            item_id = str(raw)
        if item_id not in _CANDIDATE_CACHE:
            raise KeyError(
                f"Unknown or expired csp_gen candidate ID: {item_id!r}. Run search() first."
            )
        name, atoms = _CANDIDATE_CACHE[item_id]
        out.append((name, atoms.copy()))
    return out
