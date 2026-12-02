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

import json
import os
import platform
import sys
import time
import traceback
import warnings
from pathlib import Path

from .export import _append_csv, _csv_row, _json_default, _slim, finalize
from .pipeline import _process_item, estimate_seconds, process
from .progress import EXPECTED_STEPS, SPEED, Control, Progress, RunLog, fmt_s

warnings.filterwarnings("ignore")
os.environ.setdefault("PYTHONWARNINGS", "ignore")

_OUT = sys.stdout
CONTROL: Control | None = None


def emit(kind: str, **kw) -> None:
    """Emit a structured JSON event line prefixed with '@@EV ' to stdout."""
    kw["type"] = kind
    kw["t"] = time.time()
    try:
        _OUT.write("@@EV " + json.dumps(kw, default=_json_default) + "\n")
        _OUT.flush()
    except Exception:
        pass


def _collect_for_cfg(cfg: dict, log=print) -> tuple[list[dict], object]:
    from .sources import get_source

    src = cfg.get("source", "structures")
    if src in ("structures", "formulas", "generator", "local"):
        local = get_source("local")
        return local.collect(cfg, log=log), local
    source_mod = get_source(src)
    hits = source_mod.search(cfg)
    fetched = dict(source_mod.fetch([h["id"] for h in hits]))
    items = []
    for h in hits:
        meta = h.get("meta") or {}
        name = meta.get("name") or h["id"]
        at = fetched.get(name)
        items.append({"name": name, "kind": "structure", "atoms": at, "formula": h.get("formula")})
    return items, source_mod


def run(run_dir: Path) -> None:
    """Execute a screening run from `<run_dir>/config.json`."""
    global CONTROL
    run_dir = Path(run_dir)
    cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    log = RunLog(run_dir, emit_fn=emit)
    CONTROL = Control(run_dir, emit_fn=emit)
    try:
        from .catalog import TIERS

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
        from .mlip import resolve_run_device
        cfg["device"] = resolve_run_device(cfg.get("device", "auto"), log)
        cfg.setdefault("dtype", "float64")
        cfg.setdefault("optimizer", "BFGS")
        log(
            f"MatScreen worker started - tier '{tier['label']}', models: {', '.join(cfg['models']) or 'none'}, "
            f"{threads} CPU threads, device {cfg['device']}"
        )

        items, source_mod = _collect_for_cfg(cfg, log=log)
        if not items:
            log("no input items found - check the input path / pattern", "error")
            emit("done", status="failed", n=0)
            return
        log(f"{len(items)} items to screen")

        est = []
        for it in items:
            n = 40
            if it["kind"] == "structure":
                if it.get("atoms") is not None:
                    n = len(it["atoms"])
                else:
                    try:
                        it["atoms"] = source_mod.read_structure(Path(it["path"]))
                        n = len(it["atoms"])
                    except Exception as e:
                        it["read_error"] = str(e)
            est.append(estimate_seconds(it, cfg, n))
        prog = Progress(est, control=CONTROL, emit_fn=emit)
        emit("plan", n_items=len(items), est_total_s=round(sum(est), 1), names=[i["name"] for i in items][:5000])
        log(f"first time estimate: {fmt_s(sum(est))} (refined while running)")

        from . import lite_model

        prog.stage(0.0, "loading Lite model", force=True)
        lite_model.load(log=log)
        if cfg["models"]:
            from .models import all_models, load_calc, model_cached

            meta = all_models()
            for m in cfg["models"]:
                label = meta.get(m, {}).get("label", m)
                if not model_cached(m):
                    log(f"model {label} is not on disk yet - downloading (needs internet)", "warn")
                prog.stage(0.0, f"loading {label}", force=True)
                load_calc(m, cfg["device"], cfg["dtype"])

        rows = []
        csv_path = run_dir / "results_partial.csv"
        status = "completed"
        for i, it in enumerate(items):
            row, stopped = _process_item(i, it, len(items), cfg, log, prog, run_dir, control=CONTROL, emit_fn=emit)
            if row is None:
                status = "cancelled"
                break
            rows.append(row)
            _append_csv(csv_path, _csv_row(row))
            if stopped:
                status = "cancelled"
                break

        finalize(run_dir, cfg, rows, status, log, emit_fn=emit)
    finally:
        log.close()


def scan(cfg_path: str | Path) -> None:
    """Preview input items for the GUI before launching a full screening run."""
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    try:
        items, source_mod = _collect_for_cfg(cfg, log=lambda *a: None)
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return
    out = []
    for it in items[:400]:
        d = {"name": it["name"], "kind": it["kind"]}
        if it["kind"] == "structure":
            try:
                at = it.get("atoms") or source_mod.read_structure(Path(it["path"]))
                d["formula"] = at.get_chemical_formula(mode="reduce", empirical=False)
                d["natoms"] = len(at)
            except Exception as e:
                d["error"] = str(e)
        else:
            d["formula"] = it["formula"]
        try:
            from pymatgen.core import Composition
            from .descriptors import FAMILIES, guess_family

            d["family"] = FAMILIES[guess_family(Composition(d["formula"]).reduced_formula)]
        except Exception:
            pass
        out.append(d)
    print(json.dumps({"ok": True, "n": len(items), "items": out}))


def _probe_engine(py_path: str) -> dict:
    """Probe an engine Python executable for version and availability without crashing."""
    import shutil
    import subprocess

    if not py_path:
        return {"path": py_path, "available": False, "python": None, "error": "not configured"}
    if os.path.normcase(os.path.abspath(py_path)) == os.path.normcase(os.path.abspath(sys.executable)):
        return {"path": py_path, "available": True, "python": sys.version.split()[0], "current": True}
    if not Path(py_path).exists() and shutil.which(py_path) is None:
        return {"path": py_path, "available": False, "python": None, "error": "executable not found"}
    try:
        flags = 0x08000000 if os.name == "nt" else 0
        proc = subprocess.run(
            [py_path, "-X", "utf8", "-c", "import sys; print(sys.version.split()[0])"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=flags,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return {"path": py_path, "available": True, "python": proc.stdout.strip().splitlines()[-1], "current": False}
        err = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()[:300]
        return {"path": py_path, "available": False, "python": None, "error": err}
    except Exception as e:
        return {"path": py_path, "available": False, "python": None, "error": f"{type(e).__name__}: {e}"}


def doctor() -> None:
    """Print JSON environment, package, model-backend, plugin, and source diagnostics."""
    import importlib
    import shutil
    import subprocess

    info = {
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "packages": {},
    }
    for p in [
        "numpy", "scipy", "pandas", "sklearn", "joblib", "ase", "pymatgen", "spglib",
        "torch", "mace", "psutil", "cuequivariance_torch", "phonopy", "seekpath",
        "torch_dftd", "e3nn", "chgnet", "sevenn", "mattersim", "orb_models",
        "matgl", "alignn", "cgcnn", "crabnet", "hiphive", "phono3py",
        "BoltzTraP2", "pyprocar", "amset", "catkit", "fairchem",
        "nequip", "allegro", "deepmd", "hubbardml", "pymatgen.analysis.defects",
        "jarvis", "pet_mad",
    ]:
        try:
            m = importlib.import_module(p)
            info["packages"][p] = getattr(m, "__version__", "installed")
        except Exception:
            info["packages"][p] = None
    try:
        import torch

        info["cuda"] = torch.cuda.is_available()
        info["gpu"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
        if torch.cuda.is_available():
            info["cuda_vram_gb"] = round(torch.cuda.get_device_properties(0).total_memory / (1024 ** 3), 2)
        else:
            info["cuda_vram_gb"] = None
        info["cuequivariance"] = info["packages"].get("cuequivariance_torch") is not None
        info["torch_threads"] = torch.get_num_threads()
    except Exception:
        info["cuda"] = False
        info["cuda_vram_gb"] = None
        info["cuequivariance"] = False
    try:
        from .fetch import model_report

        info["models"] = model_report()
    except Exception as e:
        info["models_error"] = str(e)
    try:
        from .properties import list_plugins

        info["plugins"] = [p["id"] for p in list_plugins()]
    except Exception as e:
        info["plugins_error"] = str(e)
    try:
        from .sources import list_sources

        info["sources"] = [s["id"] for s in list_sources()]
    except Exception as e:
        info["sources_error"] = str(e)
    try:
        from .lite_model import model_card

        info["lite_card"] = model_card()
    except Exception:
        info["lite_card"] = None
    try:
        from .models import load_engines_config

        engines_cfg = load_engines_config()
        info["engines"] = {name: _probe_engine(py) for name, py in engines_cfg.items()}
        for name, eng in info["engines"].items():
            if name == "default" or not eng.get("available"):
                continue
            py_exe = eng["path"]
            missing = [k for k, v in info["packages"].items() if v is None]
            if missing:
                probe_code = (
                    "import importlib.metadata as im, importlib.util as iu, json, sys; "
                    "vers = {d.metadata['Name'].lower().replace('-', '_'): d.version for d in im.distributions() if d.metadata.get('Name')}; "
                    "alias = {'allegro': 'nequip_allegro', 'fairchem': 'fairchem_core'}; "
                    "print(json.dumps({p: vers.get(alias.get(p.split('.')[0], p.split('.')[0]).lower(), 'installed') for p in json.loads(sys.argv[1]) if iu.find_spec(p.split('.')[0]) is not None}))"
                )
                flags = 0x08000000 if sys.platform == "win32" else 0
                try:
                    proc = subprocess.run(
                        [py_exe, "-X", "utf8", "-c", probe_code, json.dumps(missing)],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=25,
                        creationflags=flags,
                    )
                    if proc.returncode == 0 and proc.stdout.strip():
                        found = json.loads(proc.stdout.strip().splitlines()[-1])
                        for k, ver in found.items():
                            info["packages"][k] = f"{name}:{ver}"
                except Exception as exc:
                    info[f"probe_err_{name}"] = f"{type(exc).__name__}: {exc}"
        if sys.platform == "win32" and shutil.which("wsl"):
            still_missing = [k for k, v in info["packages"].items() if v is None]
            wsl_cmd = (
                "if [ -x \"$HOME/dft-hpc/bin/python\" ]; then "
                "\"$HOME/dft-hpc/bin/python\" -c \"import importlib.metadata as im, json; "
                "vers = {d.metadata['Name'].lower().replace('-', '_'): d.version for d in im.distributions() if d.metadata.get('Name')}; "
                "print('PKGS:' + json.dumps(vers))\"; fi; "
                "for b in \"$HOME/alamode-env/bin/alm\" \"$HOME/dft-hpc/bin/wannier90.x\" \"$HOME/dft-hpc/bin/yambo\"; do "
                "if [ -x \"$b\" ]; then echo \"BIN:$b\"; fi; done"
            )
            try:
                wproc = subprocess.run(
                    ["wsl", "bash", "-c", wsl_cmd],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=15,
                    creationflags=0x08000000,
                )
                if wproc.returncode == 0:
                    hpc_bins: dict[str, str] = {}
                    for line in wproc.stdout.splitlines():
                        if line.startswith("PKGS:"):
                            wvers = json.loads(line[5:])
                            for k in still_missing:
                                wk = k.lower().replace("-", "_")
                                if wk in wvers:
                                    info["packages"][k] = f"wsl:{wvers[wk]}"
                        elif line.startswith("BIN:"):
                            bpath = line[4:].strip()
                            bname = bpath.rsplit("/", 1)[-1]
                            hpc_bins[bname] = f"wsl:{bpath}"
                    if hpc_bins:
                        info["hpc_binaries"] = hpc_bins
            except Exception:
                pass
    except Exception as e:
        info["engines_error"] = str(e)
    print(json.dumps(info, default=str))


def train_job(run_dir: Path) -> None:
    """Run a custom Model Lab training job from `<run_dir>/config.json`."""
    from .modellab import train_custom

    global CONTROL
    run_dir = Path(run_dir)
    cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    log = RunLog(run_dir, emit_fn=emit)
    CONTROL = Control(run_dir, emit_fn=emit)
    emit("state", state="starting")
    try:
        res = train_custom(cfg, log=log, emit=emit, control=CONTROL)
        (run_dir / "results.json").write_text(json.dumps(res, indent=1, default=_json_default), encoding="utf-8")
        emit("train_done", result=res)
        emit("done", status="completed", n=1, n_ok=1, n_err=0, run_dir=str(run_dir))
    except Exception as e:
        log.error("training", f"{type(e).__name__}: {e}", traceback.format_exc())
        emit("done", status="failed", n=0, n_ok=0, n_err=1, run_dir=str(run_dir))
    finally:
        log.close()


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
    elif mode == "fetch":
        from .fetch import fetch_main

        fetch_main(sys.argv[2], emit)
    else:
        doctor()
