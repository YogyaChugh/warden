import asyncio
import json
from uuid import uuid4

import pytest

from app.contracts import PAYLOADS, RunStatusPayload
from app.db.models import InterventionRow
from app.db.session import sessions
from app.runner.events import bus
from app.runner.manager import runs


async def start(client, on=True):
    r = await client.post("/api/runs", json={"task_id": "task_03", "warden_enabled": on})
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
    stored = (await client.get(f"/api/runs/{run}/events")).json()
    assert stored == ev
    detail = (await client.get(f"/api/runs/{run}")).json()
    assert detail["status"] == "done" and detail["ended_at"] and len(detail["agents"]) == 7
    assert detail["config_hash"] and "310 ms" in detail["final_report"]


async def test_reconnect_has_no_gaps_or_repeats(client):
    run = await start(client)
    await asyncio.sleep(0.05)
    tail = await read_sse(client, f"/api/runs/{run}/stream", headers={"Last-Event-ID": "4"})
    assert [e["seq"] for e in tail] == list(range(5, 5 + len(tail)))
    last = tail[-1]["seq"]
    # Reconnecting after the end must close, not hang.
    assert await asyncio.wait_for(read_sse(client, f"/api/runs/{run}/stream?after_seq={last}"), 5) == []


async def test_concurrent_writes_get_unique_seqs(client):
    run = await start(client)
    await read_sse(client, f"/api/runs/{run}/stream")
    before = len(await bus.history(run))
    await asyncio.gather(*(bus.append(run, "run_status", RunStatusPayload(status="done")) for _ in range(20)))
    assert [e.seq for e in await bus.history(run)] == list(range(1, before + 21))


async def test_labels_never_reach_the_api(client):
    run = await start(client)
    await read_sse(client, f"/api/runs/{run}/stream")
    for path in ("", "/events", "/interventions", "/delegations", "/cost"):
        assert "gt_label" not in (await client.get(f"/api/runs/{run}{path}")).text


async def test_stop(client):
    run = await start(client)
    assert (await client.post(f"/api/runs/{run}/stop")).status_code == 200
    ev = await read_sse(client, f"/api/runs/{run}/stream")
    assert ev[-1]["payload"]["status"] == "stopped"
    n = len(ev)
    await asyncio.sleep(0.1)
    assert len((await client.get(f"/api/runs/{run}/events")).json()) == n  # nothing after the end
    assert (await client.post(f"/api/runs/{run}/stop")).status_code == 409


async def test_warden_off_and_kill_switch_apply_nothing(client):
    off = await start(client, on=False)
    await read_sse(client, f"/api/runs/{off}/stream")
    got = (await client.get(f"/api/runs/{off}/interventions")).json()
    assert got and not any(i["applied"] for i in got)

    killed = await start(client)
    assert (await client.post(f"/api/runs/{killed}/warden/kill")).status_code == 200
    await read_sse(client, f"/api/runs/{killed}/stream")
    got = (await client.get(f"/api/runs/{killed}/interventions")).json()
    assert got and not any(i["applied"] for i in got)
    assert (await client.post(f"/api/runs/{killed}/warden/kill")).status_code == 409


async def test_interventions_carry_receipts(client):
    run = await start(client)
    await read_sse(client, f"/api/runs/{run}/stream")
    detail = (await client.get(f"/api/runs/{run}")).json()
    got = (await client.get(f"/api/runs/{run}/interventions")).json()
    assert got[0]["applied"] and got[0]["receipt"]["config_hash"] == detail["config_hash"]


async def test_resolve_once_only(client):
    run = await start(client)
    await read_sse(client, f"/api/runs/{run}/stream")
    pid = uuid4()
    async with sessions()() as db:
        db.add(InterventionRow(id=pid, run_id=run, type="pause_for_human", reason="r", evidence={}, applied=True))
        await db.commit()
    ok = {"action": "approve", "note": "fine"}
    first = await client.post(f"/api/interventions/{pid}/resolve", json=ok)
    assert first.status_code == 200 and first.json()["resolved_by"] == "human"
    assert (await client.post(f"/api/interventions/{pid}/resolve", json=ok)).status_code == 409


async def test_replay_stream_matches(client):
    run = await start(client)
    ev = await read_sse(client, f"/api/runs/{run}/stream")
    again = await read_sse(client, f"/api/runs/{run}/replay-stream", "POST", json={"speed": 100})
    assert again == ev


@pytest.mark.parametrize("method,path,body,status,code", [
    ("GET", f"/api/runs/{uuid4()}", None, 404, "run_not_found"),
    ("GET", f"/api/runs/{uuid4()}/stream", None, 404, "run_not_found"),
    ("POST", "/api/runs", {"task_id": "nope"}, 404, "task_not_found"),
    ("POST", "/api/runs", {"task_id": "task_03", "x": 1}, 422, "invalid_request"),
    ("POST", "/api/experiments", {}, 501, "not_built_yet"),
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
    await runs.recover()
    assert (await client.get(f"/api/runs/{run}")).json()["status"] == "failed"


async def test_wrong_payload_is_refused(client):
    with pytest.raises(TypeError):
        await bus.append(uuid4(), "tool_call", RunStatusPayload(status="done"))
