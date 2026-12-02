"""
Machine-learned interatomic potentials (MACE foundation models) and the
"heavy" structure calculations built on them:

  relax()        positions + cell (VASP ISIF=3 analogue), optional symmetry lock,
                 2D mode (vacuum direction is not relaxed)
  eos()          energy-volume curve -> bulk modulus (Birch-Murnaghan)
  rattle_test()  shake 0.03 A and relax without symmetry -> local-minimum check
  md_test()      short Langevin NVT molecular dynamics -> thermal stability
  dimensionality / vacuum / heterostructure detection
  build_perovskite()  ABX3 in any Glazer tilt pattern (from the RCuO3 scripts)
"""
from __future__ import annotations

import math
import os
import time
import warnings

import numpy as np

warnings.filterwarnings("ignore")

from .catalog import MLIP_MODELS, TIERS  # noqa: F401

class Cancelled(Exception):
    pass


# ----------------------------------------------------------------------------- models
_calc_cache: dict = {}


def _bundled_model_path(cache_name: str | None):
    from pathlib import Path
    if not cache_name:
        return None
    bases = [Path.home() / ".cache" / "mace", Path(__file__).resolve().parent.parent / "models_cache"]
    if os.environ.get("MATSCREEN_MODELS_DIR"):
        # portable edition: weights shipped next to the app (models/mace/<file>)
        bases.insert(0, Path(os.environ["MATSCREEN_MODELS_DIR"]) / "mace")
    for base in bases:
        p = base / cache_name
        if p.exists():
            return p
    return None


def model_cached(key: str) -> bool:
    c = MLIP_MODELS[key].get("cache")
    return _bundled_model_path(c) is not None


def model_bundled(key: str) -> bool:
    """True when the weights ship inside the portable app (not downloaded by the user)."""
    from pathlib import Path
    d = os.environ.get("MATSCREEN_MODELS_DIR")
    c = MLIP_MODELS.get(key, {}).get("cache")
    return bool(d and c and (Path(d) / "mace" / c).exists())


def has_cuequivariance() -> bool:
    """Return True when NVIDIA cuequivariance CUDA kernels (including ops) are usable."""
    try:
        import cuequivariance  # noqa: F401
        import cuequivariance_torch  # noqa: F401
        import cuequivariance_ops_torch  # noqa: F401
        return True
    except Exception:
        return False


def select_device_for_atoms(requested_device: str = "auto", natoms: int = 0) -> tuple[str, str | None]:
    """Resolve compute device with a VRAM-safe fallback to CPU for large supercells."""
    req = (requested_device or "cpu").lower()
    if req == "cpu":
        return "cpu", None
    try:
        import torch

        if req in ("auto", "cuda") and torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            vram_gb = getattr(props, "total_memory", 0) / (1024 ** 3)
            safe_atoms = max(120, int(vram_gb * 45)) if vram_gb > 0 else 250
            if natoms > safe_atoms:
                return "cpu", f"Using CPU fallback ({natoms} atoms exceeds ~{safe_atoms}-atom safe limit for {vram_gb:.1f} GB VRAM)."
            return "cuda", None
        if req == "auto" and getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            return "mps", None
    except Exception:
        pass
    return "cpu", None


def resolve_run_device(requested: str = "auto", log=print) -> str:
    """Turn the user's choice (auto / cpu / cuda) into a device this PC really has, once per run."""
    req = str(requested or "auto").lower()
    if req == "cpu":
        return "cpu"
    dev, _ = select_device_for_atoms("cuda" if req.startswith("cuda") else req, 0)
    if dev == "cpu" and req.startswith("cuda"):
        log("no NVIDIA GPU found on this PC - running on the CPU instead", "warn")
    elif dev == "cpu":
        log("no NVIDIA GPU found - using the CPU")
    elif req == "auto":
        log("NVIDIA GPU found - using the GPU")
    return dev


def load_calc(key: str, device="cpu", dtype="float64"):
    k = (key, device, dtype)
    if k not in _calc_cache:
        from pathlib import Path
        from mace.calculators import mace_mp
        use_cueq = str(device).startswith("cuda") and has_cuequivariance()
        local_p = _bundled_model_path(MLIP_MODELS[key].get("cache"))
        model_arg = str(local_p) if (local_p and not (Path.home() / ".cache" / "mace" / MLIP_MODELS[key].get("cache", "")).exists()) else MLIP_MODELS[key]["arg"]
        try:
            _calc_cache[k] = mace_mp(
                model=model_arg,
                device=device,
                default_dtype=dtype,
                enable_cueq=use_cueq,
            )
        except Exception:
            _calc_cache[k] = mace_mp(model=model_arg, device=device, default_dtype=dtype)
    return _calc_cache[k]


def available_devices():
    out = ["cpu"]
    try:
        import torch
        if torch.cuda.is_available():
            out.append("cuda")
        elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            out.append("mps")
    except Exception:
        pass
    return out


# ----------------------------------------------------------------------------- geometry analysis
def vacuum_axis(atoms, min_gap=5.0):
    """Index of the lattice vector along which there is a vacuum gap > min_gap A, else None."""
    cell = atoms.cell
    frac = atoms.get_scaled_positions() % 1.0
    best, axis = 0.0, None
    for i in range(3):
        normal = np.cross(cell[(i + 1) % 3], cell[(i + 2) % 3])
        h = abs(np.dot(cell[i], normal / np.linalg.norm(normal)))  # layer spacing
        f = np.sort(frac[:, i])
        gaps = np.diff(np.concatenate([f, [f[0] + 1]])) * h
        g = gaps.max()
        if g > min_gap and g > best:
            best, axis = g, i
    return axis


def dimensionality(atoms) -> dict:
    """Topological dimensionality (Larsen et al. RDA via ASE) + heterostructure check."""
    from ase.geometry.dimensionality import analyze_dimensionality, isolate_components
    out = {"dim": None, "dim_score": None, "vacuum_axis": vacuum_axis(atoms), "n_layers": None,
           "layer_formulas": None, "is_heterostructure": False}
    try:
        ints = analyze_dimensionality(atoms, method="RDA")
        top = ints[0]
        out["dim"], out["dim_score"] = top.dimtype, round(float(top.score), 3)
        if top.dimtype in ("2D", "1D", "0D", "0D2D", "2D3D") and math.isfinite(top.b):
            kc = (top.a + top.b) / 2
        else:
            kc = top.a + 0.1 if math.isfinite(top.a) else None
        if top.dimtype.startswith("2D") or "2D" in top.dimtype:
            comps = isolate_components(atoms, kcutoff=kc)
            layers = comps.get("2D", [])
            forms = [l.get_chemical_formula(mode="reduce") for l in layers]
            out["n_layers"] = len(layers)
            out["layer_formulas"] = forms
            out["is_heterostructure"] = len(set(forms)) > 1
    except Exception as e:
        out["dim_error"] = str(e)
    return out


def space_group(atoms, symprec=1e-2):
    import spglib
    cell = (atoms.cell[:], atoms.get_scaled_positions(), atoms.numbers)
    try:
        ds = spglib.get_symmetry_dataset(cell, symprec=symprec)
        return ds.international, int(ds.number)
    except Exception:
        return "P1?", 1


def standard_cell(atoms, symprec=1e-2):
    import spglib
    from ase import Atoms
    try:
        lat, pos, num = spglib.standardize_cell((atoms.cell[:], atoms.get_scaled_positions(), atoms.numbers),
                                                to_primitive=False, symprec=symprec)
        return Atoms(numbers=num, scaled_positions=pos, cell=lat, pbc=True)
    except Exception:
        return atoms.copy()


def density(atoms):
    return float(atoms.get_masses().sum() / atoms.get_volume() * 1.66053906660)  # g/cm3


# ----------------------------------------------------------------------------- calculations
def _cell_mask(axis):
    if axis is None:
        return None
    # Voigt order xx yy zz yz xz xy ; freeze strain along / coupled to the vacuum axis
    m = [1, 1, 1, 1, 1, 1]
    m[axis] = 0
    for v, (i, j) in zip((3, 4, 5), ((1, 2), (0, 2), (0, 1))):
        if axis in (i, j):
            m[v] = 0
    return m


def relax(atoms, calc, fmax=0.02, steps=500, optimizer="BFGS", keep_symmetry=True, relax_cell=True,
          vacuum_ax=None, callback=None, control=None, label="relax"):
    from ase.constraints import FixSymmetry
    from ase.filters import FrechetCellFilter
    from ase import optimize as aopt

    at = atoms.copy()
    at.calc = calc
    if keep_symmetry:
        try:
            at.set_constraint(FixSymmetry(at, symprec=1e-3))
        except Exception:
            pass
    obj = FrechetCellFilter(at, mask=_cell_mask(vacuum_ax)) if relax_cell else at
    Opt = {"BFGS": aopt.BFGS, "FIRE": aopt.FIRE, "LBFGS": aopt.LBFGS, "BFGSLineSearch": aopt.BFGSLineSearch,
           "GPMin": aopt.GPMin}.get(optimizer, aopt.BFGS)
    opt = Opt(obj, logfile=None)
    state = {"n": 0, "t0": time.time()}

    def obs():
        state["n"] += 1
        if control:
            control.check()
        if callback:
            f = obj.get_forces()
            fm = float(np.sqrt((f ** 2).sum(axis=1)).max())
            callback(label, state["n"], fm, float(at.get_potential_energy()))

    opt.attach(obs, interval=1)
    converged = bool(opt.run(fmax=fmax, steps=steps))
    at.set_constraint()
    f = at.get_forces()
    stress = at.get_stress() * 160.21766208  # eV/A3 -> GPa
    return {"atoms": at, "energy": float(at.get_potential_energy()), "converged": converged,
            "steps": state["n"], "fmax": float(np.sqrt((f ** 2).sum(axis=1)).max()),
            "pressure_GPa": float(-stress[:3].mean()), "time_s": time.time() - state["t0"]}


def eos(atoms, calc, n=7, strain=0.04, relax_ions=False, control=None, callback=None):
    from ase.eos import EquationOfState
    from ase.optimize import BFGS
    vols, ens = [], []
    for k, s in enumerate(np.linspace(-strain, strain, n)):
        if control:
            control.check()
        at = atoms.copy()
        at.set_cell(atoms.cell[:] * (1 + s) ** (1 / 3), scale_atoms=True)   # s = volume strain
        at.calc = calc
        if relax_ions:
            BFGS(at, logfile=None).run(fmax=0.03, steps=80)
        vols.append(at.get_volume()); ens.append(at.get_potential_energy())
        if callback:
            callback("eos", k + 1, 0.0, float(ens[-1]))
    try:
        e = EquationOfState(vols, ens, eos="birchmurnaghan")
        v0, e0, B = e.fit()
        return {"B_GPa": float(B * 160.21766208), "V0": float(v0), "E0": float(e0),
                "eos_points": [[float(v), float(x)] for v, x in zip(vols, ens)]}
    except Exception as ex:
        return {"B_GPa": None, "eos_error": str(ex)}


def rattle_test(relaxed, calc, fmax=0.02, steps=600, vacuum_ax=None, control=None, callback=None, seed=1):
    sg0 = space_group(relaxed)
    sh = relaxed.copy()
    sh.rattle(stdev=0.03, seed=seed)
    r = relax(sh, calc, fmax=fmax, steps=steps, keep_symmetry=False, vacuum_ax=vacuum_ax,
              control=control, callback=callback, label="rattle")
    e0 = relaxed.calc.get_potential_energy(relaxed) if relaxed.calc else None
    n = len(relaxed)
    dE = 1000 * (r["energy"] - e0) / n if e0 is not None else None
    # loose tolerance: a 0.03 A shake never relaxes back perfectly; what matters physically is
    # whether the energy drops (a real lower-symmetry minimum) - criterion > 1 meV/atom lower
    sg1 = space_group(r["atoms"], symprec=0.1)
    sg0 = space_group(relaxed, symprec=0.1)
    stable = dE is None or dE > -1.0
    return {"rattle_sg_before": sg0[0], "rattle_sg_after": sg1[0], "rattle_dE_meV_atom": dE,
            "rattle_stable": bool(stable), "rattle_atoms": r["atoms"]}


def md_test(atoms, calc, T=300, steps=500, dt_fs=2.0, control=None, callback=None):
    from ase import units
    from ase.md.langevin import Langevin
    from ase.md.velocitydistribution import MaxwellBoltzmannDistribution
    at = atoms.copy()
    at.calc = calc
    MaxwellBoltzmannDistribution(at, temperature_K=T, rng=np.random.default_rng(0))
    dyn = Langevin(at, dt_fs * units.fs, temperature_K=T, friction=0.02)
    p0 = at.get_positions().copy()
    temps = []
    st = {"n": 0}

    def obs():
        st["n"] += 1
        if control:
            control.check()
        temps.append(float(at.get_temperature()))
        if callback and st["n"] % 5 == 0:
            callback("md", st["n"], temps[-1], float(at.get_potential_energy()))

    dyn.attach(obs, interval=1)
    dyn.run(steps)
    d = at.get_positions() - p0
    # remove centre-of-mass drift
    d -= d.mean(axis=0)
    rmsd = float(np.sqrt((d ** 2).sum(axis=1).mean()))
    return {"md_T_K": T, "md_steps": steps, "md_time_ps": steps * dt_fs / 1000, "md_rmsd_A": rmsd,
            "md_mean_T": float(np.mean(temps[len(temps) // 2:])) if temps else None,
            "md_stable": bool(rmsd < 0.6)}


# ----------------------------------------------------------------------------- perovskite builder
TILT_SYSTEMS = {
    "Pm-3m": (("0", "0", "0"), (0, 0, 0), 0.0),
    "P4/mbm": (("0", "0", "+"), (0, 0, 10), 0.0),
    "I4/mcm": (("0", "0", "-"), (0, 0, 10), 0.0),
    "Imma": (("0", "-", "-"), (0, 8, 8), 0.0),
    "R-3c": (("-", "-", "-"), (8, 8, 8), 0.0),
    "Pnma": (("-", "-", "+"), (8, 8, 10), 0.0),
    "P21/n": (("-", "-", "+"), (8, 8, 10), 0.06),
}


def build_perovskite(A, B, X="O", system="Pnma", a_pc=None):
    """2x2x2 pseudocubic ABX3 supercell (40 atoms) with BX6 tilts in Glazer pattern `system`."""
    from ase import Atoms
    if a_pc is None:
        a_pc = _guess_apc(A, B, X)
    types, angles, breathing = TILT_SYSTEMS[system]
    ax = np.eye(3)
    symbols, pos = [], []
    for i in range(2):
        for j in range(2):
            for k in range(2):
                n = np.array([i, j, k])
                Bp = n * a_pc
                symbols.append(B); pos.append(Bp)
                symbols.append(A); pos.append(Bp + 0.5 * a_pc)
                for beta in range(3):
                    O = Bp + 0.5 * a_pc * ax[beta]
                    disp = np.zeros(3)
                    for alpha in range(3):
                        if alpha == beta or types[alpha] == "0":
                            continue
                        perp = [m for m in range(3) if m != alpha]
                        sign = (-1) ** int(sum(n[perp])) if types[alpha] == "+" else (-1) ** int(sum(n))
                        theta = math.radians(angles[alpha]) * sign
                        disp += theta * np.cross(ax[alpha], 0.5 * a_pc * ax[beta])
                    if breathing:
                        disp += -((-1) ** int(sum(n))) * breathing * a_pc * ax[beta]
                    symbols.append(X); pos.append(O + disp)
    return Atoms(symbols=symbols, positions=pos, cell=np.eye(3) * 2 * a_pc, pbc=True)


def _guess_apc(A, B, X):
    try:
        from .descriptors import perovskite_factors, shannon
        from .features import oxidation_guess
        ox = oxidation_guess(f"{A}{B}{X}3")
        if ox:
            rB = shannon(B, int(round(ox[B])), "VI")
            rX = shannon(X, int(round(ox[X])), "VI")
            if rB and rX:
                return 2 * (rB + rX)
    except Exception:
        pass
    return 3.9
