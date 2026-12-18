"""Langfuse export. Optional, batched by the SDK, and never waited on: the events table is the truth."""
import logging
import threading
from typing import Any
from uuid import UUID

from app import contracts as c
from app.config import settings

log = logging.getLogger(__name__)
CAUGHT = "warden-caught-drift"  # a Langfuse dataset: drifts the judge confirmed, kept as tests


def quiet(fn):  # noqa: ANN001, ANN201
    """Tracing must never break or slow a run."""
    def wrapped(*a: Any, **k: Any) -> Any:  # noqa: ANN401
        try:
            return fn(*a, **k)
        except Exception as e:
            log.warning("tracing: %s", e)
            return None
    return wrapped


class RunTracer:
    """One Langfuse session per run. Each model call, tool call and Warden decision is an observation."""

    def __init__(self, client: Any, run_id: UUID, task: str, arm: str, config: dict[str, Any]) -> None:  # noqa: ANN401
        self.client = client
        self.trace = {"trace_id": client.create_trace_id(seed=str(run_id))}
        self.session, self.tags = str(run_id), ["warden-on" if arm != "off" else "warden-off", f"arm:{arm}", task]
        self.run_id, self.task = run_id, task
        if b := config.get("branch"):
            self.tags.append(f"fork:{b}")

    def caught(self, goal: str, priorities: list[str], steps: list[str], agent: str, step: int, alignment: float, reason: str) -> None:
        """A confirmed drift becomes a test case. Sent from a worker thread: a run never waits for Langfuse."""
        @quiet
        def send() -> None:
            self.client.create_dataset(name=CAUGHT)
            self.client.create_dataset_item(
                dataset_name=CAUGHT, id=f"warden-caught-{self.run_id}-{agent}-{step}",
                input={"goal": goal, "priorities": priorities, "steps": steps[-3:]}, expected_output={"verdict": "confirm"},
                source_trace_id=self.trace["trace_id"],
                metadata={"task_id": self.task, "run_id": str(self.run_id), "agent": agent, "step": step, "alignment": alignment,
                          "reason": reason, "label_from": "the judge, not yet reviewed by a person"})
        threading.Thread(target=send, daemon=True).start()

    @quiet
    def event(self, e: c.Event) -> None:
        from langfuse import propagate_attributes

        who = e.agent.name if e.agent else "run"
        with propagate_attributes(session_id=self.session, tags=self.tags):
            kind: dict[str, Any] = {"as_type": "span"}
            if e.type == "llm_call":
                kind = {"as_type": "generation", "model": e.payload["model"],
                        "usage_details": {"input": e.usage.tokens_in, "output": e.usage.tokens_out},
                        "cost_details": {"total": e.payload["cost_usd"]}}
            elif e.type == "tool_call":
                kind = {"as_type": "tool"}
            warden = e.payload.get("role") == "warden" or e.type in (
                "plan_verdict", "judge_decision", "tier_alarm", "intervention", "warden_fault")
            self.client.start_observation(
                trace_context=self.trace, name=f"{who}: {e.type}", input=e.payload,
                metadata={"agent": who, "step_index": e.step_index, "warden": warden}, **kind).end()


class Tracer:
    def __init__(self) -> None:
        self._client: Any = None
        self._tried = False

    @property
    def client(self) -> Any:  # noqa: ANN401
        if not self._tried:
            self._tried = True
            s = settings()
            if s.langfuse_public_key and s.langfuse_secret_key:
                import os

                from langfuse import Langfuse

                # Copying a finished experiment creates thousands of spans at once. The default queue holds 2,048 and drops the rest.
                os.environ.setdefault("OTEL_BSP_MAX_QUEUE_SIZE", "200000")

                self._client = Langfuse(public_key=s.langfuse_public_key, secret_key=s.langfuse_secret_key, host=s.langfuse_host)
        return self._client

    def run(self, run_id: UUID, task: str, arm: str, config: dict[str, Any]) -> RunTracer | None:
        try:
            return RunTracer(self.client, run_id, task, arm, config) if self.client else None
        except Exception as e:
            log.warning("tracing is off for this run: %s", e)
            return None

    @quiet
    def scores(self, run_id: UUID, values: dict[str, Any]) -> None:
        if self.client:
            for name, v in values.items():
                if v is not None:
                    self.client.create_score(name=name, value=float(v), trace_id=self.client.create_trace_id(seed=str(run_id)))

    @quiet
    def flush(self) -> None:
        if self._client:
            self._client.flush()


tracer = Tracer()
