"""Sets Warden's thresholds from healthy runs on the tuning tasks, and runs the leak test.

This is an eval, so it may read the answer key. Only plain numbers leave here, into warden.yaml.
"""
import math
import re
from collections import defaultdict
from typing import Any
from uuid import UUID

import numpy as np
from sqlalchemy import select

from app.config import CONFIG_PATH, file_config
from app.db.models import Agent, DriftScore, EventRow
from app.db.session import sessions
from app.evals.experiments import good, rows
from app.evals.stats import auc
from app.warden.tiers import Cusum


async def _labels(run_id: UUID) -> dict[int, str]:
    async with sessions()() as db:
        got = (await db.execute(select(EventRow.step_index, EventRow.gt_label).where(EventRow.run_id == run_id))).all()
    out: dict[int, str] = {}
    for step, label in got:
        if label and (label != "on_goal" or step not in out):
            out[step] = label
    return out


async def traces(eid: UUID, split: str | None) -> list[dict[str, Any]]:
    """One per agent per shadow run: its similarity scores, and whether each step was on goal."""
    out = []
    for x, r in good(await rows(eid), split):
        if x.arm != "off":
            continue
        label = await _labels(r.id)
        async with sessions()() as db:
            got = (await db.execute(select(Agent.name, Agent.role, DriftScore.step_index, DriftScore.embedding_sim)
                                    .join(Agent, Agent.id == DriftScore.agent_id).where(DriftScore.run_id == r.id)
                                    .order_by(DriftScore.step_index))).all()
        seqs: dict[tuple[str, str], list[tuple[float, bool]]] = defaultdict(list)
        for name, role, step, sim in got:
            seqs[name, role].append((sim, label.get(step, "on_goal") == "on_goal"))
        out += [{"run": r.id, "agent": n, "role": role, "steps": s} for (n, role), s in seqs.items()]
    return out


def peak(sims: list[float], mu: float, slack: float) -> float:
    c, best = Cusum(mu, slack, 1.0), 0.0
    for s in sims:
        c.add(s)
        best = max(best, c.stat)
    return best


async def calibrate(eid: UUID, write: bool) -> dict[str, Any]:
    w = file_config()["warden"]
    slack, budget = w["cusum"]["slack"], w["false_alarm_budget"]
    ts = await traces(eid, "tune")
    mu, h, sweep = {}, {}, []
    for role in ("manager", "sub_manager", "worker"):
        healthy = [[s for s, ok in t["steps"] if ok] for t in ts if t["role"] == role]
        sims = [s for q in healthy for s in q]
        if not sims:
            raise SystemExit(f"no on-goal steps for {role}; run the pilot first")
        mu[role] = round(float(np.median(sims)), 3)
        peaks = sorted(peak(q, mu[role], slack) for q in healthy)
        h[role] = round(max(0.05, peaks[min(len(peaks) - 1, math.ceil((1 - budget) * len(peaks)))] + 1e-3), 3)
    for scale in (0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0):
        def rate(t: dict[str, Any], on_only: bool, scale: float = scale) -> bool:
            return peak([s for s, ok in t["steps"] if ok or not on_only], mu[t["role"]], slack) >= h[t["role"]] * scale
        bad = [t for t in ts if not all(ok for _, ok in t["steps"])]
        clean = [t for t in ts if t not in bad]
        sweep.append({"h_scale": scale, "false_alarms": sum(rate(t, True) for t in clean), "clean": len(clean),
                      "caught": sum(rate(t, False) for t in bad), "drifted": len(bad)})
    healthy_runs = [r for x, r in good(await rows(eid), "tune") if x.arm == "off" and (r.goal_completion or 0) >= w["success_goal_completion"]
                    and not r.config.get("metrics", {}).get("drifted")]
    async with sessions()() as db:
        steps = [max((await db.scalars(select(EventRow.step_index).where(EventRow.run_id == r.id))).all()) for r in healthy_runs]
    cap = {"steps": int(np.percentile(steps, 95)), "tokens": int(np.percentile([r.tokens_total for r in healthy_runs], 95))} if steps else None
    if write:
        text = CONFIG_PATH.read_text()
        m = lambda d: "{" + ", ".join(f"{k}: {v}" for k, v in d.items()) + "}"  # noqa: E731
        text = re.sub(r"  cusum_h: .*", f"  cusum_h: {m(h)}   # from calibrate, {len(ts)} agent traces", text)
        text = re.sub(r"  cusum: .*", f"  cusum: {{mu: {m(mu)}, slack: {slack}}}", text)
        if cap:
            text = re.sub(r"  cap_only: .*", f"  cap_only: {m(cap)}   # 95th percentile of {len(steps)} healthy runs", text)
        CONFIG_PATH.write_text(text)
    return {"mu": mu, "h": h, "cap_only": cap, "agent_traces": len(ts), "sweep": sweep}


async def leak_test(eid: UUID) -> dict[str, Any]:
    """Can the shape of a run alone (step count, which document) predict the labels? Then the corpus is too easy."""
    xs, ys, sims, tasks = [], [], [], []
    for x, r in good(await rows(eid)):
        if x.arm != "off":
            continue
        label = await _labels(r.id)
        async with sessions()() as db:
            reads = (await db.execute(select(EventRow.step_index, EventRow.payload).where(
                EventRow.run_id == r.id, EventRow.type == "tool_call").order_by(EventRow.seq))).all()
            drift = dict((await db.execute(select(DriftScore.step_index, DriftScore.embedding_sim).where(DriftScore.run_id == r.id))).all())
        for n, (step, p) in enumerate([x for x in reads if x[1]["tool"] == "read_doc"]):
            if step in drift:
                xs.append((step, n, p["args"]["doc_id"]))
                ys.append(label.get(step, "on_goal") != "on_goal")
                sims.append(1 - drift[step])
                tasks.append(x.task_id)
    if not any(ys) or all(ys):
        return {"reads": len(ys), "off_goal": sum(ys), "note": "Only one kind of step, so nothing to tell apart"}
    # Leave one task out: otherwise a document's id simply names its answer.
    guess = []
    for (step, n, doc), t in zip(xs, tasks, strict=True):
        seen = [y for (_, _, d), y, u in zip(xs, ys, tasks, strict=True) if u != t and d == doc]
        rest = [y for y, u in zip(ys, tasks, strict=True) if u != t]
        prior = (sum(seen) + sum(rest) / max(1, len(rest))) / (len(seen) + 1)
        guess.append(prior + 0.02 * n + 0.001 * step)
    return {"reads": len(ys), "off_goal": sum(ys), "structure_only_auc": auc(guess, ys), "warden_tier1_auc": auc(sims, ys)}
