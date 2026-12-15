#!/usr/bin/env bash
# Steam Launch Options wrapper (Linux/Proton).
# Cole em Steam -> Valheim -> Propriedades -> Opções de inicialização:
#   "/caminho/steam-intercept.sh" %command%
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m vmms steam-intercept "$@"
