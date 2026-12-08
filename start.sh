#!/usr/bin/env bash
# One Railway service, up to two processes:
#   web     FastAPI on Railway's public $PORT (health check now; pages from Phase 2)
#   worker  Procrastinate, only when RUN_JOBS=1: ticks every 5 minutes and runs due jobs
# If either stops, the other is stopped too and the container exits, so Railway
# restarts the whole service instead of leaving half of it running.
set -euo pipefail

# 0. Settings first: a missing or wrong setting stops the service here, with a
#    plain message, instead of failing later on every tick.
python -m engine check-settings

# 1. The database schema up to date (our tables and Procrastinate's queue).
alembic upgrade head

# 2. The web process.
# No access log: it would write every /pick/<token> link to the logs, where anyone
# with log access could use it until 3 PM.
uvicorn engine.web:create_app --factory --host 0.0.0.0 --port "${PORT:-8000}" --no-access-log &
web_pid=$!
pids=("$web_pid")

# 3. The worker, only when jobs are switched on.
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
