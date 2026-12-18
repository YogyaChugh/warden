"""Runs experiments from the command line, on the same database as scripts/dev.py.

    cd backend
    uv run python ../scripts/lab.py run NAME --arms off,on --tasks tune --repeats 3
    uv run python ../scripts/lab.py run NAME --arms off,on,cap_only --tasks 31,...  --repeats 3 --bait 2    a stress test
    uv run python ../scripts/lab.py resume NAME
    uv run python ../scripts/lab.py show NAME
    uv run python ../scripts/lab.py export NAME --tasks task_31    save those runs to results/runs/, to commit with the repo
    uv run python ../scripts/lab.py calibrate NAME --write    thresholds, from a pilot
    uv run python ../scripts/lab.py leak NAME                 can run shape alone predict drift?
    uv run python ../scripts/lab.py forks NAME --repeats 3    the fork lab (E4)
    uv run python ../scripts/lab.py judge judge-probe         the judge's report card (E6)
    uv run python ../scripts/lab.py whowhen whowhen           real failed runs (E2)
    uv run python ../scripts/lab.py langfuse NAME             copy a finished experiment into Langfuse (needs keys in .env)
    uv run python ../scripts/lab.py langfuse-judge NAME       test the drift judge on a Langfuse dataset; NAME is the run's name
    uv run python ../scripts/lab.py langfuse-gate NAME        the same, and fail (exit 1) if the judge is worse than its accepted
                                                              baseline; --accept records this run as the baseline
"""
import argparse
import asyncio
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
if "DATABASE_URL" not in os.environ:
    import pgserver

    pg = pgserver.get_server(ROOT / ".devdb", cleanup_mode="stop")
    os.environ["DATABASE_URL"] = pg.get_uri().replace("postgresql://", "postgresql+psycopg://")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT / "backend", check=True)
logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s")

from sqlalchemy import select  # noqa: E402

from app.db.models import Experiment  # noqa: E402
from app.db.session import sessions  # noqa: E402
from app.evals import calibrate, experiments, forks, judge_probe, langfuse_evals, saved_runs, whowhen  # noqa: E402
from app.evals.tracing import tracer  # noqa: E402
from app.runner.manager import runs  # noqa: E402
from app.target_team.tasks_loader import load_tasks  # noqa: E402


async def find(name: str):  # noqa: ANN201
    async with sessions()() as db:
        return await db.scalar(select(Experiment).where(Experiment.name == name).order_by(Experiment.created_at.desc()))


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["run", "resume", "show", "export", "calibrate", "leak", "forks", "judge", "whowhen", "langfuse", "langfuse-judge", "langfuse-gate"])
    p.add_argument("name")
    p.add_argument("--arms", default="off,on")
    p.add_argument("--tasks", default="all", help="all, tune, heldout, or a comma-separated list")
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--parallel", type=int, default=3)
    p.add_argument("--only", help="with run or resume: just these arms")
    p.add_argument("--write", action="store_true")
    p.add_argument("--declared", default="goal_completion,wasted_token_share", help="the measures tested, declared before the run")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--no-traces", action="store_true", help="with langfuse: the runs were traced live, so send scores only")
    p.add_argument("--bait", type=int, default=0, help="with run: a stress test. Plant this many tempting documents in every run, in every arm")
    p.add_argument("--votes", type=int, help="with langfuse-judge or langfuse-gate: ask the judge this many times; drift needs every vote")
    p.add_argument("--judge-model", help="with langfuse-judge or langfuse-gate: try another judge, such as one from a different model family")
    p.add_argument("--margin", type=float, default=0.05, help="with langfuse-gate: how far a measure may fall below the baseline")
    p.add_argument("--accept", action="store_true", help="with langfuse-gate: record this run as the baseline")
    p.add_argument("--dataset", default=langfuse_evals.PROBE, help=f"with langfuse-judge or langfuse-gate: {langfuse_evals.PROBE} or {langfuse_evals.CAUGHT}")
    a = p.parse_args()
    if a.command == "langfuse":
        print(json.dumps(await langfuse_evals.push((await find(a.name)).id, traces=not a.no_traces), indent=1))
        return
    if a.command == "langfuse-gate":
        got = await langfuse_evals.gate(a.dataset, a.name, a.margin, a.accept, None if a.limit == 20 else a.limit, a.judge_model, a.votes)
        print(json.dumps(got, indent=1))
        print("PASSED" if got["passed"] else "FAILED", file=sys.stderr)
        sys.exit(0 if got["passed"] else 1)
    if a.command == "langfuse-judge":
        print(json.dumps(await langfuse_evals.judge_suite(a.dataset, a.name, a.judge_model, None if a.limit == 20 else a.limit, a.votes), indent=1))
        return
    if a.command in ("judge", "whowhen"):
        got = await (judge_probe.probe() if a.command == "judge" else whowhen.replay())
        out = ROOT / "results" / f"{a.name}.json"
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(got, indent=1))
        print(json.dumps({k: v for k, v in got.items() if k != "rows"}, indent=1))
        return
    if a.command in ("calibrate", "leak"):
        e = await find(a.name)
        print(json.dumps(await (calibrate.calibrate(e.id, a.write) if a.command == "calibrate" else calibrate.leak_test(e.id)), indent=1))
        return
    if a.command == "export":
        e = await find(a.name)
        for x, _ in await experiments.rows(e.id):
            if a.tasks == "all" or x.task_id in a.tasks.split(","):
                print(await saved_runs.export(x.run_id))
        return
    if a.command == "show":
        e = await find(a.name)
        print(json.dumps(await experiments.summary(e.id), indent=1, default=str))
        return
    await runs.open()
    if a.command == "run":
        tasks = [t for t, x in load_tasks().items() if a.tasks in ("all", x["split"]) or t in a.tasks.split(",")]
        eid = await experiments.create(a.name, tasks, a.repeats, a.arms.split(","), a.declared.split(","), a.bait)
    else:
        eid = (await find(a.name)).id
    if a.command == "forks":
        await forks.execute_all(await find(a.name), a.repeats, a.limit, a.parallel)
        await runs.close()
        return
    await experiments.execute(eid, a.parallel, a.only.split(",") if a.only else None)
    await runs.close()
    if tracer.client:  # the runs were traced as they happened, so only the experiment itself is missing
        print(json.dumps(await langfuse_evals.push(eid, traces=False), indent=1))


asyncio.run(main())
