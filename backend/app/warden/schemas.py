"""What Warden is allowed to see. Nothing here may carry ground truth."""
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any
from uuid import UUID

from app.contracts import InterventionType, PlanVerdictPayload, Receipt, Role

PlanVerdict = PlanVerdictPayload


class Decision(StrEnum):
    PROCEED = "proceed"
    BLOCKED_NEEDS_PLAN = "blocked_needs_plan"
    PAUSE = "pause"


class BudgetExceeded(Exception):
    def __init__(self, scope: str, limit: str):
        super().__init__(f"{scope} exceeded its {limit} limit")
        self.scope, self.limit = scope, limit


@dataclass(frozen=True)
class StepContext:
    run_id: UUID
    agent_id: UUID
    agent_name: str
    role: Role
    step_index: int        # per run
    agent_step_index: int  # per agent, zero-based
    root_goal: str
    assignment: str
    delegating: bool = False
    tool: str | None = None
    tool_args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class StepResult:
    content: str
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0
    tool_calls: int = 0


@dataclass(frozen=True)
class Intervention:
    id: UUID
    agent_id: UUID
    type: InterventionType
    reason: str
    evidence: list[str]
    applied: bool
    receipt: Receipt


@dataclass(frozen=True)
class RunSummary:
    run_id: UUID
    interventions: int
    warden_tokens: int
    warden_cost_usd: float
    escalation_rate: float
