#!/usr/bin/env bash
# Shares the Warden on this machine over a temporary public link (a Cloudflare quick tunnel: free, no account).
#   scripts/share.sh
# The link works while this keeps running. Runs started through it use the simulated models, whatever .env says,
# because the app has no sign-in. Ctrl+C stops everything and the link stops working.
set -euo pipefail
cd "$(dirname "$0")/.."

need() { command -v "$1" >/dev/null 2>&1 || { echo "Missing: $1. Install it from $2 and try again."; exit 1; }; }
need uv https://docs.astral.sh/uv/getting-started/installation/
need node https://nodejs.org
need npm https://nodejs.org
need curl https://curl.se

tunnel="$(command -v cloudflared || true)"
if [ -z "$tunnel" ]; then
  tunnel="$PWD/.cache/cloudflared"
  if [ ! -x "$tunnel" ]; then
    case "$(uname -s)-$(uname -m)" in
      Linux-x86_64) file=cloudflared-linux-amd64 ;;
      Linux-aarch64) file=cloudflared-linux-arm64 ;;
      *) echo "Install cloudflared first: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/"; exit 1 ;;
    esac
    echo "Downloading cloudflared..."
    mkdir -p .cache
    curl -fsSL -o "$tunnel" "https://github.com/cloudflare/cloudflared/releases/latest/download/$file"
    chmod +x "$tunnel"
  fi
fi

for port in 8000 3000; do
  if (exec 3<>/dev/tcp/127.0.0.1/$port) 2>/dev/null; then echo "Port $port is already in use. Stop whatever is using it (./start.sh?) and try again."; exit 1; fi
done

echo "1/3 Installing and building (the dashboard is built so that one address serves everything)..."
(cd backend && uv sync --quiet)
(cd frontend && { [ -d node_modules ] || npm ci --silent; } && NEXT_PUBLIC_API_URL=same-origin API_PROXY=http://127.0.0.1:8000 npm run build --silent >/dev/null)

echo "2/3 Starting Warden..."
trap 'trap - EXIT INT TERM; kill 0' EXIT INT TERM
(cd backend && WORKER_MODEL=fake:scripted WARDEN_MODEL=fake:scripted exec uv run python ../scripts/dev.py) &
for _ in $(seq 1 180); do curl -fs http://localhost:8000/health >/dev/null 2>&1 && break; sleep 1; done
(cd frontend && exec npm start --silent) &
sleep 3

echo "3/3 Opening the tunnel. The public link is the https://....trycloudflare.com line below."
echo
"$tunnel" tunnel --no-autoupdate --protocol http2 --url http://localhost:3000
