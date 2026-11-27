"""Screening pipeline: Lite model, descriptors, plugin execution, and scoring."""
from __future__ import annotations

import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .export import _slim
from .progress import EXPECTED_STEPS, SPEED

_HEADLINE_KEYS = (
    "E_atom", "a", "b", "c", "alpha", "beta", "gamma", "V_atom", "density", "spacegroup",
    "sg_number", "B_GPa", "converged", "fmax", "pressure_GPa", "rattle_stable", "md_stable", "cif",
)
_STAGE0_PLUGINS = {"relax", "eos", "rattle", "md"}
_SUB_RANGES = {"relax": (0.0, 0.5), "eos": (0.55, 0.15), "rattle": (0.7, 0.2), "md": (0.9, 0.1)}


@dataclass
class PluginContext:
    """Execution context passed to property plugins."""
    atoms: Any
    relaxed: Any
    calc: Callable[[str | None], Any]
    cfg: dict
    params: dict
    progress: Callable[[float, str], None]
    log: Callable[..., None]
    control: Any
    out_dir: Path | None
    warnings: list[str] = field(default_factory=list)
    model_id: str | None = None
    model_index: int = 0
    name: str | None = None
    vacuum_axis: int | None = None
    on_opt: Callable[..., None] | None = None

def _resolve_emit(emit_fn):
    if emit_fn is not None:
        return emit_fn
    from .worker import emit
    return emit

def _can_build(item: dict, cfg: dict) -> bool:
    from .descriptors import guess_family
    fam = cfg.get("family", "auto")
    return fam in ("auto", "perovskite") and cfg.get("build_perovskites", True) and guess_family(item.get("formula", "")) == "perovskite"


def estimate_seconds(item: dict, cfg: dict, natoms: int) -> float:
    """Estimate item runtime in seconds using plugin cost() functions."""
    from . import properties

    models = cfg["models"]
    t = 0.05
    if not models or (item["kind"] == "formula" and not _can_build(item, cfg)):
        return t
    n_poly = len(cfg.get("polymorphs") or []) if item["kind"] == "formula" else 1
    plugin_ids = list(cfg.get("plugins") or [])
    if not plugin_ids:
        plugin_ids = ["relax"]
        for pid in ("eos", "rattle", "md"):
            if cfg.get(pid):
                plugin_ids.append(pid)
    for k, m in enumerate(models):
        scale = SPEED.get(m, 0.03) / 0.016
        for pid in plugin_ids:
            if pid == "md" and k != 0:
                continue
            mod = properties.get_plugin(pid)
            if mod is None:
                continue
            c = float(mod.PLUGIN["cost"](natoms, cfg)) * scale
            if pid == "relax" and k == 0:
                c *= n_poly
            t += c
    return t


def _predict_custom(path: str, formula: str):
    import joblib
    from .features import featurize

    m = joblib.load(path)
    x = featurize(formula).reshape(1, -1)
    if m["task"] == "classification":
        return str(m["model"].predict(x)[0])
    return round(float(m["model"].predict(x)[0]), 4)


def stability_score(row: dict) -> float | None:
    """Aggregate normalized stability score in [0, 1] from available checks."""
    parts = []
    if row.get("perovskite_prob_tau") is not None and row.get("family") == "perovskite":
        parts.append(row["perovskite_prob_tau"])
    if "converged" in row:
        parts.append(1.0 if row["converged"] else 0.5)
    if row.get("rattle_stable") is not None:
        parts.append(1.0 if row["rattle_stable"] else 0.3)
    if row.get("md_stable") is not None:
        parts.append(1.0 if row["md_stable"] else 0.3)
    if row.get("B_GPa") is not None:
        parts.append(1.0 if row["B_GPa"] > 5 else 0.2)
    if row.get("V_spread_pct") is not None:
        parts.append(max(0.0, 1 - row["V_spread_pct"] / 10))
    if row.get("flags", {}).get("oxidation_states") is None and row.get("flags", {}).get("has_oxide"):
        parts.append(0.4)
    return round(sum(parts) / len(parts), 3) if parts else None


def _cb(prog, base: float, span: float, stage: str, emit_fn):
    def f(label, step, fmax, energy):
        frac = min(0.95, step / EXPECTED_STEPS) if label != "eos" else step / 7
        prog.stage(base + span * frac, stage, step=step, fmax=round(fmax, 5), energy=round(energy, 5), label=label)
        emit_fn("opt", label=label, stage=stage, step=step, fmax=fmax, energy=energy)

    return f


def _selected_plugins(cfg: dict) -> list[str]:
    from .properties import run_order

    if cfg.get("plugins") is not None:
        return run_order(cfg["plugins"])
    sel = []
    if cfg.get("models"):
        sel.append("relax")
    for flag in ("eos", "rattle", "md"):
        if cfg.get(flag):
            sel.append(flag)
    return run_order(sel)


def _plugin_params(plugin_meta: dict, cfg: dict) -> dict:
    pid = plugin_meta["id"]
    out = {k: spec["default"] for k, spec in (plugin_meta.get("params") or {}).items()}
    for k in out:
        if k in cfg and cfg[k] is not None:
            out[k] = cfg[k]
    out.update((cfg.get("plugin_params") or {}).get(pid, {}))
    return out


def _sub_range(pid: str, idx: int, total: int, use_stage0: bool) -> tuple[float, float]:
    if use_stage0 and pid in _SUB_RANGES:
        return _SUB_RANGES[pid]
    w = 1.0 / max(1, total)
    return idx * w, w


def _resolve_device(cfg: dict, natoms: int, warnings: list[str], log) -> str:
    req = str(cfg.get("device") or "cpu").lower()
    if req in ("auto", "cuda"):
        from . import mlip

        device, warn_msg = mlip.select_device_for_atoms(req, natoms)
        if warn_msg:
            if warn_msg not in warnings:
                warnings.append(warn_msg)
            log(warn_msg, "warn")
        return device
    return req


def _build_perovskite_item(row, cfg, log, prog, control, emit_fn):
    from pymatgen.core import Composition
    from . import descriptors as D
    from .mlip import build_perovskite, relax
    from .models import load_calc

    f = D.perovskite_factors(row["reduced_formula"])
    A, B = f.get("A_site"), f.get("B_site")
    X = [e for e in Composition(row["reduced_formula"]).as_dict() if e not in (A, B)]
    if not (A and B and X):
        row["warnings"].append("could not assign A/B sites; structure not built")
        return None
    pats = cfg.get("polymorphs") or ["Pnma"]
    device = _resolve_device(cfg, 8, row["warnings"], log)
    calc = load_calc(cfg["models"][0], device, cfg["dtype"])
    poly = {}
    for k, pat in enumerate(pats):
        at0 = build_perovskite(A, B, X[0], pat)
        r = relax(at0, calc, fmax=max(cfg["fmax"], 0.02), steps=cfg["steps"], optimizer=cfg["optimizer"],
                  keep_symmetry=True, control=control,
                  callback=_cb(prog, k / len(pats) * 0.4, 0.4 / len(pats), f"polymorph {pat}", emit_fn), label=f"{pat}")
        poly[pat] = r
        log(f"  {row['name']} {pat:7s} E = {r['energy'] / len(at0):.4f} eV/atom  "
            f"({'converged' if r['converged'] else 'NOT converged'}, {r['steps']} steps)")
    best = min(poly, key=lambda p: poly[p]["energy"])
    e0 = poly[best]["energy"] / 8
    row["polymorph_ranking"] = {p: round(1000 * (poly[p]["energy"] / 8 - e0), 1) for p in poly}
    row["best_polymorph"] = best
    atoms = poly[best]["atoms"]
    row["natoms"] = len(atoms)
    row["structure_source"] = f"built ({best} tilt pattern, lowest of {len(pats)})"
    return atoms


def _run_structure_plugins(item, row, atoms, cfg, log, prog, out_dir, control, emit_fn):
    from .mlip import space_group
    from .models import load_calc
    from .properties import get_plugin

    models = cfg["models"]
    warnings = row["warnings"]
    vac = row.get("vacuum_axis") if cfg.get("auto_2d", True) else None
    if row["family"] in ("2d", "heterostructure") and vac is None:
        warnings.append("2D family chosen but no vacuum gap found: relaxing as bulk")

    plugin_ids = _selected_plugins(cfg)
    struct_pids = [
        pid for pid in plugin_ids
        if any(n in ("structure", "relaxed_structure") for n in (get_plugin(pid).PLUGIN.get("needs") or ()))
    ]
    use_stage0 = set(struct_pids).issubset(_STAGE0_PLUGINS)
    per_model: dict[str, dict] = {}
    extra_keys: list[str] = []
    nmod = len(models)
    device = _resolve_device(cfg, len(atoms), warnings, log)

    for k, m in enumerate(models):
        base = 0.4 + 0.55 * k / nmod if row.get("best_polymorph") else 0.05 + 0.9 * k / nmod
        span = (0.55 if row.get("best_polymorph") else 0.9) / nmod

        def calc_for(mid=None, _m=m, _dev=device):
            return load_calc(mid or _m, _dev, cfg["dtype"])

        ctx = PluginContext(
            atoms=atoms, relaxed=atoms, calc=calc_for, cfg=cfg, params={},
            progress=lambda frac, stage="": None, log=log, control=control, out_dir=out_dir,
            warnings=warnings, model_id=m, model_index=k, name=row["name"], vacuum_axis=vac,
        )
        res: dict[str, Any] = {}
        for idx, pid in enumerate(struct_pids):
            plug = get_plugin(pid)
            rel_base, rel_span = _sub_range(pid, idx, len(struct_pids), use_stage0)
            sub_base, sub_span = base + span * rel_base, span * rel_span
            ctx.params = _plugin_params(plug.PLUGIN, cfg)
            ctx.progress = lambda frac, stage="", _b=sub_base, _s=sub_span, _m=m, _p=pid: prog.stage(
                _b + _s * max(0.0, min(1.0, frac)), stage or f"{_m} {_p}"
            )
            eos_n = int(ctx.params.get("eos_points", cfg.get("eos_points", 7)))

            def _on_opt(label, step, fm, energy, stage="", _b=sub_base, _s=sub_span, _en=eos_n):
                frac = min(0.95, step / EXPECTED_STEPS) if label != "eos" else step / max(1, _en)
                prog.stage(_b + _s * frac, stage, step=step, fmax=round(fm, 5), energy=round(energy, 5), label=label)
                emit_fn("opt", label=label, stage=stage, step=step, fmax=fm, energy=energy)

            ctx.on_opt = _on_opt
            out = plug.run(ctx) or {}
            res.update(out)
            if k == 0 and pid not in _STAGE0_PLUGINS:
                extra_keys.extend(out.keys())
        per_model[m] = res

    row["mlip"] = per_model
    first = per_model[models[0]]
    for key in (*_HEADLINE_KEYS, *extra_keys):
        if key in first:
            row[key] = first[key]

    if nmod > 1:
        import numpy as np

        vols = [v["V_atom"] for v in per_model.values() if v.get("V_atom") is not None]
        if vols:
            row["V_spread_pct"] = round(100 * (max(vols) - min(vols)) / np.mean(vols), 2)
            if row["V_spread_pct"] > 3:
                warnings.append(f"models disagree on volume by {row['V_spread_pct']} % - treat structure with caution")
        Bs = [v.get("B_GPa") for v in per_model.values() if v.get("B_GPa")]
        if len(Bs) > 1:
            row["B_spread_GPa"] = round(max(Bs) - min(Bs), 1)
        sgs = {v["spacegroup"] for v in per_model.values() if "spacegroup" in v}
        if sgs:
            row["models_agree_sg"] = len(sgs) == 1

    sg_in = space_group(item["atoms"])[0] if item.get("atoms") is not None else None
    if sg_in and sg_in != row.get("spacegroup") and cfg.get("keep_symmetry", True):
        warnings.append(f"space group changed {sg_in} -> {row.get('spacegroup')} (symprec 0.01)")
    row["input_spacegroup"] = sg_in


def process(item: dict, cfg: dict, log, prog, out_dir, control=None, emit_fn=None) -> dict:
    """Run full Lite + descriptor + MLIP plugin + scoring pipeline for one item."""
    from pymatgen.core import Composition
    from . import descriptors as D
    from . import lite_model as L
    from .applications import score
    from .mlip import dimensionality

    emit_fn = _resolve_emit(emit_fn)
    row: dict[str, Any] = {"name": item["name"], "kind": item["kind"], "status": "ok", "warnings": []}
    W = row["warnings"]
    atoms = item.get("atoms")
    if atoms is not None:
        row["formula"] = atoms.get_chemical_formula(mode="reduce", empirical=False)
        row["natoms"] = len(atoms)
        row["input_file"] = item.get("path")
    else:
        row["formula"] = item["formula"]
    row["reduced_formula"] = Composition(row["formula"]).reduced_formula

    # 1. Lite composition model
    prog.stage(0.02, "composition model")
    pred = L.predict(row["reduced_formula"], log=log)
    gp = cfg.get("global_params", {})
    row.update({k: round(v, 3) for k, v in pred.items()})
    row["e_class"] = L.electronic_class(pred, gp.get("metal_cut", 0.1), gp.get("semi_max", 4.0))
    pm = pred["p_metal"]
    row["class_confidence"] = round(max(pm, 1 - pm), 3)
    if 0.35 < pm < 0.65:
        W.append("metal / non-metal call is uncertain (p_metal %.2f)" % pm)
        row["e_class_note"] = "uncertain"

    # 2. Descriptors & flags
    fam = cfg.get("family", "auto")
    row["family"] = D.guess_family(row["reduced_formula"]) if fam == "auto" else fam
    if atoms is not None:
        dim = dimensionality(atoms)
        row.update({"dimensionality": dim["dim"], "vacuum_axis": dim["vacuum_axis"],
                    "n_layers": dim["n_layers"], "layer_formulas": dim["layer_formulas"]})
        if fam == "auto":
            if dim["is_heterostructure"]:
                row["family"] = "heterostructure"
            elif dim["vacuum_axis"] is not None:
                row["family"] = "2d"
            elif dim["dim"] and dim["dim"].startswith("2D") and row["family"] in ("other", "rocksalt", "layered"):
                row["family"] = "layered"
    row["family_label"] = D.FAMILIES.get(row["family"], row["family"])
    if row["family"] == "perovskite" or (fam == "auto" and D.guess_family(row["reduced_formula"]) == "perovskite"):
        row.update(D.perovskite_factors(row["reduced_formula"]))
    row.update(D.band_edges(row["reduced_formula"], row["gap_eV"]))
    row["SQ_efficiency_pct"] = round(100 * D.sq_efficiency(row["gap_eV"]), 2) if row["e_class"] != "Metal" else 0.0
    row["flags"] = D.element_flags(row["reduced_formula"])
    if row["flags"]["oxidation_states"] is None:
        W.append("no charge-balanced oxidation states found (intermetallic or unusual valence)")
    if any(e in row["flags"]["elements"] for e in "Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb".split()):
        W.append("contains open-4f lanthanide: band gaps and ML energies less reliable")

    for cm in cfg.get("custom_models", []):
        try:
            row[f"custom_{cm['name']}"] = _predict_custom(cm["path"], row["reduced_formula"])
        except Exception as e:
            W.append(f"custom model {cm.get('name')} failed: {e}")

    # 3. MLIP structure plugins
    models = cfg["models"]
    if models and atoms is None and _can_build(item, cfg):
        atoms = _build_perovskite_item(row, cfg, log, prog, control, emit_fn)
    elif models and atoms is None:
        W.append("formula-only input: MLIP stage skipped (give a structure file for heavy calculations)")

    if models and atoms is not None:
        _run_structure_plugins(item, row, atoms, cfg, log, prog, out_dir, control, emit_fn)

    # 4. Stability + application scores
    row["stability_score"] = stability_score(row)
    apps = cfg.get("applications") or ["classify"]
    row["scores"] = {}
    for a in apps:
        s, why = score(a, row, cfg.get("app_params", {}).get(a, {}), gp)
        row["scores"][a] = {"score": s, "why": why}
    row["score"] = row["scores"][apps[0]]["score"]
    prog.stage(1.0, "done")
    return row


def _process_item(index: int, item: dict, n_items: int, cfg: dict, log, prog, run_dir: Path, control=None, emit_fn=None):
    """Execute one screening item with error/cancellation handling and event emission."""
    from .mlip import Cancelled

    emit_fn = _resolve_emit(emit_fn)
    prog.start_item(index)
    emit_fn("item", index=index, name=item["name"], n_items=n_items)
    t0 = time.time()
    try:
        if item.get("read_error"):
            raise ValueError(item["read_error"])
        row = process(item, cfg, log, prog, run_dir, control=control, emit_fn=emit_fn)
    except Cancelled:
        log("run cancelled by user", "warn")
        return None, True
    except Exception as e:
        log.error(item["name"], f"{type(e).__name__}: {e}", traceback.format_exc())
        row = {"name": item["name"], "status": "error", "error": f"{type(e).__name__}: {e}",
               "formula": item.get("formula"), "warnings": []}
    row["time_s"] = round(time.time() - t0, 2)
    row["index"] = index
    prog.finish_item()
    emit_fn("result", row=_slim(row))
    cls = row.get("e_class", "-")
    sc = f", score {row['score']}" if row.get("score") is not None else ""
    sg = f", {row.get('spacegroup')}" if row.get("spacegroup") else ""
    log(f"[{index + 1}/{n_items}] {row['name']}: {cls}, gap {row.get('gap_eV', '-')} eV{sc}{sg}  ({row['time_s']} s)")
    return row, bool(control and control.stopped)
