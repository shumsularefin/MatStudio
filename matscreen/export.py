"""Result serialization, CSV/JSON/VASP export, and HTML report generation."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .catalog import PLUGINS_META

CSV_COLS = [
    "rank", "name", "formula", "reduced_formula", "status", "score", "e_class", "e_class_note", "gap_eV",
    "gap_std_eV", "p_metal", "class_confidence", "family_label", "dimensionality", "spacegroup",
    "input_spacegroup", "natoms", "a", "b", "c", "alpha", "beta", "gamma", "V_atom", "density", "E_atom",
    "B_GPa", "converged", "fmax", "pressure_GPa", "rattle_stable", "md_stable", "V_spread_pct",
    "tolerance_t", "octahedral_mu", "bartel_tau", "perovskite_prob_tau", "best_polymorph",
    "CBM_vac_eV", "VBM_vac_eV", "SQ_efficiency_pct", "stability_score", "warnings", "cif", "input_file",
]

_STAGE0_PLUGINS = {"relax", "eos", "rattle", "md"}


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


def _safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in name)[:120]


def write_struct(at, out_dir: Path, name: str, tag: str) -> str | None:
    """Write an ASE Atoms structure as CIF inside `out_dir/structures`."""
    from ase.io import write

    d = Path(out_dir) / "structures"
    d.mkdir(exist_ok=True)
    p = d / f"{_safe(name)}__{tag}.cif"
    try:
        write(str(p), at)
        return str(p.relative_to(out_dir))
    except Exception:
        return None


_write_struct = write_struct


def _csv_row(r: dict) -> dict:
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
    for pid, meta in PLUGINS_META.items():
        if pid in _STAGE0_PLUGINS:
            continue
        for k in meta.get("outputs", {}):
            if k in r and k not in out:
                v = r[k]
                out[k] = " | ".join(map(str, v)) if isinstance(v, list) else v
    return out


def _slim(row: dict) -> dict:
    r = dict(row)
    if "mlip" in r:
        r["mlip"] = {m: {k: v for k, v in d.items() if k != "eos_points"} for m, d in r["mlip"].items()}
    return r


def _append_csv(path: Path, d: dict) -> None:
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(d.keys()), extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(d)


def export_vasp_candidates(run_dir: Path, cfg: dict, ok_rows: list[dict], log) -> None:
    """Export top-ranked relaxed candidates as VASP POSCAR folders."""
    try:
        topn = int(cfg.get("export_top", 5))
        if topn and any(r.get("cif") for r in ok_rows):
            from ase.io import read, write

            d = run_dir / "vasp_candidates"
            d.mkdir(exist_ok=True)
            for r in [r for r in ok_rows if r.get("cif")][:topn]:
                at = read(str(run_dir / r["cif"]))
                sub = d / f"{r['rank']:02d}_{_safe(r['name'])}"
                sub.mkdir(exist_ok=True)
                write(str(sub / "POSCAR"), at, format="vasp", direct=True, sort=True)
                (sub / "README.txt").write_text(
                    f"{r['name']}  rank {r['rank']}  score {r.get('score')}\n"
                    f"ML-relaxed structure ({r.get('spacegroup')}). Starting point for DFT - re-relax with VASP.\n",
                    encoding="utf-8",
                )
    except Exception as e:
        log(f"VASP export failed: {e}", "warn")


def finalize(run_dir: Path, cfg: dict, rows: list[dict], status: str, log, emit_fn=None) -> None:
    """Rank results, write CSV/JSON, export VASP candidates, write HTML report, and emit done."""
    if emit_fn is None:
        from .worker import emit as emit_fn

    run_dir = Path(run_dir)
    ok = [r for r in rows if r.get("status") == "ok"]
    ok.sort(key=lambda r: (-(r.get("score") if r.get("score") is not None else -1), r.get("name")))
    for k, r in enumerate(ok):
        r["rank"] = k + 1
    allrows = ok + [r for r in rows if r.get("status") != "ok"]

    cols: list[str] = []
    flat = [_csv_row(r) for r in allrows]
    for d in flat:
        for c in d:
            if c not in cols:
                cols.append(c)
    with open(run_dir / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(flat)
    (run_dir / "results.json").write_text(
        json.dumps({"config": cfg, "status": status, "results": allrows}, indent=1, default=_json_default),
        encoding="utf-8",
    )

    export_vasp_candidates(run_dir, cfg, ok, log)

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
    emit_fn("done", status=status, n=len(rows), n_ok=len(ok), n_err=n_err, run_dir=str(run_dir))
