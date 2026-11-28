#!/usr/bin/env bash
# Build MatScreen Studio standalone bundle for Linux or macOS using PyInstaller.
# Mirrors build_exe.py for Unix platforms (pywebview WebKit/GTK on Linux, WebKit/Cocoa on macOS).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON="${PYTHON:-python3}"
OS_NAME="$(uname -s)"

echo "=== MatScreen Studio Unix Build (${OS_NAME}) ==="

if ! command -v "${PYTHON}" >/dev/null 2>&1; then
    echo "ERROR: ${PYTHON} not found. Set PYTHON=/path/to/python3 and retry." >&2
    exit 1
fi

# Verify GUI + PyInstaller dependencies
if ! "${PYTHON}" -c "import PyInstaller, webview, psutil" >/dev/null 2>&1; then
    echo "ERROR: Missing build dependencies (PyInstaller, pywebview, psutil)." >&2
    echo "Install with: ${PYTHON} -m pip install -r \"${ROOT}/requirements-gui.txt\"" >&2
    if [[ "${OS_NAME}" == "Linux" ]]; then
        echo "On Linux, pywebview also requires GTK / WebKit2GTK system packages, e.g.:" >&2
        echo "  sudo apt-get install -y python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1" >&2
    fi
    exit 1
fi

# Stage engine_src (mirrors build_exe.py)
STAGE="${ROOT}/build/engine_src"
rm -rf "${STAGE}"
mkdir -p "${STAGE}"

"${PYTHON}" - "${ROOT}" "${STAGE}" <<'PYEOF'
import shutil
import sys
from pathlib import Path

root = Path(sys.argv[1])
stage = Path(sys.argv[2])

shutil.copytree(
    root / "matscreen",
    stage / "matscreen",
    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
)
shutil.copytree(
    root / "examples",
    stage / "examples",
    ignore=shutil.ignore_patterns("__pycache__"),
)
shutil.copy(root / "requirements-engine.txt", stage / "requirements-engine.txt")
if (root / "setup_engine.ps1").exists():
    shutil.copy(root / "setup_engine.ps1", stage / "setup_engine.ps1")
if (root / "setup_engine.sh").exists():
    shutil.copy(root / "setup_engine.sh", stage / "setup_engine.sh")
PYEOF

EXCLUDES=(
    torch numpy scipy pandas sklearn matplotlib ase pymatgen spglib mace
    e3nn IPython PIL tkinter.test sympy h5py plotly networkx pytest
)

EXCLUDE_ARGS=()
for mod in "${EXCLUDES[@]}"; do
    EXCLUDE_ARGS+=(--exclude-module "${mod}")
done

PLATFORM_ARGS=()
case "${OS_NAME}" in
    Darwin)
        PLATFORM_ARGS+=(--osx-bundle-identifier "com.matscreen.studio")
        if [[ -f "${ROOT}/assets/matscreen.icns" ]]; then
            PLATFORM_ARGS+=(--icon "${ROOT}/assets/matscreen.icns")
        fi
        ;;
    Linux)
        if "${PYTHON}" -c "import gi" >/dev/null 2>&1; then
            PLATFORM_ARGS+=(--hidden-import gi)
        else
            echo "WARNING: PyGObject (gi) not importable; pywebview GTK backend may require system python3-gi." >&2
        fi
        if [[ -f "${ROOT}/assets/matscreen.png" ]]; then
            PLATFORM_ARGS+=(--icon "${ROOT}/assets/matscreen.png")
        fi
        ;;
    *)
        echo "ERROR: Unsupported Unix OS: ${OS_NAME}" >&2
        exit 1
        ;;
esac

"${PYTHON}" -m PyInstaller \
    --noconfirm \
    --clean \
    --windowed \
    --onedir \
    --name "MatScreen Studio" \
    --add-data "${STAGE}:engine_src" \
    --collect-submodules webview \
    --hidden-import psutil \
    --hidden-import matscreen.app \
    --paths "${ROOT}" \
    --distpath "${ROOT}/dist" \
    --workpath "${ROOT}/build/pyi" \
    --specpath "${ROOT}/build" \
    "${EXCLUDE_ARGS[@]}" \
    "${PLATFORM_ARGS[@]}" \
    "${ROOT}/launcher_exe.py"

echo ""
if [[ "${OS_NAME}" == "Darwin" ]]; then
    echo "Built: ${ROOT}/dist/MatScreen Studio.app"
else
    echo "Built: ${ROOT}/dist/MatScreen Studio/MatScreen Studio"
fi
