#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --locked --extra dev
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync ruff check --select ANN001,ANN002,ANN003,ANN201,ANN202,ANN204,ANN205,ANN206 src scripts
uv run --no-sync ty check --error-on-warning src scripts
uv run --no-sync pyright src
uv run --no-sync pytest --cov --cov-report=term-missing --cov-report=xml
uv run --no-sync python -m compileall -q src scripts
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
bash -n scripts/run-service.sh
uv run --no-sync python - "$build/source.zip" <<'PYTHON'
import sys
from pathlib import Path
from zipfile import ZipFile

with ZipFile(sys.argv[1], "w") as archive:
    for folder in ("src", "scripts"):
        for path in sorted(Path(folder).rglob("*")):
            if path.suffix in {".py", ".sh"}:
                archive.write(path)
PYTHON
uv run --no-sync python -m zipfile -t "$build/source.zip"
