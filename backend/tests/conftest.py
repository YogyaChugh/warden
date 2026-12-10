import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pgserver
import pytest

BACKEND = Path(__file__).resolve().parent.parent
_pg = pgserver.get_server(tempfile.mkdtemp(), cleanup_mode="delete")
os.environ["DATABASE_URL"] = _pg.get_uri().replace("postgresql://", "postgresql+psycopg://")
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True, capture_output=True)


@pytest.fixture(scope="session")
async def client():
    import httpx
    from asgi_lifespan import LifespanManager

    from app.main import app
    from app.runner.manager import runs

    runs.fixture_delay = 0.005
    async with LifespanManager(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://t", timeout=20) as c:
        yield c
