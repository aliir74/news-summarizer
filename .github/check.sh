#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --locked --extra dev
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync ruff check --select ANN001,ANN002,ANN003,ANN201,ANN202,ANN204,ANN205,ANN206 src scripts
uv run --no-sync ty check --error-on-warning src scripts
uv run --no-sync pyright src
uv run --no-sync pytest --cov
uv run --no-sync python -m compileall -q src scripts
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
git archive --format=zip --output="$build/source.zip" HEAD -- src scripts
uv run --no-sync python -m zipfile -t "$build/source.zip"
