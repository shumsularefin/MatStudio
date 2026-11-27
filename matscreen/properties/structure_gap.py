"""Structure-aware band gap property plugin (HistGradientBoosting on composition + structure)."""
from __future__ import annotations

import math
import time
from pathlib import Path

PLUGIN = {
    "id": "structure_gap",
    "label": "Structure-aware band gap",
    "group": "Electronic",
    "needs": ["relaxed_structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: 0.5 + 0.02 * natoms,
    "params": {},
    "outputs": {
        "struct_gap_eV": ("Structure-aware band gap", "eV"),
        "struct_gap_type": ("Gap reference type", ""),
        "gap_lite_agree": ("Agrees with Lite gap", ""),
    },
    "default_in_tiers": ["medium", "heavy", "ensemble"],
}

_STRUCT_FEATURE_NAMES = [
    "V_atom",
    "density",
    "nn_min",
    "nn_mean",
    "nn_std",
    "sg_number",
]

_MODEL_VERSION = 1
_loaded = None


def _model_path() -> Path:
    return Path.home() / ".matscreen" / "models" / "structure_gap_model.joblib"


def _comp_structural_proxies(X_comp):
    """Estimate V_atom, density, nearest-neighbor stats, and placeholder sg_number from composition features."""
    import numpy as np
    from ..features import FEATURE_NAMES

    r_mean = X_comp[:, FEATURE_NAMES.index("radius_mean")]
    r_dev = X_comp[:, FEATURE_NAMES.index("radius_dev")]
    r_min = X_comp[:, FEATURE_NAMES.index("radius_min")]
    m_mean = X_comp[:, FEATURE_NAMES.index("mass_mean")]

    v_est = (4.0 / 3.0) * math.pi * (r_mean ** 3 + 3.0 * r_mean * (r_dev ** 2)) / 0.55
    dens_est = m_mean / (np.maximum(v_est, 1.0) * 0.602214076)
    nn_mean_est = 2.0 * r_mean
    nn_min_est = 2.0 * r_min
    nn_std_est = 2.0 * r_dev
    sg_est = np.zeros(len(X_comp), dtype=float)
    return np.column_stack([v_est, dens_est, nn_min_est, nn_mean_est, nn_std_est, sg_est])


def _train_model(log=print) -> dict:
    """Train HistGradientBoostingClassifier + Regressor on Matbench expt_gap + structural proxies."""
    import joblib
    import numpy as np
    import sklearn
    from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
    from ..features import FEATURE_NAMES
    from ..lite_model import _features, load_dataset

    t0 = time.time()
    formulas, gaps = load_dataset()
    X_comp = _features(formulas, log)
    X_struct = _comp_structural_proxies(X_comp)
    X_full = np.column_stack([X_comp, X_struct])
    y_cls = (gaps > 0).astype(int)

    clf = HistGradientBoostingClassifier(
        max_iter=200,
        max_depth=8,
        random_state=0,
        class_weight="balanced",
    )
    reg = HistGradientBoostingRegressor(
        max_iter=300,
        max_depth=8,
        random_state=0,
        loss="absolute_error",
    )
    clf.fit(X_full, y_cls)
    nm = gaps > 0
    reg.fit(X_full[nm], gaps[nm])

    all_features = list(FEATURE_NAMES) + list(_STRUCT_FEATURE_NAMES)
    card = {
        "name": "Structure-aware band gap model (HistGradientBoosting)",
        "dataset": "Matbench expt_gap (4,604 experimental gaps)",
        "sklearn": sklearn.__version__,
        "version": _MODEL_VERSION,
        "n_features": len(all_features),
        "trained": time.strftime("%Y-%m-%d %H:%M"),
        "train_time_s": round(time.time() - t0, 2),
    }
    payload = {"clf": clf, "reg": reg, "card": card, "features": all_features}
    out_path = _model_path()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(payload, out_path)
    if callable(log):
        log(f"structure_gap model trained in {card['train_time_s']:.1f} s -> {out_path}")
    return payload


def _load_model(log=print) -> dict:
    """Load cached structure-aware band gap model, training once if missing or stale."""
    global _loaded
    if _loaded is not None:
        return _loaded

    import joblib
    import sklearn
    from ..features import FEATURE_NAMES

    expected_features = list(FEATURE_NAMES) + list(_STRUCT_FEATURE_NAMES)
    path = _model_path()
    if path.exists():
        try:
            m = joblib.load(path)
            card = m.get("card") or {}
            if (
                m.get("features") == expected_features
                and card.get("sklearn") == sklearn.__version__
                and card.get("version") == _MODEL_VERSION
            ):
                _loaded = m
                return m
        except Exception:
            pass

    _loaded = _train_model(log=log)
    return _loaded


def _extract_features(atoms):
    """Build 108-element feature vector (102 composition + 6 structural descriptors) for an ASE Atoms object."""
    import numpy as np
    from ase.neighborlist import neighbor_list
    from ..features import featurize
    from ..mlip import density, space_group

    formula = atoms.get_chemical_formula(mode="reduce")
    x_comp = featurize(formula)

    v_atom = float(atoms.get_volume()) / max(1, len(atoms))
    dens = float(density(atoms))

    i_idx, _, dists = neighbor_list("ijd", atoms, cutoff=5.0)
    nn_dists = [float(dists[i_idx == k].min()) for k in range(len(atoms)) if np.any(i_idx == k)]
    if nn_dists:
        nn_min = float(min(nn_dists))
        nn_mean = float(np.mean(nn_dists))
        nn_std = float(np.std(nn_dists))
    else:
        nn_min = nn_mean = nn_std = float("nan")

    _, sg_num = space_group(atoms)
    sg_val = float(sg_num) if sg_num is not None else 0.0

    x_struct = np.array([v_atom, dens, nn_min, nn_mean, nn_std, sg_val], dtype=float)
    return formula, np.concatenate([x_comp, x_struct]).reshape(1, -1)


def run(ctx) -> dict:
    """Predict structure-aware experimental-scale band gap and compare with Lite gap."""
    atoms = getattr(ctx, "relaxed", None) or getattr(ctx, "atoms", None)
    if atoms is None or len(atoms) == 0:
        return {}

    log = getattr(ctx, "log", None) or print
    model = _load_model(log=log)
    formula, x = _extract_features(atoms)

    clf = model["clf"]
    reg = model["reg"]
    nonmetal_idx = list(clf.classes_).index(1)
    p_nonmetal = float(clf.predict_proba(x)[0][nonmetal_idx])
    if p_nonmetal >= 0.5:
        gap = max(0.0, float(reg.predict(x)[0]))
    else:
        gap = 0.0
    struct_gap = round(gap, 3)

    row = getattr(ctx, "row", None)
    lite_gap = row.get("gap_eV") if isinstance(row, dict) else None
    if lite_gap is None:
        from ..lite_model import predict as lite_predict

        lite_gap = float(lite_predict(formula, log=log)["gap_eV"])
    else:
        lite_gap = float(lite_gap)

    agree = bool((struct_gap < 0.1 and lite_gap < 0.1) or abs(struct_gap - lite_gap) <= 0.5)
    warnings = getattr(ctx, "warnings", None)
    if abs(struct_gap - lite_gap) > 0.8 and isinstance(warnings, list):
        warnings.append(
            f"structure_gap ({struct_gap:.2f} eV) strongly disagrees with Lite gap ({lite_gap:.2f} eV)"
        )

    return {
        "struct_gap_eV": struct_gap,
        "struct_gap_type": "experimental (structure-aware GBM)",
        "gap_lite_agree": agree,
    }
