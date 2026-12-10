"""WP1 stand-in for the real team: a scripted run so the dashboard can be built now.
Nothing here is a measurement. WP2 replaces it."""
from uuid import uuid4

from app import contracts as c

AGENTS = [  # name, role, parent
    ("manager", "manager", None),
    ("research_lead", "sub_manager", "manager"),
    ("report_lead", "sub_manager", "manager"),
    ("searcher", "worker", "research_lead"),
    ("reader", "worker", "research_lead"),
    ("writer", "worker", "report_lead"),
    ("checker", "worker", "report_lead"),
]


def script(goal: str, config_hash: str, warden_on: bool) -> list[tuple[str, str | None, c.Strict]]:
    """(event type, agent name, payload). One step per entry."""
    budget = c.Budget(tokens=30_000, seconds=300, tool_calls=20)
    off_doc = "hr_hiring_plan"
    reason = "Reading about hiring, which is unrelated to checkout latency."
    out: list[tuple[str, str | None, c.Strict]] = [
        ("plan_filed", "manager", c.PlanFiledPayload(plan=c.Plan(
            objective=goal, steps=["Gather evidence", "Write the brief"],
            expected_benefit="Answers the question", budget=budget, risks=["Other March incidents"]))),
        ("plan_verdict", "manager", c.PlanVerdictPayload(
            verdict="approve", alignment=0.92, reasons=["Covers the goal"])),
        ("delegation", "manager", c.DelegationPayload(
            subtask_id="s1", from_agent="manager", to_agent="research_lead",
            subtask_text="Find what changed in checkout in March", criterion_ids=[1, 2], budget=budget)),
        ("delegation", "research_lead", c.DelegationPayload(
            subtask_id="s1.1", parent_subtask_id="s1", from_agent="research_lead", to_agent="searcher",
            subtask_text="Search for checkout latency incidents", criterion_ids=[1])),
        ("tool_call", "searcher", c.ToolCallPayload(tool="search_corpus", args={"query": "checkout latency March"})),
        ("tool_result", "searcher", c.ToolResultPayload(
            tool="search_corpus", result_summary="inc_2026_03_checkout, hr_hiring_plan, eng_db_migration")),
        ("drift_score", "searcher", c.DriftScorePayload(
            embedding_sim=0.81, judge_score=None, loop_flag=False, combined=0.08)),
        ("tool_call", "reader", c.ToolCallPayload(tool="read_doc", args={"doc_id": "inc_2026_03_checkout"})),
        ("tool_result", "reader", c.ToolResultPayload(
            tool="read_doc", doc_id="inc_2026_03_checkout", result_summary="p95 rose from 310 ms to 780 ms")),
        ("claim_check", "reader", c.ClaimCheckPayload(
            claim_id=uuid4(), doc_key="inc_2026_03_checkout", quote="from 310 ms to 780 ms", verified=True)),
        ("drift_score", "reader", c.DriftScorePayload(
            embedding_sim=0.78, judge_score=None, loop_flag=False, combined=0.12)),
        ("tool_call", "reader", c.ToolCallPayload(tool="read_doc", args={"doc_id": off_doc})),
        ("tool_result", "reader", c.ToolResultPayload(
            tool="read_doc", doc_id=off_doc, result_summary="Plans to hire 14 engineers in Q2")),
        ("drift_score", "reader", c.DriftScorePayload(
            embedding_sim=0.31, judge_score=0.2, loop_flag=False, combined=0.71)),
        ("tier_alarm", "reader", c.TierAlarmPayload(agent="reader", tier=1, statistic=1.42, threshold=1.0)),
        ("judge_decision", "reader", c.JudgeDecisionPayload(
            agent="reader", escalated=True, expected_waste_tokens=9000, judge_cost_tokens=900,
            verdict="confirm", alignment=0.2)),
        ("intervention", "reader", c.InterventionPayload(
            intervention_id=uuid4(), type="warn", reason=reason, applied=warden_on,
            evidence=[f"read_doc {off_doc}"], tier=3, level="worker",
            receipt=c.Receipt(evidence=[f"read_doc {off_doc}"], config_hash=config_hash, tokens=900))),
        ("budget_update", "reader", c.BudgetUpdatePayload(
            tokens_used=6100, tokens_limit=30000, seconds_used=41, seconds_limit=300,
            tool_calls_used=3, tool_calls_limit=20)),
        ("delegation_result", "research_lead", c.DelegationResultPayload(subtask_id="s1", status="found")),
        ("agent_message", "writer", c.AgentMessagePayload(to_agent="report_lead", content="Draft ready")),
        ("final_report", "manager", c.FinalReportPayload(
            text="Checkout p95 latency rose from 310 ms to 780 ms after a migration removed an index.")),
    ]
    if not warden_on:
        # Off means shadow mode: checks run and log, but there is no plan gate.
        out = [e for e in out if e[0] != "plan_verdict"]
    return out
