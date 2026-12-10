"""Runs the API without Docker, on a private Postgres kept in .devdb/.

    cd backend && uv run python ../scripts/dev.py
"""
import os
import subprocess
import sys
from pathlib import Path

import pgserver

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
pg = pgserver.get_server(ROOT / ".devdb", cleanup_mode="stop")
env = {"FAKE_DELAY": "0.7"} | os.environ | {"DATABASE_URL": pg.get_uri().replace("postgresql://", "postgresql+psycopg://")}
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True)
try:
    subprocess.run([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8000"], cwd=BACKEND, env=env)
except KeyboardInterrupt:
    pass
