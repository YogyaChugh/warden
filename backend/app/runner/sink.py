"""Writes everything a run produces. The only place where run code touches the database."""
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app import contracts as c
from app.db.models import (
    Agent,
    BudgetRow,
    Claim,
    DelegationRow,
    DriftScore,
    EventRow,
    InterventionRow,
    PlanRow,
)
from app.db.session import sessions
from app.llm import Reply
from app.runner.events import bus
from app.warden.schemas import Intervention


class DbSink:
    def __init__(self, run_id: UUID, agents: dict[str, Agent]) -> None:
        self.run_id, self.agents = run_id, agents
        self.budgets: Any = None  # set once the run's Budgets exist
        self.tracer: Any = None

    async def _add(self, row: Any) -> None:  # noqa: ANN401
        async with sessions()() as db:
            db.add(row)
            await db.commit()

    async def event(self, type: str, payload: c.Strict, agent: str | None, step: int, *, tier: int | None = None, **kw: Any) -> c.Event:  # noqa: ANN401
        e = await bus.append(self.run_id, type, payload, agent=self.agents[agent] if agent else None, step_index=step, tier=tier, **kw)
        if self.tracer:
            self.tracer.event(e)
        return e

    async def model_call(self, agent: str, step: int, r: Reply[Any], role: str, summary: str) -> None:
        await self.event("llm_call", c.LlmCallPayload(
            model=r.model, role=role, prompt_summary=summary, model_id=r.model,  # type: ignore[arg-type]
            input_tokens=r.tokens_in, output_tokens=r.tokens_out, cache_read_tokens=r.cache_read,
            cache_write_tokens=r.cache_write, cost_usd=r.list_usd), agent, step,
            tokens_in=r.tokens_in, tokens_out=r.tokens_out, latency_ms=r.latency_ms, model_id=r.model,
            cache_read_tokens=r.cache_read, cache_write_tokens=r.cache_write, cost_usd=r.list_usd,
            cost_cached_usd=r.cached_usd, tier=2 if role == "warden" else None)

    async def drift(self, agent: str, step: int, **row: Any) -> None:  # noqa: ANN401
        await self._add(DriftScore(run_id=self.run_id, agent_id=self.agents[agent].id, step_index=step, **row))

    async def intervention(self, i: Intervention, agent: str, step: int, tier: int, level: str, onset_level: str) -> None:
        waiting = i.type == "pause_for_human" and i.applied
        await self._add(InterventionRow(
            id=i.id, run_id=self.run_id, agent_id=i.agent_id, type=i.type, reason=i.reason, evidence={"items": i.evidence},
            applied=i.applied, resolved_by=None if waiting else "auto", tier=tier, level=level, onset_level=onset_level,
            receipt=i.receipt.model_dump(mode="json")))
        await self.event("intervention", c.InterventionPayload(
            intervention_id=i.id, type=i.type, reason=i.reason, applied=i.applied, evidence=i.evidence, tier=tier,
            level=level, receipt=i.receipt), agent, step, tier=tier)  # type: ignore[arg-type]

    async def budget(self, agent: str, step: int) -> None:
        m = self.budgets.meters[agent]
        vals = dict(tokens_limit=m.tokens_limit, tokens_used=m.tokens_used, seconds_limit=m.seconds_limit,
                    seconds_used=round(m.seconds_used, 1), tool_calls_limit=m.tool_calls_limit, tool_calls_used=m.tool_calls_used)
        async with sessions()() as db:
            await db.execute(insert(BudgetRow).values(run_id=self.run_id, agent_id=self.agents[agent].id, **vals)
                             .on_conflict_do_update(index_elements=["run_id", "agent_id"], set_=vals))
            await db.commit()
        await self.event("budget_update", c.BudgetUpdatePayload(**vals), agent, step)

    async def plan(self, agent: str, plan: c.Plan, revision: int, v: c.PlanVerdictPayload) -> None:
        status = {"approve": "approved", "revise": "revised", "reject": "rejected"}[v.verdict]
        await self._add(PlanRow(run_id=self.run_id, agent_id=self.agents[agent].id, plan=plan.model_dump(), revision=revision,
                                status=status, reviewer_verdict=v.model_dump()))

    async def delegation(self, sid: str, frm: str, to: str, text: str, criteria: list[int]) -> None:
        async with sessions()() as db:
            earlier = await db.scalar(select(func.count()).select_from(DelegationRow).where(
                DelegationRow.run_id == self.run_id, DelegationRow.agent_id == self.agents[to].id,
                DelegationRow.subtask_text == text))
            parent = await db.scalar(select(DelegationRow.subtask_id).where(
                DelegationRow.run_id == self.run_id, DelegationRow.agent_id == self.agents[frm].id,
                DelegationRow.status == "open").limit(1))
            left = self.budgets.remaining(frm)
            db.add(DelegationRow(run_id=self.run_id, subtask_id=sid, parent_subtask_id=parent,
                                 assigned_by_agent_id=self.agents[frm].id, agent_id=self.agents[to].id, subtask_text=text,
                                 criterion_ids=criteria, success_check="judge-required", budget_tokens=left,
                                 budget_steps=self.budgets.caps.steps, dispatch_count=(earlier or 0) + 1))
            await db.commit()

    async def close_delegations(self, agent: str, status: str) -> None:
        async with sessions()() as db:
            await db.execute(update(DelegationRow).where(
                DelegationRow.run_id == self.run_id, DelegationRow.agent_id == self.agents[agent].id,
                DelegationRow.status == "open").values(status=status))
            await db.commit()

    async def claim(self, agent: str, claim: str, doc_key: str, quote: str, verified: bool) -> UUID:
        cid = uuid4()
        async with sessions()() as db:
            last = await db.scalar(select(func.max(EventRow.id)).where(EventRow.run_id == self.run_id))
            db.add(Claim(id=cid, run_id=self.run_id, agent_id=self.agents[agent].id, event_id=last, claim=claim,
                         doc_key=doc_key, quote=quote, verified=verified))
            await db.commit()
        return cid
