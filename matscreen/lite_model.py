"""
"Lite" band-gap model: composition -> (metal probability, band gap in eV).

Trained on Matbench `expt_gap` (4,604 experimentally measured gaps,
Zhuo, Mansouri Tehrani & Brgoch, J. Phys. Chem. Lett. 9, 1668 (2018);
curated by Dunn et al., npj Comput. Mater. 6, 138 (2020)).

Two random forests:
  * classifier   : gap == 0 (metal)  vs  gap > 0 (non-metal)
  * regressor    : gap value, trained on non-metals only
The spread over the trees is reported as the uncertainty.

Because the training targets are EXPERIMENTAL gaps, predictions are not
affected by the PBE band-gap underestimate. They are composition-only, so
polymorphs of the same formula get the same prediction.
"""
from __future__ import annotations

import gzip
import json
import time
from pathlib import Path

import numpy as np

from .features import DATA, FEATURE_NAMES, featurize, featurize_many

USER_DIR = Path.home() / ".matscreen"
MODEL_DIR = USER_DIR / "models"
DATASET = DATA / "matbench_expt_gap.json.gz"
MODEL_FILE = MODEL_DIR / "lite_gap_model.joblib"
FEATURE_CACHE = MODEL_DIR / "expt_gap_features.npz"


def load_dataset():
    d = json.load(gzip.open(DATASET))
    formulas = [r[0] for r in d["data"]]
    gaps = np.array([r[1] for r in d["data"]], dtype=float)
    return formulas, gaps


def _features(formulas, log):
    if FEATURE_CACHE.exists():
        z = np.load(FEATURE_CACHE, allow_pickle=True)
        if list(z["names"]) == FEATURE_NAMES and len(z["X"]) == len(formulas):
            return z["X"]
    t = time.time()
    X = featurize_many(formulas, progress=lambda i, n: log(f"featurizing training set {i}/{n}"))
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    np.savez(FEATURE_CACHE, X=X, names=np.array(FEATURE_NAMES))
    log(f"features computed in {time.time() - t:.0f} s")
    return X


def train(n_estimators=300, max_depth=None, cv_folds=5, seed=0, n_jobs=-1, log=print):
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
    from sklearn.model_selection import KFold
    import joblib, sklearn

    formulas, gaps = load_dataset()
    log(f"training set: {len(formulas)} compositions, {int((gaps > 0).sum())} non-metals")
    X = _features(formulas, log)
    y_cls = (gaps > 0).astype(int)

    def make():
        clf = RandomForestClassifier(n_estimators=n_estimators, max_depth=max_depth,
                                     n_jobs=n_jobs, random_state=seed, class_weight="balanced")
        reg = RandomForestRegressor(n_estimators=n_estimators, max_depth=max_depth,
                                    n_jobs=n_jobs, random_state=seed, min_samples_leaf=1)
        return clf, reg

    # ---- cross validation (honest accuracy numbers for the model card) ----
    metrics = {}
    if cv_folds and cv_folds > 1:
        kf = KFold(cv_folds, shuffle=True, random_state=seed)
        acc, mae, mae_all = [], [], []
        for k, (tr, te) in enumerate(kf.split(X)):
            clf, reg = make()
            clf.fit(X[tr], y_cls[tr])
            nm = tr[gaps[tr] > 0]
            reg.fit(X[nm], gaps[nm])
            pc = clf.predict(X[te])
            acc.append(float((pc == y_cls[te]).mean()))
            te_nm = te[gaps[te] > 0]
            mae.append(float(np.abs(reg.predict(X[te_nm]) - gaps[te_nm]).mean()))
            pred_all = np.where(pc == 1, reg.predict(X[te]), 0.0)
            mae_all.append(float(np.abs(pred_all - gaps[te]).mean()))
            log(f"cross-validation fold {k + 1}/{cv_folds}: metal/non-metal accuracy {acc[-1]:.3f}, "
                f"gap MAE (non-metals) {mae[-1]:.2f} eV")
        metrics = {"cv_folds": cv_folds, "classification_accuracy": float(np.mean(acc)),
                   "gap_MAE_nonmetals_eV": float(np.mean(mae)), "gap_MAE_all_eV": float(np.mean(mae_all))}

    clf, reg = make()
    clf.fit(X, y_cls)
    nm = gaps > 0
    reg.fit(X[nm], gaps[nm])
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    card = {"name": "Lite composition gap model (RandomForest)", "dataset": "Matbench expt_gap (4,604 experimental gaps)",
            "n_estimators": n_estimators, "max_depth": max_depth, "sklearn": sklearn.__version__,
            "trained": time.strftime("%Y-%m-%d %H:%M"), "n_features": len(FEATURE_NAMES), **metrics}
    joblib.dump({"clf": clf, "reg": reg, "card": card, "features": FEATURE_NAMES}, MODEL_FILE)
    log(f"model saved to {MODEL_FILE}")
    return card


_loaded = None


def load(log=print, retrain_if_missing=True):
    global _loaded
    if _loaded is not None:
        return _loaded
    import joblib, sklearn
    if MODEL_FILE.exists():
        try:
            m = joblib.load(MODEL_FILE)
            if m.get("features") == FEATURE_NAMES and m["card"].get("sklearn") == sklearn.__version__:
                _loaded = m
                return m
            log("stored lite model is from another version - retraining")
        except Exception as e:
            log(f"could not read stored lite model ({e}) - retraining")
    if not retrain_if_missing:
        raise FileNotFoundError(MODEL_FILE)
    log("first use: training the Lite band-gap model (one time, ~1-3 min)")
    train(log=log)
    _loaded = joblib.load(MODEL_FILE)
    return _loaded


def model_card():
    try:
        import joblib
        if MODEL_FILE.exists():
            return joblib.load(MODEL_FILE)["card"]
    except Exception:
        pass
    return None


def predict(formula: str, log=print) -> dict:
    m = load(log=log)
    x = featurize(formula).reshape(1, -1)
    p_nonmetal = float(m["clf"].predict_proba(x)[0][list(m["clf"].classes_).index(1)])
    trees = np.array([t.predict(x)[0] for t in m["reg"].estimators_])
    gap = float(trees.mean())
    std = float(trees.std())
    return {"p_metal": 1 - p_nonmetal, "gap_if_nonmetal_eV": gap, "gap_std_eV": std,
            "gap_eV": gap if p_nonmetal >= 0.5 else 0.0}


def electronic_class(pred: dict, metal_cut=0.1, semi_max=4.0) -> str:
    """Metal / Semiconductor / Insulator from a prediction (thresholds in eV are tunable)."""
    if pred["p_metal"] >= 0.5 or pred["gap_eV"] < metal_cut:
        return "Metal"
    if pred["gap_eV"] <= semi_max:
        return "Semiconductor"
    return "Insulator"


if __name__ == "__main__":
    print(train())
    for f in ["Si", "GaAs", "NdCuO3", "LaCuO3", "SrTiO3", "CaWO4", "MoS2", "Cu", "NaCl", "CsPbI3", "TiO2", "ZnO"]:
        p = predict(f)
        print(f"{f:8s} p_metal={p['p_metal']:.2f} gap={p['gap_eV']:.2f}±{p['gap_std_eV']:.2f}  {electronic_class(p)}")
