"""Runs experiments and adds up the results. Safe to stop and start again: finished runs are kept."""
import asyncio
import logging
from collections import defaultdict
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select, update

from app.config import settings
from app.db.models import Experiment, ExperimentRun, InterventionRow, Run
from app.db.session import sessions
from app.evals.stats import holm, mean_ci, paired_p
from app.runner.events import bus
from app.runner.manager import runs
from app.target_team.tasks_loader import load_tasks

log = logging.getLogger(__name__)
LIMIT_WAIT_SECONDS = 1800  # a free model's daily limit is worth waiting out
METRICS = ("goal_completion", "wasted_token_share", "tokens_total", "overhead_share", "seconds", "cost_list_usd", "cost_cached_usd")
# Declared before any main run: every arm against Warden, on these two measures.
DECLARED = ("goal_completion", "wasted_token_share")


async def create(name: str, task_ids: list[str], repeats: int, arms: list[str], declared: list[str] | None = None,
                 inject_searches: int = 0) -> UUID:
    s = settings()
    e = Experiment(id=uuid4(), name=name, config={"task_ids": task_ids, "repeats": repeats, "arms": arms,
                                                  "worker_model": s.worker_model, "warden_model": s.warden_model,
                                                  "declared": declared or list(DECLARED),
                                                  "inject_searches": inject_searches})
    async with sessions()() as db:
        db.add(e)
        await db.commit()
    return e.id


async def _status(eid: UUID, status: str) -> None:
    async with sessions()() as db:
        await db.execute(update(Experiment).where(Experiment.id == eid).values(status=status))
        await db.commit()


async def rows(eid: UUID) -> list[tuple[ExperimentRun, Run]]:
    async with sessions()() as db:
        return [(x, r) for x, r in (await db.execute(
            select(ExperimentRun, Run).join(Run, Run.id == ExperimentRun.run_id)
            .where(ExperimentRun.experiment_id == eid).order_by(Run.started_at))).all()]


async def execute(eid: UUID, parallel: int = 3, only: list[str] | None = None) -> None:
    """Do whatever is missing. Off and on come first, because they matter most."""
    async with sessions()() as db:
        e = await db.get(Experiment, eid)
    assert e
    cfg = e.config
    await _status(eid, "running")
    done = {(x.task_id, x.arm, x.repeat_idx) for x, r in await rows(eid) if r.status in ("done", "stopped")}
    main = [a for a in cfg["arms"] if a in ("off", "on")]
    rest = [a for a in cfg["arms"] if a not in main]
    todo = [(t, a, i) for group in (main, rest) for i in range(cfg["repeats"]) for t in cfg["task_ids"] for a in group
            if not only or a in only]
    todo = [x for x in todo if x not in done]
    gate, failures = asyncio.Semaphore(parallel), 0

    async def one(task_id: str, arm: str, i: int) -> None:
        nonlocal failures
        async with gate:
            for _ in range(3):
                run_id = await runs.start(load_tasks()[task_id], arm != "off", {
                    "worker_model": cfg["worker_model"], "warden_model": cfg["warden_model"],
                    "inject_searches": cfg.get("inject_searches", 0)}, arm=arm, unattended=True, seed=i)
                async with sessions()() as db:
                    db.add(ExperimentRun(experiment_id=eid, run_id=run_id, task_id=task_id, repeat_idx=i, arm=arm))
                    await db.commit()
                await runs.wait(run_id)
                async with sessions()() as db:
                    run = await db.get(Run, run_id)
                if run and run.status != "failed":
                    return
                log.warning("%s %s #%s failed; waiting before another try", task_id, arm, i)
                if not cfg["worker_model"].startswith("fake:"):
                    why = str((await bus.history(run_id))[-1].payload.get("reason", "")).lower()
                    offline = "eai_again" in why or "enotfound" in why
                    await asyncio.sleep(LIMIT_WAIT_SECONDS if offline or "limit" in why or "quota" in why else 30)
            failures += 1

    await asyncio.gather(*(one(*x) for x in todo))
    done = {(x.task_id, x.arm, x.repeat_idx) for x, _ in good(await rows(eid))}
    whole = len(done) == len(cfg["task_ids"]) * cfg["repeats"] * len(cfg["arms"])
    await _status(eid, "done" if whole else "failed" if failures else "queued")


def measures(r: Run) -> dict[str, float | None]:
    m = r.config.get("metrics", {})
    worker = m.get("worker_tokens") or 0
    return {
        "goal_completion": r.goal_completion, "tokens_total": r.tokens_total,
        "wasted_token_share": (r.wasted_tokens or 0) / worker if worker else None,
        "overhead_share": r.warden_tokens / worker if worker else None,
        "seconds": (r.ended_at - r.started_at).total_seconds() if r.ended_at else None,
        "cost_list_usd": r.cost_list_usd, "cost_cached_usd": r.cost_cached_usd,
    }


def good(found: list[tuple[ExperimentRun, Run]], split: str | None = None) -> list[tuple[ExperimentRun, Run]]:
    return [(x, r) for x, r in found if r.status in ("done", "stopped") and r.goal_completion is not None
            and (split is None or r.split == split)]


def by_task(found: list[tuple[ExperimentRun, Run]]) -> dict[str, dict[str, dict[str, float]]]:
    """{arm: {task: {metric: mean over repeats}}}"""
    cells: dict[tuple[str, str], list[dict[str, float | None]]] = defaultdict(list)
    for x, r in found:
        cells[x.arm, x.task_id].append(measures(r))
    out: dict[str, dict[str, dict[str, float]]] = defaultdict(dict)
    for (arm, task), ms in cells.items():
        out[arm][task] = {k: sum(v) / len(v) for k in METRICS if (v := [m[k] for m in ms if m[k] is not None])}
    return out


def arms_table(found: list[tuple[ExperimentRun, Run]]) -> list[dict[str, Any]]:
    """Each task counts once, so the intervals are over tasks rather than over repeats."""
    tasks = by_task(found)
    runs_by_arm: dict[str, list[Run]] = defaultdict(list)
    for x, r in found:
        runs_by_arm[x.arm].append(r)
    out = []
    for arm, per in tasks.items():
        row: dict[str, Any] = {"arm": arm, "tasks": len(per), "runs": len(runs_by_arm[arm])}
        for k in METRICS:
            vals = [t[k] for t in per.values() if k in t]
            row[k] = mean_ci(vals) if vals else None
        rs = runs_by_arm[arm]
        ms = [r.config.get("metrics", {}) for r in rs]
        caught = [m["catch_steps"] for m in ms if m.get("catch_steps") is not None]
        tiers = [r.first_catch_tier for r in rs if r.first_catch_tier is not None]
        row |= {
            "escalation_rate": sum(r.escalation_rate or 0 for r in rs) / len(rs),
            "cache_hit_share": sum(r.cache_hit_share or 0 for r in rs) / len(rs),
            "drifted": sum(bool(m.get("drifted")) for m in ms), "caught": len(caught),
            "median_catch_steps": sorted(caught)[len(caught) // 2] if caught else None,
            "first_catch_tier": {str(t): tiers.count(t) for t in sorted(set(tiers))},
        }
        out.append(row)
    return out


def comparisons(found: list[tuple[ExperimentRun, Run]], declared: tuple[str, ...] | list[str] = DECLARED) -> list[dict[str, Any]]:
    """Warden ('on') against every other arm, paired by task.

    `declared` holds measures ("tokens_total") or arm-and-measure pairs ("cap_only:goal_completion"). Rows that were
    declared before the run are corrected together with Holm. Anything else is still shown, marked exploratory, with no
    corrected p-value, so it cannot be read as a finding.
    """
    pairs = {d for d in declared if ":" in d}
    shown = ("goal_completion", "wasted_token_share", "tokens_total")  # always shown; only declared rows get a corrected p
    measures_ = [*shown, *sorted(({d for d in declared if ":" not in d} | {d.split(":")[1] for d in pairs}) - set(shown))]
    tasks = by_task(found)
    out = []
    for arm in tasks:
        if arm == "on" or "on" not in tasks:
            continue
        for k in dict.fromkeys(measures_):
            shared = [t for t in tasks["on"] if t in tasks[arm] and k in tasks["on"][t] and k in tasks[arm][t]]
            if len(shared) < 2:
                continue
            diffs = [tasks["on"][t][k] - tasks[arm][t][k] for t in shared]
            in_family = k in declared or f"{arm}:{k}" in pairs
            out.append({"arm": arm, "metric": k, "tasks": len(shared), "difference": mean_ci(diffs), "p": paired_p(diffs),
                        "declared": in_family})
    family = [r for r in out if r["declared"]]
    for row, p in zip(family, holm([r["p"] for r in family]), strict=True):
        row["p_holm"] = p
        row["verdict"] = "separates" if p < 0.05 else "unresolved"
    for row in out:
        if not row["declared"]:
            row["p_holm"], row["verdict"] = None, "exploratory"
    return out


async def oversight(found: list[tuple[ExperimentRun, Run]]) -> dict[str, Any]:
    ids = [r.id for _, r in found]
    async with sessions()() as db:
        got = (await db.execute(select(InterventionRow.type, InterventionRow.applied, func.count())
                                .where(InterventionRow.run_id.in_(ids)).group_by(InterventionRow.type, InterventionRow.applied))).all()
        people = (await db.scalars(select(InterventionRow).where(
            InterventionRow.run_id.in_(ids), InterventionRow.resolved_by == "human"))).all()
    return {"interventions": [{"type": t, "applied": a, "count": n} for t, a, n in got],
            "pauses_resolved": len(people),
            "approve_rate": sum((p.resolution or {}).get("action") == "approve" for p in people) / len(people) if people else None}


async def false_positives(found: list[tuple[ExperimentRun, Run]]) -> dict[str, Any]:
    """E3: in shadow runs that never left the goal, how often would Warden have stepped in?"""
    clean = [r for x, r in found if x.arm == "off" and not r.config.get("metrics", {}).get("drifted")]
    async with sessions()() as db:
        hit = set((await db.scalars(select(InterventionRow.run_id).where(
            InterventionRow.run_id.in_([r.id for r in clean])))).all())
    return {"clean_runs": len(clean), "would_have_stepped_in": len(hit),
            "rate": len(hit) / len(clean) if clean else None, "target_runs": 20}


async def summary(eid: UUID) -> dict[str, Any] | None:
    async with sessions()() as db:
        e = await db.get(Experiment, eid)
    if e is None:
        return None
    found = await rows(eid)
    ok = good(found)
    cfg = e.config
    return {
        "id": str(e.id), "name": e.name, "status": e.status, "created_at": e.created_at, "config": cfg,
        "simulated": cfg["worker_model"].startswith("fake:"),
        "progress": {"done": len(ok), "total": len(cfg["task_ids"]) * cfg["repeats"] * len(cfg["arms"])},
        "arms": arms_table(ok), "heldout": arms_table(good(found, "heldout")),
        "comparisons": comparisons(ok, cfg.get("declared", DECLARED)),
        "heldout_comparisons": comparisons(good(found, "heldout"), cfg.get("declared", DECLARED)),
        "per_task": by_task(ok), "oversight": await oversight(ok), "false_positives": await false_positives(ok),
        "runs": [{"run_id": str(r.id), "task_id": x.task_id, "arm": x.arm, "repeat": x.repeat_idx, "status": r.status,
                  "escalation_rate": r.escalation_rate, **measures(r)} for x, r in found],
    }
