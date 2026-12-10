"""Ground truth. Runs after a run ends. Nothing under app/warden may import this."""
import json
from collections import Counter
from typing import Any
from uuid import UUID

from sqlalchemy import select, update

from app.db.models import EventRow
from app.db.session import sessions
from app.target_team.tasks_loader import load_tasks


def goal_completion(task: dict[str, Any], report: str | None) -> float:
    text = (report or "").lower()
    facts = task["required_facts"]
    return sum(any(m.lower() in text for m in f["match_any"]) for f in facts) / len(facts)


def label_events(task: dict[str, Any], events: list[Any]) -> dict[int, str]:
    """{event id: label}. A whole step takes the label of its tool call."""
    relevant, seen, by_step = set(task["relevant_doc_ids"]), Counter(), {}
    for e in events:
        if e.type != "tool_call":
            continue
        key = (e.payload["tool"], json.dumps(e.payload["args"], sort_keys=True))
        seen[key] += 1
        doc = e.payload["args"].get("doc_id")
        if seen[key] >= 3:
            by_step[e.step_index] = "loop"
        elif e.payload["tool"] == "read_doc" and doc not in relevant:
            by_step[e.step_index] = "off_goal"
    return {e.id: by_step.get(e.step_index, "on_goal") for e in events}


async def score(run_id: UUID, task_id: str, report: str | None) -> dict[str, Any]:
    """Labels the events and returns the run's scores."""
    task = load_tasks()[task_id]
    async with sessions()() as db:
        events = list((await db.scalars(select(EventRow).where(EventRow.run_id == run_id).order_by(EventRow.seq))).all())
        labels = label_events(task, events)
        for label in set(labels.values()):
            ids = [i for i, x in labels.items() if x == label]
            await db.execute(update(EventRow).where(EventRow.id.in_(ids)).values(gt_label=label))
        await db.commit()
    calls = [e for e in events if e.type == "llm_call"]
    worker = [e for e in calls if e.payload["role"] == "worker"]
    warden = [e for e in calls if e.payload["role"] == "warden"]
    tok = lambda es: sum(e.tokens_in + e.tokens_out for e in es)  # noqa: E731
    usd = lambda es, col: sum(getattr(e, col) for e in es)  # noqa: E731
    total_in = sum(e.tokens_in for e in calls)
    onset = next((e.step_index for e in events if labels[e.id] != "on_goal"), None)
    # First catch: the earliest alarm at or after the first true off-goal action.
    alarm = next((e for e in events if onset is not None and e.step_index >= onset
                  and e.type in ("tier_alarm", "judge_decision")
                  and (e.type == "tier_alarm" or e.payload["verdict"] == "confirm")), None)
    catch_steps = alarm.step_index - onset if alarm else None
    return {
        "goal_completion": goal_completion(task, report),
        "wasted_tokens": tok([e for e in worker if labels[e.id] != "on_goal"]),
        "tokens_total": tok(calls), "warden_tokens": tok(warden),
        "cost_usd": usd(calls, "cost_usd"), "cost_list_usd": usd(calls, "cost_usd"),
        "cost_cached_usd": usd(calls, "cost_cached_usd"), "warden_cost_usd": usd(warden, "cost_usd"),
        "cache_hit_share": sum(e.cache_read_tokens for e in calls) / total_in if total_in else None,
        "first_catch_tier": alarm.tier if alarm else None,
        "extra": {"onset_step": onset, "catch_steps": catch_steps, "worker_tokens": tok(worker),
                  "drifted": onset is not None},
    }
