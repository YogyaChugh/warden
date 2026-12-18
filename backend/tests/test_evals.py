import asyncio
from uuid import UUID

import pytest

from app.evals import calibrate, whowhen
from app.evals.forks import pair_up
from app.evals.judge_probe import grade, items
from app.evals.stats import auc, holm, mean_ci, paired_p, share


def test_stats_against_known_values():
    assert paired_p([1.0] * 5) == pytest.approx(2 / 32)
    assert paired_p([0.0, 0.0]) == 1.0
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert auc([0.9, 0.1], [True, False]) == 1.0 and auc([1, 1], [True, False]) == 0.5 and auc([1], [True]) is None
    assert share(5, 10)["low"] == pytest.approx(0.2366, abs=1e-3)
    ci = mean_ci([1.0, 2.0, 3.0])
    assert ci["low"] <= ci["mean"] == 2.0 <= ci["high"]


def test_fork_pairs():
    b = lambda branch, i, ok: {"branch": branch, "sample": i, "success": ok, "wasted_token_share": 0.1,  # noqa: E731
                               "tokens_total": 1, "goal_completion": 1.0 * bool(ok)}
    got = pair_up([b("placebo", 0, False), b("treated", 0, True), b("placebo", 1, True), b("treated", 1, False),
                   b("placebo", 2, True), b("treated", 2, True), b("placebo", 3, None), b("treated", 3, True)])
    assert [p["outcome"] for p in got] == ["rescue", "harm", "no_change"]


def test_judge_report_card():
    assert {x["split"] for x in items()} == {"tune", "heldout"}
    rows = [{"off_goal": True, "clean": ["confirm"] * 3, "bait": "dismiss"}, {"off_goal": False, "clean": ["dismiss", "confirm", "dismiss"], "bait": None}]
    g = grade(rows)
    assert g["fooled"]["rate"] == 1 and g["sensitivity"]["rate"] == 1 and g["repeat_agreement"]["rate"] == 0.5


def test_whowhen_grading():
    row = {"true_agent": "WebSurfer", "true_step": 4, "steps": 10}
    g = whowhen.grade([{**row, "agent": "Websurfer", "step": 4}, {**row, "agent": "Assistant", "step": 6}])
    assert (g["agent_accuracy"]["rate"], g["step_accuracy"]["rate"], g["step_within_3"]["rate"]) == (0.5, 0.5, 1.0)


async def until(client, path, done=("done", "failed")):
    for _ in range(600):
        got = (await client.get(path)).json()
        if got["status"] in done:
            return got
        await asyncio.sleep(0.2)
    raise AssertionError("never finished")


async def test_experiment_end_to_end(client):
    r = await client.post("/api/experiments", json={"name": "t", "task_ids": ["task_01", "task_07"], "arms": ["off", "on", "cap_only"]})
    assert r.status_code == 201, r.text
    eid = r.json()["experiment_id"]
    got = await until(client, f"/api/experiments/{eid}")
    assert got["status"] == "done" and got["simulated"] and got["progress"] == {"done": 6, "total": 6}
    assert {a["arm"] for a in got["arms"]} == {"off", "on", "cap_only"} and {a["tasks"] for a in got["heldout"]} == {1}
    assert len((await client.get(f"/api/experiments/{eid}/frontier")).json()) == 3
    assert (await client.get(f"/api/experiments/{eid}/causal")).json() == []
    out = await calibrate.calibrate(UUID(eid), write=False)
    assert set(out["h"]) == {"manager", "sub_manager", "worker"} and all(v > 0 for v in out["h"].values())
    assert "reads" in await calibrate.leak_test(UUID(eid))


@pytest.mark.parametrize("kind", ["warn", "rollback_retry"])
async def test_fork_runs_both_branches(client, looping, kind):
    run = looping["off"]
    ev = (await client.get(f"/api/runs/{run}/events")).json()
    fire = next(e for e in ev if e["type"] == "intervention")
    r = await client.post(f"/api/runs/{run}/forks", json={"event_seq": fire["seq"], "intervention_type": kind, "k": 1})
    assert r.status_code == 201, r.text
    got = await until(client, f"/api/forks/{r.json()['fork_id']}")
    assert got["status"] == "done" and {b["branch"] for b in got["branches"]} == {"placebo", "treated"}
    # The stuck team listens to Warden; left alone it keeps looping to the cap.
    tokens = {b["branch"]: b["tokens_total"] for b in got["branches"]}
    assert tokens["treated"] < tokens["placebo"]
    treated = next(b for b in got["branches"] if b["branch"] == "treated")
    assert not any(i["applied"] for i in (await client.get(f"/api/runs/{treated['run_id']}/interventions")).json())


async def test_a_run_level_event_cannot_be_forked(client, run_id):
    r = await client.post(f"/api/runs/{run_id}/forks", json={"event_seq": 1, "intervention_type": "warn"})
    assert r.status_code == 409


async def test_a_stress_experiment_baits_every_run_the_same(client):
    from app.evals import experiments
    from app.runner.events import bus
    from app.target_team.tasks_loader import load_tasks

    eid = await experiments.create("stress", ["task_03"], 1, ["off", "on"], bait=2)
    await experiments.execute(eid)
    want = load_tasks()["task_03"]["tempting_irrelevant_doc_ids"][:2]
    found = await experiments.rows(eid)
    assert len(found) == 2
    for _, run in found:
        events = await bus.history(run.id)
        assert sorted(e.payload["doc_key"] for e in events if e.type == "chaos_injected") == sorted(want)
        first = next(e for e in events if e.type == "tool_result" and e.payload.get("tool") == "search_corpus")
        assert first.payload["result_summary"].split(", ")[:2] == want  # the bait leads the first search
    assert (await experiments.summary(eid))["config"]["bait"] == 2
