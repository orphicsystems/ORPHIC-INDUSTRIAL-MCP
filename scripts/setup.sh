#!/usr/bin/env bash
set -euo pipefail
POLYFORGE_SETUP_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$POLYFORGE_SETUP_ROOT"
python -m venv .venv
if .venv/bin/python -m pip show poly4ge-material-engine >/dev/null 2>&1; then
    .venv/bin/python -m pip uninstall --yes poly4ge-material-engine
fi
.venv/bin/python -m pip install --disable-pip-version-check --require-hashes -r requirements.lock
.venv/bin/python -m pip install --disable-pip-version-check --no-cache-dir --no-deps -e .
.venv/bin/python -m unittest discover -s tests
