#!/usr/bin/env bash
# Start PostgreSQL, the FastAPI backend and the dashboard. Press Ctrl+C to stop.
# On exit, the backend and dashboard are stopped. The database container and
# Docker are also shut down, but only if this run started them: if they were
# already running beforehand, they are left running.
set -euo pipefail
cd -- "$(dirname -- "$0")"

if [ ! -x .venv/bin/python ] || [ ! -d frontend/node_modules ]; then
  printf 'Dependencies are missing. Run first: bash ./install_dependencies.sh\n' >&2
  exit 1
fi

port_in_use() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }
for port in 8000 5173; do
  if port_in_use "$port"; then
    printf 'Port %s is already in use, probably by an earlier IndexMaxxer server.\n' "$port" >&2
    printf 'Stop it (Ctrl+C in its terminal, or: lsof -ti tcp:%s | xargs kill) and run this script again.\n' "$port" >&2
    exit 1
  fi
done

# Docker counts as started by this run if it is not running yet, or if
# indexmaxxer.sh started it just before (it sets INDEXMAXXER_STOP_DOCKER=1).
stop_docker="${INDEXMAXXER_STOP_DOCKER:-0}"
if ! docker info >/dev/null 2>&1; then
  bash ./install_docker.sh
  stop_docker=1
fi
stop_db=1
if [ "$(docker inspect -f '{{.State.Running}}' indexmaxxer-db 2>/dev/null)" = "true" ]; then
  stop_db=0
fi

api_pid=
ui_pid=
# Shut down whatever this run started, however it ends (Ctrl+C, closed terminal, error).
cleanup() {
  trap - INT TERM HUP
  kill $api_pid $ui_pid 2>/dev/null || true
  # Wait until both have exited, so their ports are free when this script ends.
  wait $api_pid $ui_pid 2>/dev/null || true
  if [ "$stop_db" -eq 1 ]; then
    printf '\nStopping the database container...\n'
    docker stop indexmaxxer-db >/dev/null 2>&1 || true
  fi
  if [ "$stop_docker" -eq 1 ]; then
    printf 'Shutting down Docker...\n'
    if ! docker desktop stop >/dev/null 2>&1; then
      case "$(uname -s)" in
        Darwin) osascript -e 'quit app "Docker"' >/dev/null 2>&1 || true ;;
        *) printf 'Docker Engine was left running. To stop it: sudo systemctl stop docker docker.socket\n' ;;
      esac
    fi
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP

bash ./setup_database.sh

printf '\nStarting the API on http://127.0.0.1:8000 ...\n'
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 &
api_pid=$!

for _ in $(seq 1 30); do
  port_in_use 8000 && break
  if ! kill -0 "$api_pid" 2>/dev/null; then
    printf 'The API failed to start; see the error above.\n' >&2
    exit 1
  fi
  sleep 1
done

printf '\nDashboard: http://127.0.0.1:5173   (press Ctrl+C to stop)\n\n'
# Run Vite directly (not through npm) so the stop signal reaches the server itself.
(cd frontend && exec ./node_modules/.bin/vite) &
ui_pid=$!
wait "$ui_pid"
