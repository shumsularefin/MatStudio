#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

if [[ -x "dist/MatScreen Studio/MatScreen Studio" ]]; then
    exec "dist/MatScreen Studio/MatScreen Studio" "$@"
fi

if [[ -x "${HOME}/mlip-env/bin/python" ]]; then
    exec "${HOME}/mlip-env/bin/python" -X utf8 -m matscreen.app "$@"
fi

echo "MatScreen Studio could not find dist/MatScreen Studio/MatScreen Studio or ~/mlip-env." >&2
echo "Run ./setup_engine.sh first (and optionally ./packaging/build_unix.sh)." >&2
exit 1
