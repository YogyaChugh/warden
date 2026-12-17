"""The Langfuse evals, driven through the real SDK against a stand-in server (tests/langfuse_stub.py)."""
import time

import pytest

from app.evals import experiments, langfuse_evals
from app.evals.tracing import CAUGHT, tracer
from tests.langfuse_stub import Stub


@pytest.fixture(scope="session")
def connected():
    """One stand-in server and one SDK client for the session: the SDK keeps a single client per key."""
    from langfuse import Langfuse

    stub = Stub()
    yield stub, Langfuse(public_key="pk-test", secret_key="sk-test", host=stub.url)
    stub.close()


@pytest.fixture
def langfuse(client, connected):
    stub, sdk = connected
    before = tracer._client, tracer._tried
    tracer._client, tracer._tried = sdk, True
    yield stub
    sdk.flush()
    tracer._client, tracer._tried = before


def wait_for(check, seconds=10):
    end = time.monotonic() + seconds
    while not check() and time.monotonic() < end:
        time.sleep(0.1)
    return check()


def test_task_items_carry_the_answer_key():
    from app.target_team.tasks_loader import load_tasks

    item = langfuse_evals.task_item(load_tasks()["task_03"])
    assert item["id"] == "warden-task_03" and item["input"]["goal"].startswith("Find out why engineers")
    assert {"fact": "3.8 pages a week", "any_of": ["3.8"]} in item["expected_output"]["required_facts"]


async def test_needs_keys(client):
    with pytest.raises(langfuse_evals.NotConfigured):
        langfuse_evals.client()
    assert (await client.get("/api/langfuse")).json() == {"configured": False, "host": None}


async def test_an_experiment_becomes_one_langfuse_run_per_arm(client, langfuse):
    eid = await experiments.create("lf", ["task_03", "task_04"], 2, ["off", "on"])
    await experiments.execute(eid)
    r = await client.post(f"/api/experiments/{eid}/langfuse")
    assert r.status_code == 200 and set(r.json()) == {"off", "on"} and all("/experiments/" in u for u in r.json().values())

    assert {i["id"] for i in langfuse.items.values() if i["datasetName"] == langfuse_evals.TASKS} == {"warden-task_03", "warden-task_04"}
    items = [s for s in langfuse.spans if s["name"] == "experiment-item-task"]
    assert sorted((s["langfuse.experiment.name"], s["langfuse.experiment.item.id"]) for s in items) == [
        (f"lf · Warden {arm}", f"warden-task_0{t}") for arm in ("off", "on") for t in (3, 4)]
    assert all('"try": 2' in s["langfuse.observation.output"] for s in items)  # both tries of each task are in the output

    names = {s["name"] for s in langfuse.scores}
    assert {"goal_completion", "tokens_total", "mean_goal_completion", "p_holm_goal_completion_vs_off"} <= names
    summary = await experiments.summary(eid)
    want = next(a for a in summary["arms"] if a["arm"] == "on")["goal_completion"]["mean"]
    on_run = {s["datasetRunId"] for s in langfuse.scores if s["name"] == "p_holm_goal_completion_vs_off"}
    got = [s["value"] for s in langfuse.scores if s["name"] == "mean_goal_completion" and s.get("datasetRunId") in on_run]
    assert got == [pytest.approx(want)]  # Langfuse shows the same number as the dashboard
    # The stored events were replayed as traces: model calls as generations, with their tokens.
    assert any(s.get("langfuse.observation.type") == "generation" and s["name"].endswith("llm_call") for s in langfuse.spans)
    assert not langfuse.unknown


async def test_a_confirmed_drift_becomes_a_test_case(client, langfuse):
    from app.runner.manager import runs
    from app.target_team.tasks_loader import load_tasks

    # The judge is asked at every step, so the test does not depend on which embedding model raises the alarm.
    rid = await runs.start(load_tasks()["task_03"], True, {"worker_model": "fake:loop"}, arm="judge_every_step", unattended=True)
    await runs.wait(rid)
    caught = lambda: [i for i in langfuse.items.values() if i["datasetName"] == CAUGHT and str(rid) in i["id"]]  # noqa: E731
    assert wait_for(caught), "the judge confirmed a drift, so Langfuse should have a new dataset item"
    item = caught()[0]
    assert item["expectedOutput"] == {"verdict": "confirm"} and item["input"]["steps"] and item["sourceTraceId"]
    assert item["metadata"]["label_from"].startswith("the judge")


async def test_the_judge_is_graded_on_a_labelled_dataset(client, langfuse):
    got = await langfuse_evals.judge_suite(limit=8, run_name="judge check")
    assert got["items"] == 8 and {"sensitivity", "specificity"} <= set(got["scores"])
    labels = {i["expectedOutput"]["verdict"] for i in langfuse.items.values() if i["datasetName"] == langfuse_evals.PROBE}
    assert labels == {"confirm", "dismiss"}
    assert sum(s["name"] == "correct" for s in langfuse.scores) == 8
    assert sum(s["name"] == "drift judge" and s.get("langfuse.observation.type") == "generation" for s in langfuse.spans) == 8


def test_the_gate_fails_a_judge_that_got_worse():
    run = lambda sens, spec, wrong: {  # noqa: E731
        "scores": {"sensitivity": {"value": sens}, "specificity": {"value": spec}}, "items": 4, "model": "m", "prompt": "p",
        "right": [i for i in "abcd" if i not in wrong], "wrong": list(wrong)}
    base = run(0.9, 0.8, "d")
    assert langfuse_evals.compare(run(0.86, 0.8, "d"), base, 0.05)["passed"]  # a small fall is within the margin
    worse = langfuse_evals.compare(run(0.7, 0.8, "ad"), base, 0.05)
    assert not worse["passed"] and worse["newly_wrong"] == ["a"]
    assert [c["ok"] for c in worse["checks"]] == [False, True]
    assert not langfuse_evals.compare({**run(0.9, 0.8, "d"), "scores": {}}, base, 0.05)["passed"]  # a missing measure fails


async def test_the_gate_needs_a_baseline_then_holds_to_it(client, langfuse, tmp_path, monkeypatch):
    monkeypatch.setattr(langfuse_evals, "BASELINES", tmp_path / "judge-gate.json")
    first = await langfuse_evals.gate(limit=8)
    assert not first["passed"] and "--accept" in first["why"]
    accepted = await langfuse_evals.gate(limit=8, accept=True)
    assert accepted["passed"] and len(accepted["accepted"]["right"]) + len(accepted["accepted"]["wrong"]) == 8
    again = await langfuse_evals.gate(limit=8)
    assert again["passed"] and again["newly_wrong"] == [] and again["baseline"]["prompt"] == again["now"]["prompt"]
    monkeypatch.setattr(langfuse_evals, "JUDGE", langfuse_evals.JUDGE + " (changed)")
    assert (await langfuse_evals.gate(limit=8))["now"]["prompt"] != again["baseline"]["prompt"]
