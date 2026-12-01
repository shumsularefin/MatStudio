"""Category 02 Property Prediction adapters: ALIGNN, JARVIS-ALIGNN, MEGNet/MatGL, CGCNN, CrabNet.

All heavy imports (torch, numpy, pymatgen, matgl, alignn, cgcnn, crabnet,
pytorch_lightning) happen inside prediction functions so importing this module
remains instant and safe in the GUI process.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

PROPERTY_COLLECTIONS: dict[str, dict[str, Any]] = {
    "alignn_optb88_gap": {
        "label": "ALIGNN (JARVIS OptB88vdW band gap)",
        "framework": "ALIGNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "gap_eV",
        "unit": "eV",
        "trained_on": "JARVIS-DFT (~75 K crystals, OptB88vdW)",
        "license": "NIST / MIT",
        "package": "alignn",
        "jarvis_ff_model": "optb88vdw_bandgap",
        "jarvis_model": "jv_optb88vdw_bandgap_alignn",
    },
    "alignn_mbj_gap": {
        "label": "ALIGNN (JARVIS MBJ band gap)",
        "framework": "ALIGNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "gap_mbj_eV",
        "unit": "eV",
        "trained_on": "JARVIS-DFT (~18 K crystals, TB-mBJ)",
        "license": "NIST / MIT",
        "package": "alignn",
        "jarvis_ff_model": "mbj_bandgap",
        "jarvis_model": "jv_mbj_bandgap_alignn",
    },
    "alignn_formation_e": {
        "label": "ALIGNN (JARVIS formation energy)",
        "framework": "ALIGNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "Ef_eV_atom",
        "unit": "eV/atom",
        "trained_on": "JARVIS-DFT (~75 K crystals)",
        "license": "NIST / MIT",
        "package": "alignn",
        "jarvis_ff_model": "formation_energy_peratom",
        "jarvis_model": "jv_formation_energy_peratom_alignn",
    },
    "alignn_bulk_modulus": {
        "label": "ALIGNN (JARVIS bulk modulus Kv)",
        "framework": "ALIGNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "B_GPa",
        "unit": "GPa",
        "trained_on": "JARVIS-DFT (~24 K elastic tensors)",
        "license": "NIST / MIT",
        "package": "alignn",
        "jarvis_ff_model": "bulk_modulus_kv",
        "jarvis_model": "jv_bulk_modulus_kv_alignn",
    },
    "alignn_shear_modulus": {
        "label": "ALIGNN (JARVIS shear modulus Gv)",
        "framework": "ALIGNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "G_GPa",
        "unit": "GPa",
        "trained_on": "JARVIS-DFT (~24 K elastic tensors)",
        "license": "NIST / MIT",
        "package": "alignn",
        "jarvis_ff_model": "shear_modulus_gv",
        "jarvis_model": "jv_shear_modulus_gv_alignn",
    },
    "megnet_mp_eform": {
        "label": "MEGNet / M3GNet (MP formation energy via MatGL)",
        "framework": "MatGL / MEGNet",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "Ef_eV_atom",
        "unit": "eV/atom",
        "trained_on": "Materials Project (~133 K crystals)",
        "license": "BSD-3-Clause",
        "package": "matgl",
        "matgl_model": "M3GNet-Eform-MP-2019.4.1",
        "matgl_fallback": "MEGNet-MP-2018.6.1-Eform",
    },
    "megnet_mp_bandgap": {
        "label": "MEGNet (MP band gap via MatGL 1.x)",
        "framework": "MatGL / MEGNet",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "gap_eV",
        "unit": "eV",
        "trained_on": "Materials Project (~69 K crystals, PBE)",
        "license": "BSD-3-Clause",
        "package": "matgl",
        "matgl_model": "MEGNet-MP-2019.4.1-BandGap-mfi",
    },
    "cgcnn_band_gap": {
        "label": "CGCNN (MP band gap)",
        "framework": "CGCNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "gap_eV",
        "unit": "eV",
        "trained_on": "Materials Project (~27 K semiconductors)",
        "license": "MIT",
        "package": "cgcnn",
        "cgcnn_checkpoint": "band-gap.pth.tar",
    },
    "cgcnn_formation_e": {
        "label": "CGCNN (MP formation energy)",
        "framework": "CGCNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "Ef_eV_atom",
        "unit": "eV/atom",
        "trained_on": "Materials Project (~46 K crystals)",
        "license": "MIT",
        "package": "cgcnn",
        "cgcnn_checkpoint": "formation-energy-per-atom.pth.tar",
    },
    "cgcnn_final_e": {
        "label": "CGCNN (MP total/final energy)",
        "framework": "CGCNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "E_eV_atom",
        "unit": "eV/atom",
        "trained_on": "Materials Project (~46 K crystals)",
        "license": "MIT",
        "package": "cgcnn",
        "cgcnn_checkpoint": "final-energy-per-atom.pth.tar",
    },
    "cgcnn_bulk_modulus": {
        "label": "CGCNN (MP bulk modulus K_VRH)",
        "framework": "CGCNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "B_GPa",
        "unit": "GPa",
        "trained_on": "Materials Project (~3.4 K elastic tensors)",
        "license": "MIT",
        "package": "cgcnn",
        "cgcnn_checkpoint": "bulk-moduli.pth.tar",
        "log10_transform": True,
    },
    "cgcnn_shear_modulus": {
        "label": "CGCNN (MP shear modulus G_VRH)",
        "framework": "CGCNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "G_GPa",
        "unit": "GPa",
        "trained_on": "Materials Project (~3.4 K elastic tensors)",
        "license": "MIT",
        "package": "cgcnn",
        "cgcnn_checkpoint": "shear-moduli.pth.tar",
        "log10_transform": True,
    },
    "cgcnn_poisson_ratio": {
        "label": "CGCNN (MP Poisson ratio)",
        "framework": "CGCNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "poisson_ratio",
        "unit": "",
        "trained_on": "Materials Project (~3.4 K elastic tensors)",
        "license": "MIT",
        "package": "cgcnn",
        "cgcnn_checkpoint": "poisson-ratio.pth.tar",
    },
    "cgcnn_efermi": {
        "label": "CGCNN (MP Fermi energy)",
        "framework": "CGCNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "efermi_eV",
        "unit": "eV",
        "trained_on": "Materials Project (~46 K crystals)",
        "license": "MIT",
        "package": "cgcnn",
        "cgcnn_checkpoint": "efermi.pth.tar",
    },
    "cgcnn_semi_metal": {
        "label": "CGCNN (MP metal vs semiconductor classifier)",
        "framework": "CGCNN",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "p_metal",
        "unit": "",
        "trained_on": "Materials Project (~46 K crystals)",
        "license": "MIT",
        "package": "cgcnn",
        "cgcnn_checkpoint": "semi-metal-classification.pth.tar",
    },
    "cgcnn_custom": {
        "label": "CGCNN (crystal graph CNN checkpoint)",
        "framework": "CGCNN",
        "kind": "Neural Architecture / Framework",
        "input": "structure",
        "output": "property",
        "unit": "",
        "trained_on": "Materials Project / user DFT",
        "license": "MIT",
        "package": "cgcnn",
    },
    "crabnet_custom": {
        "label": "CrabNet (composition attention predictor)",
        "framework": "CrabNet",
        "kind": "Neural Architecture / Framework",
        "input": "composition",
        "output": "property",
        "unit": "",
        "trained_on": "Matbench / user CSV",
        "license": "MIT",
        "package": "crabnet",
    },
}

_SYMBOLS_118 = (
    "H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne", "Na", "Mg", "Al", "Si",
    "P", "S", "Cl", "Ar", "K", "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni",
    "Cu", "Zn", "Ga", "Ge", "As", "Se", "Br", "Kr", "Rb", "Sr", "Y", "Zr", "Nb",
    "Mo", "Tc", "Ru", "Rh", "Pd", "Ag", "Cd", "In", "Sn", "Sb", "Te", "I", "Xe",
    "Cs", "Ba", "La", "Ce", "Pr", "Nd", "Pm", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho",
    "Er", "Tm", "Yb", "Lu", "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt", "Au", "Hg",
    "Tl", "Pb", "Bi", "Po", "At", "Rn", "Fr", "Ra", "Ac", "Th", "Pa", "U", "Np",
    "Pu", "Am", "Cm", "Bk", "Cf", "Es", "Fm", "Md", "No", "Lr", "Rf", "Db", "Sg",
    "Bh", "Hs", "Mt", "Ds", "Rg", "Cn", "Nh", "Fl", "Mc", "Lv", "Ts", "Og",
)


def list_property_models() -> list[dict[str, Any]]:
    """Return metadata for all Category 02 property-prediction models."""
    return [{"id": k, **v} for k, v in PROPERTY_COLLECTIONS.items()]


def _to_pmg_structure(structure_or_formula: Any) -> Any:
    """Convert an ASE Atoms, Structure, dict, or structure file path to pymatgen Structure."""
    from pymatgen.core import Structure
    from pymatgen.io.ase import AseAtomsAdaptor

    if isinstance(structure_or_formula, Structure):
        return structure_or_formula
    if hasattr(structure_or_formula, "get_positions"):
        return AseAtomsAdaptor.get_structure(structure_or_formula)
    if isinstance(structure_or_formula, dict):
        if "structure" in structure_or_formula:
            return _to_pmg_structure(structure_or_formula["structure"])
        if "lattice" in structure_or_formula and "sites" in structure_or_formula:
            return Structure.from_dict(structure_or_formula)
    if isinstance(structure_or_formula, (str, Path)):
        p = Path(structure_or_formula)
        if p.is_file():
            return Structure.from_file(str(p))
    raise ValueError(
        f"Expected a pymatgen Structure, ASE Atoms, or structure file path; got {structure_or_formula!r}"
    )


def _cgcnn_cache_dirs(extra_dir: Path | None = None) -> list[Path]:
    """Return candidate directories holding offline CGCNN checkpoints and atom_init.json."""
    repo_cache = Path(__file__).resolve().parent.parent.parent / "models_cache" / "cgcnn"
    cwd_cache = Path.cwd() / "models_cache" / "cgcnn"
    home_cache = Path.home() / ".matscreen" / "models" / "cgcnn"
    dirs: list[Path] = []
    for d in (extra_dir, repo_cache, cwd_cache, home_cache):
        if d is not None and d not in dirs:
            dirs.append(d)
    return dirs


def _resolve_cgcnn_file(filename: str, extra_dir: Path | None = None) -> Path:
    """Locate a CGCNN artifact (checkpoint or atom_init.json) across offline cache paths."""
    searched: list[str] = []
    for d in _cgcnn_cache_dirs(extra_dir=extra_dir):
        cand = d / filename
        searched.append(str(cand))
        if cand.is_file():
            return cand
    raise FileNotFoundError(
        f"Offline CGCNN file {filename!r} not found. Searched: {', '.join(searched)}"
    )


def _predict_cgcnn(
    model_id: str,
    spec: dict[str, Any],
    structure_or_formula: Any,
    checkpoint_path: str | Path | None = None,
    atom_init_path: str | Path | None = None,
    max_num_nbr: int = 12,
    radius: float = 8.0,
) -> dict[str, Any]:
    """Run in-memory CGCNN crystal-graph inference using offline checkpoints."""
    try:
        import numpy as np
        import torch
        from cgcnn.data import AtomCustomJSONInitializer, GaussianDistance
        from cgcnn.model import CrystalGraphConvNet
    except ImportError as exc:
        raise ImportError(
            f"cgcnn is not installed; cannot run {model_id!r}. "
            "Install `cgcnn` into your environment to enable CGCNN inference."
        ) from exc

    try:
        from cgcnn.data import Normalizer  # type: ignore[attr-defined]
    except ImportError:
        class Normalizer:  # fallback if upstream cgcnn.data lacks Normalizer
            def __init__(self, tensor):
                t = torch.as_tensor(tensor, dtype=torch.float32)
                self.mean = torch.mean(t)
                self.std = torch.std(t)

            def denorm(self, normed_tensor):
                return normed_tensor * self.std + self.mean

            def load_state_dict(self, state_dict):
                self.mean = torch.as_tensor(state_dict["mean"], dtype=torch.float32)
                self.std = torch.as_tensor(state_dict["std"], dtype=torch.float32)

    if checkpoint_path is not None:
        ckpt_p = Path(checkpoint_path)
        if not ckpt_p.is_file():
            raise FileNotFoundError(f"CGCNN checkpoint not found: {ckpt_p}")
    elif "cgcnn_checkpoint" in spec:
        ckpt_p = _resolve_cgcnn_file(spec["cgcnn_checkpoint"])
    else:
        raise ValueError(
            "cgcnn_custom requires a `checkpoint_path` pointing to a trained CGCNN .pth.tar file."
        )

    if atom_init_path is not None:
        init_p = Path(atom_init_path)
        if not init_p.is_file():
            raise FileNotFoundError(f"CGCNN atom_init.json not found: {init_p}")
    else:
        init_p = _resolve_cgcnn_file("atom_init.json", extra_dir=ckpt_p.parent)

    pmg_struct = _to_pmg_structure(structure_or_formula)
    ari = AtomCustomJSONInitializer(str(init_p))
    gdf = GaussianDistance(dmin=0, dmax=radius, step=0.2)

    atomic_numbers = [
        site.specie.number
        if getattr(site, "is_ordered", True)
        else max(site.species.items(), key=lambda kv: kv[1])[0].number
        for site in pmg_struct
    ]
    atom_fea = torch.as_tensor(
        np.vstack([ari.get_atom_fea(z) for z in atomic_numbers]),
        dtype=torch.float32,
    )

    all_nbrs = [sorted(nbrs, key=lambda x: x[1]) for nbrs in pmg_struct.get_all_neighbors(radius, include_index=True)]
    nbr_fea_idx_list: list[list[int]] = []
    nbr_dist_list: list[list[float]] = []
    for nbr in all_nbrs:
        if len(nbr) < max_num_nbr:
            pad = max_num_nbr - len(nbr)
            nbr_fea_idx_list.append([int(n[2]) for n in nbr] + [0] * pad)
            nbr_dist_list.append([float(n[1]) for n in nbr] + [float(radius) + 1.0] * pad)
        else:
            nbr_fea_idx_list.append([int(n[2]) for n in nbr[:max_num_nbr]])
            nbr_dist_list.append([float(n[1]) for n in nbr[:max_num_nbr]])

    nbr_fea = torch.as_tensor(
        gdf.expand(np.asarray(nbr_dist_list, dtype=np.float32)),
        dtype=torch.float32,
    )
    nbr_fea_idx = torch.as_tensor(np.asarray(nbr_fea_idx_list, dtype=np.int64), dtype=torch.long)
    crystal_atom_idx = [torch.arange(len(pmg_struct), dtype=torch.long)]

    ckpt = torch.load(str(ckpt_p), map_location="cpu", weights_only=False)
    raw_args = ckpt.get("args", {})
    margs = raw_args if isinstance(raw_args, dict) else vars(raw_args)
    is_cls = margs.get("task", "regression") == "classification"

    model = CrystalGraphConvNet(
        orig_atom_fea_len=int(atom_fea.shape[-1]),
        nbr_fea_len=int(nbr_fea.shape[-1]),
        atom_fea_len=int(margs.get("atom_fea_len", 64)),
        n_conv=int(margs.get("n_conv", 3)),
        h_fea_len=int(margs.get("h_fea_len", 128)),
        n_h=int(margs.get("n_h", 1)),
        classification=is_cls,
    )
    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    with torch.no_grad():
        out = model(atom_fea, nbr_fea, nbr_fea_idx, crystal_atom_idx)

    if is_cls:
        probs = torch.exp(out).squeeze(0)
        p_pos = float(probs[1].item())
        return {
            "model": model_id,
            spec["output"]: p_pos,
            "is_metal": bool(p_pos >= 0.5),
            "probs": [float(probs[0].item()), p_pos],
            "unit": spec["unit"],
            "trained_on": spec["trained_on"],
            "checkpoint": str(ckpt_p),
        }

    normalizer = Normalizer(torch.zeros(3))
    if "normalizer" in ckpt and ckpt["normalizer"] is not None:
        normalizer.load_state_dict(ckpt["normalizer"])
    raw_val = float(normalizer.denorm(out).squeeze().item())

    if spec.get("log10_transform"):
        phys_val = float(10.0 ** raw_val)
        return {
            "model": model_id,
            spec["output"]: phys_val,
            f"log10_{spec['output']}": raw_val,
            "unit": spec["unit"],
            "trained_on": spec["trained_on"],
            "checkpoint": str(ckpt_p),
        }

    return {
        "model": model_id,
        spec["output"]: raw_val,
        "unit": spec["unit"],
        "trained_on": spec["trained_on"],
        "checkpoint": str(ckpt_p),
    }


def _extract_formula(structure_or_formula: Any) -> str:
    """Extract a chemical formula string from a formula, ASE Atoms, or pymatgen object."""
    if isinstance(structure_or_formula, str):
        return structure_or_formula
    if isinstance(structure_or_formula, dict) and "formula" in structure_or_formula:
        return str(structure_or_formula["formula"])
    if hasattr(structure_or_formula, "get_chemical_formula"):
        return str(structure_or_formula.get_chemical_formula())
    if hasattr(structure_or_formula, "composition"):
        return str(structure_or_formula.composition.reduced_formula)
    if hasattr(structure_or_formula, "reduced_formula"):
        return str(structure_or_formula.reduced_formula)
    raise ValueError(f"Cannot extract chemical formula from {structure_or_formula!r}")


def _predict_crabnet(
    model_id: str,
    spec: dict[str, Any],
    structure_or_formula: Any,
    checkpoint_path: str | Path | None = None,
) -> dict[str, Any]:
    """Load a trained CrabNet checkpoint and run composition-only inference."""
    import sys

    try:
        import crabnet
    except ImportError as exc:
        raise ImportError(
            "crabnet is not installed; install with `pip install crabnet` and provide a trained checkpoint."
        ) from exc

    if isinstance(structure_or_formula, dict) and checkpoint_path is None:
        checkpoint_path = structure_or_formula.get("checkpoint_path")

    if not checkpoint_path:
        raise ValueError(
            "crabnet_custom requires a `checkpoint_path` to a trained CrabNet checkpoint."
        )

    ckpt_p = Path(checkpoint_path)
    if not ckpt_p.is_file():
        raise FileNotFoundError(f"CrabNet checkpoint not found: {ckpt_p}")

    # Upstream crabnet 1.0.1 imports `CrabNet.utils.*` with capitalized package name.
    sys.modules.setdefault("CrabNet", crabnet)

    import numpy as np
    import pandas as pd
    import torch
    from crabnet.kingcrab import CrabNet
    from crabnet.utils.composition import _element_composition

    formula = _extract_formula(structure_or_formula)
    el_counts = _element_composition(formula)
    if not el_counts:
        raise ValueError(f"Empty or invalid chemical formula for CrabNet: {formula!r}")

    ckpt = torch.load(str(ckpt_p), map_location="cpu", weights_only=False)
    if isinstance(ckpt, dict) and "weights" in ckpt:
        weights = ckpt["weights"]
    elif isinstance(ckpt, dict) and "state_dict" in ckpt:
        weights = ckpt["state_dict"]
    elif isinstance(ckpt, dict):
        weights = ckpt
    else:
        raise ValueError(f"Unrecognized CrabNet checkpoint format in {ckpt_p}")

    out_dims = int(weights["output_nn.fc_out.weight"].shape[0]) if "output_nn.fc_out.weight" in weights else 3
    d_model = int(weights["encoder.embed.fc_mat2vec.weight"].shape[0]) if "encoder.embed.fc_mat2vec.weight" in weights else 512
    layer_indices = {
        k.split(".")[3]
        for k in weights
        if k.startswith("encoder.transformer_encoder.layers.") and len(k.split(".")) > 4
    }
    n_layers = len(layer_indices) if layer_indices else 3
    heads = int(ckpt.get("heads", 4)) if isinstance(ckpt, dict) else 4

    # CrabNet.Embedder reads mat2vec.csv during __init__ even though weights overwrite cbfv.weight.
    mat2vec_path = Path(crabnet.kingcrab.__file__).resolve().parent.parent / "data" / "element_properties" / "mat2vec.csv"
    if mat2vec_path.is_file():
        model = CrabNet(out_dims=out_dims, d_model=d_model, N=n_layers, heads=heads, compute_device="cpu")
    else:
        cbfv_w = weights.get("encoder.embed.cbfv.weight")
        n_rows = int(cbfv_w.shape[0] - 1) if cbfv_w is not None else 118
        n_cols = int(cbfv_w.shape[1]) if cbfv_w is not None else 200
        orig_read_csv = pd.read_csv

        def _patched_read_csv(filepath, *args, **kwargs):
            if str(filepath).endswith("mat2vec.csv"):
                return pd.DataFrame(np.zeros((n_rows, n_cols), dtype=np.float32))
            return orig_read_csv(filepath, *args, **kwargs)

        pd.read_csv = _patched_read_csv
        try:
            model = CrabNet(out_dims=out_dims, d_model=d_model, N=n_layers, heads=heads, compute_device="cpu")
        finally:
            pd.read_csv = orig_read_csv

    model.load_state_dict(weights)
    model.eval()

    ordered = sorted(el_counts.items(), key=lambda kv: -kv[1])
    total = float(sum(v for _, v in ordered))
    src_ids = [_SYMBOLS_118.index(el) + 1 for el, _ in ordered]
    fracs = [float(cnt) / total for _, cnt in ordered]

    src_t = torch.as_tensor([src_ids], dtype=torch.long)
    frac_t = torch.as_tensor([fracs], dtype=torch.float32)

    with torch.no_grad():
        out = model(src_t, frac_t)
    pred_t, uncert_t = out.chunk(2, dim=-1)

    scaler_state = ckpt.get("scaler_state", {}) if isinstance(ckpt, dict) else {}
    mean = float(torch.as_tensor(scaler_state.get("mean", 0.0), dtype=torch.float32).item())
    std = float(torch.as_tensor(scaler_state.get("std", 1.0), dtype=torch.float32).item())

    pred_val = float((pred_t.squeeze() * std + mean).item())
    uncert_val = float((torch.exp(uncert_t.squeeze()) * std).item())

    return {
        "model": model_id,
        spec["output"]: pred_val,
        "uncertainty": uncert_val,
        "formula": formula,
        "unit": spec["unit"],
        "trained_on": spec["trained_on"],
        "checkpoint": str(ckpt_p),
    }


def predict_property(
    model_id: str,
    structure_or_formula: Any,
    checkpoint_path: str | Path | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Run a Category 02 property predictor when its underlying package is installed."""
    if model_id not in PROPERTY_COLLECTIONS:
        raise KeyError(f"Unknown property model {model_id!r}")
    spec = PROPERTY_COLLECTIONS[model_id]
    pkg = spec["package"]

    if isinstance(structure_or_formula, dict) and checkpoint_path is None:
        checkpoint_path = structure_or_formula.get("checkpoint_path")

    if pkg == "alignn":
        try:
            from alignn.ff.ff import AlignnAtomwiseCalculator, get_figshare_model_ff
            from pymatgen.io.ase import AseAtomsAdaptor
        except ImportError as exc:
            raise ImportError(
                f"alignn is not installed; cannot run {model_id!r}. "
                "Install with `pip install alignn`."
            ) from exc
        pmg_struct = _to_pmg_structure(structure_or_formula)
        ff_name = spec.get("jarvis_ff_model")
        if ff_name:
            mdir = get_figshare_model_ff(model_name=ff_name)
            ase_at = AseAtomsAdaptor.get_atoms(pmg_struct)
            ase_at.calc = AlignnAtomwiseCalculator(path=mdir)
            val = float(ase_at.get_potential_energy())
            return {"model": model_id, spec["output"]: val, "unit": spec["unit"], "trained_on": spec["trained_on"]}
        from alignn.pretrained import get_figshare_model
        from jarvis.core.atoms import Atoms as JarvisAtoms

        j_atoms = JarvisAtoms.from_pymatgen(pmg_struct)
        model = get_figshare_model(spec["jarvis_model"])
        val = float(model.predict(j_atoms)[0])
        return {"model": model_id, spec["output"]: val, "unit": spec["unit"], "trained_on": spec["trained_on"]}

    if pkg == "matgl":
        try:
            import matgl
        except ImportError as exc:
            raise ImportError(
                f"matgl is not installed; cannot run {model_id!r}. "
                "Install with `pip install matgl` in your py312 engine."
            ) from exc
        pmg_struct = _to_pmg_structure(structure_or_formula)
        candidates = [spec["matgl_model"]]
        if spec.get("matgl_fallback"):
            candidates.append(spec["matgl_fallback"])
        model = None
        last_err: Exception | None = None
        for m_name in candidates:
            try:
                model = matgl.load_model(m_name)
                break
            except Exception as exc:
                last_err = exc
        if model is None:
            raise last_err or RuntimeError(f"Failed to load MatGL model {candidates!r}")
        val = float(model.predict_structure(pmg_struct))
        return {"model": model_id, spec["output"]: val, "unit": spec["unit"], "trained_on": spec["trained_on"]}

    if pkg == "cgcnn":
        return _predict_cgcnn(
            model_id=model_id,
            spec=spec,
            structure_or_formula=structure_or_formula,
            checkpoint_path=checkpoint_path,
            atom_init_path=kwargs.get("atom_init_path"),
            max_num_nbr=int(kwargs.get("max_num_nbr", 12)),
            radius=float(kwargs.get("radius", 8.0)),
        )

    if pkg == "crabnet":
        return _predict_crabnet(
            model_id=model_id,
            spec=spec,
            structure_or_formula=structure_or_formula,
            checkpoint_path=checkpoint_path,
        )

    raise KeyError(model_id)
