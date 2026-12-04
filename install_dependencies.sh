#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"

python_bin="${PYTHON_BIN:-python3.12}"
if ! command -v "$python_bin" >/dev/null 2>&1; then
  printf 'Install Python 3.12 or set PYTHON_BIN to its executable.\n' >&2
  exit 1
fi
if ! command -v npm >/dev/null 2>&1; then
  printf 'Install Node.js and npm before running this script.\n' >&2
  exit 1
fi

"$python_bin" -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix frontend ci

if [ ! -e .env ]; then
  cp .env.example .env
fi
printf 'Setup complete. Activate with: source .venv/bin/activate\n'
