#!/usr/bin/env bash
# One Railway service, up to three processes:
#   web     Next.js (web/) on Railway's public $PORT: the dashboard, and every public address
#           (/health, marketing's /pick and /suggest links) passed through to the engine
#   engine  FastAPI on 127.0.0.1:8000, reachable only inside the container; its dashboard API
#           answers only calls carrying this boot's INTERNAL_API_TOKEN
#   worker  Procrastinate, only when RUN_JOBS=1: ticks every 5 minutes and runs due jobs
# If any stops, the others are stopped too and the container exits, so Railway restarts the
# whole service instead of leaving part of it running.
set -euo pipefail

# 0. Settings first: a missing or wrong setting stops the service here, with a
#    plain message, instead of failing later on every tick.
python -m engine check-settings

# 1. The database schema up to date (our tables and Procrastinate's queue).
alembic upgrade head

# 2. The private connection between Next.js and the engine: a new secret at every boot,
#    never stored, known only to these two processes.
INTERNAL_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
ENGINE_URL="http://127.0.0.1:8000"

# 3. The engine, private. No access log: it would write every /pick/<token> link to the
#    logs, where anyone with log access could use it until 3 PM.
INTERNAL_API_TOKEN="$INTERNAL_API_TOKEN" \
  uvicorn engine.web:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log &
pids=("$!")

# 4. Next.js, public. Its own request log is off too (next.config.ts).
INTERNAL_API_TOKEN="$INTERNAL_API_TOKEN" ENGINE_URL="$ENGINE_URL" PORT="${PORT:-3000}" HOSTNAME=0.0.0.0 \
  node web/server.js &
pids+=("$!")

# 5. The worker, only when jobs are switched on. It never needs the dashboard's secret.
if [ "${RUN_JOBS:-}" = "1" ]; then
  python -m procrastinate --app=engine.worker.app worker &
  pids+=("$!")
else
  echo "RUN_JOBS is not 1: no worker, no scheduled jobs."
fi

stop() {
  for pid in "${pids[@]}"; do kill -TERM "$pid" 2>/dev/null || true; done
  for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done
}
trap 'stop; exit 0' TERM INT

set +e
wait -n "${pids[@]}"
status=$?
echo "A process stopped (exit $status); stopping the service." >&2
stop
if [ "$status" -eq 0 ]; then status=1; fi  # an early stop is never a success
exit "$status"
