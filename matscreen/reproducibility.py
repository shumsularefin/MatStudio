"""Reproducibility run card, publication Methods text, and Origin/SVG export."""
from __future__ import annotations

import hashlib
import html
import importlib.metadata
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from .catalog import MLIP_MODELS, PLUGINS_META, TIERS

_TRACKED_PACKAGES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("ase", ("ase",)),
    ("pymatgen", ("pymatgen",)),
    ("torch", ("torch",)),
    ("mace", ("mace-torch", "mace")),
)

_EXTRA_UNITS: dict[str, str] = {
    "gap_eV": "eV",
    "gap_std_eV": "eV",
    "B_GPa": "GPa",
    "CBM_vac_eV": "eV",
    "VBM_vac_eV": "eV",
    "SQ_efficiency_pct": "%",
    "V_spread_pct": "%",
    "score": "0-100",
    "natoms": "atoms",
}


def _unit_for(key: str) -> str:
    """Return display unit string for a result row key, or '' if dimensionless."""
    if key in _EXTRA_UNITS:
        return _EXTRA_UNITS[key]
    for meta in PLUGINS_META.values():
        outputs = meta.get("outputs") or {}
        if key in outputs:
            return str(outputs[key][1] or "")
    return ""


def _package_version(module_name: str, dist_names: tuple[str, ...]) -> str:
    """Return installed version without importing heavy packages."""
    for dist in dist_names:
        try:
            return importlib.metadata.version(dist)
        except importlib.metadata.PackageNotFoundError:
            continue
    mod = sys.modules.get(module_name)
    if mod is not None:
        ver = getattr(mod, "__version__", None)
        if ver:
            return str(ver)
    return "not installed"


def _collect_packages() -> dict[str, str]:
    return {name: _package_version(name, dists) for name, dists in _TRACKED_PACKAGES}


def _config_hash(cfg: Mapping[str, Any]) -> str:
    canonical = json.dumps(cfg, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _resolve_models(cfg: Mapping[str, Any]) -> list[str]:
    tier_key = str(cfg.get("tier", "lite"))
    tier_models = list((TIERS.get(tier_key) or {}).get("models", []))
    raw = cfg.get("models")
    if raw is None:
        return tier_models
    return [str(m) for m in raw]


def _extract_seeds(cfg: Mapping[str, Any]) -> dict[str, Any]:
    seeds: dict[str, Any] = {}
    if isinstance(cfg.get("seeds"), Mapping):
        for k, v in cfg["seeds"].items():
            seeds[str(k)] = v
    for k, v in cfg.items():
        if k != "seeds" and "seed" in str(k).lower():
            seeds[str(k)] = v
    if not seeds:
        seeds["seed"] = cfg.get("seed")
    return seeds


def build_run_card(
    run_dir: str | Path,
    cfg: Mapping[str, Any],
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Capture environment, config hash, model keys, and seeds; write `run_card.json`."""
    import platform

    out_dir = Path(run_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    tier_key = str(cfg.get("tier", "lite"))
    model_keys = _resolve_models(cfg)
    model_details = {
        k: {
            "label": MLIP_MODELS[k]["label"],
            "license": MLIP_MODELS[k]["license"],
            "trained_on": MLIP_MODELS[k]["trained_on"],
        }
        for k in model_keys
        if k in MLIP_MODELS
    }

    card: dict[str, Any] = {
        "schema_version": "1.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(),
        "os": platform.platform(),
        "packages": _collect_packages(),
        "config_hash": _config_hash(cfg),
        "tier": tier_key,
        "model_keys": model_keys,
        "models": model_details,
        "seeds": _extract_seeds(cfg),
        "config": dict(cfg),
    }
    if extra is not None:
        card["extra"] = dict(extra)

    card_path = out_dir / "run_card.json"
    card_path.write_text(
        json.dumps(card, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
    return card


def _format_model_citation(key: str) -> str:
    info = MLIP_MODELS.get(key)
    if not info:
        return key
    return f"{info['label']} ({key}, trained on {info['trained_on']}, {info['license']} license)"


def generate_methods_paragraph(cfg: Mapping[str, Any], run_card: Mapping[str, Any]) -> str:
    """Generate a publication-ready Methods paragraph from config and run card."""
    tier_key = str(cfg.get("tier") or run_card.get("tier") or "lite")
    tier_info = TIERS.get(tier_key) or {}
    tier_label = str(tier_info.get("label", tier_key))

    model_keys = list(run_card.get("model_keys") or _resolve_models(cfg))
    if model_keys:
        models_text = "; ".join(_format_model_citation(k) for k in model_keys)
        mlip_clause = f"using the {models_text} machine-learning interatomic potential(s)"
    else:
        mlip_clause = "using composition-only Random Forest band-gap and descriptor models (no atomistic MLIP)"

    fmax = cfg.get("fmax", tier_info.get("fmax", 0.05))
    steps = cfg.get("steps", tier_info.get("steps", 0))
    eos = bool(cfg.get("eos", tier_info.get("eos", False)))
    rattle = bool(cfg.get("rattle", tier_info.get("rattle", False)))
    md = bool(cfg.get("md", tier_info.get("md", False)))

    if steps and int(steps) > 0:
        conv_clause = (
            f"Structure relaxations were performed with a force convergence criterion of "
            f"fmax <= {fmax} eV/Å for up to {steps} optimization steps"
        )
    else:
        conv_clause = f"No ionic relaxation was performed (steps = {steps}, fmax = {fmax} eV/Å)"

    checks: list[str] = []
    if eos:
        checks.append("equation-of-state bulk modulus fitting")
    if rattle:
        checks.append("symmetry-breaking rattle stability testing")
    if md:
        checks.append("molecular dynamics stability screening")
    checks_clause = f", followed by {', '.join(checks)}" if checks else ""

    pkgs = run_card.get("packages") or {}
    ver_parts = [f"Python {run_card.get('python', 'unknown')}"]
    for pkg in ("ase", "pymatgen", "torch", "mace"):
        ver = pkgs.get(pkg)
        if ver and ver != "not installed":
            ver_parts.append(f"{pkg} {ver}")
    versions_text = ", ".join(ver_parts)

    cfg_hash = str(run_card.get("config_hash") or "")
    hash_clause = f" (configuration SHA-256: {cfg_hash[:12]})" if cfg_hash else ""

    return (
        f"Materials screening was carried out in MatScreen Studio at the {tier_label} tier "
        f"{mlip_clause}{hash_clause}. {conv_clause}{checks_clause}. "
        f"Calculations were executed with {versions_text}. "
        f"All MLIP-derived energies and derived properties are machine-learned approximations "
        f"intended for high-throughput pre-screening and should be validated with DFT."
    )


def _to_finite_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def export_pub_dat(
    rows: Iterable[Mapping[str, Any]],
    out_path: str | Path,
    x_key: str = "V_atom",
    y_key: str = "E_atom",
) -> Path:
    """Export an Origin-ready tab-delimited `.dat` file with `#` header and units."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    x_unit = _unit_for(x_key)
    y_unit = _unit_for(y_key)
    x_col = f"{x_key} ({x_unit})" if x_unit else x_key
    y_col = f"{y_key} ({y_unit})" if y_unit else y_key

    lines = [
        "# MatScreen Studio publication export",
        f"# x: {x_key} [{x_unit or 'dimensionless'}]",
        f"# y: {y_key} [{y_unit or 'dimensionless'}]",
        f"# {x_col}\t{y_col}\tname\tformula",
    ]
    for row in rows:
        xv = _to_finite_float(row.get(x_key))
        yv = _to_finite_float(row.get(y_key))
        if xv is None or yv is None:
            continue
        name = str(row.get("name") or "").replace("\t", " ")
        formula = str(row.get("formula") or "").replace("\t", " ")
        lines.append(f"{xv:.6g}\t{yv:.6g}\t{name}\t{formula}")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _padded_bounds(vals: list[float]) -> tuple[float, float]:
    lo, hi = min(vals), max(vals)
    span = hi - lo
    if span <= 0:
        pad = abs(lo) * 0.1 if lo != 0 else 1.0
        return lo - pad, hi + pad
    pad = span * 0.08
    return lo - pad, hi + pad


def export_svg_scatter(
    rows: Iterable[Mapping[str, Any]],
    x_key: str,
    y_key: str,
    out_path: str | Path,
    title: str | None = None,
    width: int = 640,
    height: int = 440,
) -> Path:
    """Generate a standalone offline SVG scatter plot for `(x_key, y_key)`."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    points: list[tuple[float, float, str]] = []
    for row in rows:
        xv = _to_finite_float(row.get(x_key))
        yv = _to_finite_float(row.get(y_key))
        if xv is None or yv is None:
            continue
        label = str(row.get("name") or row.get("formula") or "")
        points.append((xv, yv, label))

    x_unit = _unit_for(x_key)
    y_unit = _unit_for(y_key)
    x_label = f"{x_key} ({x_unit})" if x_unit else x_key
    y_label = f"{y_key} ({y_unit})" if y_unit else y_key
    plot_title = title or f"{y_key} vs {x_key}"

    ml, mr, mt, mb = 78, 28, 44, 58
    pw = max(120, width - ml - mr)
    ph = max(120, height - mt - mb)

    elems: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="system-ui, -apple-system, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{ml + pw / 2:.1f}" y="24" text-anchor="middle" font-size="14" '
        f'font-weight="600" fill="#111827">{html.escape(plot_title)}</text>',
        f'<rect x="{ml}" y="{mt}" width="{pw}" height="{ph}" fill="#f9fafb" '
        f'stroke="#374151" stroke-width="1.2"/>',
        f'<text x="{ml + pw / 2:.1f}" y="{height - 14}" text-anchor="middle" '
        f'font-size="12" fill="#1f2937">{html.escape(x_label)}</text>',
        f'<text x="20" y="{mt + ph / 2:.1f}" text-anchor="middle" font-size="12" '
        f'fill="#1f2937" transform="rotate(-90 20 {mt + ph / 2:.1f})">{html.escape(y_label)}</text>',
    ]

    if not points:
        elems.append(
            f'<text x="{ml + pw / 2:.1f}" y="{mt + ph / 2:.1f}" text-anchor="middle" '
            f'font-size="13" fill="#6b7280">No valid data points</text>'
        )
    else:
        xmin, xmax = _padded_bounds([p[0] for p in points])
        ymin, ymax = _padded_bounds([p[1] for p in points])
        nticks = 5
        for i in range(nticks):
            frac = i / (nticks - 1)
            xv = xmin + frac * (xmax - xmin)
            yv = ymin + frac * (ymax - ymin)
            px = ml + frac * pw
            py = mt + ph - frac * ph
            elems.append(
                f'<line x1="{px:.1f}" y1="{mt + ph}" x2="{px:.1f}" y2="{mt + ph + 5}" '
                f'stroke="#374151" stroke-width="1"/>'
            )
            elems.append(
                f'<text x="{px:.1f}" y="{mt + ph + 19}" text-anchor="middle" '
                f'font-size="10" fill="#4b5563">{xv:.4g}</text>'
            )
            elems.append(
                f'<line x1="{ml - 5}" y1="{py:.1f}" x2="{ml}" y2="{py:.1f}" '
                f'stroke="#374151" stroke-width="1"/>'
            )
            elems.append(
                f'<text x="{ml - 8}" y="{py + 3.5:.1f}" text-anchor="end" '
                f'font-size="10" fill="#4b5563">{yv:.4g}</text>'
            )

        for xv, yv, label in points:
            cx = ml + ((xv - xmin) / (xmax - xmin)) * pw
            cy = mt + ph - ((yv - ymin) / (ymax - ymin)) * ph
            tip = f"{label}: ({xv:.5g}, {yv:.5g})" if label else f"({xv:.5g}, {yv:.5g})"
            elems.append(
                f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="4.5" fill="#2563eb" '
                f'fill-opacity="0.85" stroke="#1e40af" stroke-width="1">'
                f'<title>{html.escape(tip)}</title></circle>'
            )

    elems.append("</svg>")
    path.write_text("\n".join(elems) + "\n", encoding="utf-8")
    return path
