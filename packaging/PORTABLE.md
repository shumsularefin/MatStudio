# Portable build (nothing to install)

`packaging/build_portable.py` makes one folder that runs on a computer with nothing installed:

```
MatScreen Studio/
  MatScreen Studio.exe   (Windows)  /  MatScreenStudio  (Linux)   <- the only thing to open
  README.txt
  runtime/               engine/  models/  and the app's own files
```

| Inside `runtime/` | What it holds |
|---|---|
| `engine/` | a private Python 3.12 with PyTorch (CUDA 12.8 build), MACE, scikit-learn, pymatgen, ASE, phonopy |
| `models/mace/` | MACE-MP-0 small, MACE-MP-0 medium, MACE-MPA-0 medium (MIT licence) |

On first start the app adds a shortcut to the Desktop and Start menu (Windows) or the applications
menu and Desktop (Linux). It does this once per folder location, so a deleted shortcut stays deleted.

## One build for CPU and GPU

The PyTorch inside is the CUDA build, which also runs on PCs without an NVIDIA card. The user picks
**Run on: Automatic / CPU only / NVIDIA GPU** on the New Screening page (remembered in `settings.json`).
"NVIDIA GPU" is greyed out when no card is found, and a run that asks for the GPU on a PC without one
continues on the CPU with a warning (`mlip.resolve_run_device`). `--lite` builds a smaller CPU-only copy.

Every other model (CHGNet, SevenNet, MatterSim, Orb, UMA, PET-MAD, GRACE, MACE-OMAT, MACE-MP-0 large…)
has a **Download** button on the Models page. The app installs that model's package (if needed) and
downloads its weights once; after that it works offline. Downloaded packages go to
`~/.matscreen/extras` and weights to each library's normal cache, so the app folder can stay read-only.

## Build

The base Python must be relocatable (python-build-standalone). `uv python install 3.12` gives one.

```powershell
# Windows (needs a Python with pyinstaller + pywebview for the .exe, e.g. mlip-env)
python packaging/build_portable.py --gui-python $env:USERPROFILE\mlip-env\Scripts\python.exe --zip
```

```bash
# Linux (Ubuntu / Mint, or WSL2). One build runs on Ubuntu 22.04+ and Linux Mint 21+.
python3 packaging/build_portable.py --zip          # -> .tar.gz
```

Output: `release/MatScreen Studio/` plus `release/MatScreenStudio-<version>-<windows|linux>.zip|.tar.gz`.
`--app-only` refreshes everything except `runtime/engine` and `runtime/models` (add `--trim` to also
strip test suites from an existing engine). The build removes package test suites and the stdlib
`test`/`idlelib`/`turtledemo` folders, and clears the PyInstaller `build/` and `dist/` leftovers.

## How the app finds its parts

* `PORTABLE_ROOT` = the folder of the .exe, or `$MATSCREEN_HOME` (set by the Linux launcher).
* `runtime/engine/python.exe` or `runtime/engine/bin/python3` (older builds: `engine/` at the top) is
  used automatically unless the user picked another engine in Engine & Settings.
* `runtime/models/` is passed to the engine as `MATSCREEN_MODELS_DIR`; MACE looks in `models/mace/` first.
* The app uses the same local port each launch (47615, with a fallback to a free port), and the
  "tour seen" flag is saved in `settings.json`, so the welcome tour no longer reopens on every start.
