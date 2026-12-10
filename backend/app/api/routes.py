import asyncio
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Header
from sqlalchemy import func, select
from sse_starlette import EventSourceResponse, ServerSentEvent

from app import contracts as c
from app.api.errors import ApiError
from app.config import settings
from app.db.models import Agent, BudgetRow, DelegationRow, EventRow, InterventionRow, Run
from app.db.session import sessions
from app.runner.events import bus
from app.runner.manager import runs
from app.target_team.corpus_store import docs
from app.target_team.tasks_loader import load_tasks

api = APIRouter(prefix="/api")


def columns(row: Any, *skip: str) -> dict[str, Any]:
    return {k.key: getattr(row, k.key) for k in row.__table__.columns if k.key not in skip}


async def find_run(run_id: UUID) -> Run:
    async with sessions()() as db:
        run = await db.get(Run, run_id)
    if run is None:
        raise ApiError(404, "run_not_found", f"No run {run_id}")
    return run


async def rows_for(model: Any, run_id: UUID) -> list[Any]:
    async with sessions()() as db:
        return list((await db.scalars(select(model).where(model.run_id == run_id))).all())


@api.get("/tasks")
async def list_tasks() -> list[c.TaskSummary]:
    return [c.TaskSummary(id=t["id"], goal=t["goal"]) for t in load_tasks().values()]


@api.post("/runs", status_code=201)
async def start_run(req: c.StartRun) -> c.RunCreated:
    task = load_tasks().get(req.task_id)
    if task is None:
        raise ApiError(404, "task_not_found", f"No task {req.task_id!r}")
    on = settings().warden_enabled_default if req.warden_enabled is None else req.warden_enabled
    return c.RunCreated(run_id=await runs.start(task, on, req.overrides))


@api.get("/runs")
async def list_runs() -> list[dict[str, Any]]:
    async with sessions()() as db:
        found = (await db.scalars(select(Run).order_by(Run.started_at.desc()))).all()
    return [columns(r, "config", "final_report") | {"warden_enabled": r.config["warden_enabled"]} for r in found]


@api.get("/runs/{run_id}")
async def get_run(run_id: UUID) -> dict[str, Any]:
    run = await find_run(run_id)
    return columns(run) | {
        "agents": [columns(a) for a in await rows_for(Agent, run_id)],
        "budgets": [columns(b) for b in await rows_for(BudgetRow, run_id)],
    }


@api.get("/runs/{run_id}/events")
async def get_events(run_id: UUID, after_seq: int = 0) -> list[c.Event]:
    await find_run(run_id)
    return await bus.history(run_id, after_seq)


def sse(e: c.Event) -> ServerSentEvent:
    return ServerSentEvent(event="warden_event", id=str(e.seq), data=e.model_dump_json())


@api.get("/runs/{run_id}/stream")
async def stream(run_id: UUID, after_seq: int = 0,
                 last_event_id: str | None = Header(default=None)) -> EventSourceResponse:
    await find_run(run_id)
    # EventSource sends Last-Event-ID by itself when it reconnects.
    start = max(after_seq, int(last_event_id) if last_event_id and last_event_id.isdigit() else 0)

    async def body() -> AsyncIterator[ServerSentEvent]:
        async for e in bus.stream(run_id, start):
            yield sse(e)

    return EventSourceResponse(body())


@api.post("/runs/{run_id}/replay-stream")
async def replay_stream(run_id: UUID, req: c.ReplayStream) -> EventSourceResponse:
    await find_run(run_id)
    events = await bus.history(run_id)

    async def body() -> AsyncIterator[ServerSentEvent]:
        for i, e in enumerate(events):
            if i:
                gap = (e.ts - events[i - 1].ts).total_seconds()
                await asyncio.sleep(min(gap, 5.0) / req.speed)  # no dead air in a demo
            yield sse(e)

    return EventSourceResponse(body(), headers={"X-Warden-Replay": "true"})


@api.post("/runs/{run_id}/stop")
async def stop_run(run_id: UUID) -> dict[str, str]:
    await find_run(run_id)
    if not await runs.stop(run_id, "stopped by the user"):
        raise ApiError(409, "run_already_ended", "This run has already ended")
    return {"status": "stopped"}


@api.post("/runs/{run_id}/warden/kill")
async def kill_warden(run_id: UUID) -> dict[str, bool]:
    await find_run(run_id)
    if not await runs.kill_warden(run_id):
        raise ApiError(409, "run_already_ended", "This run is not active")
    return {"warden_enabled": False}


@api.get("/runs/{run_id}/interventions")
async def list_interventions(run_id: UUID) -> list[dict[str, Any]]:
    await find_run(run_id)
    return [columns(i) for i in await rows_for(InterventionRow, run_id)]


@api.get("/runs/{run_id}/delegations")
async def list_delegations(run_id: UUID) -> list[dict[str, Any]]:
    await find_run(run_id)
    return [columns(d) for d in await rows_for(DelegationRow, run_id)]


@api.get("/runs/{run_id}/cost")
async def get_cost(run_id: UUID) -> list[dict[str, Any]]:
    """Per role. 'warden' is whoever the llm_call event says made the call."""
    await find_run(run_id)
    role = EventRow.payload["role"].astext
    async with sessions()() as db:
        found = await db.execute(
            select(role, func.sum(EventRow.tokens_in), func.sum(EventRow.tokens_out),
                   func.sum(EventRow.cache_read_tokens), func.sum(EventRow.cost_usd),
                   func.sum(EventRow.cost_cached_usd))
            .where(EventRow.run_id == run_id, EventRow.type == "llm_call").group_by(role))
        return [{"role": r, "tokens_in": i, "tokens_out": o, "cache_read_tokens": cr,
                 "cache_hit_share": cr / i if i else 0.0, "cost_list_usd": usd, "cost_cached_usd": cached}
                for r, i, o, cr, usd, cached in found.all()]


@api.post("/interventions/{intervention_id}/resolve")
async def resolve(intervention_id: UUID, req: c.ResolveIntervention) -> dict[str, Any]:
    async with sessions()() as db:
        row = await db.get(InterventionRow, intervention_id, with_for_update=True)
        if row is None:
            raise ApiError(404, "intervention_not_found", f"No intervention {intervention_id}")
        if row.type != "pause_for_human":
            raise ApiError(409, "not_waiting", "Only a pause waits for a person")
        if row.resolved_by:
            raise ApiError(409, "already_resolved", "Someone already resolved this")
        row.resolved_by, row.resolution = "human", req.model_dump()
        await db.commit()
    if row.run_id in runs.live:
        runs.resolve(row.run_id, req.model_dump())
    return columns(row)


@api.post("/runs/{run_id}/chaos")
async def inject_chaos(run_id: UUID, req: c.Chaos) -> dict[str, str]:
    await find_run(run_id)
    if req.doc_key and req.doc_key not in docs():
        raise ApiError(404, "document_not_found", f"No document {req.doc_key!r}")
    if not await runs.chaos(run_id, req.doc_key, req.mode, req.level):
        raise ApiError(409, "run_already_ended", "This run is not active")
    return {"status": "injected"}


def planned(method: str, path: str, package: str) -> None:
    """Contract endpoints owned by a later work package: honest 501s, never fake data."""
    async def endpoint() -> None:
        raise ApiError(501, "not_built_yet", f"Arrives with {package}")
    api.add_api_route(path, endpoint, methods=[method], name=f"{method} {path}")


for m, p, wp in [
    ("POST", "/experiments", "WP6"), ("GET", "/experiments/{id}", "WP6"),
    ("GET", "/experiments/{id}/frontier", "WP6"), ("GET", "/experiments/{id}/causal", "WP8"),
    ("POST", "/replay", "WP6"), ("GET", "/replay/{id}", "WP6"),
    ("POST", "/runs/{id}/forks", "WP8"), ("GET", "/forks/{id}", "WP8"),
]:
    planned(m, p, wp)
