"""
Build the PORTABLE MatScreen Studio: one folder that runs on a PC with nothing installed.

    MatScreen Studio/
      MatScreen Studio.exe   (Windows)  or  MatScreenStudio  (Linux)   <- the only thing to open
      README.txt
      runtime/               everything else, kept out of the way:
        engine/              private Python 3.12 + PyTorch (CUDA build: uses an NVIDIA GPU if present,
                             otherwise the CPU) + MACE + scikit-learn + pymatgen ...
        models/mace/         the basic MACE models (MIT licence), ready offline
        app/ or the exe's own support files

One build covers both: the user picks "Automatic / CPU only / NVIDIA GPU" on the New Screening page.
Other models are downloaded later from inside the app (Models page -> Download).

Usage (run with any Python 3.10+):
    python packaging/build_portable.py --zip
    python packaging/build_portable.py --lite       # smaller CPU-only PyTorch (no GPU support)
    python packaging/build_portable.py --app-only   # refresh the app part, keep runtime/engine and runtime/models

--base-python must be a *relocatable* CPython (python-build-standalone, e.g. what `uv python install 3.12`
puts under %APPDATA%\\uv\\python or ~/.local/share/uv/python). By default the newest uv-managed 3.12 is used.
The build downloads PyTorch and the science packages from PyPI / download.pytorch.org (pip cache is reused).
"""
from __future__ import annotations

import argparse
import os
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IS_WIN = os.name == "nt"
sys.path.insert(0, str(ROOT))
from matscreen import __version__  # noqa: E402
from matscreen.catalog import MLIP_MODELS  # noqa: E402

APP_NAME = "MatScreen Studio"
# basic models shipped inside the app (MIT licence, used by the Small / Medium / Heavy levels)
DEFAULT_MODELS = ["mace-mp-0-small", "mace-mp-0-medium", "mace-mpa-0-medium"]
TORCH_INDEX = {"lite": "https://download.pytorch.org/whl/cpu", "full": "https://download.pytorch.org/whl/cu128"}
EXTRA_SCIENCE = ["phonopy", "seekpath", "torch-dftd"]
GPU_EXTRAS = ["cuequivariance-torch", "cuequivariance-ops-torch-cu12"]
LINUX_GUI = ["pywebview[qt]"]          # Qt WebEngine window (self-contained wheels); browser fallback otherwise
KEEP_IN_RUNTIME = ("engine", "models")  # survive an --app-only refresh


def log(msg):
    print(f"[build] {msg}", flush=True)


def find_uv_python():
    roots = [Path(os.environ.get("APPDATA", "")) / "uv" / "python", Path.home() / ".local" / "share" / "uv" / "python"]
    cands = []
    for r in roots:
        if r.is_dir():
            cands += [p for p in r.glob("cpython-3.12*") if (p / ("python.exe" if IS_WIN else "bin/python3")).exists()]
    if not cands:
        sys.exit("No standalone Python 3.12 found. Install one with:  uv python install 3.12   (or pass --base-python)")
    return sorted(cands)[-1]


def engine_python(engine: Path) -> Path:
    return engine / "python.exe" if IS_WIN else engine / "bin" / "python3"


def run(cmd, **kw):
    log(" ".join(str(c) for c in cmd))
    subprocess.check_call([str(c) for c in cmd], **kw)


def _rm_readonly(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def rmtree(p: Path):
    shutil.rmtree(p, onerror=_rm_readonly)


def make_engine(base: Path, engine: Path, edition: str):
    log(f"copying standalone Python from {base}")
    shutil.copytree(base, engine, symlinks=not IS_WIN)
    # allow in-app installs of optional model packages (pip --user into ~/.matscreen/extras)
    for em in list(engine.glob("Lib/EXTERNALLY-MANAGED")) + list(engine.glob("lib/python3*/EXTERNALLY-MANAGED")):
        em.unlink()
    py = engine_python(engine)
    env = dict(os.environ, PYTHONNOUSERSITE="1", PIP_DISABLE_PIP_VERSION_CHECK="1")
    run([py, "-m", "ensurepip", "--upgrade"], env=env)
    run([py, "-m", "pip", "install", "--no-warn-script-location", "torch", "--index-url", TORCH_INDEX[edition]], env=env)
    tv = subprocess.check_output([str(py), "-c", "import torch; print(torch.__version__)"], text=True, env=env).strip()
    cons = engine.parent / "_constraints.txt"
    cons.write_text(f"torch=={tv}\n", encoding="utf-8")        # nothing may replace the chosen torch build
    pk = ["-r", str(ROOT / "requirements-engine.txt"), *EXTRA_SCIENCE]
    if edition == "full" and not IS_WIN:      # cuEquivariance kernels are published for Linux only
        pk += GPU_EXTRAS
    if not IS_WIN:
        pk += LINUX_GUI
    run([py, "-m", "pip", "install", "--no-warn-script-location", *pk, "-c", cons], env=env)
    cons.unlink()
    trim_engine(engine)
    verify_engine(engine)


def verify_engine(engine: Path):
    run([engine_python(engine), "-c",
         "import torch, mace, sklearn, pymatgen.core, ase, phonopy, scipy, pandas; "
         "print('engine OK, torch', torch.__version__, '| GPU support:', torch.backends.cuda.is_built())"],
        env=dict(os.environ, PYTHONNOUSERSITE="1"))


def _size(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink())


def trim_engine(engine: Path):
    """Drop what a user never needs: packages' unit-test suites and the stdlib test package, IDLE and
    turtle demos. Nothing that any import at run time uses."""
    before = _size(engine)
    lib = engine / "Lib" if IS_WIN else next(engine.glob("lib/python3.*"))
    site = lib / "site-packages"
    doomed = [lib / n for n in ("test", "idlelib", "turtledemo")]
    doomed += [p for p in site.rglob("tests") if p.is_dir()]
    for p in doomed:
        if p.exists():
            rmtree(p)
    log(f"trimmed engine: {before / 1e9:.2f} GB -> {_size(engine) / 1e9:.2f} GB")


def copy_models(models_out: Path, keys, extra_dir=None):
    dst = models_out / "mace"
    dst.mkdir(parents=True, exist_ok=True)
    src_dirs = ([Path(extra_dir)] if extra_dir else []) + [Path.home() / ".cache" / "mace", ROOT / "models_cache"]
    for k in keys:
        name = MLIP_MODELS[k]["cache"]
        src = next((d / name for d in src_dirs if (d / name).exists()), None)
        if not src:
            sys.exit(f"Model weights for {k} not found in {src_dirs}. Run one Small/Medium screening first.")
        shutil.copy2(src, dst / name)
        log(f"bundled model {k} ({src.stat().st_size / 1e6:.0f} MB)")


def windows_gui(out: Path, gui_python: str | None):
    """Build the .exe (PyInstaller puts its support files in runtime/) and copy it to the top of out/."""
    exe_dir = ROOT / "dist" / APP_NAME
    py = gui_python or sys.executable
    run([py, str(ROOT / "build_exe.py")], cwd=str(ROOT))
    for item in exe_dir.iterdir():
        dst = out / item.name
        if item.is_dir():
            shutil.copytree(item, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(item, dst)
    # build leftovers are not needed once copied
    rmtree(ROOT / "dist" / APP_NAME)
    if (ROOT / "build").is_dir():
        rmtree(ROOT / "build")


LINUX_LAUNCHER = """#!/usr/bin/env bash
# MatScreen Studio (portable). Double-click or run ./MatScreenStudio
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
export MATSCREEN_HOME="$HERE"
export PYTHONPATH="$HERE/runtime/app${PYTHONPATH:+:$PYTHONPATH}"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
cd "$HERE/runtime/app"
exec "$HERE/runtime/engine/bin/python3" -X utf8 -m matscreen.app "$@"
"""


def linux_gui(out: Path):
    app = out / "runtime" / "app"
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(ROOT / "matscreen", app / "matscreen", ignore=skip)
    shutil.copytree(ROOT / "examples", app / "examples", ignore=skip)
    for icon in ("matscreen.png", "icon.png"):
        if (ROOT / "assets" / icon).exists():
            shutil.copy2(ROOT / "assets" / icon, app / "matscreen.png")
            break
    lp = out / "MatScreenStudio"
    lp.write_text(LINUX_LAUNCHER, encoding="utf-8", newline="\n")
    lp.chmod(0o755)


README = """MatScreen Studio {ver} for {plat}
==================================

START
  {start}
  Nothing to install. On first start a shortcut is added to your {menus}.

CPU OR GPU
  One download for every PC. On the New Screening page choose "Run on":
    Automatic   - uses an NVIDIA graphics card if this PC has one, otherwise the processor (default)
    CPU only    - always the processor
    NVIDIA GPU  - greyed out when no NVIDIA card is found
  GPU use needs an NVIDIA driver from 2025 or newer (version 570+).

INCLUDED, WORKS OFFLINE
  {models}.

MORE MODELS
  Open "Models" in the app and click "Download" next to any model (CHGNet, SevenNet, MatterSim,
  Orb, MACE-OMAT, MACE-MP-0 large ...). Each is downloaded once (internet needed), then works offline.

WHERE YOUR FILES GO
  Results:   Documents/MatScreen Runs   (change in Engine & Settings)
  Settings and downloaded models:  {settings}

The "runtime" folder holds the engine and models. Leave it next to the start file.
{extra}"""


def write_readme(out: Path, edition: str, models):
    extra = ""
    if not IS_WIN:
        extra = ("\nLINUX NOTES\n  Made for Ubuntu 22.04+ / Linux Mint 21+ (64-bit PC).\n"
                 "  If double-clicking opens a text editor, right-click MatScreenStudio -> Run as a Program.\n"
                 "  If no app window appears, the app opens in your web browser instead - that is normal.\n")
    if edition == "lite":
        extra += "\nLITE BUILD\n  This copy runs on the processor only (smaller download, no GPU support).\n"
    (out / "README.txt").write_text(README.format(
        ver=__version__, plat="Windows" if IS_WIN else "Linux",
        start="Double-click  'MatScreen Studio.exe'" if IS_WIN else "Double-click  MatScreenStudio  (or run ./MatScreenStudio)",
        menus="Desktop and Start menu" if IS_WIN else "applications menu (and Desktop)",
        models=", ".join(MLIP_MODELS[k]["label"] for k in models) + " and the composition-only Lite band-gap model",
        settings="%USERPROFILE%\\.matscreen" if IS_WIN else "~/.matscreen", extra=extra), encoding="utf-8")


def archive_name(out: Path, edition: str) -> Path:
    plat = "windows" if IS_WIN else "linux"
    tag = "-cpu-only" if edition == "lite" else ""
    return out.parent / f"MatScreenStudio-{__version__}-{plat}{tag}{'.zip' if IS_WIN else '.tar.gz'}"


def make_archive(out: Path, edition: str):
    dst = archive_name(out, edition)
    if dst.exists():
        dst.unlink()
    if IS_WIN:
        log(f"zipping -> {dst}")
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
            for p in sorted(out.rglob("*")):
                if p.is_file():
                    zf.write(p, arcname=str(Path(out.name) / p.relative_to(out)))
    else:
        run(["tar", "-czf", str(dst), "-C", str(out.parent), out.name])
    log(f"archive {dst} ({dst.stat().st_size / 1e9:.2f} GB)")


def clean_app_part(out: Path):
    """Remove everything except runtime/engine and runtime/models."""
    for item in list(out.iterdir()):
        if item.name == "runtime":
            for sub in list(item.iterdir()):
                if sub.name not in KEEP_IN_RUNTIME:
                    rmtree(sub) if sub.is_dir() else sub.unlink()
        else:
            rmtree(item) if item.is_dir() else item.unlink()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lite", action="store_true", help="CPU-only PyTorch (smaller, no GPU support)")
    ap.add_argument("--base-python", help="relocatable CPython 3.12 folder (default: newest uv-managed 3.12)")
    ap.add_argument("--out", default=str(ROOT / "release"), help="parent folder for the portable build")
    ap.add_argument("--models", default=",".join(DEFAULT_MODELS), help="MACE model keys to include")
    ap.add_argument("--models-dir", help="extra folder holding MACE weight files (default: ~/.cache/mace)")
    ap.add_argument("--gui-python", help="(Windows) Python with pyinstaller + pywebview used to build the .exe")
    ap.add_argument("--app-only", action="store_true",
                    help="refresh only the app part of an existing build (keeps runtime/engine and runtime/models)")
    ap.add_argument("--trim", action="store_true", help="(with --app-only) also trim an existing engine")
    ap.add_argument("--zip", action="store_true", help="also make a .zip (Windows) / .tar.gz (Linux)")
    a = ap.parse_args()

    edition = "lite" if a.lite else "full"
    out = Path(a.out) / (APP_NAME + (" (CPU only)" if a.lite else ""))
    models = [m.strip() for m in a.models.split(",") if m.strip()]
    runtime = out / "runtime"

    if a.app_only:
        if not (runtime / "engine").is_dir():
            sys.exit(f"--app-only needs an existing build at {out}")
        clean_app_part(out)
        if a.trim:
            trim_engine(runtime / "engine")
            verify_engine(runtime / "engine")
    else:
        if out.exists():
            log(f"removing old build {out}")
            rmtree(out)
        runtime.mkdir(parents=True)
        make_engine(Path(a.base_python) if a.base_python else find_uv_python(), runtime / "engine", edition)
        copy_models(runtime / "models", models, a.models_dir)
    windows_gui(out, a.gui_python) if IS_WIN else linux_gui(out)
    write_readme(out, edition, models)
    log(f"portable folder ready: {out}  ({_size(out) / 1e9:.2f} GB)")
    if a.zip:
        make_archive(out, edition)


if __name__ == "__main__":
    main()
