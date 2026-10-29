#!/usr/bin/env bash
set -euo pipefail
POLYFORGE_NVIDIA_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
POLYFORGE_NVIDIA_ENV="$POLYFORGE_NVIDIA_ROOT/.workers/nvidia"
cd "$POLYFORGE_NVIDIA_ROOT"
python -m venv "$POLYFORGE_NVIDIA_ENV"
"$POLYFORGE_NVIDIA_ENV/bin/python" -m pip install --disable-pip-version-check --no-input --require-hashes --no-deps -r workers/nvidia/build-requirements.lock
"$POLYFORGE_NVIDIA_ENV/bin/python" -m pip install --disable-pip-version-check --no-input --require-hashes --no-deps --no-build-isolation -r workers/nvidia/requirements.lock
"$POLYFORGE_NVIDIA_ENV/bin/python" -m pip install --disable-pip-version-check --no-input --no-deps --no-build-isolation ./workers/nvidia
(cd /tmp && "$POLYFORGE_NVIDIA_ENV/bin/python" -m pip check)
(cd /tmp && "$POLYFORGE_NVIDIA_ENV/bin/python" -m polyforge_nvidia_worker <<'JSON'
{"operation":"probe","input":{}}
JSON
)
