"""Starts, tracks and stops runs. One background task per run."""
import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select, update

from app.config import config_hash, run_config
from app.contracts import InterventionPayload, RunState, RunStatusPayload
from app.db.models import Agent, InterventionRow, Run
from app.db.session import sessions
from app.fixtures import demo_run
from app.runner.events import ENDED, bus

log = logging.getLogger(__name__)


@dataclass
class Live:
    task: asyncio.Task[None] | None = None
    warden_killed: bool = False
    resume: asyncio.Event = field(default_factory=asyncio.Event)


class RunManager:
    def __init__(self) -> None:
        self.live: dict[UUID, Live] = {}
        self.fixture_delay = 0.4  # seconds between scripted events

    async def start(self, task: dict[str, Any], warden_enabled: bool, overrides: dict[str, Any]) -> UUID:
        config = run_config(task["id"], warden_enabled, overrides)
        run_id = uuid4()
        run = Run(id=run_id, task_id=task["id"], goal=task["goal"], config=config,
                  config_hash=config_hash(config), split=task.get("split"))
        agents: dict[str, Agent] = {}
        async with sessions()() as db:
            db.add(run)
            await db.flush()
            for name, role, parent in demo_run.AGENTS:
                agents[name] = Agent(id=uuid4(), run_id=run_id, name=name, role=role,
                                     parent_agent_id=agents[parent].id if parent else None)
                db.add(agents[name])
                await db.flush()
            await db.commit()
        live = self.live[run_id] = Live()
        live.task = asyncio.create_task(self._execute(run, agents, live))
        return run_id

    async def set_status(self, run_id: UUID, status: RunState, reason: str = "") -> bool:
        """False if the run had already ended: the first ending wins."""
        values: dict[str, Any] = {"status": status}
        if status in ENDED:
            values["ended_at"] = func.now()
        async with sessions()() as db:
            changed = await db.execute(
                update(Run).where(Run.id == run_id, Run.status.not_in(ENDED)).values(**values))
            await db.commit()
        if changed.rowcount:
            await bus.append(run_id, "run_status", RunStatusPayload(status=status, reason=reason))
        return bool(changed.rowcount)

    async def _execute(self, run: Run, agents: dict[str, Agent], live: Live) -> None:
        try:
            await self.set_status(run.id, "running", "scripted fixture, not real agents")
            events = demo_run.script(run.goal, run.config_hash, run.config["warden_enabled"])
            for step, (type_, who, payload) in enumerate(events, 1):
                await asyncio.sleep(self.fixture_delay)
                agent = agents[who] if who else None
                if isinstance(payload, InterventionPayload):
                    payload.applied = payload.applied and not live.warden_killed
                    await self._store_intervention(run.id, agent, payload)
                await bus.append(run.id, type_, payload, agent=agent, step_index=step)
                if type_ == "final_report":
                    async with sessions()() as db:
                        await db.execute(update(Run).where(Run.id == run.id).values(final_report=payload.text))
                        await db.commit()
            await self.set_status(run.id, "done")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.exception("run %s failed", run.id)
            await self.set_status(run.id, "failed", f"{type(e).__name__}: {e}")
        finally:
            self.live.pop(run.id, None)

    async def _store_intervention(self, run_id: UUID, agent: Agent | None, p: InterventionPayload) -> None:
        async with sessions()() as db:
            db.add(InterventionRow(
                id=p.intervention_id, run_id=run_id, agent_id=agent.id if agent else None, type=p.type,
                reason=p.reason, evidence={"items": p.evidence}, applied=p.applied, resolved_by="auto",
                tier=p.tier, level=p.level,
                receipt=p.receipt.model_dump(mode="json") if p.receipt else None))
            await db.commit()

    async def stop(self, run_id: UUID, reason: str) -> bool:
        # Cancel first: nothing may be logged after the run's final status.
        live = self.live.get(run_id)
        if live and live.task:
            live.task.cancel()
            await asyncio.gather(live.task, return_exceptions=True)
        return await self.set_status(run_id, "stopped", reason)

    async def kill_warden(self, run_id: UUID) -> bool:
        live = self.live.get(run_id)
        if not live:
            return False
        live.warden_killed = True
        await bus.append(run_id, "run_status", RunStatusPayload(
            status="running", reason="Warden turned off; hard budget still applies"))
        return True

    async def recover(self) -> None:
        """After a crash nothing is executing, so anything still 'running' is an orphan."""
        async with sessions()() as db:
            ids = (await db.scalars(select(Run.id).where(Run.status.not_in(ENDED)))).all()
        for run_id in ids:
            await self.set_status(run_id, "failed", "the server restarted during this run")

    async def shutdown(self) -> None:
        for run_id in list(self.live):
            await self.stop(run_id, "the server is shutting down")


runs = RunManager()
