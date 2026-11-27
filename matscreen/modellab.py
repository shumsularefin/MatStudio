"""
Model Lab: train your own composition -> property model from a CSV.

CSV needs a formula column and a target column (any property: band gap,
formation energy, Curie temperature, catalytic activity, ...).
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from .catalog import ALGORITHMS  # noqa: F401

CUSTOM_DIR = Path.home() / ".matscreen" / "custom_models"



def _make(alg, task, hp, seed):
    from sklearn import ensemble, linear_model, neighbors, neural_network, pipeline, preprocessing
    n = int(hp.get("n_estimators", 300))
    depth = hp.get("max_depth") or None
    depth = int(depth) if depth else None
    lr = float(hp.get("learning_rate", 0.1))
    reg = task == "regression"
    if alg == "random_forest":
        return (ensemble.RandomForestRegressor if reg else ensemble.RandomForestClassifier)(
            n_estimators=n, max_depth=depth, n_jobs=-1, random_state=seed)
    if alg == "extra_trees":
        return (ensemble.ExtraTreesRegressor if reg else ensemble.ExtraTreesClassifier)(
            n_estimators=n, max_depth=depth, n_jobs=-1, random_state=seed)
    if alg == "gradient_boosting":
        return (ensemble.HistGradientBoostingRegressor if reg else ensemble.HistGradientBoostingClassifier)(
            max_iter=n, max_depth=depth, learning_rate=lr, random_state=seed)
    if alg == "knn":
        k = int(hp.get("n_neighbors", 5))
        m = neighbors.KNeighborsRegressor(k) if reg else neighbors.KNeighborsClassifier(k)
        return pipeline.make_pipeline(preprocessing.StandardScaler(), m)
    if alg == "ridge":
        m = linear_model.Ridge(alpha=float(hp.get("alpha", 1.0))) if reg else linear_model.LogisticRegression(max_iter=2000)
        return pipeline.make_pipeline(preprocessing.StandardScaler(), m)
    if alg == "mlp":
        h = tuple(int(x) for x in str(hp.get("hidden", "128,64")).split(",") if x.strip())
        m = (neural_network.MLPRegressor if reg else neural_network.MLPClassifier)(
            hidden_layer_sizes=h, max_iter=int(hp.get("max_iter", 500)), random_state=seed, early_stopping=True)
        return pipeline.make_pipeline(preprocessing.StandardScaler(), m)
    raise ValueError(f"unknown algorithm {alg}")


def train_custom(cfg, log=print, emit=None, control=None):
    import joblib
    import pandas as pd
    from sklearn.model_selection import KFold, StratifiedKFold
    from .features import FEATURE_NAMES, featurize

    if cfg.get("retrain_lite"):
        from . import lite_model
        card = lite_model.train(n_estimators=int(cfg.get("hp", {}).get("n_estimators", 300)),
                                cv_folds=int(cfg.get("cv_folds", 5)), log=log)
        return {"lite_card": card}

    df = pd.read_csv(cfg["csv_path"]) if not str(cfg["csv_path"]).lower().endswith((".xlsx", ".xls")) \
        else pd.read_excel(cfg["csv_path"])
    fcol, tcol = cfg.get("formula_column") or "formula", cfg["target_column"]
    if fcol not in df.columns:
        raise ValueError(f"column '{fcol}' not in CSV (columns: {', '.join(map(str, df.columns))})")
    if tcol not in df.columns:
        raise ValueError(f"target column '{tcol}' not in CSV (columns: {', '.join(map(str, df.columns))})")
    df = df[[fcol, tcol]].dropna()
    task = cfg.get("task", "auto")
    if task == "auto":
        task = "regression" if pd.api.types.is_numeric_dtype(df[tcol]) and df[tcol].nunique() > 10 else "classification"
    log(f"{len(df)} rows, task: {task}, algorithm: {ALGORITHMS.get(cfg.get('algorithm'), cfg.get('algorithm'))}")
    X, y, bad = [], [], 0
    t0 = time.time()
    for i, (f, v) in enumerate(zip(df[fcol], df[tcol])):
        if control and i % 50 == 0:
            control.check()
        try:
            X.append(featurize(str(f))); y.append(v)
        except Exception:
            bad += 1
        if emit and (i % 50 == 0 or i == len(df) - 1):
            pct = 60 * (i + 1) / len(df)
            el = time.time() - t0
            emit("progress", pct=round(pct, 1), eta_s=round(el / max(pct, 1e-3) * (100 - pct), 1),
                 elapsed_s=round(el, 1), item_index=i, n_items=len(df), stage="featurizing")
    if bad:
        log(f"{bad} rows skipped (unparseable formula)", "warn")
    X = np.array(X)
    y = np.array(y, dtype=float if task == "regression" else object)
    if task == "classification":
        y = y.astype(str)
    folds = int(cfg.get("cv_folds", 5))
    seed = int(cfg.get("seed", 0))
    alg, hp = cfg.get("algorithm", "random_forest"), cfg.get("hp", {})
    kf = KFold(folds, shuffle=True, random_state=seed) if task == "regression" else \
        StratifiedKFold(folds, shuffle=True, random_state=seed)
    pred = np.empty(len(y), dtype=object if task == "classification" else float)
    fold_metrics = []
    for k, (tr, te) in enumerate(kf.split(X, y)):
        if control:
            control.check()
        m = _make(alg, task, hp, seed)
        m.fit(X[tr], y[tr])
        p = m.predict(X[te])
        pred[te] = p
        if task == "regression":
            fold_metrics.append(float(np.abs(p - y[te]).mean()))
            log(f"fold {k + 1}/{folds}: MAE {fold_metrics[-1]:.4g}")
        else:
            fold_metrics.append(float((p == y[te]).mean()))
            log(f"fold {k + 1}/{folds}: accuracy {fold_metrics[-1]:.3f}")
        if emit:
            pct = 60 + 35 * (k + 1) / folds
            el = time.time() - t0
            emit("progress", pct=round(pct, 1), eta_s=round(el / pct * (100 - pct), 1), elapsed_s=round(el, 1),
                 item_index=k, n_items=folds, stage=f"cross-validation fold {k + 1}/{folds}")
    res = {"task": task, "algorithm": alg, "n": int(len(y)), "cv_folds": folds}
    if task == "regression":
        yy = y.astype(float)
        pp = pred.astype(float)
        ss = ((yy - yy.mean()) ** 2).sum()
        res.update(MAE=float(np.abs(pp - yy).mean()), RMSE=float(np.sqrt(((pp - yy) ** 2).mean())),
                   R2=float(1 - ((pp - yy) ** 2).sum() / ss) if ss else None)
        idx = np.random.default_rng(0).permutation(len(yy))[:1500]
        res["parity"] = [[float(yy[i]), float(pp[i])] for i in idx]
    else:
        res["accuracy"] = float((pred == y).mean())
        labels = sorted(set(y))
        res["labels"] = labels
        res["confusion"] = [[int(((y == a) & (pred == b)).sum()) for b in labels] for a in labels]
    log("training final model on all data")
    m = _make(alg, task, hp, seed)
    m.fit(X, y)
    CUSTOM_DIR.mkdir(parents=True, exist_ok=True)
    name = "".join(c if c.isalnum() or c in "-_" else "_" for c in (cfg.get("model_name") or tcol))
    path = CUSTOM_DIR / f"{name}.joblib"
    import sklearn
    card = {"name": name, "target": tcol, "csv": str(cfg["csv_path"]), "trained": time.strftime("%Y-%m-%d %H:%M"),
            "sklearn": sklearn.__version__, **{k: v for k, v in res.items() if k not in ("parity", "confusion")}}
    joblib.dump({"model": m, "task": task, "features": FEATURE_NAMES, "card": card}, path)
    (CUSTOM_DIR / f"{name}.json").write_text(__import__("json").dumps(card, indent=1), encoding="utf-8")
    res["path"] = str(path)
    res["name"] = name
    log(f"saved model '{name}' -> {path}")
    return res


def list_custom():
    import json
    out = []
    if CUSTOM_DIR.exists():
        for j in sorted(CUSTOM_DIR.glob("*.json")):
            try:
                c = json.loads(j.read_text(encoding="utf-8"))
                c["path"] = str(j.with_suffix(".joblib"))
                out.append(c)
            except Exception:
                pass
    return out
