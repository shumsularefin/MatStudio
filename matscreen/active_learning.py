"""Active learning for DFT candidate selection (WP S5-B).

Selects the next batch of candidates for expensive DFT evaluation by combining
predicted promise (target score) and uncertainty (e.g. ensemble/model std) via
Expected Improvement (EI) or Upper Confidence Bound (UCB), and provides a
closed-loop benchmark comparing active learning against random selection.
"""
from __future__ import annotations

import math
import random
from typing import Any, Callable, Iterable, Mapping, Sequence

_ID_KEYS = ("id", "material_id", "mp_id", "name", "formula", "path")
_EXCLUDED_FEATURE_KEYS = frozenset(
    {"acq_score", "acq_reason", "oracle_value", "id", "material_id", "mp_id"}
)


def _to_float(val: Any) -> float | None:
    """Convert a scalar to finite float, returning None for missing/NaN/inf."""
    if val is None or isinstance(val, bool):
        return None
    try:
        out = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(out):
        return None
    return out


def _norm_pdf(z: float) -> float:
    """Standard normal probability density function."""
    zc = max(-40.0, min(40.0, z))
    return math.exp(-0.5 * zc * zc) / math.sqrt(2.0 * math.pi)


def _norm_cdf(z: float) -> float:
    """Standard normal cumulative distribution function."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _normalize_confidence(conf: float | None) -> float | None:
    """Normalize confidence to [0.0, 1.0], accepting either 0-1 or 0-100."""
    if conf is None:
        return None
    if conf > 1.0:
        conf = conf / 100.0
    return max(0.0, min(1.0, conf))


def _is_already_in_dft(
    row: Mapping[str, Any], index: int, already_set: set[Any]
) -> bool:
    """Return True if row matches any identifier in already_set."""
    if index in already_set:
        return True
    for key in _ID_KEYS:
        val = row.get(key)
        if val is not None and val in already_set:
            return True
    return False


def acquisition_scores(
    rows: Sequence[Mapping[str, Any]],
    target_key: str = "score",
    uncertainty_key: str = "gap_std_eV",
    confidence_key: str = "confidence",
    mode: str = "ei",
    beta: float = 1.0,
    best_so_far: float | None = None,
) -> list[float]:
    """Compute EI or UCB acquisition scores per candidate row.

    Missing target values are penalized below all valid candidates; missing
    uncertainty or low confidence values are penalized gracefully without
    raising errors.
    """
    mode_norm = str(mode).strip().lower()
    if mode_norm not in ("ei", "ucb"):
        raise ValueError(f"Unknown acquisition mode: {mode!r} (expected 'ei' or 'ucb')")
    if not rows:
        return []

    beta_val = max(0.0, float(beta))
    mus = [_to_float(r.get(target_key)) for r in rows]
    sigmas = [_to_float(r.get(uncertainty_key)) for r in rows]
    confs = [_normalize_confidence(_to_float(r.get(confidence_key))) for r in rows]

    valid_mus = [m for m in mus if m is not None]
    if not valid_mus:
        return [0.0] * len(rows)

    mu_max = max(valid_mus)
    mu_min = min(valid_mus)
    mu_span = max(1e-6, mu_max - mu_min)
    y_best = float(best_so_far) if best_so_far is not None else mu_max

    valid_sigmas = sorted(max(0.0, s) for s in sigmas if s is not None)
    median_sigma = valid_sigmas[len(valid_sigmas) // 2] if valid_sigmas else 0.0

    scores: list[float] = []
    for mu, raw_sigma, conf in zip(mus, sigmas, confs):
        if mu is None:
            scores.append(-1.0 if mode_norm == "ei" else mu_min - mu_span - 1.0)
            continue

        missing_sigma = raw_sigma is None
        if missing_sigma:
            if conf is not None:
                base_sigma = median_sigma if median_sigma > 0.0 else 0.1 * mu_span
                sigma = (1.0 - conf) * base_sigma
            else:
                sigma = 0.0
        else:
            sigma = max(0.0, raw_sigma)

        conf_factor = 0.25 + 0.75 * conf if conf is not None else 1.0
        if missing_sigma:
            conf_factor *= 0.8

        eff_sigma = beta_val * sigma
        if mode_norm == "ei":
            if eff_sigma <= 1e-12:
                raw = max(0.0, mu - y_best)
            else:
                z = (mu - y_best) / eff_sigma
                raw = (mu - y_best) * _norm_cdf(z) + eff_sigma * _norm_pdf(z)
            scores.append(raw * conf_factor)
        else:
            raw = mu + eff_sigma
            if raw >= 0.0:
                scores.append(raw * conf_factor)
            else:
                scores.append(raw / max(conf_factor, 1e-6))

    return scores


def select_next_dft(
    rows: Sequence[Mapping[str, Any]],
    k: int = 5,
    already_in_dft: Iterable[Any] | None = None,
    **kw: Any,
) -> list[dict[str, Any]]:
    """Return top-k candidate dicts annotated with acq_score and acq_reason."""
    if k <= 0 or not rows:
        return []

    already_set = set(already_in_dft) if already_in_dft is not None else set()
    remaining: list[tuple[int, Mapping[str, Any]]] = [
        (idx, row)
        for idx, row in enumerate(rows)
        if not _is_already_in_dft(row, idx, already_set)
    ]
    if not remaining:
        return []

    target_key = str(kw.get("target_key", "score"))
    uncertainty_key = str(kw.get("uncertainty_key", "gap_std_eV"))
    confidence_key = str(kw.get("confidence_key", "confidence"))
    mode = str(kw.get("mode", "ei")).strip().lower()

    rem_rows = [row for _, row in remaining]
    scores = acquisition_scores(rem_rows, **kw)

    ranked: list[tuple[float, float, int, dict[str, Any]]] = []
    for (orig_idx, row), sc in zip(remaining, scores):
        mu = _to_float(row.get(target_key))
        sigma = _to_float(row.get(uncertainty_key))
        conf = _normalize_confidence(_to_float(row.get(confidence_key)))

        if mu is None:
            reason = f"Missing {target_key}; penalized"
        else:
            parts = [f"{target_key}={mu:.3g}"]
            if sigma is not None:
                parts.append(f"{uncertainty_key}={max(0.0, sigma):.3g}")
            else:
                parts.append(f"{uncertainty_key}=missing(penalized)")
            if conf is not None:
                parts.append(f"{confidence_key}={conf:.2f}")
            reason = f"{mode.upper()}={sc:.4g} ({', '.join(parts)})"

        item = dict(row)
        item["acq_score"] = round(float(sc), 6)
        item["acq_reason"] = reason
        ranked.append((float(sc), mu if mu is not None else -math.inf, -orig_idx, item))

    ranked.sort(key=lambda t: (t[0], t[1], t[2]), reverse=True)
    return [t[3] for t in ranked[:k]]


def _extract_feature_matrix(candidates: Sequence[Mapping[str, Any]]) -> list[list[float]]:
    """Build a standardized numeric feature matrix for surrogate modeling."""
    if candidates and isinstance(candidates[0].get("features"), (list, tuple)):
        raw = [[float(v) for v in c["features"]] for c in candidates]
    else:
        shared_keys = [
            key
            for key in candidates[0].keys()
            if key not in _EXCLUDED_FEATURE_KEYS
            and all(_to_float(c.get(key)) is not None for c in candidates)
        ]
        if shared_keys:
            raw = [
                [float(_to_float(c[key])) for key in shared_keys]  # type: ignore[arg-type]
                for c in candidates
            ]
        else:
            raw = [[float(i)] for i in range(len(candidates))]

    n = len(raw)
    dim = len(raw[0]) if raw else 0
    if n == 0 or dim == 0:
        return raw

    means = [sum(row[j] for row in raw) / n for j in range(dim)]
    stds = []
    for j in range(dim):
        var = sum((row[j] - means[j]) ** 2 for row in raw) / max(1, n)
        s = math.sqrt(var)
        stds.append(s if s > 1e-12 else 1.0)

    return [[(row[j] - means[j]) / stds[j] for j in range(dim)] for row in raw]


def _fit_predict_surrogate(
    x_train: list[list[float]],
    y_train: list[float],
    x_test: list[list[float]],
    seed: int = 0,
) -> tuple[list[float], list[float]]:
    """Fit a GP surrogate on (x_train, y_train) and return (mean, std) on x_test."""
    try:
        from sklearn.gaussian_process import GaussianProcessRegressor
        from sklearn.gaussian_process.kernels import ConstantKernel, RBF

        kernel = ConstantKernel(1.0, (1e-3, 1e3)) * RBF(
            length_scale=1.0, length_scale_bounds=(1e-2, 50.0)
        )
        gp = GaussianProcessRegressor(
            kernel=kernel,
            alpha=1e-4,
            normalize_y=True,
            n_restarts_optimizer=0,
            random_state=seed,
        )
        gp.fit(x_train, y_train)
        mu, std = gp.predict(x_test, return_std=True)
        return [float(m) for m in mu], [max(0.0, float(s)) for s in std]
    except Exception:
        # Pure-Python RBF kernel regression fallback
        y_mean = sum(y_train) / len(y_train)
        mus: list[float] = []
        stds: list[float] = []
        for xt in x_test:
            weights = []
            d2_min = math.inf
            for xtr in x_train:
                d2 = sum((a - b) ** 2 for a, b in zip(xt, xtr))
                d2_min = min(d2_min, d2)
                weights.append(math.exp(-0.5 * d2))
            w_sum = sum(weights)
            if w_sum > 1e-12:
                mu = sum(w * y for w, y in zip(weights, y_train)) / w_sum
            else:
                mu = y_mean
            std = math.sqrt(max(0.0, 1.0 - math.exp(-0.5 * d2_min)))
            mus.append(mu)
            stds.append(std)
        return mus, stds


def simulate_closed_loop(
    candidates: Sequence[Mapping[str, Any]],
    oracle_fn: Callable[[Mapping[str, Any]], float],
    k_per_round: int = 3,
    rounds: int = 5,
    seed: int = 0,
    mode: str = "ei",
    beta: float = 1.0,
    target_value: float | None = None,
) -> dict[str, Any]:
    """Compare active-learning selection vs random selection on a toy target.

    Returns ``{al_best, rand_best, al_calls_to_target, rand_calls_to_target}``.
    If a strategy does not reach the target within the call budget, its
    ``calls_to_target`` is reported as ``total_budget + 1``.
    """
    if not candidates or k_per_round <= 0 or rounds <= 0:
        return {
            "al_best": None,
            "rand_best": None,
            "al_calls_to_target": 0,
            "rand_calls_to_target": 0,
        }

    n = len(candidates)
    total_budget = min(n, k_per_round * rounds)
    true_vals = [float(oracle_fn(c)) for c in candidates]
    opt_val = max(true_vals)
    min_val = min(true_vals)
    goal = (
        float(target_value)
        if target_value is not None
        else (min_val + 0.95 * (opt_val - min_val) if opt_val > min_val else opt_val)
    )

    # Random baseline
    rng = random.Random(seed)
    rand_order = list(range(n))
    rng.shuffle(rand_order)
    rand_best = -math.inf
    rand_calls_to_target: int | None = None
    for call_num, idx in enumerate(rand_order[:total_budget], start=1):
        val = true_vals[idx]
        if val > rand_best:
            rand_best = val
        if rand_calls_to_target is None and val >= goal:
            rand_calls_to_target = call_num
    if rand_calls_to_target is None:
        rand_calls_to_target = total_budget + 1

    # Active learning closed loop
    features = _extract_feature_matrix(candidates)
    evaluated: list[int] = []
    evaluated_set: set[int] = set()
    al_best = -math.inf
    al_calls_to_target: int | None = None
    calls = 0

    for round_idx in range(rounds):
        remaining = [i for i in range(n) if i not in evaluated_set]
        if not remaining:
            break
        batch_k = min(k_per_round, len(remaining))

        if round_idx == 0 and not evaluated:
            has_prior = all(_to_float(candidates[i].get("score")) is not None for i in remaining)
            if has_prior:
                proxy = [dict(candidates[i], _idx=i) for i in remaining]
                chosen = select_next_dft(proxy, k=batch_k, mode=mode, beta=beta)
                selected_indices = [int(row["_idx"]) for row in chosen]
            else:
                # Farthest-point sampling in feature space for informative initial batch
                selected_indices = [remaining[0]]
                while len(selected_indices) < batch_k:
                    best_idx = remaining[0]
                    best_min_d2 = -1.0
                    for cand_idx in remaining:
                        if cand_idx in selected_indices:
                            continue
                        d2 = min(
                            sum((a - b) ** 2 for a, b in zip(features[cand_idx], features[sel]))
                            for sel in selected_indices
                        )
                        if d2 > best_min_d2:
                            best_min_d2 = d2
                            best_idx = cand_idx
                    selected_indices.append(best_idx)
        else:
            x_train = [features[i] for i in evaluated]
            y_train = [true_vals[i] for i in evaluated]
            x_test = [features[i] for i in remaining]
            mus, sigmas = _fit_predict_surrogate(x_train, y_train, x_test, seed=seed)
            proxy = [
                {
                    "_idx": idx,
                    "score": mu,
                    "gap_std_eV": sig,
                    "confidence": 1.0,
                }
                for idx, mu, sig in zip(remaining, mus, sigmas)
            ]
            chosen = select_next_dft(
                proxy,
                k=batch_k,
                mode=mode,
                beta=beta,
                best_so_far=al_best,
            )
            selected_indices = [int(row["_idx"]) for row in chosen]

        for idx in selected_indices:
            evaluated.append(idx)
            evaluated_set.add(idx)
            calls += 1
            val = true_vals[idx]
            if val > al_best:
                al_best = val
            if al_calls_to_target is None and val >= goal:
                al_calls_to_target = calls

    if al_calls_to_target is None:
        al_calls_to_target = calls + 1

    return {
        "al_best": float(al_best),
        "rand_best": float(rand_best),
        "al_calls_to_target": int(al_calls_to_target),
        "rand_calls_to_target": int(rand_calls_to_target),
    }
