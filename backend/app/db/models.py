"""Every table in the spec's data model, including the later additions."""
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMBEDDING_DIM = 384  # bge-small via fastembed: local, free, no API key

Pk = Annotated[UUID, mapped_column(primary_key=True, default=uuid4)]
Now = Annotated[datetime, mapped_column(server_default=func.now())]
RunFk = Annotated[UUID, mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)]
AgentFk = Annotated[UUID, mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))]
Json = dict[str, Any]


def one_of(column: str, *values: str) -> CheckConstraint:
    allowed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} in ({allowed})", name=f"ck_{column}")


class Base(DeclarativeBase):
    type_annotation_map = {
        datetime: DateTime(timezone=True),
        Json: JSONB,
        list[int]: ARRAY(Integer),
    }


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[Pk]
    task_id: Mapped[str]
    goal: Mapped[str]
    config: Mapped[Json]
    config_hash: Mapped[str]
    split: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="queued")
    started_at: Mapped[Now]
    ended_at: Mapped[datetime | None]
    tokens_total: Mapped[int] = mapped_column(default=0)
    warden_tokens: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(default=0.0)
    warden_cost_usd: Mapped[float] = mapped_column(default=0.0)
    cost_list_usd: Mapped[float] = mapped_column(default=0.0)
    cost_cached_usd: Mapped[float] = mapped_column(default=0.0)
    cache_hit_share: Mapped[float | None]
    escalation_rate: Mapped[float | None]
    first_catch_tier: Mapped[int | None]
    langfuse_session_id: Mapped[str | None]
    final_report: Mapped[str | None]
    goal_completion: Mapped[float | None]
    wasted_tokens: Mapped[int | None]
    __table_args__ = (
        one_of("status", "queued", "running", "paused", "done", "failed", "stopped"),
        one_of("split", "tune", "heldout"),
    )


class Agent(Base):
    __tablename__ = "agents"
    id: Mapped[Pk]
    run_id: Mapped[RunFk]
    name: Mapped[str]
    role: Mapped[str]
    parent_agent_id: Mapped[UUID | None] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))
    __table_args__ = (
        UniqueConstraint("run_id", "name"),
        one_of("role", "manager", "sub_manager", "worker"),
    )


class EventRow(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    run_id: Mapped[RunFk]
    agent_id: Mapped[UUID | None] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))
    seq: Mapped[int]
    type: Mapped[str]
    step_index: Mapped[int] = mapped_column(default=0)
    payload: Mapped[Json]
    tokens_in: Mapped[int] = mapped_column(default=0)
    tokens_out: Mapped[int] = mapped_column(default=0)
    latency_ms: Mapped[int] = mapped_column(default=0)
    # Scoring only. Deferred + raiseload, so any code that touches it by accident fails.
    gt_label: Mapped[str | None] = mapped_column(deferred=True, deferred_raiseload=True)
    langfuse_observation_id: Mapped[str | None]
    ts: Mapped[Now]
    model_id: Mapped[str | None]
    cache_read_tokens: Mapped[int] = mapped_column(default=0)
    cache_write_tokens: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(default=0.0)
    cost_cached_usd: Mapped[float] = mapped_column(default=0.0)
    tier: Mapped[int | None]
    __table_args__ = (
        UniqueConstraint("run_id", "seq"),
        one_of("gt_label", "on_goal", "off_goal", "loop"),
    )


class PlanRow(Base):
    __tablename__ = "plans"
    id: Mapped[Pk]
    run_id: Mapped[RunFk]
    agent_id: Mapped[AgentFk]
    plan: Mapped[Json]
    revision: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(default="pending")
    reviewer_verdict: Mapped[Json | None]
    __table_args__ = (one_of("status", "pending", "approved", "revised", "rejected"),)


class BudgetRow(Base):
    __tablename__ = "budgets"
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True)
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), primary_key=True)
    tokens_limit: Mapped[int]
    tokens_used: Mapped[int] = mapped_column(default=0)
    seconds_limit: Mapped[float]
    seconds_used: Mapped[float] = mapped_column(default=0.0)
    tool_calls_limit: Mapped[int]
    tool_calls_used: Mapped[int] = mapped_column(default=0)


class DriftScore(Base):
    __tablename__ = "drift_scores"
    id: Mapped[Pk]
    run_id: Mapped[RunFk]
    agent_id: Mapped[AgentFk]
    step_index: Mapped[int]
    embedding_sim: Mapped[float | None]
    judge_score: Mapped[float | None]
    loop_flag: Mapped[bool] = mapped_column(default=False)
    combined: Mapped[float]
    cusum_stat: Mapped[float | None]
    threshold_h: Mapped[float | None]
    tier: Mapped[int | None]
    escalated: Mapped[bool] = mapped_column(default=False)
    expected_waste_tokens: Mapped[float | None]
    judge_cost_est_tokens: Mapped[float | None]
    ts: Mapped[Now]


class Finding(Base):
    __tablename__ = "findings"
    id: Mapped[Pk]
    run_id: Mapped[RunFk]
    event_ids: Mapped[list[int]]
    mast_category: Mapped[str]
    mast_mode: Mapped[str]
    confidence: Mapped[float]
    explanation: Mapped[str]


class InterventionRow(Base):
    __tablename__ = "interventions"
    id: Mapped[Pk]
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    agent_id: Mapped[UUID | None] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))
    type: Mapped[str]
    reason: Mapped[str]
    evidence: Mapped[Json]
    applied: Mapped[bool]
    resolved_by: Mapped[str | None]
    resolution: Mapped[Json | None]
    ts: Mapped[Now]
    tier: Mapped[int | None]
    level: Mapped[str | None]
    onset_level: Mapped[str | None]
    receipt: Mapped[Json | None]
    rolled_back_to_checkpoint: Mapped[str | None]
    __table_args__ = (
        Index("ix_interventions_run_resolved", "run_id", "resolved_by"),
        one_of("type", "approve", "warn", "force_replan", "cut_budget", "rollback_retry",
               "pause_for_human", "terminate", "refocus"),
        one_of("resolved_by", "auto", "human"),
    )


class Experiment(Base):
    __tablename__ = "experiments"
    id: Mapped[Pk]
    name: Mapped[str]
    config: Mapped[Json]
    created_at: Mapped[Now]
    status: Mapped[str] = mapped_column(default="queued")


class ExperimentRun(Base):
    __tablename__ = "experiment_runs"
    experiment_id: Mapped[UUID] = mapped_column(
        ForeignKey("experiments.id", ondelete="CASCADE"), primary_key=True)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True)
    task_id: Mapped[str]
    repeat_idx: Mapped[int]
    arm: Mapped[str]
    __table_args__ = (
        one_of("arm", "off", "on", "judge_every_step", "tier0_only", "cap_only", "random_matched",
               "reanchor"),
    )


class ReplayCase(Base):
    __tablename__ = "replay_cases"
    id: Mapped[Pk]
    source: Mapped[str]
    trace_ref: Mapped[str]
    annotated_labels: Mapped[Json]


class ReplayResult(Base):
    __tablename__ = "replay_results"
    id: Mapped[Pk]
    case_id: Mapped[UUID] = mapped_column(ForeignKey("replay_cases.id", ondelete="CASCADE"))
    predicted: Mapped[Json]
    metrics: Mapped[Json]
    experiment_id: Mapped[UUID | None] = mapped_column(ForeignKey("experiments.id", ondelete="CASCADE"))


class CorpusDoc(Base):
    __tablename__ = "corpus_docs"
    id: Mapped[Pk]
    doc_key: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    cluster: Mapped[str]
    body: Mapped[str]
    embedding: Mapped[Any] = mapped_column(Vector(EMBEDDING_DIM))


class Fork(Base):
    __tablename__ = "forks"
    id: Mapped[Pk]
    run_id: Mapped[RunFk]
    checkpoint_id: Mapped[str]
    fire_event_seq: Mapped[int]
    intervention_type: Mapped[str]
    k: Mapped[int] = mapped_column(default=3)
    status: Mapped[str] = mapped_column(default="queued")
    created_at: Mapped[Now]


class ForkBranch(Base):
    __tablename__ = "fork_branches"
    id: Mapped[Pk]
    fork_id: Mapped[UUID] = mapped_column(ForeignKey("forks.id", ondelete="CASCADE"), index=True)
    branch: Mapped[str]
    sample_idx: Mapped[int]
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    success: Mapped[bool | None]
    __table_args__ = (one_of("branch", "placebo", "treated"),)


class ChaosInjection(Base):
    __tablename__ = "chaos_injections"
    id: Mapped[Pk]
    run_id: Mapped[RunFk]
    doc_key: Mapped[str]
    injected_at_seq: Mapped[int]
    first_affected_event_seq: Mapped[int | None]


class DelegationRow(Base):
    __tablename__ = "delegations"
    id: Mapped[Pk]
    run_id: Mapped[RunFk]
    subtask_id: Mapped[str]
    parent_subtask_id: Mapped[str | None]
    assigned_by_agent_id: Mapped[AgentFk]
    agent_id: Mapped[AgentFk]
    subtask_text: Mapped[str]
    criterion_ids: Mapped[list[int]]
    success_check: Mapped[str | None]
    budget_tokens: Mapped[int]
    budget_steps: Mapped[int]
    status: Mapped[str] = mapped_column(default="open")
    dispatch_count: Mapped[int] = mapped_column(default=1)
    __table_args__ = (one_of("status", "open", "found", "not_found", "unverifiable", "failed"),)


class Claim(Base):
    __tablename__ = "claims"
    id: Mapped[Pk]
    run_id: Mapped[RunFk]
    agent_id: Mapped[AgentFk]
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    claim: Mapped[str]
    doc_key: Mapped[str]
    quote: Mapped[str]
    verified: Mapped[bool]
    checked_at: Mapped[Now]
