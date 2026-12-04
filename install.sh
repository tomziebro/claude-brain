#!/usr/bin/env sh
# claude-brain installer for macOS / Linux. Safe to re-run.
set -e
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python) || { echo "Python 3.8+ required"; exit 1; }
"$PY" -c 'import sys; assert sys.version_info >= (3, 8)' || { echo "Python 3.8+ required"; exit 1; }
command -v git >/dev/null || echo "warning: git not found; sync is off until installed"
exec "$PY" tools/brain.py install
