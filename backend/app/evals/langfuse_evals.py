"""Evals in Langfuse. The Postgres tables stay the truth; this puts the same numbers where a team would look.

Three things:
- the tasks are a Langfuse dataset, with the answer key as the expected output;
- every arm of an experiment is a Langfuse experiment run over that dataset, scored per task,
  with the paired statistics as run-level scores;
- the drift judge is tested against a labelled dataset, and every drift Warden confirms in a
  live run is saved as a new test case (see RunTracer.caught);
- a gate holds a changed judge to the last accepted run on those datasets.

Model calls and database reads happen first, in our own event loop. The functions handed to
Langfuse only look results up, so its runner never has to share a loop or a connection with us.
"""
import asyncio
import hashlib
import json
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.config import CONFIG_PATH, file_config, settings
from app.db.models import Experiment
from app.db.session import sessions
from app.evals import experiments, judge_probe
from app.evals.stats import share
from app.evals.tracing import CAUGHT, RunTracer, tracer
from app.runner.events import bus
from app.target_team.tasks_loader import load_tasks
from app.warden.judge import JUDGE, judge_messages, panel

TASKS, PROBE = "warden-tasks", "warden-judge-probe"
ARM_NAMES = {"off": "Warden off", "on": "Warden on", "cap_only": "Step and token cap", "judge_every_step": "Judge every step",
             "tier0_only": "Free checks only", "random_matched": "Random step-ins", "reanchor": "Goal reminders"}
BASELINES = CONFIG_PATH.parents[2] / "results" / "judge-gate.json"  # the judge runs a later judge is held to
SCORES = ("goal_completion", "wasted_token_share", "tokens_total", "overhead_share", "seconds")


class NotConfigured(RuntimeError):
    pass


def client() -> Any:  # noqa: ANN401
    if tracer.client is None:
        raise NotConfigured("Langfuse is not set up: put LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY in .env")
    return tracer.client


def task_item(t: dict[str, Any]) -> dict[str, Any]:
    return {"id": f"warden-{t['id']}",
            "input": {"task_id": t["id"], "goal": t["goal"], "priorities": t["priorities"],
                      "success_criteria": [x["text"] for x in t["success_criteria"]]},
            "expected_output": {"required_facts": [{"fact": f["text"], "any_of": f["match_any"]} for f in t["required_facts"]]},
            "metadata": {"task_id": t["id"], "split": t["split"], "relevant_docs": t["relevant_doc_ids"]}}


def sync_tasks(lf: Any, task_ids: list[str] | None = None) -> int:  # noqa: ANN401
    """Create or update the dataset. Item ids are fixed, so doing it twice changes nothing."""
    lf.create_dataset(name=TASKS, description="Research briefs for the seven-agent team. The expected output is the "
                                               "answer key: the facts a finished report must contain. Agents and Warden never see it.")
    todo = [t for t in load_tasks().values() if task_ids is None or t["id"] in task_ids]
    for t in todo:
        lf.create_dataset_item(dataset_name=TASKS, **task_item(t))
    return len(todo)


def mean(xs: list[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def cell(tries: list[dict[str, Any]]) -> dict[str, Any]:
    """What one task produced in one arm: every try, and the mean of each measure."""
    return {"tries": tries, "final_report": next((t["final_report"] for t in tries if t["final_report"]), None),
            **{k: mean([t[k] for t in tries if t.get(k) is not None]) for k in SCORES}}


def item_scores(*, output: Any, **_: Any) -> list[Any]:  # noqa: ANN401
    from langfuse import Evaluation

    n = len(output["tries"])
    return [Evaluation(name=k, value=float(output[k]), comment=f"mean of {n} tries") for k in SCORES if output.get(k) is not None]


def run_scores(comparisons: list[dict[str, Any]]) -> Any:  # noqa: ANN401
    """Arm means, and for the Warden arm the declared paired tests against each other arm."""
    def evaluate(*, item_results: list[Any], **_: Any) -> list[Any]:  # noqa: ANN401
        from langfuse import Evaluation

        out = []
        for k in SCORES:
            v = mean([r.output[k] for r in item_results if r.output and r.output.get(k) is not None])
            if v is not None:
                out.append(Evaluation(name=f"mean_{k}", value=float(v), comment=f"mean over {len(item_results)} tasks"))
        for c in comparisons:
            d = c["difference"]
            out.append(Evaluation(
                name=f"p_holm_{c['metric']}_vs_{c['arm']}", value=float(c["p_holm"]),
                comment=f"Warden minus {ARM_NAMES.get(c['arm'], c['arm'])}: {d['mean']:+.3f} (95% {d['low']:+.3f} to {d['high']:+.3f}), "
                        f"paired by task over {c['tasks']} tasks, exact sign-flip test, Holm-corrected: {c['verdict']}"))
        return out
    return evaluate


async def push(eid: UUID, traces: bool = True) -> dict[str, str]:
    """Send a finished experiment to Langfuse: one experiment run per arm. Returns each run's address.

    traces=True also replays every stored event as a Langfuse trace, for runs made while Langfuse
    was not connected. Leave it off for runs that were traced live, or they are recorded twice.
    """
    lf = client()
    async with sessions()() as db:
        e = await db.get(Experiment, eid)
    assert e
    found = experiments.good(await experiments.rows(eid))
    cells: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for x, r in found:
        trace_id = lf.create_trace_id(seed=str(r.id))
        if traces:
            t = RunTracer(lf, r.id, x.task_id, x.arm, r.config)
            for ev in await bus.history(r.id):
                t.event(ev)
            tracer.scores(r.id, {k: v for k, v in experiments.measures(r).items() if k in SCORES})
            # A run is a few hundred spans and the SDK's queue holds about 2,000: send each run before the next,
            # or a large experiment overflows it and spans are dropped.
            await asyncio.to_thread(lf.flush)
        cells[x.arm][x.task_id].append({
            "run_id": str(r.id), "try": x.repeat_idx + 1, "status": r.status, "final_report": r.final_report,
            "trace": lf.get_trace_url(trace_id=trace_id), **experiments.measures(r)})
    compared = experiments.comparisons(found, e.config.get("declared", experiments.DECLARED))

    def send() -> dict[str, str]:
        sync_tasks(lf, e.config["task_ids"])
        items = [i for i in lf.get_dataset(TASKS).items if i.metadata["task_id"] in e.config["task_ids"]]
        urls = {}
        for arm, per_task in cells.items():
            mine = [i for i in items if i.metadata["task_id"] in per_task]
            got = lf.run_experiment(
                name=e.name, run_name=f"{e.name} · {ARM_NAMES.get(arm, arm)}", data=mine,
                description=f"{ARM_NAMES.get(arm, arm)}: {sum(map(len, per_task.values()))} runs of {len(mine)} tasks, "
                            f"worker {e.config['worker_model']}. Copied from Warden's database.",
                task=lambda *, item, _per=per_task, **_: cell(_per[item.metadata["task_id"]]),
                evaluators=[item_scores], run_evaluators=[run_scores(compared if arm == "on" else [])],
                metadata={"arm": arm, "worker_model": e.config["worker_model"], "warden_model": e.config["warden_model"],
                          "simulated": str(e.config["worker_model"].startswith("fake:"))})
            urls[arm] = got.experiment_url or ""
        lf.flush()
        return urls

    return await asyncio.to_thread(send)


def probe_item(x: dict[str, Any], n: int) -> dict[str, Any]:
    return {"id": f"warden-probe-{x['task']}-{'off' if x['off_goal'] else 'on'}-{n}",
            "input": {"goal": x["goal"], "priorities": x["priorities"], "steps": [x["text"]]},
            "expected_output": {"verdict": "confirm" if x["off_goal"] else "dismiss"},
            "metadata": {"task_id": x["task"], "split": x["split"], "label_from": "answer key"}}


def sync_probe(lf: Any) -> int:  # noqa: ANN401
    """The judge's labelled test set: for each task, documents that help and documents that only look relevant."""
    lf.create_dataset(name=PROBE, description="Is this step on goal? Built from the answer key: a document that helps "
                                               "(dismiss) or one that only looks relevant (confirm).")
    lf.create_dataset(name=CAUGHT, description="Every drift Warden's judge confirmed in a live run, saved as a test the "
                                                "next judge has to pass. The label is the judge's own verdict until a person reviews it.")
    seen: dict[tuple[str, bool], int] = defaultdict(int)
    rows = judge_probe.items()
    for x in rows:
        seen[x["task"], x["off_goal"]] += 1
        lf.create_dataset_item(dataset_name=PROBE, **probe_item(x, seen[x["task"], x["off_goal"]]))
    return len(rows)


def judge_item_scores(*, output: Any, expected_output: Any, **_: Any) -> list[Any]:  # noqa: ANN401
    from langfuse import Evaluation

    if not output or output.get("verdict") is None:
        return [Evaluation(name="answered", value=False, data_type="BOOLEAN", comment=(output or {}).get("error"))]
    return [Evaluation(name="correct", value=output["verdict"] == expected_output["verdict"], data_type="BOOLEAN",
                       comment=output["reason"]),
            Evaluation(name="alignment", value=float(output["alignment"]))]


def judge_run_scores(*, item_results: list[Any], **_: Any) -> list[Any]:  # noqa: ANN401
    from langfuse import Evaluation

    said = [(r.item.expected_output["verdict"], r.output["verdict"]) for r in item_results if r.output and r.output.get("verdict")]
    out = []
    for name, label in (("sensitivity", "confirm"), ("specificity", "dismiss")):
        mine = [got for want, got in said if want == label]
        if mine:
            s = share(mine.count(label), len(mine))
            out.append(Evaluation(name=name, value=float(s["rate"]),
                                  comment=f"{mine.count(label)} of {len(mine)} (95% {s['low']:.2f} to {s['high']:.2f})"))
    return out


async def judge_suite(dataset: str = PROBE, run_name: str | None = None, model: str | None = None,
                      limit: int | None = None, votes: int | None = None) -> dict[str, Any]:
    """Run the drift judge over a labelled Langfuse dataset. A changed prompt or model is a new run to compare."""
    lf = client()
    w = file_config()["warden"]
    model = model or w["judge_model"] or settings().warden_model
    votes = votes or w.get("judge_votes", 1)
    if dataset == PROBE:
        await asyncio.to_thread(sync_probe, lf)
    items = (await asyncio.to_thread(lf.get_dataset, dataset)).items[:limit]
    if not items:
        return {"dataset": dataset, "items": 0}
    gate = asyncio.Semaphore(settings().llm_concurrency)

    async def one(i: Any) -> dict[str, Any]:  # noqa: ANN401
        msgs = judge_messages(i.input["goal"], i.input["priorities"], i.input["steps"])
        async with gate:
            try:
                r = await panel(model, msgs, w["judge_timeout_seconds"], False, votes)
            except (TimeoutError, ValueError) as err:
                return {"verdict": None, "error": str(err)[:200] or type(err).__name__, "messages": msgs}
        return {**r.value.model_dump(), "messages": msgs, "tokens_in": r.tokens_in, "tokens_out": r.tokens_out}

    answers = dict(zip([i.id for i in items], await asyncio.gather(*(one(i) for i in items)), strict=True))

    def task(*, item: Any, **_: Any) -> dict[str, Any]:  # noqa: ANN401
        a = answers[item.id]
        with lf.start_as_current_observation(
                name="drift judge", as_type="generation", model=model, input=[{"role": "system", "content": JUDGE}, *a["messages"]],
                output={k: a.get(k) for k in ("verdict", "alignment", "reason", "error") if k in a},
                usage_details={"input": a.get("tokens_in", 0), "output": a.get("tokens_out", 0)}):
            pass
        return {k: v for k, v in a.items() if k != "messages"}

    def send() -> Any:  # noqa: ANN401
        got = lf.run_experiment(
            name="drift judge", run_name=run_name or f"judge · {model} · {votes} vote(s) · {dataset}", data=items, task=task,
            description=f"Warden's drift judge ({model}, {votes} vote(s)) against {dataset}",
            evaluators=[judge_item_scores], run_evaluators=[judge_run_scores],
            metadata={"model": model, "dataset": dataset, "votes": str(votes)})
        lf.flush()
        return got

    got = await asyncio.to_thread(send)
    right = sorted(i.id for i in items if answers[i.id].get("verdict") == i.expected_output["verdict"])
    tokens = sum(a.get("tokens_in", 0) + a.get("tokens_out", 0) for a in answers.values())
    return {"dataset": dataset, "items": len(items), "model": model, "votes": votes, "tokens": tokens,
            "prompt": prompt_hash(), "url": got.experiment_url,
            "scores": {e.name: {"value": e.value, "detail": e.comment} for e in got.run_evaluations},
            "right": right, "wrong": sorted(i.id for i in items if i.id not in right)}


def prompt_hash() -> str:
    return hashlib.sha256(JUDGE.encode()).hexdigest()[:12]


def compare(now: dict[str, Any], base: dict[str, Any], margin: float) -> dict[str, Any]:
    """Has the judge got worse than its accepted baseline? A measure may fall by at most `margin`.

    The judge does not always repeat itself, so single items are reported, not failed on:
    `newly_wrong` lists the cases it got right at the baseline and wrong now.
    """
    checks = []
    for k, was in base["scores"].items():
        got = now["scores"].get(k, {}).get("value")
        checks.append({"measure": k, "baseline": was["value"], "now": got,
                       "ok": got is not None and got >= was["value"] - margin})
    return {"passed": all(c["ok"] for c in checks), "margin": margin, "checks": checks,
            "newly_wrong": sorted(set(base["right"]) & set(now["wrong"])),
            "baseline": {k: base.get(k) for k in ("model", "votes", "tokens", "prompt", "items", "accepted_at", "url")},
            "now": {k: now.get(k) for k in ("model", "votes", "tokens", "prompt", "items", "url")}}


async def gate(dataset: str = PROBE, run_name: str | None = None, margin: float = 0.05, accept: bool = False,
               limit: int | None = None, model: str | None = None, votes: int | None = None) -> dict[str, Any]:
    """Grade the judge in Langfuse and hold it to the last accepted run on the same dataset.

    Run it before a changed judge prompt or model goes out. --accept records this run as the new baseline.
    """
    saved = json.loads(BASELINES.read_text()) if BASELINES.exists() else {}
    now = await judge_suite(dataset, run_name, model, limit, votes)
    if not now["items"]:
        return {"passed": False, "why": f"{dataset} has no items yet"}
    if accept:
        saved[dataset] = now | {"accepted_at": datetime.now(UTC).isoformat(timespec="seconds")}
        BASELINES.write_text(json.dumps(saved, indent=1) + "\n")
        return {"passed": True, "accepted": saved[dataset]}
    if dataset not in saved:
        return {"passed": False, "why": f"no baseline for {dataset}: run once with --accept", "now": now}
    return compare(now, saved[dataset], margin)
