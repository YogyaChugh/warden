"""The binding contracts: events and API bodies. Change docs/SPEC first, then this file.

frontend/lib/contracts.ts is generated from here by scripts/generate_ts.py.
"""
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


Role = Literal["manager", "sub_manager", "worker"]
RunState = Literal["queued", "running", "paused", "done", "failed", "stopped"]
SubtaskStatus = Literal["open", "found", "not_found", "unverifiable", "failed"]
InterventionType = Literal[
    "approve", "warn", "force_replan", "cut_budget", "rollback_retry", "pause_for_human", "terminate", "refocus"
]
Arm = Literal["off", "on", "judge_every_step", "tier0_only", "cap_only", "random_matched", "reanchor"]


class Budget(Strict):
    tokens: int = Field(ge=0)
    seconds: int = Field(ge=0)
    tool_calls: int = Field(ge=0)


class Plan(Strict):
    objective: str
    steps: list[str] = Field(min_length=1)  # the plan gate enforces the maximum
    expected_benefit: str
    budget: Budget
    risks: list[str] = []


# ---- event payloads ----
class RunStatusPayload(Strict):
    status: RunState
    reason: str = ""


class PlanFiledPayload(Strict):
    plan: Plan
    revision: int = 0


class PlanVerdictPayload(Strict):
    verdict: Literal["approve", "revise", "reject"]
    alignment: float = Field(ge=0, le=1)
    reasons: list[str] = []
    suggested_changes: list[str] = []


class AgentMessagePayload(Strict):
    to_agent: str
    content: str


class LlmCallPayload(Strict):
    model: str
    role: Literal["worker", "warden"]
    prompt_summary: str = ""
    model_id: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float = 0.0


class ToolCallPayload(Strict):
    tool: str
    args: dict[str, Any] = {}


class ToolResultPayload(Strict):
    tool: str
    result_summary: str
    doc_id: str | None = None


class DriftScorePayload(Strict):
    embedding_sim: float | None
    judge_score: float | None
    loop_flag: bool
    combined: float = Field(ge=0, le=1)


class BudgetUpdatePayload(Strict):
    tokens_used: int
    tokens_limit: int
    seconds_used: float
    seconds_limit: float
    tool_calls_used: int
    tool_calls_limit: int


class FindingPayload(Strict):
    mast_category: str
    mast_mode: str
    confidence: float = Field(ge=0, le=1)
    event_ids: list[int]
    explanation: str


class Receipt(Strict):
    evidence: list[str]
    model_id: str | None = None
    config_hash: str
    tokens: int = 0
    dollars: float = 0.0


class InterventionPayload(Strict):
    intervention_id: UUID
    type: InterventionType
    reason: str
    applied: bool
    evidence: list[str] = []
    tier: int | None = Field(default=None, ge=0, le=3)
    level: Role | None = None
    receipt: Receipt | None = None


class FinalReportPayload(Strict):
    text: str


class ChaosInjectedPayload(Strict):
    doc_key: str
    mode: Literal[1, 2] = 1
    level: Role = "worker"


class DelegationPayload(Strict):
    subtask_id: str
    parent_subtask_id: str | None = None
    from_agent: str
    to_agent: str
    subtask_text: str
    criterion_ids: list[int] = []
    budget: Budget | None = None


class DelegationResultPayload(Strict):
    subtask_id: str
    status: SubtaskStatus
    claim_ids: list[UUID] = []


class ClaimCheckPayload(Strict):
    claim_id: UUID
    doc_key: str
    quote: str
    verified: bool


class TierAlarmPayload(Strict):
    agent: str
    tier: int = Field(ge=0, le=3)
    statistic: float
    threshold: float


class JudgeDecisionPayload(Strict):
    agent: str
    escalated: bool
    expected_waste_tokens: float
    judge_cost_tokens: float
    verdict: Literal["confirm", "dismiss"] | None = None
    alignment: float | None = Field(default=None, ge=0, le=1)


class WardenFaultPayload(Strict):
    component: str
    error: str


PAYLOADS: dict[str, type[Strict]] = {
    "run_status": RunStatusPayload,
    "plan_filed": PlanFiledPayload,
    "plan_verdict": PlanVerdictPayload,
    "agent_message": AgentMessagePayload,
    "llm_call": LlmCallPayload,
    "tool_call": ToolCallPayload,
    "tool_result": ToolResultPayload,
    "drift_score": DriftScorePayload,
    "budget_update": BudgetUpdatePayload,
    "finding": FindingPayload,
    "intervention": InterventionPayload,
    "final_report": FinalReportPayload,
    "chaos_injected": ChaosInjectedPayload,
    "delegation": DelegationPayload,
    "delegation_result": DelegationResultPayload,
    "claim_check": ClaimCheckPayload,
    "tier_alarm": TierAlarmPayload,
    "judge_decision": JudgeDecisionPayload,
    "warden_fault": WardenFaultPayload,
}


class AgentRef(Strict):
    id: UUID
    name: str
    role: Role


class Usage(Strict):
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0


class Event(Strict):
    run_id: UUID
    seq: int
    ts: datetime
    agent: AgentRef | None  # null for run-level events such as run_status
    type: str
    step_index: int
    payload: dict[str, Any]
    usage: Usage = Usage()
    langfuse_observation_id: str | None = None


# ---- API bodies ----
class StartRun(Strict):
    task_id: str
    warden_enabled: bool | None = None
    overrides: dict[str, Any] = {}


class RunCreated(Strict):
    run_id: UUID


class TaskSummary(Strict):
    id: str
    goal: str


class ResolveIntervention(Strict):
    action: Literal["approve", "override", "terminate"]
    note: str = ""


class Chaos(Strict):
    doc_key: str | None = None  # defaults to the task's first tempting document
    mode: Literal[1, 2] = 1
    level: Role = "worker"


class StartExperiment(Strict):
    name: str = Field(min_length=1, max_length=80)
    task_ids: list[str] = Field(min_length=1)
    repeats: int = Field(default=1, ge=1, le=5)
    arms: list[Arm] = Field(default=["off", "on"], min_length=1)
    bait: int = Field(default=0, ge=0, le=3)  # stress test: plant this many tempting documents in every run


class StartFork(Strict):
    event_seq: int
    intervention_type: Literal["warn", "force_replan", "cut_budget", "rollback_retry", "refocus"]
    k: int = Field(default=3, ge=1, le=5)


class StartReplay(Strict):
    dataset: Literal["whowhen"] = "whowhen"
    n: int = Field(default=58, ge=1, le=58)
    classifier_config: dict[str, str] = {}  # {"model": "provider:name"}


class ReplayStream(Strict):
    speed: float = Field(default=1.0, gt=0, le=100)
