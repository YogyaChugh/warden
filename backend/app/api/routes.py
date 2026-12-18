import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Header
from sqlalchemy import func, select
from sse_starlette import EventSourceResponse, ServerSentEvent

from app import contracts as c
from app.api.errors import ApiError
from app.config import CONFIG_PATH, settings
from app.db.models import (
    Agent,
    BudgetRow,
    DelegationRow,
    DriftScore,
    EventRow,
    Experiment,
    Fork,
    InterventionRow,
    ReplayCase,
    ReplayResult,
    Run,
)
from app.db.session import sessions
from app.evals import experiments, forks, langfuse_evals, saved_runs, whowhen
from app.evals.tracing import tracer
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
async def list_runs(limit: int = 300) -> list[dict[str, Any]]:
    peak = select(func.max(DriftScore.combined)).where(DriftScore.run_id == Run.id).scalar_subquery()
    async with sessions()() as db:
        found = (await db.execute(select(Run, peak).order_by(Run.started_at.desc()).limit(min(limit, 1000)))).all()
    return [columns(r, "config", "final_report") | {
        "warden_enabled": r.config["warden_enabled"], "arm": r.config.get("arm"), "worker_model": r.config["models"]["worker"],
        "fork_branch": r.config.get("branch"), "drift_peak": drift, "saved": bool(r.config.get("saved"))} for r, drift in found]


@api.get("/pairs")
async def list_pairs() -> list[dict[str, Any]]:
    """Real runs that came with the repo, paired by task: Warden off and Warden on."""
    async with sessions()() as db:
        found = (await db.scalars(select(Run).where(Run.config.has_key("saved")))).all()
    return saved_runs.pairs(list(found))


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
    # Ids end in the step they were handed out on.
    found = sorted(await rows_for(DelegationRow, run_id), key=lambda d: int(d.subtask_id.rsplit("-", 1)[1]))
    return [columns(d) for d in found]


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


background: set[asyncio.Task[Any]] = set()


def later(work: Any) -> None:  # noqa: ANN401
    """asyncio only keeps a weak reference to a task, so hold one until it ends."""
    t = asyncio.create_task(work)
    background.add(t)
    t.add_done_callback(background.discard)


@api.post("/experiments", status_code=201)
async def start_experiment(req: c.StartExperiment) -> dict[str, str]:
    for t in req.task_ids:
        if t not in load_tasks():
            raise ApiError(404, "task_not_found", f"No task {t!r}")
    eid = await experiments.create(req.name, req.task_ids, req.repeats, list(req.arms), bait=req.bait)

    async def work() -> None:
        await experiments.execute(eid)
        if tracer.client:  # runs were traced live; add the experiment itself
            await langfuse_evals.push(eid, traces=False)
    later(work())
    return {"experiment_id": str(eid)}


@api.get("/langfuse")
async def langfuse_status() -> dict[str, Any]:
    return {"configured": tracer.client is not None, "host": settings().langfuse_host if tracer.client else None}


@api.post("/experiments/{experiment_id}/langfuse")
async def send_to_langfuse(experiment_id: UUID, traces: bool = True) -> dict[str, str]:
    """Copy a finished experiment into Langfuse: one experiment run per arm. Returns their addresses."""
    if (await find_summary(experiment_id)).get("saved"):
        raise ApiError(409, "runs_not_here", "Only the summary of this experiment is here, not its runs")
    try:
        return await langfuse_evals.push(experiment_id, traces=traces)
    except langfuse_evals.NotConfigured as e:
        raise ApiError(409, "langfuse_not_configured", str(e)) from e


RESULTS = CONFIG_PATH.parents[2] / "results"


def saved_experiments() -> dict[str, dict[str, Any]]:
    """Experiment summaries kept in results/, so a fresh copy of the repo can show them without their runs."""
    out = {}
    for f in sorted(RESULTS.glob("*.json")):
        try:
            d = json.loads(f.read_text() or "null")
        except ValueError:
            continue
        if isinstance(d, dict) and {"id", "name", "config", "arms", "runs"} <= d.keys():
            out[d["id"]] = d | {"saved": f"results/{f.name}"}
    return out


@api.get("/experiments")
async def list_experiments() -> list[dict[str, Any]]:
    async with sessions()() as db:
        found = [columns(e) for e in (await db.scalars(select(Experiment).order_by(Experiment.created_at.desc()))).all()]
    here = {str(e["id"]) for e in found}
    saved = [{k: d[k] for k in ("id", "name", "status", "created_at", "config", "saved")}
             for i, d in saved_experiments().items() if i not in here]
    return found + sorted(saved, key=lambda d: str(d["created_at"]), reverse=True)


async def find_summary(experiment_id: UUID) -> dict[str, Any]:
    got = await experiments.summary(experiment_id) or saved_experiments().get(str(experiment_id))
    if got is None:
        raise ApiError(404, "experiment_not_found", f"No experiment {experiment_id}")
    return got


@api.get("/experiments/{experiment_id}")
async def get_experiment(experiment_id: UUID) -> dict[str, Any]:
    return await find_summary(experiment_id)


@api.get("/experiments/{experiment_id}/frontier")
async def get_frontier(experiment_id: UUID) -> list[dict[str, Any]]:
    keep = ("arm", "runs", "cost_list_usd", "cost_cached_usd", "goal_completion", "seconds")
    return [{k: row[k] for k in keep} for row in (await find_summary(experiment_id))["arms"]]


@api.get("/experiments/{experiment_id}/causal")
async def get_causal(experiment_id: UUID) -> list[dict[str, Any]]:
    e = await find_summary(experiment_id)
    if e.get("saved"):
        f = RESULTS / f"forks-{e['name']}.json"
        return json.loads(f.read_text()) if f.exists() else []
    return await forks.causal(experiment_id)


@api.post("/runs/{run_id}/forks", status_code=201)
async def start_fork(run_id: UUID, req: c.StartFork) -> dict[str, str]:
    run = await find_run(run_id)
    if run.status not in ("done", "stopped"):
        raise ApiError(409, "run_not_finished", "Only a finished run can be forked")
    try:
        fid = await forks.create(run_id, req.event_seq, req.intervention_type, req.k)
    except forks.CannotFork as e:
        raise ApiError(409, "cannot_fork", str(e)) from e
    later(forks.execute(fid))
    return {"fork_id": str(fid)}


@api.get("/runs/{run_id}/forks")
async def list_forks(run_id: UUID) -> list[dict[str, Any]]:
    await find_run(run_id)
    return [columns(f) for f in await rows_for(Fork, run_id)]


@api.get("/forks/{fork_id}")
async def get_fork(fork_id: UUID) -> dict[str, Any]:
    got = await forks.detail(fork_id)
    if got is None:
        raise ApiError(404, "fork_not_found", f"No fork {fork_id}")
    return got


async def run_replay(case_id: UUID, n: int, model: str | None) -> None:
    try:
        got = await whowhen.replay(n, model)
    except Exception as e:
        got = {"error": str(e)[:300]}
    async with sessions()() as db:
        db.add(ReplayResult(case_id=case_id, predicted={"rows": got.pop("rows", [])}, metrics=got))
        await db.commit()


@api.post("/replay", status_code=201)
async def start_replay(req: c.StartReplay) -> dict[str, str]:
    if not whowhen.load(1):
        raise ApiError(409, "dataset_missing", "The Who&When files are not on this machine; see README")
    case = ReplayCase(id=uuid4(), source=req.dataset, trace_ref=f"first {req.n}", annotated_labels={})
    async with sessions()() as db:
        db.add(case)
        await db.commit()
    later(run_replay(case.id, req.n, req.classifier_config.get("model")))
    return {"replay_id": str(case.id)}


@api.get("/replay")
async def list_replays() -> list[dict[str, Any]]:
    async with sessions()() as db:
        return [columns(x) for x in (await db.scalars(select(ReplayCase))).all()]


@api.get("/replay/{replay_id}")
async def get_replay(replay_id: UUID) -> dict[str, Any]:
    async with sessions()() as db:
        if await db.get(ReplayCase, replay_id) is None:
            raise ApiError(404, "replay_not_found", f"No replay {replay_id}")
        got = await db.scalar(select(ReplayResult).where(ReplayResult.case_id == replay_id))
    return {"status": "done", **got.metrics, **got.predicted} if got else {"status": "running"}


@api.get("/results")
async def get_results() -> dict[str, Any]:
    """Saved results of the offline tests (judge report card, Who&When, leak test)."""
    folder = RESULTS
    return {p.stem: json.loads(p.read_text()) for p in sorted(folder.glob("*.json"))}
