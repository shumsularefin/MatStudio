"""Auto-discovering registry for MLIP model backends (§2.2)."""
from __future__ import annotations

import importlib
import json
import os
import pkgutil
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType

_BACKENDS: dict[str, ModuleType] = {}
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class EngineError(RuntimeError):
    """Raised when a model's configured Python engine is missing or fails."""


def _discover(refresh: bool = False) -> dict[str, ModuleType]:
    if _BACKENDS and not refresh:
        return _BACKENDS
    found: dict[str, ModuleType] = {}
    names = {m.name for m in pkgutil.iter_modules(__path__) if not m.name.startswith("_")}
    for p in Path(__file__).parent.glob("*.py"):
        if not p.name.startswith("_"):
            names.add(p.stem)
    for name in sorted(names):
        mod = importlib.import_module(f"{__name__}.{name}")
        meta = getattr(mod, "BACKEND", None)
        if (
            isinstance(meta, dict)
            and meta.get("id")
            and callable(getattr(mod, "load_calc", None))
            and callable(getattr(mod, "capabilities", None))
        ):
            found[meta["id"]] = mod
    _BACKENDS.clear()
    _BACKENDS.update(found)
    return _BACKENDS


def list_backends(refresh: bool = False) -> list[dict]:
    """Return metadata dicts for all discovered model backends."""
    reg = _discover(refresh=refresh)
    return [reg[bid].BACKEND for bid in sorted(reg)]


def get_backend(backend_id: str) -> ModuleType:
    """Return the backend module for `backend_id`."""
    reg = _discover()
    if backend_id not in reg:
        raise KeyError(f"Unknown model backend: {backend_id!r}")
    return reg[backend_id]


def backend_for_model(model_key: str) -> ModuleType:
    """Return the backend module responsible for `model_key`."""
    reg = _discover()
    for mod in reg.values():
        if model_key in (mod.BACKEND.get("models") or {}):
            return mod
    raise KeyError(f"Unknown model key: {model_key!r}")


def all_models(refresh: bool = False) -> dict[str, dict]:
    """Return merged metadata for all models across discovered backends."""
    reg = _discover(refresh=refresh)
    out: dict[str, dict] = {}
    for mod in reg.values():
        meta = mod.BACKEND
        for key, info in (meta.get("models") or {}).items():
            out[key] = {**info, "backend": meta["id"], "engine": info.get("engine") or meta.get("engine", "default")}
    return out


def _settings_path() -> Path:
    return Path.home() / ".matscreen" / "settings.json"


def load_engines_config(settings_path: Path | None = None) -> dict[str, str]:
    """Load `{engine_name: python_path}` from settings.json, ensuring `'default'` exists."""
    p = settings_path or _settings_path()
    data: dict = {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        pass
    if settings_path is None and os.environ.get("MATSCREEN_ENGINES"):
        # set by the GUI for the engine it launched (authoritative, e.g. in the portable edition)
        try:
            env_engines = json.loads(os.environ["MATSCREEN_ENGINES"])
            if isinstance(env_engines, dict) and env_engines:
                data["engines"] = env_engines
        except Exception:
            pass
    raw = data.get("engines")
    engines: dict[str, str] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(k, str) and isinstance(v, str) and v.strip():
                engines[k] = v.strip()
    if not engines.get("default"):
        fallback = data.get("engine_python")
        engines["default"] = str(fallback).strip() if isinstance(fallback, str) and fallback.strip() else sys.executable
    if not engines.get("py312"):
        for cand in (
            Path.home() / "py312-engine" / "Scripts" / "python.exe",
            Path.home() / "py312-engine" / "bin" / "python",
        ):
            if cand.is_file():
                engines["py312"] = str(cand)
                break
    return engines


def _same_python(path_a: str, path_b: str) -> bool:
    return os.path.normcase(os.path.abspath(path_a)) == os.path.normcase(os.path.abspath(path_b))


def engine_for(model_key: str, engines_cfg: dict[str, str] | None = None) -> str:
    """Resolve the Python executable path configured for `model_key`'s backend engine."""
    mod = backend_for_model(model_key)
    info = (mod.BACKEND.get("models") or {}).get(model_key) or {}
    tag = str(info.get("engine") or mod.BACKEND.get("engine") or "default")
    cfg = load_engines_config() if engines_cfg is None else dict(engines_cfg)
    py = cfg.get(tag)
    if py:
        return str(py)
    if tag == "default":
        return sys.executable
    raise EngineError(f"Engine {tag!r} required by model {model_key!r} is not configured in settings.engines.")


def load_calc(model_key: str, device: str = "cpu", dtype: str = "float64", engines_cfg: dict[str, str] | None = None):
    """Load an ASE calculator in-process when `model_key` uses the current/default engine."""
    mod = backend_for_model(model_key)
    info = (mod.BACKEND.get("models") or {}).get(model_key) or {}
    tag = str(info.get("engine") or mod.BACKEND.get("engine") or "default")
    if tag != "default":
        py = engine_for(model_key, engines_cfg=engines_cfg)
        if not _same_python(py, sys.executable):
            raise EngineError(
                f"Model {model_key!r} requires engine {tag!r} ({py}), not current Python ({sys.executable}). "
                "Use run_in_engine() for cross-engine execution."
            )
    return mod.load_calc(model_key, device, dtype)


def run_in_engine(
    model_key: str,
    atoms,
    device: str = "cpu",
    dtype: str = "float64",
    engines_cfg: dict[str, str] | None = None,
    timeout: int = 300,
) -> tuple[object, dict]:
    """Evaluate `atoms` with `model_key` in its configured engine via subprocess + extxyz."""
    from ase.io import read as ase_read
    from ase.io import write as ase_write

    py = engine_for(model_key, engines_cfg=engines_cfg)
    if not Path(py).exists() and shutil.which(py) is None:
        raise EngineError(f"Python executable for model {model_key!r} does not exist: {py}")

    root = Path(__file__).resolve().parent.parent.parent
    env = os.environ.copy()
    env["PYTHONPATH"] = str(root) + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    with tempfile.TemporaryDirectory(prefix="ms_eng_") as tmp:
        tmp_dir = Path(tmp)
        in_xyz = tmp_dir / "in.extxyz"
        out_xyz = tmp_dir / "out.extxyz"
        out_json = tmp_dir / "out.json"
        ase_write(str(in_xyz), atoms, format="extxyz")
        cmd = [
            py,
            "-X",
            "utf8",
            "-c",
            "import sys; from matscreen.models import _subprocess_main; _subprocess_main(sys.argv[1:])",
            model_key,
            str(in_xyz),
            str(out_xyz),
            str(out_json),
            device,
            dtype,
        ]
        proc = subprocess.run(
            cmd,
            cwd=str(root),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=_NO_WINDOW,
        )
        if proc.returncode != 0 or not out_json.exists() or not out_xyz.exists():
            tail = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()[-1500:]
            raise EngineError(f"Cross-engine call for {model_key!r} failed ({py}): {tail}")
        result = json.loads(out_json.read_text(encoding="utf-8"))
        out_atoms = ase_read(str(out_xyz), format="extxyz")
        return out_atoms, result


def _subprocess_main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    model_key, in_xyz, out_xyz, out_json, device, dtype = args[:6]
    from ase.io import read as ase_read
    from ase.io import write as ase_write

    atoms = ase_read(in_xyz, format="extxyz")
    calc = backend_for_model(model_key).load_calc(model_key, device, dtype)
    atoms.calc = calc
    caps = capabilities(model_key)
    res: dict = {"model": model_key}
    if "energy" in caps:
        res["energy"] = float(atoms.get_potential_energy())
    if "forces" in caps:
        res["forces"] = atoms.get_forces().tolist()
    if "stress" in caps:
        try:
            res["stress"] = atoms.get_stress().tolist()
        except Exception:
            pass
    ase_write(out_xyz, atoms, format="extxyz")
    Path(out_json).write_text(json.dumps(res), encoding="utf-8")


def capabilities(model_key: str) -> set[str]:
    """Return supported capabilities for `model_key`."""
    return set(backend_for_model(model_key).capabilities(model_key))


def model_cached(model_key: str) -> bool:
    """Return True if `model_key` weights are cached locally."""
    mod = backend_for_model(model_key)
    fn = getattr(mod, "model_cached", None)
    return bool(fn(model_key)) if callable(fn) else False
