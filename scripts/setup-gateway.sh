#!/usr/bin/env bash
set -euo pipefail
POLYFORGE_GATEWAY_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
POLYFORGE_GATEWAY_ENV="$POLYFORGE_GATEWAY_ROOT/.workers/gateway"
cd "$POLYFORGE_GATEWAY_ROOT"
python -m venv "$POLYFORGE_GATEWAY_ENV"
"$POLYFORGE_GATEWAY_ENV/bin/python" -m pip install --disable-pip-version-check --no-input --no-cache-dir --require-hashes --no-deps -r workers/gateway/build-requirements.lock
"$POLYFORGE_GATEWAY_ENV/bin/python" -m pip install --disable-pip-version-check --no-input --no-cache-dir --require-hashes --no-deps -r workers/gateway/requirements.lock
"$POLYFORGE_GATEWAY_ENV/bin/python" -m pip install --disable-pip-version-check --no-input --no-deps --no-build-isolation ./workers/gateway
"$POLYFORGE_GATEWAY_ENV/bin/python" -m pip check
