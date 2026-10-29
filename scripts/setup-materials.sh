#!/usr/bin/env bash
set -euo pipefail
POLYFORGE_MATERIALS_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
POLYFORGE_MATERIALS_ENV="$POLYFORGE_MATERIALS_ROOT/.workers/materials"
cd "$POLYFORGE_MATERIALS_ROOT"
python -m venv "$POLYFORGE_MATERIALS_ENV"
"$POLYFORGE_MATERIALS_ENV/bin/python" -m pip install --disable-pip-version-check --no-input --require-hashes --no-deps -r workers/materials/build-requirements.lock
"$POLYFORGE_MATERIALS_ENV/bin/python" -m pip install --disable-pip-version-check --no-input --require-hashes --no-deps -r workers/materials/requirements.lock
"$POLYFORGE_MATERIALS_ENV/bin/python" -m pip install --disable-pip-version-check --no-input --no-deps --no-build-isolation ./workers/materials
(cd /tmp && "$POLYFORGE_MATERIALS_ENV/bin/python" -m pip check)
(cd /tmp && "$POLYFORGE_MATERIALS_ENV/bin/python" -m polyforge_materials_worker <<'JSON'
{"operation":"probe","input":{}}
JSON
)
