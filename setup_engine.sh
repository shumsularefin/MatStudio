#!/usr/bin/env bash
# Creates ~/mlip-env for MatScreen Studio on Ubuntu / Linux.
# Usage:
#   ./setup_engine.sh          # CPU PyTorch
#   ./setup_engine.sh --cuda   # NVIDIA CUDA PyTorch
set -euo pipefail

CUDA=0
for arg in "$@"; do
    case "$arg" in
        --cuda) CUDA=1 ;;
        -h|--help)
            echo "Usage: $0 [--cuda]"
            exit 0
            ;;
        *)
            echo "Unknown option: $arg" >&2
            exit 1
            ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_DIR="${HOME}/mlip-env"
PYTHON_BIN="${PYTHON:-python3}"

if ! command -v "${PYTHON_BIN}" >/dev/null 2>&1; then
    echo "ERROR: ${PYTHON_BIN} not found. Install Python 3.12+ first." >&2
    exit 1
fi

echo "=== MatScreen Studio Engine Setup (Linux) ==="
if [[ ! -d "${ENV_DIR}" ]]; then
    echo "Creating virtual environment at ${ENV_DIR} ..."
    "${PYTHON_BIN}" -m venv "${ENV_DIR}"
fi

PIP="${ENV_DIR}/bin/pip"
PY="${ENV_DIR}/bin/python"

"${PY}" -m pip install --upgrade pip

if [[ "${CUDA}" -eq 1 ]]; then
    echo "Installing PyTorch (CUDA) ..."
    "${PIP}" install torch --index-url https://download.pytorch.org/whl/cu124
else
    echo "Installing PyTorch (CPU) ..."
    "${PIP}" install torch --index-url https://download.pytorch.org/whl/cpu
fi

echo "Installing MatScreen Studio engine dependencies ..."
"${PIP}" install -r "${SCRIPT_DIR}/requirements-engine.txt"

echo "Optional GUI packages (for running from source on Ubuntu):"
echo "  sudo apt-get install -y python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1"
echo "  ${PIP} install -r ${SCRIPT_DIR}/requirements-gui.txt"

echo ""
echo "Engine ready: ${PY}"
echo "To pre-download MACE-MP-0 weights (~200 MB), run:"
echo "  ${PY} -c \"from mace.calculators import mace_mp; [mace_mp(model=m, device='cpu') for m in ('small','medium','medium-mpa-0','medium-omat-0','large')]\""
