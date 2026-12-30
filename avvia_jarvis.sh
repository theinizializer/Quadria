#!/usr/bin/env bash
set -euo pipefail
JARVIS_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "$JARVIS_DIR"
JARVIS_PYTHON="$JARVIS_DIR/venv/bin/python"
# Older installations used an absolute symlink. Recover the same runtime
# after moving the project, without silently dropping optional dependencies.
if [[ ! -x "$JARVIS_PYTHON" && -L "$JARVIS_DIR/venv" ]]; then
    JARVIS_ENV_TARGET="$(readlink -- "$JARVIS_DIR/venv")"
    if [[ "$JARVIS_ENV_TARGET" == */.runtime/* ]]; then
        JARVIS_PYTHON="$JARVIS_DIR/.runtime/${JARVIS_ENV_TARGET##*/}/bin/python"
    fi
fi
if [[ -x "$JARVIS_PYTHON" ]]; then
    exec "$JARVIS_PYTHON" "$JARVIS_DIR/jarvis_v10.py" "$@"
fi
if [[ -e "$JARVIS_DIR/venv" || -L "$JARVIS_DIR/venv" ]]; then
    printf '%s\n' 'Ambiente Python di Quadria non disponibile. Ripristina il collegamento venv prima di avviare.' >&2
    exit 1
fi
exec python3 "$JARVIS_DIR/jarvis_v10.py" "$@"
