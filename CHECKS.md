# Repository checks

Install uv, then run `bash .github/check.sh` from the repository root. uv uses the Python version in `.python-version` (3.11.9). The same command runs on pull requests and pushes to main.

- **Ruff** checks lint and formatting. It also requires annotations on every function in `src` and `scripts`. That measures missing arguments and returns, not inferred type coverage.
- **ty** checks `src` and `scripts`, and **Pyright** checks `src` in basic mode. Tests are not type checked.
- **Pytest** requires 100% line and branch coverage of `src` and `scripts`, including files no test imports. Coverage settings live in `pyproject.toml`. Tests run in a temporary folder and fail if they open a network connection. The shell script `scripts/run-service.sh` is not measured.
- **Build**: the service deploys from a git checkout, so the last step compiles the sources and tests a zip archive of Python and shell files in the working tree under `src` and `scripts`. It publishes nothing.
