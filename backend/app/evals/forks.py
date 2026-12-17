"""The fork lab: replay one moment twice, with and without a step-in, and see which ends better.

Safe only because every tool is read-only, so a restored moment sees exactly the same world.
Both branches run with Warden in shadow mode, so the one step-in being graded is the only difference.
"""
import asyncio
import random
from collections import defaultdict
from typing import Any, cast
from uuid import UUID, uuid4

from sqlalchemy import func, select, update

from app.config import file_config
from app.db.models import (
    Agent,
    DriftScore,
    EventRow,
    Experiment,
    ExperimentRun,
    Fork,
    ForkBranch,
    Run,
)
from app.db.session import sessions
from app.evals.experiments import measures
from app.evals.stats import mean_ci
from app.runner.manager import runs
from app.target_team import corpus_store
from app.target_team.graph import State, apply_intervention, fresh_state, goal_order
from app.target_team.tasks_loader import load_tasks

TYPES = ("warn", "force_replan", "cut_budget", "rollback_retry", "refocus")


class CannotFork(Exception):
    pass


async def create(run_id: UUID, event_seq: int, kind: str, k: int = 3) -> UUID:
    async with sessions()() as db:
        event = await db.scalar(select(EventRow).where(EventRow.run_id == run_id, EventRow.seq == event_seq))
        if event is None or event.agent_id is None:
            raise CannotFork("There is no agent step at that event")
        f = Fork(id=uuid4(), run_id=run_id, checkpoint_id=f"step-{event.step_index - 1}", fire_event_seq=event_seq,
                 intervention_type=kind, k=k)
        db.add(f)
        await db.commit()
    return f.id


async def _onset(run_id: UUID, agent_id: UUID, step: int) -> int:
    """Where this agent's drift statistic last left zero, as Warden saw it."""
    async with sessions()() as db:
        last = await db.scalar(select(func.max(DriftScore.step_index)).where(
            DriftScore.run_id == run_id, DriftScore.agent_id == agent_id, DriftScore.step_index < step,
            DriftScore.cusum_stat == 0))
    return (last or 0) + 1


async def _state(run_id: UUID, step: int) -> State:
    state = fresh_state() if step <= 0 else await runs.state_at(run_id, step)
    if state is None:
        raise CannotFork(f"No saved state after step {step}")
    return state


async def execute(fork_id: UUID, parallel: asyncio.Semaphore | None = None) -> None:
    gate = parallel or asyncio.Semaphore(2)
    async with sessions()() as db:
        f = await db.get(Fork, fork_id)
        assert f
        run = await db.get(Run, f.run_id)
        event = await db.scalar(select(EventRow).where(EventRow.run_id == f.run_id, EventRow.seq == f.fire_event_seq))
        assert run and event
        agent = await db.get(Agent, event.agent_id)
        assert agent
        used = await db.scalar(select(func.coalesce(func.sum(EventRow.tokens_in + EventRow.tokens_out), 0)).where(
            EventRow.run_id == f.run_id, EventRow.step_index < event.step_index, EventRow.type == "llm_call",
            EventRow.payload["role"].astext == "worker")) or 0
        await db.execute(update(Fork).where(Fork.id == fork_id).values(status="running"))
        await db.commit()
    task, step, kind = load_tasks()[run.task_id], event.step_index, f.intervention_type
    reason = str(event.payload.get("reason") or "The work has drifted away from the goal")
    limit = run.config.get("overrides", {}).get("token_budget", task["token_budget"])

    try:
        base = await _state(f.run_id, step - 1)
        start, changes = base, cast(dict[str, Any], {"next": base["next"]})
        if kind == "rollback_retry":
            start = await _state(f.run_id, await _onset(f.run_id, agent.id, step) - 1)
            changes = {"next": start["next"]}
        ranked = None
        if kind == "refocus":
            ranked = await goal_order([k for k in base["candidates"] if k not in base["read"]], task["goal"], task["priorities"],
                                      [x["text"] for x in task["success_criteria"]], corpus_store.docs().get)
        apply_intervention(base, changes, agent.name, kind, reason, None, task["goal"], task["priorities"], ranked)
        if kind == "rollback_retry":
            changes |= {"next": start["next"], "step": base["step"], "agent_steps": base["agent_steps"], "rollback_to": None}
        treated = cast(State, {**start, **changes})

        async def one(branch: str, i: int) -> None:
            overrides: dict[str, Any] = {f"{k}_model": run.config["models"][k] for k in ("worker", "warden")}
            overrides["token_budget"] = limit if branch == "placebo" or kind != "cut_budget" else used + (limit - used) // 2
            async with gate:
                rid = await runs.start(task, False, overrides, arm="off", unattended=True, seed=i, fork={
                    "fork_id": fork_id, "branch": branch, "state": base if branch == "placebo" else treated, "used": used})
                await runs.wait(rid)
            async with sessions()() as db:
                r = await db.get(Run, rid)
                assert r
                ok = None if r.status == "failed" else (r.goal_completion or 0) >= file_config()["warden"]["success_goal_completion"]
                db.add(ForkBranch(fork_id=fork_id, branch=branch, sample_idx=i, run_id=rid, success=ok))
                await db.commit()

        await asyncio.gather(*(one(b, i) for i in range(f.k) for b in ("placebo", "treated")))
        status = "done"
    except CannotFork:
        status = "failed"
    async with sessions()() as db:
        await db.execute(update(Fork).where(Fork.id == fork_id).values(status=status))
        await db.commit()


async def detail(fork_id: UUID) -> dict[str, Any] | None:
    async with sessions()() as db:
        f = await db.get(Fork, fork_id)
        if f is None:
            return None
        got = (await db.execute(select(ForkBranch, Run).join(Run, Run.id == ForkBranch.run_id)
                                .where(ForkBranch.fork_id == fork_id).order_by(ForkBranch.sample_idx))).all()
    branches = [{"branch": b.branch, "sample": b.sample_idx, "run_id": str(b.run_id), "success": b.success, **measures(r)} for b, r in got]
    pairs = pair_up(branches)
    return {"id": str(f.id), "run_id": str(f.run_id), "event_seq": f.fire_event_seq, "intervention_type": f.intervention_type,
            "k": f.k, "status": f.status, "branches": branches, "pairs": pairs,
            "verdict": max(("rescue", "harm", "no_change"), key=[p["outcome"] for p in pairs].count) if pairs else None}


def pair_up(branches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    at = {(b["branch"], b["sample"]): b for b in branches if b["success"] is not None}
    out = []
    for (branch, i), p in sorted(at.items()):
        t = at.get(("treated", i))
        if branch != "placebo" or not t:
            continue
        w = [x["wasted_token_share"] for x in (t, p)]
        out.append({
            "sample": i, "waste_difference": w[0] - w[1] if None not in w else None,
            "token_difference": t["tokens_total"] - p["tokens_total"],
            "goal_difference": t["goal_completion"] - p["goal_completion"],
            "outcome": "no_change" if p["success"] == t["success"] else ("rescue" if t["success"] else "harm")})
    return out


def _net_interval(forks: list[list[dict[str, Any]]], n: int = 4000) -> tuple[float, float]:
    """Resample whole forks: samples from one moment are not independent."""
    rng, draws = random.Random(0), []
    for _ in range(n):
        ps = [p for f in rng.choices(forks, k=len(forks)) for p in f]
        draws.append(sum((p["outcome"] == "rescue") - (p["outcome"] == "harm") for p in ps) / len(ps))
    draws.sort()
    return draws[int(0.025 * n)], draws[int(0.975 * n)]


async def causal(eid: UUID | None = None) -> list[dict[str, Any]]:
    q = select(Fork.id).where(Fork.status == "done")
    if eid:
        q = q.where(Fork.run_id.in_(select(ExperimentRun.run_id).where(ExperimentRun.experiment_id == eid)))
    async with sessions()() as db:
        ids = (await db.scalars(q)).all()
    by_type: dict[str, list[list[dict[str, Any]]]] = defaultdict(list)
    for i in ids:
        d = await detail(i)
        if d and d["pairs"]:
            by_type[d["intervention_type"]].append(d["pairs"])
    out = []
    for kind, forks in sorted(by_type.items()):
        ps = [p for f in forks for p in f]
        n = {o: sum(p["outcome"] == o for p in ps) for o in ("rescue", "harm", "no_change")}
        low, high = _net_interval(forks)
        waste = [p["waste_difference"] for p in ps if p["waste_difference"] is not None]
        out.append({"type": kind, "forks": len(forks), "pairs": len(ps), **n, "rescue_rate": n["rescue"] / len(ps),
                    "harm_rate": n["harm"] / len(ps), "net": (n["rescue"] - n["harm"]) / len(ps), "net_low": low, "net_high": high,
                    "waste_difference": mean_ci(waste) if waste else None,
                    "token_difference": mean_ci([p["token_difference"] for p in ps]),
                    "goal_difference": mean_ci([p["goal_difference"] for p in ps]),
                    "keep": n["harm"] < n["rescue"]})
    return out


async def pick_points(experiment: Experiment, limit: int = 30) -> list[tuple[UUID, int, str]]:
    """Moments where shadow Warden would have stepped in. Types are dealt out in turn, so each gets graded."""
    async with sessions()() as db:
        got = (await db.execute(
            select(EventRow.run_id, EventRow.seq).join(ExperimentRun, ExperimentRun.run_id == EventRow.run_id).join(Run, Run.id == EventRow.run_id)
            .where(ExperimentRun.experiment_id == experiment.id, ExperimentRun.arm == "off", EventRow.type == "intervention",
                   Run.status.in_(("done", "stopped")), EventRow.step_index > 1)
            .order_by(EventRow.run_id, EventRow.seq))).all()
    random.Random(0).shuffle(got := list(got))
    return [(r, s, TYPES[i % len(TYPES)]) for i, (r, s) in enumerate(got[:limit])]


async def execute_all(experiment: Experiment, k: int, limit: int, parallel: int = 3) -> None:
    gate = asyncio.Semaphore(parallel)
    async with sessions()() as db:
        have = set((await db.scalars(select(Fork.run_id).where(Fork.status == "done"))).all())
    todo = [(r, s, kind) for r, s, kind in await pick_points(experiment, limit) if r not in have]
    forks = [await create(r, s, kind, k) for r, s, kind in todo]
    await asyncio.gather(*(execute(f, gate) for f in forks))  # the gate limits the branches running at once
