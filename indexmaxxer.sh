#!/usr/bin/env bash
# One command to go from a fresh copy of the project to a running dashboard.
# Runs the other scripts in order, checking each step before moving on:
#   1. Python 3.12 and Node.js 22.12+ are installed
#   2. Docker is installed and running        (install_docker.sh)
#   3. Python and frontend packages are ready (install_dependencies.sh, only when needed)
#   4. Ports 8000 and 5173 are free
#   5. Optionally, the experiments are run    (run_experiments.sh)
#   6. Database, API and dashboard are started (start_app.sh -> setup_database.sh)
#
# Usage:
#   bash ./indexmaxxer.sh                    # set up and open the dashboard
#   bash ./indexmaxxer.sh --experiments      # run the core experiments first
#   bash ./indexmaxxer.sh --all-experiments  # run every experiment first
set -euo pipefail
cd -- "$(dirname -- "$0")"

experiments=""
for arg in "$@"; do
  case "$arg" in
    --experiments) experiments=core ;;
    --all-experiments) experiments=all ;;
    *) printf 'Usage: bash ./indexmaxxer.sh [--experiments | --all-experiments]\n' >&2; exit 1 ;;
  esac
done

total=5
[ -n "$experiments" ] && total=6
current=0
step() { current=$((current + 1)); printf '\n=== [%s/%s] %s ===\n' "$current" "$total" "$1"; }
fail() { printf '\nSTOPPED: %s\n' "$1" >&2; exit 1; }

case "$(uname -s)" in
  Darwin) install_hint='brew install python@3.12 node@22   (Homebrew: https://brew.sh)' ;;
  *) install_hint='use your package manager, or https://www.python.org/downloads/ and https://nodejs.org/' ;;
esac

step "Checking Python and Node.js"
python_bin="${PYTHON_BIN:-python3.12}"
command -v "$python_bin" >/dev/null 2>&1 \
  || fail "Python 3.12 was not found. Install it ($install_hint), or set PYTHON_BIN to its path."
command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1 \
  || fail "Node.js and npm were not found. Install Node.js 22 ($install_hint)."
node -e 'const [a, b] = process.versions.node.split(".").map(Number); process.exit(a > 22 || (a === 22 && b >= 12) ? 0 : 1)' \
  || fail "Node.js $(node -v) is too old. Install Node.js 22.12 or newer ($install_hint)."
printf 'Found %s and Node.js %s.\n' "$("$python_bin" --version)" "$(node -v)"

step "Checking Docker"
# If Docker is not running yet, start_app.sh shuts it down again when the app stops.
if ! docker info >/dev/null 2>&1; then
  export INDEXMAXXER_STOP_DOCKER=1
fi
bash ./install_docker.sh
docker info >/dev/null 2>&1 \
  || fail "Docker is installed but not usable yet. Follow the message above, then run this script again."

step "Checking Python and frontend packages"
stamp=.venv/.indexmaxxer-deps
wanted="$(cat requirements.txt frontend/package-lock.json | cksum)"
if [ -x .venv/bin/python ] && [ -d frontend/node_modules ] && [ "$(cat "$stamp" 2>/dev/null)" = "$wanted" ]; then
  printf 'Packages are up to date.\n'
else
  PYTHON_BIN="$python_bin" bash ./install_dependencies.sh
  printf '%s\n' "$wanted" > "$stamp"
fi

step "Checking ports 8000 and 5173"
for port in 8000 5173; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
    fail "Port $port is in use, probably by an earlier IndexMaxxer server. Stop it (Ctrl+C in its terminal, or: lsof -ti tcp:$port | xargs kill) and run this script again."
  fi
done
printf 'Both ports are free.\n'

if [ "$experiments" = core ]; then
  step "Running the core experiments (this takes a while)"
  bash ./run_experiments.sh
elif [ "$experiments" = all ]; then
  step "Running all experiments (this takes a long time)"
  bash ./run_experiments.sh --all
fi

step "Starting the database, API and dashboard"
exec bash ./start_app.sh
