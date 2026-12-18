"""Real runs kept as files in results/runs/, so a fresh copy of the repo can show and replay them.

A file holds every stored row of one run. Loading puts the rows back under the same ids. The answer-key labels
on events and the LangGraph checkpoints are left out, so a loaded run can be watched but not forked.
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import insert, select

from app.config import CONFIG_PATH
from app.db.models import (
    Agent,
    BudgetRow,
    ChaosInjection,
    Claim,
    DelegationRow,
    DriftScore,
    EventRow,
    Experiment,
    ExperimentRun,
    InterventionRow,
    PlanRow,
    Run,
)
from app.db.session import sessions

log = logging.getLogger(__name__)
FOLDER = CONFIG_PATH.parents[2] / "results" / "runs"
# In the order they must be inserted. Events lose their database id; (run, seq) identifies them.
TABLES = (Agent, EventRow, BudgetRow, DriftScore, InterventionRow, PlanRow, DelegationRow, Claim, ChaosInjection)
SKIP = {"events": {"id", "gt_label"}, "claims": {"event_id"}}
ROLE_ORDER = {"manager": 0, "sub_manager": 1, "worker": 2}


def plain(row: Any, skip: set[str] = frozenset()) -> dict[str, Any]:  # noqa: ANN401
    return {k.key: getattr(row, k.key) for k in row.__table__.columns if k.key not in skip}


def typed(model: Any, row: dict[str, Any]) -> dict[str, Any]:  # noqa: ANN401
    """JSON gave back strings; turn ids and times into what the columns hold."""
    out = {}
    for col in model.__table__.columns:
        if col.key not in row:
            continue
        v = row[col.key]
        if isinstance(v, str):
            kind = col.type.python_type
            v = UUID(v) if kind is UUID else datetime.fromisoformat(v) if kind is datetime else v
        out[col.key] = v
    return out


async def export(run_id: UUID, folder: Path = FOLDER) -> Path:
    async with sessions()() as db:
        run = await db.get(Run, run_id)
        if run is None:
            raise LookupError(f"No run {run_id}")
        link = (await db.execute(select(ExperimentRun, Experiment).join(Experiment, Experiment.id == ExperimentRun.experiment_id)
                                 .where(ExperimentRun.run_id == run_id))).first()
        data: dict[str, Any] = {
            "saved_from": {"experiment": link[1].name, "arm": link[0].arm, "repeat": link[0].repeat_idx} if link
            else {"experiment": "", "arm": run.config.get("arm") or ("on" if run.config["warden_enabled"] else "off"), "repeat": 0},
            "run": plain(run),
        }
        for model in TABLES:
            name = model.__tablename__
            found = (await db.scalars(select(model).where(model.run_id == run_id))).all()
            data[name] = [plain(r, SKIP.get(name, set())) for r in found]
    data["agents"].sort(key=lambda a: ROLE_ORDER[a["role"]])
    data["events"].sort(key=lambda e: e["seq"])
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{run.task_id}-{data['saved_from']['arm']}-{str(run_id)[:8]}.json"
    out.write_text(json.dumps(data, default=str, separators=(",", ":")))
    return out


async def load(folder: Path = FOLDER) -> int:
    """Add every saved run that this database does not have yet. Returns how many were added."""
    added = 0
    for f in sorted(folder.glob("*.json")):
        try:
            data = json.loads(f.read_text())
            run = typed(Run, data["run"])
            async with sessions()() as db:
                if await db.get(Run, run["id"]) is not None:
                    continue
                run["config"] = run["config"] | {"saved": {"file": f"results/runs/{f.name}", **data.get("saved_from", {})}}
                await db.execute(insert(Run), [run])
                for model in TABLES:
                    rows = [typed(model, r) for r in data.get(model.__tablename__, [])]
                    for group in ([[r] for r in rows] if model is Agent else [rows]):  # a lead's row must exist before its workers'
                        if group:
                            await db.execute(insert(model), group)
                await db.commit()
            added += 1
        except Exception:  # noqa: BLE001  one bad file must not stop the app from starting
            log.exception("could not load the saved run in %s", f.name)
    return added


def pairs(rows: list[Run]) -> list[dict[str, Any]]:
    """Saved runs of the same task and experiment, one with Warden off and one with it on."""
    by: dict[tuple[str, str, int], dict[str, Run]] = {}
    for r in rows:
        s = r.config.get("saved") or {}
        if s.get("arm") in ("off", "on"):
            by.setdefault((s.get("experiment", ""), r.task_id, s.get("repeat", 0)), {})[s["arm"]] = r
    return [{"experiment": exp, "task_id": task, "goal": p["off"].goal, "off": str(p["off"].id), "on": str(p["on"].id),
             "model": p["on"].config["models"]["worker"],
             "tokens": {a: p[a].tokens_total for a in ("off", "on")},
             "goal_completion": {a: p[a].goal_completion for a in ("off", "on")}}
            for (exp, task, _), p in sorted(by.items()) if len(p) == 2]
