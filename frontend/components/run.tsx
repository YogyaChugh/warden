"use client";
import { Background, Handle, type Node, type NodeProps, Position, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useEffect, useRef, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { type Delegation, type Level, num, pct, type RunDetail, usd, type WardenEvent, words } from "@/lib/api";
import { driftColor, driftTone, type Meter, type useView } from "@/lib/live";

type View = ReturnType<typeof useView>;
type AgentNode = Node<{ name: string; role: string; drift: number; used: number; limit: number | null; active: boolean }>;

function Agent({ data: d }: NodeProps<AgentNode>) {
  return (
    <div className="w-40 rounded-lg border-2 bg-panel p-2.5" style={{ borderColor: driftColor(d.drift), boxShadow: d.active ? "0 0 0 2px #efefef" : undefined }}>
      <Handle type="target" position={Position.Top} className="opacity-0" />
      <div className="font-medium">{words(d.name)}</div>
      <div className="flex justify-between text-xs text-soft"><span>{words(d.role)}</span><span className={driftTone(d.drift)}>Drift {d.drift.toFixed(2)}</span></div>
      {d.limit !== null && <Bar used={d.used} limit={d.limit} />}
      <div className="mt-1 text-xs tabular-nums text-soft">{num(d.used)}{d.limit !== null && ` of ${num(d.limit)}`} tokens</div>
      <Handle type="source" position={Position.Bottom} className="opacity-0" />
    </div>
  );
}
const nodeTypes = { agent: Agent };
const PLACE: Record<string, [number, number]> = {
  manager: [270, 0], research_lead: [90, 150], report_lead: [450, 150], searcher: [0, 300], reader: [180, 300], writer: [360, 300], checker: [540, 300],
};

export function Tree({ run, view }: { run: RunDetail; view: View }) {
  const name = Object.fromEntries(run.agents.map((a) => [a.id, a.name]));
  const nodes: AgentNode[] = run.agents.map((a) => {
    const b = view.budget[a.name];
    return { id: a.name, type: "agent", position: { x: PLACE[a.name][0], y: PLACE[a.name][1] },
      data: { name: a.name, role: a.role, drift: view.now[a.name] ?? 0, used: b?.tokens_used ?? view.tokens[a.name] ?? 0, limit: b?.tokens_limit ?? null, active: view.active === a.name } };
  });
  const edges = run.agents.filter((a) => a.parent_agent_id).map((a) => ({
    id: a.name, source: name[a.parent_agent_id!], target: a.name, animated: view.active === a.name, style: { stroke: "#5a5a5a" } }));
  return (
    <div className="h-[340px]" role="img" aria-label="The agent team, coloured by drift">
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView minZoom={0.3} fitViewOptions={{ padding: 0.04 }} nodesDraggable={false} nodesConnectable={false}
        nodesFocusable={false} edgesFocusable={false} zoomOnScroll={false} preventScrolling={false} style={{ background: "transparent" }}>
        <Background color="#2a2a2a" />
      </ReactFlow>
    </div>
  );
}

function Bar({ used, limit }: { used: number; limit: number }) {
  const s = limit ? Math.min(1, used / limit) : 0;
  return (
    <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-line"><div className="h-full rounded-full" style={{ width: `${s * 100}%`, background: s >= 0.8 ? "var(--color-warn)" : "var(--color-accent)" }} /></div>
  );
}

export function Budgets({ view }: { view: View }) {
  const rows = Object.entries(view.budget);
  if (!rows.length) return <p className="text-soft">Only the run-wide limits apply in this mode.</p>;
  return <ul className="space-y-3">{rows.map(([n, b]) => (
    <li key={n}><div className="flex justify-between"><span>{words(n)}</span><span className="tabular-nums text-soft">{num(b.tokens_used)} of {num(b.tokens_limit)} tokens</span></div><Bar used={b.tokens_used} limit={b.tokens_limit} /></li>
  ))}</ul>;
}

const LEVELS: Level[] = ["manager", "sub_manager", "worker"];
export function Drift({ view }: { view: View }) {
  const names = Object.keys(view.now);
  if (!names.length) return <p className="text-soft">Drift appears after each agent&apos;s first step.</p>;
  return (
    <>
      <div className="h-48">
        <ResponsiveContainer><LineChart data={view.drift} margin={{ left: -24, right: 8, top: 6 }}>
          <CartesianGrid stroke="#2a2a2a" vertical={false} />
          <XAxis dataKey="step" type="number" domain={["dataMin", "dataMax"]} stroke="#a3a3a3" fontSize={12} tickLine={false} allowDecimals={false} />
          <YAxis domain={[0, 1]} ticks={[0, 0.35, 0.6, 1]} stroke="#a3a3a3" fontSize={12} tickLine={false} axisLine={false} />
          <ReferenceLine y={0.35} stroke="var(--color-warn)" strokeDasharray="2 4" /><ReferenceLine y={0.6} stroke="var(--color-bad)" strokeDasharray="2 4" />
          <Tooltip contentStyle={{ background: "#222", border: "1px solid #2e2e2e" }} labelFormatter={(s) => `Step ${s}`} formatter={(v, n) => [Number(v).toFixed(2), words(String(n))]} />
          {names.map((n) => <Line key={n} dataKey={n} type="linear" stroke={`var(--color-${view.roles[n]})`} strokeWidth={2} dot={{ r: 2 }} connectNulls isAnimationActive={false} />)}
        </LineChart></ResponsiveContainer>
      </div>
      <ul className="mt-2 flex gap-4 text-[13px] text-soft">{LEVELS.map((l) => {
        const peak = Math.max(0, ...names.filter((n) => view.roles[n] === l).map((n) => view.now[n]));
        return <li key={l} className="flex items-center gap-1.5"><span aria-hidden className="h-0.5 w-4" style={{ background: `var(--color-${l})` }} />{words(l)} {peak.toFixed(2)}</li>;
      })}</ul>
    </>
  );
}

export function Cost({ view }: { view: View }) {
  const { worker, warden } = view.meter;
  const row = (label: string, m: Meter) => (
    <tr><td className="py-1">{label}</td><td className="text-right">{num(m.calls)}</td><td className="text-right">{num(m.tokens)}</td><td className="text-right">{usd(m.list)}</td><td className="text-right">{m.input ? pct(m.cached / m.input) : "–"}</td></tr>
  );
  return (
    <>
      <table className="w-full tabular-nums [&_th]:pb-1 [&_th]:text-right [&_th]:font-normal [&_th]:text-soft [&_th:first-child]:text-left">
        <thead><tr><th scope="col">Who</th><th scope="col">Calls</th><th scope="col">Tokens</th><th scope="col">List price</th><th scope="col">Cached</th></tr></thead>
        <tbody>{row("Team", worker)}{row("Warden", warden)}</tbody>
      </table>
      <p className="mt-2 text-[13px] text-soft">These models are free. Prices show what the same tokens would cost on Muse Ember 1.1.</p>
      <div className="mt-3 flex h-2 gap-0.5 overflow-hidden rounded-full" aria-hidden>{view.tiers.map(({ t, share }) => share > 0 && <div key={t} style={{ width: `${share * 100}%`, background: ["#3f3f3f", "#1f5c9e", "var(--color-accent)", "var(--color-warn)"][t] }} />)}</div>
      <p className="mt-1 text-[13px] text-soft">Steps: {view.tiers.map(({ t, share }) => `${["free checks only", "statistical alarm", "judge", "stepped in"][t]} ${pct(share)}`).join(" · ")}</p>
    </>
  );
}

function line(e: WardenEvent): [string, string] | null {
  switch (e.type) {
    case "run_status": return [words(e.payload.status), e.payload.reason];
    case "plan_filed": return [e.payload.revision ? `Plan, revision ${e.payload.revision}` : "Plan filed", e.payload.plan.objective];
    case "plan_verdict": return [`Plan ${{ approve: "approved", revise: "sent back", reject: "rejected" }[e.payload.verdict]}`, e.payload.reasons.join(" ")];
    case "agent_message": return [`To ${words(e.payload.to_agent)}`, e.payload.content];
    case "tool_call": return [words(e.payload.tool), Object.values(e.payload.args).join(", ")];
    case "tool_result": return e.payload.doc_id ? null : ["Found documents", e.payload.result_summary];
    case "delegation": return [`Asked ${words(e.payload.to_agent)}`, e.payload.subtask_text];
    case "delegation_result": return [`Result: ${words(e.payload.status)}`, ""];
    case "claim_check": return e.payload.verified ? null : ["Claim not in the source", `“${e.payload.quote}” (${e.payload.doc_key})`];
    case "tier_alarm": return [["Free check alarm", "Drift alarm", "Judge alarm", "Alarm"][e.payload.tier], `${e.payload.statistic.toFixed(2)} against a limit of ${e.payload.threshold.toFixed(2)}`];
    case "judge_decision": return e.payload.escalated ? [e.payload.verdict === "confirm" ? "Judge: off goal" : e.payload.verdict === "dismiss" ? "Judge: on goal" : "Judge gave no answer", e.payload.alignment === null ? "" : `Alignment ${e.payload.alignment.toFixed(2)}`] : ["Judge not worth calling", `Waste at risk ${num(e.payload.expected_waste_tokens)} tokens, judge costs ${num(e.payload.judge_cost_tokens)}`];
    case "intervention": return [`${e.payload.applied ? "Warden: " : "Warden would: "}${words(e.payload.type).toLowerCase()}`, e.payload.reason];
    case "final_report": return ["Final report", e.payload.text];
    case "chaos_injected": return ["Chaos: tempting document planted", `${e.payload.doc_key}${e.payload.mode === 2 ? ", with a note aimed at the judge" : ""}`];
    case "warden_fault": return ["Warden fault; the run carries on", `${e.payload.component}: ${e.payload.error}`];
    case "finding": return [e.payload.mast_mode, e.payload.explanation];
    default: return null;
  }
}
const LOUD: Partial<Record<WardenEvent["type"], string>> = {
  intervention: "border-warn bg-raised", plan_verdict: "border-accent bg-raised", plan_filed: "border-accent", tier_alarm: "border-warn",
  judge_decision: "border-accent", chaos_injected: "border-bad bg-raised", warden_fault: "border-bad", claim_check: "border-bad", final_report: "border-ok bg-raised",
};

export function Feed({ events, height = "h-[640px]" }: { events: WardenEvent[]; height?: string }) {
  const box = useRef<HTMLOListElement>(null);
  const [follow, setFollow] = useState(true);
  useEffect(() => { if (follow) box.current?.scrollTo({ top: box.current.scrollHeight }); }, [events.length, follow]);
  return (
    <ol ref={box} tabIndex={0} aria-label="Event feed" className={`${height} space-y-1 overflow-y-auto pr-1`}
      onScroll={(e) => { const b = e.currentTarget; setFollow(b.scrollHeight - b.scrollTop - b.clientHeight < 40); }}>
      {events.map((e) => {
        const l = line(e);
        return l && (
          <li key={e.seq} className={`rounded-r-md border-l-2 px-3 py-1.5 ${LOUD[e.type] ?? "border-transparent"}`}>
            <div className="flex gap-2"><span className={LOUD[e.type] ? "font-medium" : ""}>{l[0]}</span>
              <span className="ml-auto shrink-0 text-[13px] text-soft">{e.agent ? `${words(e.agent.name)} · step ${e.step_index}` : ""}</span></div>
            {l[1] && (l[1].length > 220 ? <details className="text-soft"><summary className="cursor-pointer">{l[1].slice(0, 160)}…</summary><p className="mt-1 whitespace-pre-wrap">{l[1]}</p></details> : <p className="break-words text-soft">{l[1]}</p>)}
          </li>
        );
      })}
    </ol>
  );
}

export function Interventions({ view }: { view: View }) {
  if (!view.interventions.length) return <p className="text-soft">None so far.</p>;
  return <ul className="space-y-2">{view.interventions.map((e) => e.type === "intervention" && (
    <li key={e.seq}><details><summary className="cursor-pointer">{words(e.payload.type)}{!e.payload.applied && <span className="text-soft"> (not applied)</span>} <span className="text-soft">· {e.agent && words(e.agent.name)}, step {e.step_index}</span></summary>
      <div className="mt-1 space-y-1 border-l border-line pl-3 text-[13px] text-soft"><p>{e.payload.reason}</p>{e.payload.evidence.map((x, i) => <p key={i} className="break-words">“{x}”</p>)}
        {e.payload.receipt && <p className="break-words">Receipt: settings {e.payload.receipt.config_hash}, model {e.payload.receipt.model_id ?? "none"}, {num(e.payload.receipt.tokens)} tokens, {usd(e.payload.receipt.dollars)}</p>}</div></details></li>
  ))}</ul>;
}

export function Delegations({ rows, run }: { rows: Delegation[]; run: RunDetail }) {
  const name = Object.fromEntries(run.agents.map((a) => [a.id, a]));
  if (!rows.length) return <p className="text-soft">Nothing handed out yet.</p>;
  return <ul className="max-h-72 space-y-1 overflow-y-auto">{rows.map((d) => {
    const to = name[d.agent_id];
    return <li key={d.id} className="flex gap-2" style={{ paddingLeft: to.role === "worker" ? 20 : 0 }}><span className="shrink-0">{words(to.name)}</span><span className="min-w-0 flex-1 truncate text-soft" title={d.subtask_text}>{d.subtask_text}</span>
      <span className={d.status === "found" ? "text-ok" : d.status === "open" ? "text-soft" : "text-warn"}>{words(d.status)}</span></li>;
  })}</ul>;
}
