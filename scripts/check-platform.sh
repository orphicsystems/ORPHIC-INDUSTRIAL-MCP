#!/usr/bin/env bash
set -euo pipefail
POLYFORGE_CHECK_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$POLYFORGE_CHECK_ROOT"
source scripts/env.sh
cargo +1.91.0 build --manifest-path runner/Cargo.toml --locked --features diagnostics --bins -j2
python -m unittest discover -s tests -v
for POLYFORGE_JAVASCRIPT in polyforge/static/*.js; do
    node --check "$POLYFORGE_JAVASCRIPT"
done
cargo +1.91.0 fmt --manifest-path runner/Cargo.toml -- --check
cargo +1.91.0 test --manifest-path runner/Cargo.toml --locked --features desktop,diagnostics -j2
cargo +1.91.0 build --manifest-path runner/Cargo.toml --locked --features desktop,diagnostics -j2
python scripts/smoke-runner.py
