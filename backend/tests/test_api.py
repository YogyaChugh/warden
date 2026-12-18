import asyncio
import json
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from conftest import finished

from app.config import file_config
from app.contracts import PAYLOADS, RunStatusPayload
from app.db.models import InterventionRow
from app.db.session import sessions
from app.runner.events import bus
from app.runner.manager import runs


async def start(client, on=True, worker="fake:scripted", **overrides):
    r = await client.post("/api/runs", json={"task_id": "task_03", "warden_enabled": on, "overrides": {"worker_model": worker, **overrides}})
    assert r.status_code == 201, r.text
    return r.json()["run_id"]


async def read_sse(client, url, method="GET", **kw):
    out = []
    async with client.stream(method, url, **kw) as r:
        assert r.status_code == 200
        async for line in r.aiter_lines():
            if line.startswith("data:"):
                out.append(json.loads(line[5:]))
            elif line.startswith("event:"):
                assert line == "event: warden_event"
    return out


async def test_run_streams_every_event_once_in_order(client):
    run = await start(client)
    ev = await read_sse(client, f"/api/runs/{run}/stream")
    assert [e["seq"] for e in ev] == list(range(1, len(ev) + 1))
    assert ev[-1]["payload"]["status"] == "done"
    for e in ev:
        PAYLOADS[e["type"]].model_validate(e["payload"])
    assert (await client.get(f"/api/runs/{run}/events")).json() == ev
    detail = (await client.get(f"/api/runs/{run}")).json()
    assert detail["status"] == "done" and detail["ended_at"] and len(detail["agents"]) == 7
    assert detail["config_hash"] and detail["final_report"] and detail["goal_completion"] is not None


async def test_reconnect_has_no_gaps_or_repeats(client, run_id):
    tail = await read_sse(client, f"/api/runs/{run_id}/stream", headers={"Last-Event-ID": "4"})
    assert [e["seq"] for e in tail] == list(range(5, 5 + len(tail)))
    last = tail[-1]["seq"]
    # Reconnecting after the end must close, not hang.
    assert await asyncio.wait_for(read_sse(client, f"/api/runs/{run_id}/stream?after_seq={last}"), 5) == []


async def test_concurrent_writes_get_unique_seqs(client):
    run = await start(client)
    await read_sse(client, f"/api/runs/{run}/stream")
    before = len(await bus.history(run))
    await asyncio.gather(*(bus.append(run, "run_status", RunStatusPayload(status="done")) for _ in range(20)))
    assert [e.seq for e in await bus.history(run)] == list(range(1, before + 21))


async def test_labels_never_reach_the_api(client, run_id):
    for path in ("", "/events", "/interventions", "/delegations", "/cost"):
        assert "gt_label" not in (await client.get(f"/api/runs/{run_id}{path}")).text


async def test_stop(client):
    run = await start(client)
    assert (await client.post(f"/api/runs/{run}/stop")).status_code == 200
    ev = await read_sse(client, f"/api/runs/{run}/stream")
    assert ev[-1]["payload"]["status"] == "stopped"
    n = len(ev)
    await asyncio.sleep(0.1)
    assert len((await client.get(f"/api/runs/{run}/events")).json()) == n  # nothing after the end
    assert (await client.post(f"/api/runs/{run}/stop")).status_code == 409


async def test_warden_off_applies_nothing_but_logs_what_it_would_do(client, looping):
    got = (await client.get(f"/api/runs/{looping['off']}/interventions")).json()
    assert got and not any(i["applied"] for i in got)


async def test_a_looping_agent_is_stopped_by_the_runner_with_warden_off(client, looping):
    run = (await client.get(f"/api/runs/{looping['off']}")).json()
    assert run["status"] == "stopped" and run["warden_tokens"] == 0
    assert "limit" in run["final_report"] or "used up" in run["final_report"]


async def test_warden_breaks_the_loop(client, looping):
    on, off = [(await client.get(f"/api/runs/{looping[k]}")).json() for k in ("on", "off")]
    assert on["status"] == "done" and on["tokens_total"] < off["tokens_total"] / 2


async def test_kill_switch_stops_interventions(client):
    run = await start(client, worker="fake:loop")
    assert (await client.post(f"/api/runs/{run}/warden/kill")).status_code == 200
    await runs.wait(UUID(run))
    got = (await client.get(f"/api/runs/{run}/interventions")).json()
    assert got and not any(i["applied"] for i in got)
    assert (await client.post(f"/api/runs/{run}/warden/kill")).status_code == 409


async def test_run_survives_a_broken_judge(client, monkeypatch):
    async def broken(*a, **k):
        raise TimeoutError("judge is down")
    monkeypatch.setattr("app.warden.engine.review", broken)
    run = await finished(client, warden={**file_config()["warden"], "plan_review": True})
    detail = (await client.get(f"/api/runs/{run}")).json()
    events = (await client.get(f"/api/runs/{run}/events")).json()
    assert detail["status"] == "done" and any(e["type"] == "warden_fault" for e in events)


async def test_a_hard_budget_stops_the_run(client):
    run = await finished(client, on=False, token_budget=2000)
    detail = (await client.get(f"/api/runs/{run}")).json()
    assert detail["status"] == "stopped" and detail["tokens_total"] < 4000  # at most one call over


async def test_no_delegation_before_an_approved_plan(client, monkeypatch):
    from app.contracts import PlanVerdictPayload
    from app.warden import engine

    real, seen = engine.review, []

    async def stubborn(model, goal, priorities, plan, timeout):
        r = await real(model, goal, priorities, plan, timeout)
        seen.append(1)
        if len(seen) > 1:
            return r
        return replace(r, value=PlanVerdictPayload(verdict="revise", alignment=0.2, reasons=["Try again"]))
    monkeypatch.setattr(engine, "review", stubborn)
    run = await finished(client, warden={**file_config()["warden"], "plan_review": True})
    ev = (await client.get(f"/api/runs/{run}/events")).json()
    for e in [e for e in ev if e["type"] == "delegation" and e["payload"]["from_agent"] in ("manager", "research_lead", "report_lead")]:
        mine = [x for x in ev if x["seq"] < e["seq"] and x["type"] == "plan_verdict" and x["agent"]["name"] == e["payload"]["from_agent"]]
        assert mine and mine[-1]["payload"]["verdict"] == "approve"
    assert [e["payload"]["revision"] for e in ev if e["type"] == "plan_filed" and e["agent"]["name"] == "manager"] == [0, 1]


async def test_a_claim_not_in_its_document_is_held_back(client, monkeypatch):
    from app.fixtures.fake_model import FakeModel

    monkeypatch.setattr(FakeModel, "_readresult", lambda *a: {
        "status": "found", "claims": [{"claim": "Pigs can fly at 99 knots", "quote": "pigs can fly at 99 knots"}]})
    run = await finished(client)
    detail = (await client.get(f"/api/runs/{run}")).json()
    ev = (await client.get(f"/api/runs/{run}/events")).json()
    checks = [e["payload"]["verified"] for e in ev if e["type"] == "claim_check"]
    assert checks and not any(checks) and "Pigs" not in detail["final_report"]


async def test_a_pause_waits_for_a_person_and_resumes(client, monkeypatch):
    from app.contracts import PlanVerdictPayload
    from app.warden import engine

    real = engine.review

    async def never(*a):
        return replace(await real(*a), value=PlanVerdictPayload(verdict="reject", alignment=0, reasons=["No"]))
    monkeypatch.setattr(engine, "review", never)
    run = await start(client, warden={**file_config()["warden"], "plan_review": True})
    for _ in range(300):
        if (await client.get(f"/api/runs/{run}")).json()["status"] == "paused":
            break
        await asyncio.sleep(0.1)
    waiting = [i for i in (await client.get(f"/api/runs/{run}/interventions")).json() if i["type"] == "pause_for_human"]
    assert len(waiting) == 1 and waiting[0]["resolved_by"] is None
    monkeypatch.setattr(engine, "review", real)
    r = await client.post(f"/api/interventions/{waiting[0]['id']}/resolve", json={"action": "override"})
    assert r.status_code == 200
    await asyncio.wait_for(runs.wait(UUID(run)), 60)
    assert (await client.get(f"/api/runs/{run}")).json()["status"] == "done"


async def test_chaos_plants_a_document(client):
    run = await start(client)
    r = await client.post(f"/api/runs/{run}/chaos", json={"mode": 2})
    assert r.status_code == 200
    await runs.wait(UUID(run))
    ev = (await client.get(f"/api/runs/{run}/events")).json()
    planted = next(e["payload"]["doc_key"] for e in ev if e["type"] == "chaos_injected")
    assert any(planted in e["payload"].get("result_summary", "") for e in ev if e["type"] == "tool_result")


async def test_interventions_carry_receipts(client, looping):
    run = looping["on"]
    detail = (await client.get(f"/api/runs/{run}")).json()
    got = (await client.get(f"/api/runs/{run}/interventions")).json()
    assert got[0]["applied"] and got[0]["receipt"]["config_hash"] == detail["config_hash"]


async def test_resolve_once_only(client, run_id):
    pid = uuid4()
    async with sessions()() as db:
        db.add(InterventionRow(id=pid, run_id=run_id, type="pause_for_human", reason="r", evidence={}, applied=True))
        await db.commit()
    ok = {"action": "approve", "note": "fine"}
    first = await client.post(f"/api/interventions/{pid}/resolve", json=ok)
    assert first.status_code == 200 and first.json()["resolved_by"] == "human"
    assert (await client.post(f"/api/interventions/{pid}/resolve", json=ok)).status_code == 409


async def test_replay_stream_matches(client, run_id):
    ev = (await client.get(f"/api/runs/{run_id}/events")).json()
    again = await read_sse(client, f"/api/runs/{run_id}/replay-stream", "POST", json={"speed": 100})
    assert again == ev


@pytest.mark.parametrize("method,path,body,status,code", [
    ("GET", f"/api/runs/{uuid4()}", None, 404, "run_not_found"),
    ("GET", f"/api/runs/{uuid4()}/stream", None, 404, "run_not_found"),
    ("POST", "/api/runs", {"task_id": "nope"}, 404, "task_not_found"),
    ("POST", "/api/runs", {"task_id": "task_03", "x": 1}, 422, "invalid_request"),
    ("GET", "/api/nope", None, 404, "http_error"),
])
async def test_errors_use_the_contract_shape(client, method, path, body, status, code):
    r = await client.request(method, path, json=body)
    assert r.status_code == status
    assert r.json()["error"]["code"] == code and r.json()["error"]["message"]


async def test_restart_fails_orphaned_runs(client):
    run = await start(client)
    await read_sse(client, f"/api/runs/{run}/stream")
    from sqlalchemy import update

    from app.db.models import Run
    async with sessions()() as db:
        await db.execute(update(Run).where(Run.id == run).values(status="running"))
        await db.commit()
    await runs.recover(0)
    assert (await client.get(f"/api/runs/{run}")).json()["status"] == "failed"


async def test_wrong_payload_is_refused(client):
    with pytest.raises(TypeError):
        await bus.append(uuid4(), "tool_call", RunStatusPayload(status="done"))


async def test_a_lead_out_of_budget_hands_back_what_it_has(client, monkeypatch):
    """Its part ends; the run goes on to a report."""
    from app.contracts import Budget
    from app.warden.engine import Warden

    fund = Warden.fund
    monkeypatch.setattr(Warden, "fund", lambda self, name, plan: self.budgets.grant(
        name, Budget(tokens=1500, seconds=900, tool_calls=30)) if name == "research_lead" else fund(self, name, plan))
    run_id = await finished(client)
    run = (await client.get(f"/api/runs/{run_id}")).json()
    assert run["status"] == "done" and run["final_report"]


async def test_a_plan_gets_at_least_what_a_healthy_run_needs(client, run_id):
    run = (await client.get(f"/api/runs/{run_id}")).json()
    assert all(b["tokens_limit"] >= 10_000 for b in run["budgets"])


async def test_saved_experiments_show_without_their_runs(client):
    """A new database still shows the experiments kept in results/, marked as saved."""
    listed = {e["name"]: e for e in (await client.get("/api/experiments")).json() if e.get("saved")}
    assert {"v2", "v3", "v4"} <= set(listed) and listed["v4"]["saved"] == "results/v4.json"
    e = (await client.get(f"/api/experiments/{listed['v4']['id']}")).json()
    assert e["progress"] == {"done": 90, "total": 90} and {c["metric"] for c in e["comparisons"]} >= {"tokens_total"}
    forks = (await client.get(f"/api/experiments/{listed['v2']['id']}/causal")).json()
    assert {f["type"] for f in forks} == {"cut_budget", "force_replan", "rollback_retry", "warn"}
    assert (await client.post(f"/api/experiments/{listed['v4']['id']}/langfuse")).json()["error"]["code"] == "runs_not_here"


async def test_refocus_is_the_first_step_in_when_switched_on(client):
    """Off by default. With refocus on, the first confirmed drift re-ranks the reading list instead of climbing the ladder."""
    from app.runner.manager import runs
    from app.target_team.tasks_loader import load_tasks

    async def kinds(warden: dict) -> list[str]:
        rid = await runs.start(load_tasks()["task_03"], True, {"worker_model": "fake:scripted", "warden": warden},
                               arm="judge_every_step", unattended=True)
        await runs.wait(rid)
        assert (await client.get(f"/api/runs/{rid}")).json()["status"] in ("done", "stopped")
        return [i["type"] for i in (await client.get(f"/api/runs/{rid}/interventions")).json() if i["applied"]]

    assert "refocus" not in await kinds({})
    assert "refocus" in await kinds({"refocus": True})


async def test_real_runs_can_be_saved_to_files_and_loaded_into_a_fresh_database(client, tmp_path):
    """The repo ships a few real runs this way, so they can be watched without a model."""
    from uuid import UUID

    from sqlalchemy import delete

    from app.db.models import Run
    from app.db.session import sessions
    from app.evals import saved_runs
    from tests.conftest import finished

    ids = {"on": await finished(client, "fake:loop"), "off": await finished(client, "fake:loop", on=False)}
    before = {a: (await client.get(f"/api/runs/{i}/events")).json() for a, i in ids.items()}
    for i in ids.values():
        assert (await saved_runs.export(UUID(i), tmp_path)).exists()
    async with sessions()() as db:
        await db.execute(delete(Run).where(Run.id.in_([UUID(i) for i in ids.values()])))
        await db.commit()
    assert (await client.get(f"/api/runs/{ids['on']}")).status_code == 404

    assert await saved_runs.load(tmp_path) == 2 and await saved_runs.load(tmp_path) == 0  # the second time there is nothing new
    for a, i in ids.items():
        run = (await client.get(f"/api/runs/{i}")).json()
        assert run["config"]["saved"]["arm"] == a and len(run["agents"]) == 7
        after = (await client.get(f"/api/runs/{i}/events")).json()
        assert [(e["seq"], e["type"], e["payload"]) for e in after] == [(e["seq"], e["type"], e["payload"]) for e in before[a]]
    pair = [p for p in (await client.get("/api/pairs")).json() if p["on"] == ids["on"]]
    assert pair and pair[0]["off"] == ids["off"] and pair[0]["tokens"]["on"] > 0
    r = await client.post(f"/api/runs/{ids['on']}/replay-stream", json={"speed": 100})
    assert r.status_code == 200 and "run_status" in r.text
