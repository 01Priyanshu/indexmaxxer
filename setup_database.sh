#!/usr/bin/env bash
# Create or start the PostgreSQL container, wait until it is ready, and seed it
# once. Safe to run repeatedly: an existing database is never re-seeded.
#   bash ./setup_database.sh            # database only
#   bash ./setup_database.sh --hypopg   # also install the HypoPG extension
set -euo pipefail
cd -- "$(dirname -- "$0")"

container=indexmaxxer-db
db_user=indexmaxxer
db_name=indexmaxxer

hypopg=0
for arg in "$@"; do
  case "$arg" in
    --hypopg) hypopg=1 ;;
    *) printf 'Usage: bash ./setup_database.sh [--hypopg]\n' >&2; exit 1 ;;
  esac
done

if ! docker info >/dev/null 2>&1; then
  printf 'Docker is not running. Start Docker Desktop (or run: bash ./install_docker.sh) and try again.\n' >&2
  exit 1
fi

psql_db() { docker exec -i "$container" psql -X -v ON_ERROR_STOP=1 -U "$db_user" -d "$db_name" "$@"; }

if docker container inspect "$container" >/dev/null 2>&1; then
  printf 'Starting existing container %s...\n' "$container"
  docker start "$container" >/dev/null
else
  printf 'Creating container %s (PostgreSQL 17, host port 5433)...\n' "$container"
  docker run -d --name "$container" --shm-size=256m \
    -e POSTGRES_USER="$db_user" \
    -e POSTGRES_PASSWORD=indexmaxxer_dev \
    -e POSTGRES_DB="$db_name" \
    -p 127.0.0.1:5433:5432 \
    -v indexmaxxer_pgdata:/var/lib/postgresql/data postgres:17 >/dev/null
fi

# Check over TCP: during first-time initialization PostgreSQL listens only on a
# local socket, so this reports ready only once the real server is up.
printf 'Waiting for PostgreSQL'
ready=0
for _ in $(seq 1 60); do
  if docker exec "$container" pg_isready -h 127.0.0.1 -U "$db_user" -d "$db_name" >/dev/null 2>&1; then
    ready=1
    break
  fi
  printf '.'
  sleep 1
done
printf '\n'
if [ "$ready" -ne 1 ]; then
  printf 'PostgreSQL did not become ready. Inspect: docker logs %s\n' "$container" >&2
  exit 1
fi

seeded="$(psql_db -tA -c "SELECT to_regclass('benchmark.orders') IS NOT NULL")"
if [ "$seeded" = "t" ]; then
  printf 'Database is already seeded; leaving existing data unchanged.\n'
else
  printf 'Seeding 10,000 customers and 100,000 orders...\n'
  psql_db -q < experiments/seed_data.sql
  printf 'Seeding complete.\n'
fi

if [ "$hypopg" -eq 1 ]; then
  available="$(psql_db -tA -c "SELECT count(*) FROM pg_available_extensions WHERE name = 'hypopg'")"
  if [ "$available" = "0" ]; then
    printf 'Installing HypoPG inside the container...\n'
    docker exec -u 0 -e DEBIAN_FRONTEND=noninteractive "$container" apt-get update
    docker exec -u 0 -e DEBIAN_FRONTEND=noninteractive "$container" apt-get install -y postgresql-17-hypopg
  fi
  psql_db -q -c "SET client_min_messages = warning; CREATE EXTENSION IF NOT EXISTS hypopg;"
  printf 'HypoPG version: %s\n' "$(psql_db -tA -c "SELECT extversion FROM pg_extension WHERE extname = 'hypopg'")"
fi

printf 'PostgreSQL is ready at 127.0.0.1:5433.\n'
