"""Applicability domain and out-of-distribution (OOD) confidence plugin."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

PLUGIN = {
    "id": "confidence",
    "label": "Applicability domain & confidence",
    "group": "Trust",
    "needs": ["composition"],
    "after": ["relax"],
    "cost": lambda natoms, params: 0.2,
    "params": {},
    "outputs": {
        "confidence": ("Prediction confidence (0-1)", ""),
        "ood_distance": ("Feature-space OOD distance", ""),
        "ood_flag": ("Out-of-distribution warning", ""),
    },
    "default_in_tiers": ["lite", "small", "medium", "heavy", "ensemble"],
}

_K_NEIGHBORS = 3
_OOD_THRESHOLD = 0.4
_E_SPREAD_SCALE = 0.15  # eV/atom
_F_SPREAD_SCALE = 0.10  # eV/A
_CACHED: dict[str, Any] | None = None


def _cache_paths() -> tuple[Path, Path]:
    from ..lite_model import MODEL_DIR

    return MODEL_DIR / "ood_knn.joblib", MODEL_DIR / "ood_knn_meta.json"


def _load_or_build_index(log=None) -> dict[str, Any]:
    """Load cached KDTree/NearestNeighbors index or build from local expt_gap data."""
    global _CACHED
    if _CACHED is not None:
        return _CACHED

    import joblib
    import numpy as np
    import sklearn
    from sklearn.neighbors import NearestNeighbors
    from sklearn.preprocessing import StandardScaler

    from ..features import FEATURE_NAMES, featurize_many
    from ..lite_model import FEATURE_CACHE, MODEL_DIR, load_dataset

    knn_path, meta_path = _cache_paths()
    if knn_path.exists() and meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("features") == FEATURE_NAMES and meta.get("sklearn") == sklearn.__version__:
                bundle = joblib.load(knn_path)
                _CACHED = bundle
                return bundle
        except Exception:
            pass

    if callable(log):
        log("building applicability-domain kNN index from local matbench_expt_gap")

    X = None
    if FEATURE_CACHE.exists():
        try:
            z = np.load(FEATURE_CACHE, allow_pickle=True)
            if list(z["names"]) == FEATURE_NAMES:
                X = np.asarray(z["X"], dtype=float)
        except Exception:
            X = None

    if X is None:
        formulas, _ = load_dataset()
        X = featurize_many(formulas)

    scaler = StandardScaler().fit(X)
    # Guard zero-variance features so transform never divides by zero.
    scaler.scale_ = np.where(scaler.scale_ > 1e-12, scaler.scale_, 1.0)
    Xs = scaler.transform(X)

    nn = NearestNeighbors(n_neighbors=_K_NEIGHBORS, algorithm="kd_tree", metric="euclidean")
    nn.fit(Xs)

    # Calibrate distance scale from 90th percentile of leave-one-out kNN distances.
    dists, _ = nn.kneighbors(Xs, n_neighbors=_K_NEIGHBORS + 1)
    train_knn = dists[:, 1 : _K_NEIGHBORS + 1].mean(axis=1)
    d90 = float(np.percentile(train_knn, 90))
    d_scale = max(d90 / math.sqrt(-math.log(_OOD_THRESHOLD)), 1e-6)

    bundle = {
        "scaler": scaler,
        "nn": nn,
        "d_scale": d_scale,
        "k": _K_NEIGHBORS,
    }
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, knn_path)
    meta_path.write_text(
        json.dumps(
            {
                "features": FEATURE_NAMES,
                "sklearn": sklearn.__version__,
                "n_train": int(X.shape[0]),
                "k": _K_NEIGHBORS,
                "d_scale": d_scale,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    _CACHED = bundle
    return bundle


def _resolve_formula(ctx) -> str | None:
    row = getattr(ctx, "row", None) or {}
    formula = getattr(ctx, "formula", None) or row.get("reduced_formula") or row.get("formula")
    if formula:
        return str(formula)
    atoms = getattr(ctx, "relaxed", None) or getattr(ctx, "atoms", None)
    if atoms is not None:
        return atoms.get_chemical_formula(mode="reduce", empirical=False)
    return None


def _mlip_ensemble_factor(row: dict[str, Any]) -> tuple[float, str | None]:
    """Compute confidence multiplier in (0, 1] from multi-model MLIP energy/force spread."""
    mlip = row.get("mlip", {})
    if not isinstance(mlip, dict) or len(mlip) < 2:
        return 1.0, None

    e_vals = [
        float(v["E_atom"])
        for v in mlip.values()
        if isinstance(v, dict) and v.get("E_atom") is not None
    ]
    f_vals = [
        float(v["fmax"])
        for v in mlip.values()
        if isinstance(v, dict) and v.get("fmax") is not None
    ]

    factor = 1.0
    notes = []
    if len(e_vals) >= 2:
        e_spread = max(e_vals) - min(e_vals)
        factor *= math.exp(-0.5 * (e_spread / _E_SPREAD_SCALE) ** 2)
        if e_spread > _E_SPREAD_SCALE:
            notes.append(f"MLIP energy spread {e_spread:.3f} eV/atom")
    if len(f_vals) >= 2:
        f_spread = max(f_vals) - min(f_vals)
        factor *= math.exp(-0.5 * (f_spread / _F_SPREAD_SCALE) ** 2)
        if f_spread > _F_SPREAD_SCALE:
            notes.append(f"MLIP force spread {f_spread:.3f} eV/A")

    return factor, (", ".join(notes) if notes else None)


def run(ctx) -> dict[str, Any]:
    """Estimate prediction confidence and out-of-distribution flag for a composition."""
    formula = _resolve_formula(ctx)
    if not formula:
        return {}

    from ..features import featurize

    bundle = _load_or_build_index(log=getattr(ctx, "log", None))
    x = featurize(formula).reshape(1, -1)
    xs = bundle["scaler"].transform(x)
    dists, _ = bundle["nn"].kneighbors(xs, n_neighbors=bundle["k"])
    ood_distance = float(dists[0].mean())

    feat_conf = math.exp(-((ood_distance / bundle["d_scale"]) ** 2))
    row = getattr(ctx, "row", None) or {}
    mlip_factor, spread_note = _mlip_ensemble_factor(row)
    confidence = max(0.0, min(1.0, feat_conf * mlip_factor))
    ood_flag = confidence < _OOD_THRESHOLD

    warnings = getattr(ctx, "warnings", None)
    if ood_flag and isinstance(warnings, list):
        detail = f"; {spread_note}" if spread_note else ""
        warnings.append(
            f"Low prediction confidence ({confidence:.2f}): {formula} is outside the "
            f"training applicability domain (OOD distance {ood_distance:.2f}{detail})."
        )

    return {
        "confidence": round(confidence, 4),
        "ood_distance": round(ood_distance, 4),
        "ood_flag": ood_flag,
    }
