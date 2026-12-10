import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pgserver
import pytest

BACKEND = Path(__file__).resolve().parent.parent
_pg = pgserver.get_server(tempfile.mkdtemp(), cleanup_mode="delete")
# Never let a developer's .env point the tests at a real model.
os.environ |= {"WORKER_MODEL": "fake:scripted", "WARDEN_MODEL": "fake:scripted", "LANGFUSE_PUBLIC_KEY": "", "FREE_MODELS_ONLY": "true", "FAKE_DELAY": "0"}
os.environ["DATABASE_URL"] = _pg.get_uri().replace("postgresql://", "postgresql+psycopg://")
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True, capture_output=True)


@pytest.fixture(scope="session")
async def client():
    import httpx
    from asgi_lifespan import LifespanManager

    from app.main import app

    async with LifespanManager(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://t", timeout=60) as c:
        yield c


async def finished(client, worker="fake:scripted", on=True, **overrides):
    from app.runner.manager import runs

    r = await client.post("/api/runs", json={"task_id": "task_03", "warden_enabled": on,
                                             "overrides": {"worker_model": worker, **overrides}})
    assert r.status_code == 201, r.text
    from uuid import UUID
    await runs.wait(UUID(r.json()["run_id"]))
    return r.json()["run_id"]


@pytest.fixture(scope="session")
async def run_id(client):
    """One finished ordinary run, shared by every test that only reads."""
    return await finished(client)


@pytest.fixture(scope="session")
async def looping(client):
    """The same stuck team, with Warden on and off."""
    return {"on": await finished(client, "fake:loop"), "off": await finished(client, "fake:loop", on=False)}
