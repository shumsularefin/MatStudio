"""
Calculation worker. Runs in its own process (started by the GUI) so heavy
PyTorch work never freezes the interface and a run can be cancelled cleanly.

    python -m matscreen.worker run      <run_dir>     # screening job
    python -m matscreen.worker scan     <cfg.json>    # preview inputs
    python -m matscreen.worker doctor                 # environment report
    python -m matscreen.worker train    <run_dir>     # Model Lab training job

Events are printed to stdout as lines starting with "@@EV " + JSON.
"""
from __future__ import annotations

import csv
import json
import os
import platform
import sys
import time
import traceback
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
os.environ.setdefault("PYTHONWARNINGS", "ignore")

_OUT = sys.stdout


def emit(kind, **kw):
    kw["type"] = kind
    kw["t"] = time.time()
    try:
        _OUT.write("@@EV " + json.dumps(kw, default=_json_default) + "\n")
        _OUT.flush()
    except Exception:
        pass


def _json_default(o):
    try:
        import numpy as np
        if isinstance(o, np.generic):
            return o.item()
        if isinstance(o, np.ndarray):
            return o.tolist()
    except Exception:
        pass
    return str(o)


class RunLog:
    def __init__(self, run_dir: Path):
        self.f = open(run_dir / "run.log", "a", encoding="utf-8")
        self.err = run_dir / "errors.log"

    def __call__(self, msg, level="info"):
        line = f"[{time.strftime('%H:%M:%S')}] {level.upper():5s} {msg}"
        self.f.write(line + "\n"); self.f.flush()
        emit("log", level=level, msg=str(msg))

    def error(self, item, msg, tb=""):
        with open(self.err, "a", encoding="utf-8") as e:
            e.write(f"=== {time.strftime('%Y-%m-%d %H:%M:%S')}  {item}\n{msg}\n{tb}\n")
        self(f"{item}: {msg}", "error")
        emit("error", item=item, msg=str(msg), tb=tb)


class Control:
    """Pause / stop through marker files written by the GUI."""

    def __init__(self, run_dir: Path):
        self.d = run_dir / "control"
        self.d.mkdir(exist_ok=True)
        self._paused = False
        self.paused_time = 0.0

    def check(self):
        from .mlip import Cancelled
        if (self.d / "stop").exists():
            raise Cancelled()
        if (self.d / "pause").exists():
            t0 = time.time()
            emit("state", state="paused")
            while (self.d / "pause").exists():
                if (self.d / "stop").exists():
                    raise Cancelled()
                time.sleep(0.25)
            self.paused_time += time.time() - t0
            emit("state", state="running")

    @property
    def stopped(self):
        return (self.d / "stop").exists()


# ============================================================================= progress / ETA
# rough cost model, seconds per (atom x optimiser step) on one modern CPU core-set
SPEED = {"mace-mp-0-small": 0.0075, "mace-mp-0-medium": 0.016, "mace-mpa-0-medium": 0.03,
         "mace-omat-0-medium": 0.03, "mace-mp-0-large": 0.05}
EXPECTED_STEPS = 60   # typical steps to converge from a reasonable starting structure


class Progress:
    def __init__(self, items_est):
        self.est = items_est                 # list of estimated seconds per item
        self.total = sum(items_est) or 1.0
        self.done_est = 0.0
        self.done_real = 0.0
        self.t0 = time.time()
        self.cur_est = 0.0
        self.cur_frac = 0.0
        self.i = 0
        self.last = 0.0

    def start_item(self, i):
        self.i = i
        self.cur_est = self.est[i]
        self.cur_frac = 0.0
        self.item_t0 = time.time()

    def stage(self, frac, stage="", force=False, **extra):
        self.cur_frac = max(self.cur_frac, min(0.99, frac))
        now = time.time()
        if not force and now - self.last < 0.4:
            return
        self.last = now
        elapsed = now - self.t0 - CONTROL.paused_time
        done = self.done_est + self.cur_est * self.cur_frac
        pct = 100 * done / self.total
        # calibrate the cost model with what was measured so far
        if self.done_est > 0 and self.done_real > 0:
            ratio = self.done_real / self.done_est
        elif done > 0 and elapsed > 3:
            ratio = elapsed / max(done, 1e-6)
        else:
            ratio = 1.0
        ratio = min(max(ratio, 0.05), 50)
        eta = (self.total - done) * ratio
        emit("progress", pct=round(pct, 2), eta_s=round(eta, 1), elapsed_s=round(elapsed, 1),
             item_index=self.i, n_items=len(self.est), stage=stage, item_pct=round(100 * self.cur_frac, 1), **extra)

    def finish_item(self):
        self.done_est += self.cur_est
        self.done_real += time.time() - self.item_t0
        self.stage(0.0, "next", force=True)


CONTROL: Control = None  # set in run()


# ============================================================================= pipeline
def estimate_seconds(item, cfg, natoms):
    models = cfg["models"]
    t = 0.05
    if not models:
        return t
    if item["kind"] == "formula" and not _can_build(item, cfg):
        return t
    n_poly = len(cfg.get("polymorphs") or []) if item["kind"] == "formula" else 1
    steps = min(cfg["steps"], EXPECTED_STEPS)
    for k, m in enumerate(models):
        s = SPEED.get(m, 0.03) * natoms
        t += s * steps * (n_poly if k == 0 else 1) + 6
        if cfg.get("eos"):
            t += s * (cfg.get("eos_points", 7) * (40 if cfg.get("eos_relax") else 1))
        if cfg.get("rattle"):
            t += s * steps * 1.5
        if cfg.get("md") and k == 0:
            t += s * cfg.get("md_steps", 500) * 0.6
    return t


def _can_build(item, cfg):
    from .descriptors import guess_family
    fam = cfg.get("family", "auto")
    f = item.get("formula", "")
    if fam not in ("auto", "perovskite"):
        return False
    return cfg.get("build_perovskites", True) and guess_family(f) == "perovskite"


def flatten_atoms_info(prefix, at):
    from .mlip import density, space_group, standard_cell, vacuum_axis
    sg = space_group(at)
    # report the conventional standard cell (e.g. a = 5.43 A for Si, not the 3.84 A primitive cell);
    # keep the input cell for slabs so the vacuum direction stays recognisable
    std = at if vacuum_axis(at) is not None else standard_cell(at)
    a, b, c = std.cell.lengths()
    al, be, ga = std.cell.angles()
    return {f"{prefix}a": round(float(a), 4), f"{prefix}b": round(float(b), 4), f"{prefix}c": round(float(c), 4),
            f"{prefix}alpha": round(float(al), 2), f"{prefix}beta": round(float(be), 2), f"{prefix}gamma": round(float(ga), 2),
            f"{prefix}V_atom": round(float(at.get_volume() / len(at)), 4), f"{prefix}density": round(density(at), 4),
            f"{prefix}spacegroup": sg[0], f"{prefix}sg_number": sg[1]}


def process(item, cfg, log, prog, out_dir):
    from . import descriptors as D
    from . import lite_model as L
    from .applications import score
    from .mlip import (Cancelled, build_perovskite, dimensionality, eos, load_calc, md_test, rattle_test,
                       relax, space_group, standard_cell, vacuum_axis, TILT_SYSTEMS, MLIP_MODELS)
    row = {"name": item["name"], "kind": item["kind"], "status": "ok", "warnings": []}
    W = row["warnings"]
    atoms = item.get("atoms")
    if atoms is not None:
        row["formula"] = atoms.get_chemical_formula(mode="reduce", empirical=False)
        row["natoms"] = len(atoms)
        row["input_file"] = item.get("path")
    else:
        row["formula"] = item["formula"]
    formula = row["formula"]
    from pymatgen.core import Composition
    row["reduced_formula"] = Composition(formula).reduced_formula

    # ---------------- 1. Lite composition model --------------------------------------
    prog.stage(0.02, "composition model")
    pred = L.predict(row["reduced_formula"], log=log)
    gp = cfg.get("global_params", {})
    metal_cut, semi_max = gp.get("metal_cut", 0.1), gp.get("semi_max", 4.0)
    row.update({k: round(v, 3) for k, v in pred.items()})
    row["e_class"] = L.electronic_class(pred, metal_cut, semi_max)
    pm = pred["p_metal"]
    row["class_confidence"] = round(max(pm, 1 - pm), 3)
    if 0.35 < pm < 0.65:
        W.append("metal / non-metal call is uncertain (p_metal %.2f)" % pm)
        row["e_class_note"] = "uncertain"

    # ---------------- 2. descriptors -------------------------------------------------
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
    if row["family"] in ("perovskite",) or (fam == "auto" and D.guess_family(row["reduced_formula"]) == "perovskite"):
        row.update(D.perovskite_factors(row["reduced_formula"]))
    row.update(D.band_edges(row["reduced_formula"], row["gap_eV"]))
    row["SQ_efficiency_pct"] = round(100 * D.sq_efficiency(row["gap_eV"]), 2) if row["e_class"] != "Metal" else 0.0
    row["flags"] = D.element_flags(row["reduced_formula"])
    if row["flags"]["oxidation_states"] is None:
        W.append("no charge-balanced oxidation states found (intermetallic or unusual valence)")
    if any(e in row["flags"]["elements"] for e in "Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb".split()):
        W.append("contains open-4f lanthanide: band gaps and ML energies less reliable")

    # custom Model-Lab models
    for cm in cfg.get("custom_models", []):
        try:
            row[f"custom_{cm['name']}"] = _predict_custom(cm["path"], row["reduced_formula"])
        except Exception as e:
            W.append(f"custom model {cm.get('name')} failed: {e}")

    # ---------------- 3. MLIP structure calculations ---------------------------------
    models = cfg["models"]
    if models and atoms is None and _can_build(item, cfg):
        # build ABX3 perovskite(s) from the formula, optionally a polymorph search
        f = D.perovskite_factors(row["reduced_formula"])
        A, B = f.get("A_site"), f.get("B_site")
        X = [e for e in Composition(row["reduced_formula"]).as_dict() if e not in (A, B)]
        if A and B and X:
            pats = cfg.get("polymorphs") or ["Pnma"]
            calc = load_calc(models[0], cfg["device"], cfg["dtype"])
            poly = {}
            for k, pat in enumerate(pats):
                at0 = build_perovskite(A, B, X[0], pat)
                r = relax(at0, calc, fmax=max(cfg["fmax"], 0.02), steps=cfg["steps"], optimizer=cfg["optimizer"],
                          keep_symmetry=True, control=CONTROL,
                          callback=_cb(prog, k / len(pats) * 0.4, 0.4 / len(pats), f"polymorph {pat}"),
                          label=f"{pat}")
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
        else:
            W.append("could not assign A/B sites; structure not built")
    elif models and atoms is None:
        W.append("formula-only input: MLIP stage skipped (give a structure file for heavy calculations)")

    if models and atoms is not None:
        vac = row.get("vacuum_axis") if cfg.get("auto_2d", True) else None
        if row["family"] in ("2d", "heterostructure") and vac is None:
            W.append("2D family chosen but no vacuum gap found: relaxing as bulk")
        per_model = {}
        nmod = len(models)
        for k, m in enumerate(models):
            base = 0.4 + 0.55 * k / nmod if row.get("best_polymorph") else 0.05 + 0.9 * k / nmod
            span = (0.55 if row.get("best_polymorph") else 0.9) / nmod
            log(f"  {row['name']}: {MLIP_MODELS[m]['label']} relaxation ({len(atoms)} atoms)")
            calc = load_calc(m, cfg["device"], cfg["dtype"])
            r = relax(atoms, calc, fmax=cfg["fmax"], steps=cfg["steps"], optimizer=cfg["optimizer"],
                      keep_symmetry=cfg.get("keep_symmetry", True), relax_cell=cfg.get("relax_cell", True),
                      vacuum_ax=vac, control=CONTROL, callback=_cb(prog, base, span * 0.5, f"{m} relax"),
                      label=f"{m}")
            at = r["atoms"]
            res = {"E_atom": round(r["energy"] / len(at), 5), "converged": r["converged"], "steps": r["steps"],
                   "fmax": round(r["fmax"], 5), "pressure_GPa": round(r["pressure_GPa"], 3),
                   "relax_time_s": round(r["time_s"], 2)}
            res.update(flatten_atoms_info("", at))
            if not r["converged"]:
                W.append(f"{m}: relaxation not converged in {cfg['steps']} steps (fmax {r['fmax']:.3f} eV/A)")
            if cfg.get("eos") and vac is None:
                prog.stage(base + span * 0.55, f"{m} E-V curve")
                e = eos(at, calc, n=cfg.get("eos_points", 7), strain=cfg.get("eos_strain", 0.06),
                        relax_ions=cfg.get("eos_relax", False), control=CONTROL,
                        callback=_cb(prog, base + span * 0.55, span * 0.15, f"{m} E-V curve"))
                res["B_GPa"] = round(e["B_GPa"], 2) if e.get("B_GPa") is not None else None
                res["eos_points"] = e.get("eos_points")
                if res["B_GPa"] is not None and res["B_GPa"] <= 0:
                    W.append(f"{m}: negative bulk modulus - mechanically unstable")
            if cfg.get("rattle"):
                rt = rattle_test(at, calc, fmax=max(cfg["fmax"], 0.02), steps=cfg["steps"], vacuum_ax=vac,
                                 control=CONTROL, callback=_cb(prog, base + span * 0.7, span * 0.2, f"{m} stability test"))
                ra = rt.pop("rattle_atoms")
                res.update(rt)
                if not rt["rattle_stable"]:
                    W.append(f"{m}: symmetry broke on shaking ({rt['rattle_sg_before']} -> {rt['rattle_sg_after']}, "
                             f"dE {rt['rattle_dE_meV_atom']:.1f} meV/atom) - a lower-symmetry structure is preferred")
                    _write_struct(ra, out_dir, row["name"], f"{m}_unconstrained")
            if cfg.get("md") and k == 0:
                md = md_test(at, calc, T=cfg.get("md_T", 300), steps=cfg.get("md_steps", 500), control=CONTROL,
                             callback=_cb(prog, base + span * 0.9, span * 0.1, f"{m} MD"))
                res.update(md)
                if not md["md_stable"]:
                    W.append(f"MD at {md['md_T_K']} K: large atomic displacement (RMSD {md['md_rmsd_A']:.2f} A)")
            res["cif"] = _write_struct(at, out_dir, row["name"], m)
            per_model[m] = res
        row["mlip"] = per_model
        # headline values from the first (or only) model; spread across models as uncertainty
        first = per_model[models[0]]
        for key in ("E_atom", "a", "b", "c", "alpha", "beta", "gamma", "V_atom", "density", "spacegroup",
                    "sg_number", "B_GPa", "converged", "fmax", "pressure_GPa", "rattle_stable", "md_stable", "cif"):
            if key in first:
                row[key] = first[key]
        if nmod > 1:
            import numpy as np
            vols = [v["V_atom"] for v in per_model.values()]
            row["V_spread_pct"] = round(100 * (max(vols) - min(vols)) / np.mean(vols), 2)
            Bs = [v.get("B_GPa") for v in per_model.values() if v.get("B_GPa")]
            if len(Bs) > 1:
                row["B_spread_GPa"] = round(max(Bs) - min(Bs), 1)
            sgs = {v["spacegroup"] for v in per_model.values()}
            row["models_agree_sg"] = len(sgs) == 1
            if row["V_spread_pct"] > 3:
                W.append(f"models disagree on volume by {row['V_spread_pct']} % - treat structure with caution")
        sg_in = space_group(item["atoms"])[0] if item.get("atoms") is not None else None
        if sg_in and sg_in != row.get("spacegroup") and cfg.get("keep_symmetry", True):
            W.append(f"space group changed {sg_in} -> {row.get('spacegroup')} (symprec 0.01)")
        row["input_spacegroup"] = sg_in

    # ---------------- 4. stability + application scores -----------------------------
    row["stability_score"] = stability_score(row)
    apps = cfg.get("applications") or ["classify"]
    row["scores"] = {}
    for a in apps:
        s, why = score(a, row, cfg.get("app_params", {}).get(a, {}), gp)
        row["scores"][a] = {"score": s, "why": why}
    row["score"] = row["scores"][apps[0]]["score"]
    prog.stage(1.0, "done")
    return row


def stability_score(row):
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


def _cb(prog, base, span, stage):
    def f(label, step, fmax, energy):
        frac = min(0.95, step / EXPECTED_STEPS) if label != "eos" else step / 7
        prog.stage(base + span * frac, stage, step=step, fmax=round(fmax, 5), energy=round(energy, 5), label=label)
        emit("opt", label=label, stage=stage, step=step, fmax=fmax, energy=energy)
    return f


def _safe(name):
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in name)[:120]


def _write_struct(at, out_dir, name, tag):
    from ase.io import write
    d = out_dir / "structures"
    d.mkdir(exist_ok=True)
    p = d / f"{_safe(name)}__{tag}.cif"
    try:
        write(str(p), at)
        return str(p.relative_to(out_dir))
    except Exception:
        return None


def _predict_custom(path, formula):
    import joblib
    from .features import featurize
    m = joblib.load(path)
    x = featurize(formula).reshape(1, -1)
    if m["task"] == "classification":
        return str(m["model"].predict(x)[0])
    return round(float(m["model"].predict(x)[0]), 4)


CSV_COLS = ["rank", "name", "formula", "reduced_formula", "status", "score", "e_class", "e_class_note", "gap_eV",
            "gap_std_eV", "p_metal", "class_confidence", "family_label", "dimensionality", "spacegroup",
            "input_spacegroup", "natoms", "a", "b", "c", "alpha", "beta", "gamma", "V_atom", "density", "E_atom",
            "B_GPa", "converged", "fmax", "pressure_GPa", "rattle_stable", "md_stable", "V_spread_pct",
            "tolerance_t", "octahedral_mu", "bartel_tau", "perovskite_prob_tau", "best_polymorph",
            "CBM_vac_eV", "VBM_vac_eV", "SQ_efficiency_pct", "stability_score", "warnings", "cif", "input_file"]


def _csv_row(r):
    out = {}
    for c in CSV_COLS:
        v = r.get(c)
        if isinstance(v, list):
            v = " | ".join(map(str, v))
        out[c] = v
    for a, s in (r.get("scores") or {}).items():
        out[f"score_{a}"] = s["score"]
    for k, v in r.items():
        if k.startswith("custom_"):
            out[k] = v
    return out


def run(run_dir: Path):
    global CONTROL
    run_dir = Path(run_dir)
    cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    log = RunLog(run_dir)
    CONTROL = Control(run_dir)
    from .mlip import Cancelled, TIERS
    emit("state", state="starting")
    threads = int(cfg.get("threads") or 0) or os.cpu_count()
    try:
        import torch
        torch.set_num_threads(threads)
    except Exception:
        pass
    os.environ["OMP_NUM_THREADS"] = str(threads)
    tier = TIERS[cfg.get("tier", "lite")]
    cfg.setdefault("models", tier["models"])
    for k in ("fmax", "steps", "eos", "rattle", "md"):
        cfg.setdefault(k, tier[k])
    cfg.setdefault("device", "cpu"); cfg.setdefault("dtype", "float64"); cfg.setdefault("optimizer", "BFGS")
    log(f"MatScreen worker started - tier '{tier['label']}', models: {', '.join(cfg['models']) or 'none'}, "
        f"{threads} CPU threads, device {cfg['device']}")

    from . import inputs
    items = inputs.collect(cfg, log=log)
    if not items:
        log("no input items found - check the input path / pattern", "error")
        emit("done", status="failed", n=0)
        return
    log(f"{len(items)} items to screen")
    # load structures up front (fast) so the cost estimate knows the atom counts
    est, bad = [], 0
    for it in items:
        n = 40
        if it["kind"] == "structure":
            try:
                it["atoms"] = inputs.read_structure(Path(it["path"]))
                n = len(it["atoms"])
            except Exception as e:
                it["read_error"] = str(e)
                bad += 1
        est.append(estimate_seconds(it, cfg, n))
    prog = Progress(est)
    emit("plan", n_items=len(items), est_total_s=round(sum(est), 1), names=[i["name"] for i in items][:5000])
    log(f"first time estimate: {fmt_s(sum(est))} (refined while running)")

    from . import lite_model
    prog.stage(0.0, "loading Lite model", force=True)
    lite_model.load(log=log)
    if cfg["models"]:
        from .mlip import load_calc, MLIP_MODELS, model_cached
        for m in cfg["models"]:
            if not model_cached(m):
                log(f"model {MLIP_MODELS[m]['label']} is not on disk yet - downloading (needs internet)", "warn")
            prog.stage(0.0, f"loading {MLIP_MODELS[m]['label']}", force=True)
            load_calc(m, cfg["device"], cfg["dtype"])

    rows = []
    csv_path = run_dir / "results_partial.csv"
    status = "completed"
    for i, it in enumerate(items):
        prog.start_item(i)
        emit("item", index=i, name=it["name"], n_items=len(items))
        t0 = time.time()
        try:
            if it.get("read_error"):
                raise ValueError(it["read_error"])
            row = process(it, cfg, log, prog, run_dir)
        except Cancelled:
            status = "cancelled"
            log("run cancelled by user", "warn")
            break
        except Exception as e:
            log.error(it["name"], f"{type(e).__name__}: {e}", traceback.format_exc())
            row = {"name": it["name"], "status": "error", "error": f"{type(e).__name__}: {e}",
                   "formula": it.get("formula"), "warnings": []}
        row["time_s"] = round(time.time() - t0, 2)
        row["index"] = i
        rows.append(row)
        _append_csv(csv_path, _csv_row(row))
        prog.finish_item()
        emit("result", row=_slim(row))
        cls = row.get("e_class", "-")
        log(f"[{i + 1}/{len(items)}] {row['name']}: {cls}, gap {row.get('gap_eV', '-')} eV"
            + (f", score {row['score']}" if row.get("score") is not None else "")
            + (f", {row.get('spacegroup')}" if row.get("spacegroup") else "") + f"  ({row['time_s']} s)")
        if CONTROL.stopped:
            status = "cancelled"
            break

    finalize(run_dir, cfg, rows, status, log)


def _slim(row):
    r = dict(row)
    if "mlip" in r:
        r["mlip"] = {m: {k: v for k, v in d.items() if k != "eos_points"} for m, d in r["mlip"].items()}
    return r


def _append_csv(path, d):
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(d.keys()), extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(d)


def finalize(run_dir, cfg, rows, status, log):
    ok = [r for r in rows if r.get("status") == "ok"]
    key = lambda r: (-(r.get("score") if r.get("score") is not None else -1), r.get("name"))
    ok.sort(key=key)
    for k, r in enumerate(ok):
        r["rank"] = k + 1
    allrows = ok + [r for r in rows if r.get("status") != "ok"]
    # results.csv (all columns, ranked)
    cols = []
    flat = [_csv_row(r) for r in allrows]
    for d in flat:
        for c in d:
            if c not in cols:
                cols.append(c)
    with open(run_dir / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(flat)
    (run_dir / "results.json").write_text(json.dumps({"config": cfg, "status": status, "results": allrows},
                                                     indent=1, default=_json_default), encoding="utf-8")
    # VASP-ready candidates
    try:
        topn = int(cfg.get("export_top", 5))
        if topn and any(r.get("cif") for r in ok):
            from ase.io import read, write
            d = run_dir / "vasp_candidates"
            d.mkdir(exist_ok=True)
            for r in [r for r in ok if r.get("cif")][:topn]:
                at = read(str(run_dir / r["cif"]))
                sub = d / f"{r['rank']:02d}_{_safe(r['name'])}"
                sub.mkdir(exist_ok=True)
                write(str(sub / "POSCAR"), at, format="vasp", direct=True, sort=True)
                (sub / "README.txt").write_text(
                    f"{r['name']}  rank {r['rank']}  score {r.get('score')}\n"
                    f"ML-relaxed structure ({r.get('spacegroup')}). Starting point for DFT - re-relax with VASP.\n",
                    encoding="utf-8")
    except Exception as e:
        log(f"VASP export failed: {e}", "warn")
    try:
        from .report import write_report
        write_report(run_dir, cfg, allrows, status)
    except Exception as e:
        log(f"HTML report failed: {e}", "warn")
    try:
        (run_dir / "results_partial.csv").unlink()
    except Exception:
        pass
    n_err = sum(1 for r in rows if r.get("status") == "error")
    log(f"finished ({status}): {len(ok)} ok, {n_err} errors. Results in {run_dir}")
    emit("done", status=status, n=len(rows), n_ok=len(ok), n_err=n_err, run_dir=str(run_dir))


def fmt_s(s):
    s = int(s)
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60:02d} s"
    return f"{s // 3600} h {(s % 3600) // 60:02d} min"


# ============================================================================= other modes
def scan(cfg_path):
    from . import inputs
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    try:
        items = inputs.collect(cfg, log=lambda *a: None)
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return
    out = []
    for it in items[:400]:
        d = {"name": it["name"], "kind": it["kind"]}
        if it["kind"] == "structure":
            try:
                at = inputs.read_structure(Path(it["path"]))
                d["formula"] = at.get_chemical_formula(mode="reduce", empirical=False)
                d["natoms"] = len(at)
            except Exception as e:
                d["error"] = str(e)
        else:
            d["formula"] = it["formula"]
        try:
            from .descriptors import guess_family, FAMILIES
            from pymatgen.core import Composition
            d["family"] = FAMILIES[guess_family(Composition(d["formula"]).reduced_formula)]
        except Exception:
            pass
        out.append(d)
    print(json.dumps({"ok": True, "n": len(items), "items": out}))


def doctor():
    import importlib
    info = {"python": sys.version.split()[0], "executable": sys.executable, "platform": platform.platform(),
            "cpu_count": os.cpu_count(), "packages": {}}
    for p in ["numpy", "scipy", "pandas", "sklearn", "joblib", "ase", "pymatgen", "spglib", "torch", "mace", "psutil"]:
        try:
            m = importlib.import_module(p if p != "mace" else "mace")
            info["packages"][p] = getattr(m, "__version__", "installed")
        except Exception:
            info["packages"][p] = None
    try:
        import torch
        info["cuda"] = torch.cuda.is_available()
        info["gpu"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
        info["torch_threads"] = torch.get_num_threads()
    except Exception:
        info["cuda"] = False
    try:
        from .mlip import MLIP_MODELS, model_cached
        info["models"] = {k: {**v, "cached": model_cached(k)} for k, v in MLIP_MODELS.items()}
    except Exception as e:
        info["models_error"] = str(e)
    try:
        from .lite_model import model_card
        info["lite_card"] = model_card()
    except Exception as e:
        info["lite_card"] = None
    print(json.dumps(info, default=str))


def train_job(run_dir: Path):
    from .modellab import train_custom
    global CONTROL
    run_dir = Path(run_dir)
    cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    log = RunLog(run_dir)
    CONTROL = Control(run_dir)
    emit("state", state="starting")
    try:
        res = train_custom(cfg, log=log, emit=emit, control=CONTROL)
        (run_dir / "results.json").write_text(json.dumps(res, indent=1, default=_json_default), encoding="utf-8")
        emit("train_done", result=res)
        emit("done", status="completed", n=1, n_ok=1, n_err=0, run_dir=str(run_dir))
    except Exception as e:
        log.error("training", f"{type(e).__name__}: {e}", traceback.format_exc())
        emit("done", status="failed", n=0, n_ok=0, n_err=1, run_dir=str(run_dir))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "doctor"
    if mode == "run":
        try:
            run(Path(sys.argv[2]))
        except Exception as e:
            emit("log", level="error", msg=f"fatal: {type(e).__name__}: {e}")
            emit("error", item="worker", msg=f"{type(e).__name__}: {e}", tb=traceback.format_exc())
            emit("done", status="failed", n=0, n_ok=0, n_err=1)
            raise
    elif mode == "scan":
        scan(sys.argv[2])
    elif mode == "train":
        train_job(Path(sys.argv[2]))
    else:
        doctor()
