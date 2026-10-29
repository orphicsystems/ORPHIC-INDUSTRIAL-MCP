#!/usr/bin/env bash
set -euo pipefail
POLYFORGE_TOOLING_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
POLYFORGE_TOOLING_ENV="$POLYFORGE_TOOLING_ROOT/.workers/tooling"
cd "$POLYFORGE_TOOLING_ROOT"
python -m venv "$POLYFORGE_TOOLING_ENV"
"$POLYFORGE_TOOLING_ENV/bin/python" -m pip install --disable-pip-version-check --no-input --require-hashes --no-deps -r workers/tooling/build-requirements.lock
"$POLYFORGE_TOOLING_ENV/bin/python" -m pip install --disable-pip-version-check --no-input --require-hashes --no-deps -r workers/tooling/requirements.lock
"$POLYFORGE_TOOLING_ENV/bin/python" -m pip install --disable-pip-version-check --no-input --no-deps --no-build-isolation ./workers/tooling
(cd /tmp && "$POLYFORGE_TOOLING_ENV/bin/python" -m pip check)
(cd /tmp && "$POLYFORGE_TOOLING_ENV/bin/python" -m polyforge_tooling_worker <<'JSON'
{"operation":"probe","input":{}}
JSON
)
