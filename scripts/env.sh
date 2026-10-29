#!/usr/bin/env bash
# Source this file to activate the retained POLYFORGE toolchain.
POLYFORGE_REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export POLYFORGE_REPO_ROOT
export CARGO_HOME="${POLYFORGE_CACHE_DIR:-/workspace/.cache}/cargo"
export RUSTUP_HOME="${POLYFORGE_CACHE_DIR:-/workspace/.cache}/rustup"
export PATH="$POLYFORGE_REPO_ROOT/.venv/bin:$CARGO_HOME/bin:$PATH"

export POLYFORGE_SCIENTIFIC_PYTHON="${POLYFORGE_SCIENTIFIC_PYTHON:-$POLYFORGE_REPO_ROOT/.workers/scientific/bin/python}"
export POLYFORGE_GATEWAY_PYTHON="${POLYFORGE_GATEWAY_PYTHON:-$POLYFORGE_REPO_ROOT/.workers/gateway/bin/python}"
export POLYFORGE_MATERIALS_PYTHON="${POLYFORGE_MATERIALS_PYTHON:-$POLYFORGE_REPO_ROOT/.workers/materials/bin/python}"
export POLYFORGE_NVIDIA_PYTHON="${POLYFORGE_NVIDIA_PYTHON:-$POLYFORGE_REPO_ROOT/.workers/nvidia/bin/python}"
export POLYFORGE_NVIDIA_CACHE="${POLYFORGE_NVIDIA_CACHE:-${POLYFORGE_CACHE_DIR:-/workspace/.cache}/polyforge-nvidia/warp}"

export POLYFORGE_TOOLING_PYTHON="${POLYFORGE_TOOLING_PYTHON:-$POLYFORGE_REPO_ROOT/.workers/tooling/bin/python}"
export POLYFORGE_SIGNAL_WORKER="${POLYFORGE_SIGNAL_WORKER:-$POLYFORGE_REPO_ROOT/runner/target/debug/polyforge-signal-worker}"
