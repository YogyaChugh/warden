#!/bin/sh
# Hosted demo, one container: the API with its own Postgres on :8000, the dashboard on $PORT (7860 by default).
cd "$(dirname "$0")/../backend" || exit 1
uv run --frozen python ../scripts/dev.py &
# Wait for the API (the first start downloads the embedding model), then serve the dashboard either way.
for _ in $(seq 1 150); do
  python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=2)" 2>/dev/null && break
  sleep 2
done
cd ../web && PORT="${PORT:-7860}" HOSTNAME=0.0.0.0 exec node server.js
