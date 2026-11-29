#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT_DIR="$PWD"
mkdir -p .runtime
if [[ -z "${DATABASE_URL:-}" ]]; then
  if ! command -v pg_ctl >/dev/null; then
    echo 'Install PostgreSQL or set DATABASE_URL. See README.md.' >&2; exit 1
  fi
  if [[ ! -f .runtime/postgres/PG_VERSION ]]; then
    initdb -D .runtime/postgres --auth-local=trust --auth-host=reject --no-locale -E UTF8
  fi
  if ! pg_ctl -D .runtime/postgres status >/dev/null 2>&1; then
    # macOS Postgres refuses to start without a valid locale in the environment.
    LC_ALL="${LC_ALL:-en_US.UTF-8}" pg_ctl -D .runtime/postgres -l .runtime/postgres.log -o "-k /private/tmp -p 55439 -h ''" start
  fi
  export DATABASE_URL='postgresql:///clausetrace?host=/private/tmp&port=55439'
  if ! psql -h /private/tmp -p 55439 -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='clausetrace'" | grep -q 1; then
    createdb -h /private/tmp -p 55439 clausetrace
  fi
fi
if [[ ! -x .venv/bin/python ]]; then echo 'Run the installation commands in README.md first.' >&2; exit 1; fi
pids=()
cleanup(){ for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done; }
trap cleanup EXIT INT TERM
(cd backend && exec ../.venv/bin/uvicorn clausetrace.api:app --host 127.0.0.1 --port 8000) & pids+=("$!")
(cd backend && exec ../.venv/bin/python -m clausetrace.worker) & pids+=("$!")
(cd frontend && exec npm run dev) & pids+=("$!")
echo 'ClauseTrace: http://127.0.0.1:5173'
wait
