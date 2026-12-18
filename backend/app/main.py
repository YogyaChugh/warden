from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import errors
from app.api.routes import api
from app.config import file_config, settings
from app.evals import saved_runs
from app.runner.manager import runs


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    file_config()  # fail at startup, not mid-run, if the config is broken
    await runs.open()
    await saved_runs.load()  # real runs kept in results/runs/, so a fresh copy has something real to watch
    yield
    await runs.close()


app = FastAPI(title="Warden", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings().cors_origins, allow_methods=["*"],
                   allow_headers=["*"], expose_headers=["X-Warden-Replay"])
errors.install(app)
app.include_router(api)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
