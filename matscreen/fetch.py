"""Make an optional model usable: install its package if missing, then download its weights (Models page)."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def fetch_model(model_key: str, emit) -> None:
    """Make an optional model usable offline: install its Python package if missing, then download weights.

    Talks to the GUI with `@@EV` log/done events. Downloads go to each library's normal cache folder.
    """
    import importlib
    import importlib.util
    import site
    import subprocess

    from .catalog import model_package
    from .models import all_models, backend_for_model, model_cached

    def say(msg):
        emit("log", level="info", msg=msg)

    models = all_models()
    if model_key not in models:
        emit("done", status="failed", msg=f"Unknown model: {model_key}")
        return
    label = models[model_key].get("label", model_key)
    pk = model_package(model_key)
    if pk and importlib.util.find_spec(pk[0]) is None:
        say(f"Installing the {pk[1]} package for {label} (needs internet, can take a few minutes)...")
        in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
        cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", pk[1]]
        if not in_venv and os.environ.get("PYTHONUSERBASE"):
            cmd.insert(4, "--user")
        try:
            import torch  # never let an optional package swap the bundled PyTorch (CPU/GPU) for another build

            import tempfile

            cons = Path(tempfile.gettempdir()) / "matscreen_pip_constraints.txt"
            cons.write_text(f"torch=={torch.__version__}\n", encoding="utf-8")
            cmd += ["-c", str(cons)]
        except Exception:
            pass
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace")
        tail = []
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            tail = (tail + [line])[-8:]
            if line.startswith(("Collecting", "Downloading", "Installing", "Successfully")):
                say(line[:160])
        if proc.wait() != 0:
            emit("done", status="failed", msg=f"Could not install {pk[1]}: " + (tail[-1] if tail else "pip failed"))
            return
        importlib.invalidate_caches()
        try:
            site.addsitedir(site.getusersitepackages())
        except Exception:
            pass
    say(f"Downloading the {label} weights (first time only)...")
    try:
        backend_for_model(model_key).load_calc(model_key, device="cpu", dtype="float32")
    except Exception as e:
        note = pk[2] if pk else ""
        emit("done", status="failed", msg=f"{type(e).__name__}: {str(e)[:300]}" + (f" — {note}" if note else ""))
        return
    ok = model_cached(model_key)
    emit("done", status="completed", msg=f"{label} is ready" + ("" if ok else " (loaded; cache location not recognised)"))


def model_report() -> dict:
    """Every model of every backend with: on disk?, shipped with the app?, package installed?"""
    import importlib.util

    from .catalog import model_package
    from .mlip import model_bundled
    from .models import all_models, model_cached

    out = {}
    for k, v in all_models().items():
        pk = model_package(k)
        out[k] = {**v, "cached": model_cached(k),
                  "bundled": k.startswith("mace-") and model_bundled(k),
                  "pip": pk[1] if pk else None, "note": pk[2] if pk else "",
                  "pkg_ok": (importlib.util.find_spec(pk[0]) is not None) if pk else True}
    return out


def fetch_main(model_key: str, emit) -> None:
    """`worker fetch <model>` entry point: never exits without a final `done` event."""
    try:
        fetch_model(model_key, emit)
    except Exception as e:
        emit("done", status="failed", msg=f"{type(e).__name__}: {e}")
