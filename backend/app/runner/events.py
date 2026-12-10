"""The event spine: validate, store, then push to live listeners."""
import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator
from uuid import UUID

from sqlalchemy import func, select

from app.contracts import PAYLOADS, AgentRef, Event, Strict, Usage
from app.db.models import Agent, EventRow
from app.db.session import sessions

ENDED = {"done", "failed", "stopped"}


def is_end(e: Event) -> bool:
    return e.type == "run_status" and e.payload["status"] in ENDED


def to_event(row: EventRow, agent: Agent | None) -> Event:
    """The only way an event leaves the database. Ground truth is deliberately not here."""
    return Event(
        run_id=row.run_id, seq=row.seq, ts=row.ts, type=row.type, step_index=row.step_index,
        agent=AgentRef(id=agent.id, name=agent.name, role=agent.role) if agent else None,
        payload=row.payload,
        usage=Usage(tokens_in=row.tokens_in, tokens_out=row.tokens_out, latency_ms=row.latency_ms),
        langfuse_observation_id=row.langfuse_observation_id,
    )


class EventBus:
    """Assumes one API process, which is all the spec needs; the unique (run_id, seq)
    index catches it if that ever stops being true."""

    def __init__(self) -> None:
        self._locks: dict[UUID, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._listeners: dict[UUID, set[asyncio.Queue[Event]]] = defaultdict(set)

    async def append(
        self, run_id: UUID, type: str, payload: Strict, *, agent: Agent | None = None,
        step_index: int = 0, tokens_in: int = 0, tokens_out: int = 0, latency_ms: int = 0,
        tier: int | None = None, model_id: str | None = None, cache_read_tokens: int = 0,
        cache_write_tokens: int = 0, cost_usd: float = 0.0, cost_cached_usd: float = 0.0,
    ) -> Event:
        if PAYLOADS.get(type) is not payload.__class__:
            raise TypeError(f"{type!r} events cannot carry {payload.__class__.__name__}")
        # Held through publishing, so listeners see events in seq order.
        async with self._locks[run_id], sessions()() as db:
            last = await db.scalar(select(func.max(EventRow.seq)).where(EventRow.run_id == run_id))
            row = EventRow(
                run_id=run_id, seq=(last or 0) + 1, type=type, step_index=step_index,
                agent_id=agent.id if agent else None, payload=payload.model_dump(mode="json"),
                tokens_in=tokens_in, tokens_out=tokens_out, latency_ms=latency_ms, tier=tier,
                model_id=model_id, cache_read_tokens=cache_read_tokens,
                cache_write_tokens=cache_write_tokens, cost_usd=cost_usd,
                cost_cached_usd=cost_cached_usd,
            )
            db.add(row)
            await db.commit()
            event = to_event(row, agent)
            for q in self._listeners[run_id]:
                q.put_nowait(event)
            return event

    async def history(self, run_id: UUID, after_seq: int = 0) -> list[Event]:
        async with sessions()() as db:
            rows = await db.execute(
                select(EventRow, Agent).outerjoin(Agent, EventRow.agent_id == Agent.id)
                .where(EventRow.run_id == run_id, EventRow.seq > after_seq).order_by(EventRow.seq)
            )
            return [to_event(r, a) for r, a in rows.all()]

    async def stream(self, run_id: UUID, after_seq: int = 0) -> AsyncIterator[Event]:
        """Past events then live ones, each exactly once, until the run ends."""
        q: asyncio.Queue[Event] = asyncio.Queue()
        self._listeners[run_id].add(q)  # before reading history, so nothing falls in the gap
        try:
            # Read all of it, so a client reconnecting after the end is not left waiting.
            for e in await self.history(run_id):
                if e.seq > after_seq:
                    yield e
                    after_seq = e.seq
                if is_end(e):
                    return
            while True:
                e = await q.get()
                if e.seq > after_seq:
                    yield e
                    after_seq = e.seq
                    if is_end(e):
                        return
        finally:
            self._listeners[run_id].discard(q)
            if not self._listeners[run_id]:
                del self._listeners[run_id]


bus = EventBus()
