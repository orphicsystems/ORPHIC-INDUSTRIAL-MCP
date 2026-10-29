#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"
cd "$POLYFORGE_REPO_ROOT"
POLYFORGE_RUST_VERSION=1.91.0
if [[ ! -x "$CARGO_HOME/bin/rustup" ]]; then
    POLYFORGE_BOOTSTRAP_DIR="$(mktemp -d /tmp/polyforge-rustup.XXXXXX)"
    trap 'rm -rf -- "$POLYFORGE_BOOTSTRAP_DIR"' EXIT
    curl --proto '=https' --tlsv1.2 --fail --silent --show-error \
        https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init \
        -o "$POLYFORGE_BOOTSTRAP_DIR/rustup-init"
    curl --proto '=https' --tlsv1.2 --fail --silent --show-error \
        https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init.sha256 \
        -o "$POLYFORGE_BOOTSTRAP_DIR/rustup-init.sha256"
    python - "$POLYFORGE_BOOTSTRAP_DIR" <<'PY'
import hashlib, sys
from pathlib import Path
p=Path(sys.argv[1])
expected=(p/'rustup-init.sha256').read_text().split()[0]
if hashlib.sha256((p/'rustup-init').read_bytes()).hexdigest()!=expected:
    raise SystemExit('Official rustup checksum mismatch')
PY
    chmod +x "$POLYFORGE_BOOTSTRAP_DIR/rustup-init"
    "$POLYFORGE_BOOTSTRAP_DIR/rustup-init" -y --no-modify-path --profile minimal --default-toolchain "$POLYFORGE_RUST_VERSION"
fi
rustup toolchain install "$POLYFORGE_RUST_VERSION" --profile minimal --component rustfmt
POLYFORGE_CARGO_ARGS=(build --manifest-path runner/Cargo.toml --locked -j2)
case "${1:-}" in
    '') POLYFORGE_CARGO_ARGS+=(--features diagnostics) ;;
    --desktop) POLYFORGE_CARGO_ARGS+=(--features desktop,diagnostics) ;;
    *) echo 'Usage: scripts/setup-runner.sh [--desktop]' >&2; exit 2 ;;
esac
cargo +"$POLYFORGE_RUST_VERSION" "${POLYFORGE_CARGO_ARGS[@]}"
