#!/bin/bash
set -euo pipefail
python -m worker.worker &
worker_pid=$!
node --import tsx server/index.ts &
api_pid=$!
shutdown() {
  kill -TERM "$api_pid" "$worker_pid" 2>/dev/null || true
  wait "$api_pid" "$worker_pid" 2>/dev/null || true
}
trap shutdown TERM INT
set +e
wait -n "$api_pid" "$worker_pid"
result=$?
shutdown
exit "$result"
