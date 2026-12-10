# Warden

A watchdog for teams of AI agents. Spec: [docs/SPEC.pdf](docs/SPEC.pdf).

**Status: WP1 (contracts and platform).** Runs are scripted fixtures, not real agents yet.
Endpoints owned by later packages answer 501.

    cd backend && uv sync
    uv run python ../scripts/dev.py   # API on http://localhost:8000/docs, no Docker needed
    uv run pytest

With Docker: `docker compose up` (not yet tested; no Docker on the build machine).
