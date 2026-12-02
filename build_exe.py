"""
Builds dist/MatScreen Studio/MatScreen Studio.exe with PyInstaller.

The .exe holds the user interface (small, ~40 MB). The heavy maths (PyTorch,
MACE, scikit-learn, pymatgen) runs in an "engine" Python environment that the
exe finds automatically (%USERPROFILE%\\mlip-env, or one you pick in
Settings), or that setup_engine.ps1 creates on a new PC. This keeps the exe
small and lets you update the ML packages without rebuilding.

Run:   <python with pyinstaller, pywebview, psutil> build_exe.py
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEP = ";" if sys.platform == "win32" else ":"

EXCLUDE = ["torch", "numpy", "scipy", "pandas", "sklearn", "matplotlib", "ase", "pymatgen", "spglib", "mace",
           "e3nn", "IPython", "PIL", "tkinter.test", "sympy", "h5py", "plotly", "networkx", "pytest"]

# the package source is shipped as data (engine_src) so the engine Python can import it
stage = ROOT / "build" / "engine_src"
if stage.exists():
    shutil.rmtree(stage)
shutil.copytree(ROOT / "matscreen", stage / "matscreen", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
shutil.copytree(ROOT / "examples", stage / "examples", ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy(ROOT / "setup_engine.ps1", stage / "setup_engine.ps1")
if (ROOT / "setup_engine.sh").exists():
    shutil.copy(ROOT / "setup_engine.sh", stage / "setup_engine.sh")
shutil.copy(ROOT / "requirements-engine.txt", stage / "requirements-engine.txt")
if "--offline" in sys.argv[1:]:
    mace_cache = Path.home() / ".cache" / "mace"
    if mace_cache.exists():
        shutil.copytree(mace_cache, stage / "models_cache", dirs_exist_ok=True)
        print(f"Bundled offline MACE cache from {mace_cache}")
    repo_cache = ROOT / "models_cache"
    if repo_cache.exists():
        shutil.copytree(repo_cache, stage / "models_cache", dirs_exist_ok=True)
        print(f"Bundled offline repo model cache from {repo_cache}")

cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir",
       "--name", "MatScreen Studio", "--icon", str(ROOT / "assets" / "matscreen.ico"),
       "--add-data", f"{stage}{SEP}engine_src", "--contents-directory", "runtime",
       "--collect-submodules", "webview", "--hidden-import", "psutil",
       "--paths", str(ROOT), "--hidden-import", "matscreen.app",   # pulls in the stdlib modules app.py needs
       "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build" / "pyi"), "--specpath", str(ROOT / "build"),
       *sum([["--exclude-module", m] for m in EXCLUDE], []),
       str(ROOT / "launcher_exe.py")]
print(" ".join(cmd))
subprocess.check_call(cmd)
exe = ROOT / "dist" / "MatScreen Studio" / "MatScreen Studio.exe"
print(f"\nBuilt: {exe}\nCopy the whole 'dist/MatScreen Studio' folder to share it.")
