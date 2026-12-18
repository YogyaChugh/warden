#!/usr/bin/env bash
# Starts Warden on this machine: the API on :8000 and the dashboard on :3000. Needs uv and Node 20+.
#   ./start.sh
set -euo pipefail
cd "$(dirname "$0")"

need() { command -v "$1" >/dev/null 2>&1 || { echo "Missing: $1. Install it from $2 and run ./start.sh again."; exit 1; }; }
need uv https://docs.astral.sh/uv/getting-started/installation/
need node https://nodejs.org
need npm https://nodejs.org

for port in 8000 3000; do
  if (exec 3<>/dev/tcp/127.0.0.1/$port) 2>/dev/null; then echo "Port $port is already in use. Stop whatever is using it and run ./start.sh again."; exit 1; fi
done

[ -f .env ] || { cp .env.example .env; echo "Created .env from .env.example (simulated models; no key needed)."; }

echo "1/3 Installing the back end..."
(cd backend && uv sync --quiet)

echo "2/3 Installing and building the dashboard (about a minute the first time)..."
(cd frontend && { [ -d node_modules ] || npm ci --silent; } && { [ -f .next/BUILD_ID ] && [ -z "$(find app components lib -newer .next/BUILD_ID -print -quit)" ] || npm run build --silent >/dev/null; })

echo "3/3 Starting. The first start downloads a small embedding model (130 MB)."
(cd backend && exec uv run python ../scripts/dev.py) &
api=$!
trap 'trap - EXIT INT TERM; kill 0' EXIT INT TERM   # stop everything this script started
for _ in $(seq 1 180); do
  curl -fs http://localhost:8000/health >/dev/null 2>&1 && break
  kill -0 $api 2>/dev/null || { echo "The API stopped. See the messages above."; exit 1; }
  sleep 1
done
(cd frontend && exec npm start --silent) &
echo
echo "  Warden is running: http://localhost:3000"
echo "  Press Ctrl+C to stop."
echo
wait
