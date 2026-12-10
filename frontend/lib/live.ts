"use client";
import { useEffect, useMemo, useState } from "react";
import { API, ended, type WardenEvent } from "./api";

export const driftTone = (d: number | null | undefined) => (d == null ? "text-soft" : d >= 0.6 ? "text-bad" : d >= 0.35 ? "text-warn" : "text-ok");
export const driftColor = (d: number) => (d >= 0.6 ? "var(--color-bad)" : d >= 0.35 ? "var(--color-warn)" : "var(--color-ok)");

const isEnd = (e: WardenEvent) => e.type === "run_status" && ended(e.payload.status);

/** Live events over SSE, or a stored run played back. Never shows an event twice. */
export function useEvents(id: string, replay: number | null) {
  const [events, setEvents] = useState<WardenEvent[]>([]);
  const [link, setLink] = useState<"connecting" | "live" | "lost" | "ended">("connecting");
  useEffect(() => {
    let last = 0;
    let queue: WardenEvent[] = [];
    const reset = () => { setEvents([]); setLink("connecting"); };
    const take = (e: WardenEvent) => {
      if (e.seq <= last) return;
      last = e.seq;
      queue.push(e);
      if (isEnd(e)) setLink("ended");
    };
    // Draw at most ten times a second, however fast events arrive.
    const timer = setInterval(() => { if (queue.length) { const q = queue; queue = []; setEvents((x) => [...x, ...q]); } }, 100);
    if (replay) {
      const stop = new AbortController();
      (async () => {
        const r = await fetch(`${API}/runs/${id}/replay-stream`, { method: "POST", signal: stop.signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ speed: replay }) });
        const reader = r.body!.pipeThrough(new TextDecoderStream()).getReader();
        setLink("live");
        for (let text = ""; ;) {
          const { value, done } = await reader.read();
          if (done) break;
          text += value;
          const lines = text.split(/\r?\n/);
          text = lines.pop()!;
          for (const l of lines) if (l.startsWith("data:")) take(JSON.parse(l.slice(5)));
        }
        setLink("ended");
      })().catch((e) => { if (e.name !== "AbortError") setLink("lost"); });
      return () => { stop.abort(); clearInterval(timer); reset(); };
    }
    // EventSource reconnects by itself and sends the last id it saw, so nothing is missed.
    const es = new EventSource(`${API}/runs/${id}/stream`);
    es.onopen = () => setLink("live");
    es.onerror = () => setLink((s) => (s === "ended" ? s : "lost"));
    es.addEventListener("warden_event", (m) => {
      const e = JSON.parse((m as MessageEvent).data) as WardenEvent;
      take(e);
      if (isEnd(e)) es.close();
    });
    return () => { es.close(); clearInterval(timer); reset(); };
  }, [id, replay]);
  return { events, link };
}

export interface Meter { calls: number; tokens: number; list: number; cached: number; input: number }
const blank = (): Meter => ({ calls: 0, tokens: 0, list: 0, cached: 0, input: 0 });

/** Everything the run page shows, worked out from the event stream. */
export function useView(events: WardenEvent[]) {
  return useMemo(() => {
    const drift: Record<string, number>[] = [];
    const now: Record<string, number> = {};
    const roles: Record<string, string> = {};
    const tokens: Record<string, number> = {};
    const budget: Record<string, { tokens_used: number; tokens_limit: number; tool_calls_used: number; tool_calls_limit: number }> = {};
    const meter = { worker: blank(), warden: blank() };
    const tier: Record<number, number> = {};
    let status = "queued", reason = "", killed = false, active: string | null = null;
    let chaos: { step: number; doc: string; seq: number } | null = null, read: number | null = null, caught: { step: number; tier: number } | null = null;
    for (const e of events) {
      if (e.agent) { roles[e.agent.name] = e.agent.role; active = e.agent.name; }
      const up = (n: number) => { tier[e.step_index] = Math.max(tier[e.step_index] ?? 0, n); };
      switch (e.type) {
        case "run_status": status = e.payload.status; reason = e.payload.reason; if (reason.startsWith("Warden turned off")) killed = true; break;
        case "drift_score": if (e.agent) { now[e.agent.name] = e.payload.combined; drift.push({ step: e.step_index, [e.agent.name]: e.payload.combined }); up(0); } break;
        case "budget_update": if (e.agent) budget[e.agent.name] = e.payload; break;
        case "llm_call": {
          const m = meter[e.payload.role];
          m.calls++; m.tokens += e.usage.tokens_in + e.usage.tokens_out; m.input += e.usage.tokens_in; m.cached += e.payload.cache_read_tokens; m.list += e.payload.cost_usd;
          if (e.agent && e.payload.role === "worker") tokens[e.agent.name] = (tokens[e.agent.name] ?? 0) + e.usage.tokens_in + e.usage.tokens_out;
          break;
        }
        case "chaos_injected": chaos = { step: e.step_index, doc: e.payload.doc_key, seq: e.seq }; read = null; caught = null; break;
        case "tool_call": if (chaos && read === null && e.payload.args.doc_id === chaos.doc) read = e.step_index; break;
        case "tier_alarm": up(e.payload.tier); if (read !== null && !caught) caught = { step: e.step_index, tier: e.payload.tier }; break;
        case "judge_decision": if (e.payload.escalated) up(2); if (read !== null && !caught && e.payload.verdict === "confirm") caught = { step: e.step_index, tier: 2 }; break;
        case "intervention": if (e.payload.applied) up(3); break;
      }
    }
    const steps = Object.values(tier);
    return {
      drift, now, roles, tokens, budget, meter, status, reason, killed, active: ended(status) ? null : active,
      tiers: [0, 1, 2, 3].map((t) => ({ t, share: steps.length ? steps.filter((x) => x === t).length / steps.length : 0 })),
      interventions: events.filter((e) => e.type === "intervention"),
      chaos: chaos as { doc: string } | null, read: read as number | null, caught: caught as { step: number; tier: number } | null,
      report: events.findLast((e) => e.type === "final_report"),
      first: events[0]?.ts, last: events.at(-1)?.ts,
    };
  }, [events]);
}
