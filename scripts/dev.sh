#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
pids=()
cleanup() {
  trap - EXIT INT TERM
  if ((${#pids[@]})); then
    kill "${pids[@]}" 2>/dev/null || true
    wait "${pids[@]}" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM
(cd "$ROOT/backend" && exec uv run uvicorn config.asgi:application --host 127.0.0.1 --port 8000) &
pids+=("$!")
(cd "$ROOT/backend" && exec uv run python manage.py run_agents) &
pids+=("$!")
(cd "$ROOT/frontend" && exec npm run dev -- --port 5467 --strictPort) &
pids+=("$!")
printf 'Forwarding Desk: http://127.0.0.1:5467/\nAPI documentation: http://127.0.0.1:8000/api/docs\n'
wait -n "${pids[@]}"
