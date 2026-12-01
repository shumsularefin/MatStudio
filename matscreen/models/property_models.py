"""Category 02 Property Prediction adapters: ALIGNN, JARVIS-ALIGNN, MEGNet/MatGL, CGCNN, CrabNet.

All heavy imports happen inside prediction functions so importing this module
remains instant and safe in the GUI process.
"""
from __future__ import annotations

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
        "jarvis_model": "jv_bulk_modulus_kv_alignn",
    },
    "megnet_mp_eform": {
        "label": "MEGNet (MP formation energy via MatGL)",
        "framework": "MatGL / MEGNet",
        "kind": "Property Prediction Collection",
        "input": "structure",
        "output": "Ef_eV_atom",
        "unit": "eV/atom",
        "trained_on": "Materials Project (~133 K crystals)",
        "license": "BSD-3-Clause",
        "package": "matgl",
        "matgl_model": "MEGNet-MP-2018.6.1-Eform",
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


def list_property_models() -> list[dict[str, Any]]:
    """Return metadata for all Category 02 property-prediction models."""
    return [{"id": k, **v} for k, v in PROPERTY_COLLECTIONS.items()]


def predict_property(model_id: str, structure_or_formula: Any) -> dict[str, Any]:
    """Run a Category 02 property predictor when its underlying package is installed."""
    if model_id not in PROPERTY_COLLECTIONS:
        raise KeyError(f"Unknown property model {model_id!r}")
    spec = PROPERTY_COLLECTIONS[model_id]
    pkg = spec["package"]

    if pkg == "alignn":
        try:
            from alignn.pretrained import get_figshare_model
            from jarvis.core.atoms import Atoms as JarvisAtoms
            from pymatgen.io.ase import AseAtomsAdaptor
        except ImportError as exc:
            raise ImportError(
                f"alignn is not installed; cannot run {model_id!r}. "
                "Install with `pip install alignn` in your py312 engine."
            ) from exc
        pmg_struct = (
            AseAtomsAdaptor.get_structure(structure_or_formula)
            if hasattr(structure_or_formula, "get_positions")
            else structure_or_formula
        )
        j_atoms = JarvisAtoms.from_pymatgen(pmg_struct)
        model = get_figshare_model(spec["jarvis_model"])
        val = float(model.predict(j_atoms)[0])
        return {"model": model_id, spec["output"]: val, "unit": spec["unit"], "trained_on": spec["trained_on"]}

    if pkg == "matgl":
        try:
            import matgl
            from pymatgen.io.ase import AseAtomsAdaptor
        except ImportError as exc:
            raise ImportError(
                f"matgl is not installed; cannot run {model_id!r}. "
                "Install with `pip install matgl` in your py312 engine."
            ) from exc
        pmg_struct = (
            AseAtomsAdaptor.get_structure(structure_or_formula)
            if hasattr(structure_or_formula, "get_positions")
            else structure_or_formula
        )
        model = matgl.load_model(spec["matgl_model"])
        val = float(model.predict_structure(pmg_struct))
        return {"model": model_id, spec["output"]: val, "unit": spec["unit"], "trained_on": spec["trained_on"]}

    if pkg == "cgcnn":
        raise ImportError("cgcnn requires the external `cgcnn` package and a user checkpoint.")

    if pkg == "crabnet":
        try:
            import crabnet  # noqa: F401
        except ImportError as exc:
            raise ImportError(
                "crabnet is not installed; install with `pip install crabnet` and provide a trained checkpoint."
            ) from exc
        raise NotImplementedError("Provide a trained CrabNet checkpoint via Model Lab / custom runner.")

    raise KeyError(model_id)
