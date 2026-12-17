"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Fragment, useState } from "react";
import { ArmBars, Frontier, RescueHarm } from "@/components/charts";
import { Card, Empty, Loading, Page, Problem, Simulated, Stat, StatusChip, Table } from "@/components/ui";
import { ARMS, type ArmRow, call, type Causal, type Comparison, num, pct, type Summary, usd, words } from "@/lib/api";

const MEASURES: Record<string, string> = { goal_completion: "Goal met", wasted_token_share: "Wasted tokens", tokens_total: "Tokens per run" };
const signed = (n: number, metric = "goal_completion") =>
  metric === "tokens_total" ? `${n > 0 ? "+" : ""}${Math.round(n).toLocaleString("en-US")} tokens` : `${n > 0 ? "+" : ""}${(n * 100).toFixed(1)} pts`;

function Compare({ rows }: { rows: Comparison[] }) {
  if (!rows.length) return <p className="text-soft">Needs finished runs with Warden on and at least one other mode.</p>;
  return <Table head={["Warden against", "Measure", "Difference", "95% range", "p (corrected)", "Verdict"]}>{rows.map((c) => (
    <tr key={c.arm + c.metric}><td>{ARMS[c.arm]}</td><td>{MEASURES[c.metric] ?? c.metric}</td><td>{signed(c.difference.mean, c.metric)}</td><td>{signed(c.difference.low, c.metric)} to {signed(c.difference.high, c.metric)}</td>
      <td>{c.p_holm === null ? "not declared" : c.p_holm.toFixed(3)}</td>
      <td className={c.verdict === "separates" ? "text-ok" : "text-soft"}>{c.verdict === "separates" ? "A real difference" : c.verdict === "exploratory" ? "Exploratory, not tested" : "Unresolved"}</td></tr>))}</Table>;
}
function Arms({ rows }: { rows: ArmRow[] }) {
  return <Table head={["Mode", "Runs", "Goal met", "Wasted", "Tokens", "Warden overhead", "List price", "Cached price", "Seconds", "Judged steps", "Cache hits", "Caught first by"]}>{rows.map((a) => (
    <tr key={a.arm}><td className="whitespace-nowrap">{ARMS[a.arm]}</td><td>{a.runs}</td><td>{pct(a.goal_completion?.mean)}</td><td>{pct(a.wasted_token_share?.mean)}</td><td>{num(a.tokens_total?.mean)}</td><td>{pct(a.overhead_share?.mean)}</td>
      <td>{usd(a.cost_list_usd?.mean)}</td><td>{usd(a.cost_cached_usd?.mean)}</td><td>{num(a.seconds?.mean)}</td><td>{pct(a.escalation_rate)}</td><td>{pct(a.cache_hit_share)}</td>
      <td className="whitespace-nowrap">{Object.entries(a.first_catch_tier).map(([t, n]) => `tier ${t}: ${n}`).join(", ") || "–"}</td></tr>))}</Table>;
}

export default function ExperimentPage() {
  const { id } = useParams<{ id: string }>();
  const [held, setHeld] = useState(false);
  const q = useQuery({ queryKey: ["experiment", id], queryFn: () => call<Summary>(`/experiments/${id}`), refetchInterval: (x) => (x.state.data?.status === "running" ? 15_000 : false) });
  const causal = useQuery({ queryKey: ["causal", id], queryFn: () => call<Causal[]>(`/experiments/${id}/causal`) });
  if (q.error) return <Page title="Experiment"><Problem error={q.error} /></Page>;
  if (!q.data) return <Loading what="experiment" />;
  const e = q.data;
  const arms = held ? e.heldout : e.arms;
  const taskArms = Object.keys(e.per_task);
  return (
    <Page title={e.name} actions={<StatusChip status={e.status} />}>
      {e.simulated && <Simulated />}
      <div className="flex flex-wrap items-center gap-4 text-soft"><span>{e.progress.done} of {e.progress.total} runs finished</span>
        <label className="flex items-center gap-2"><input type="checkbox" checked={held} onChange={(x) => setHeld(x.target.checked)} /> Held-out tasks only (7 to 20, not used to set any number)</label></div>
      {!arms.length ? <Empty>No finished runs yet.</Empty> : <>
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="Goal met" note="Share of required facts in the final report. Higher is better."><ArmBars arms={arms} metric="goal_completion" format={pct} /></Card>
          <Card title="Wasted tokens" note="Share of the team's tokens spent off goal or looping. Lower is better."><ArmBars arms={arms} metric="wasted_token_share" format={pct} /></Card>
          <Card title="Total tokens per run"><ArmBars arms={arms} metric="tokens_total" format={num} /></Card>
          <Card title="Warden's overhead" note="Warden's tokens as a share of the team's."><ArmBars arms={arms} metric="overhead_share" format={pct} /></Card>
          <Card title="Cost against goal met" note="Up and to the left is better."><Frontier arms={arms} x="cost_list_usd" label="List price per run" format={usd} /></Card>
          <Card title="Time against goal met" note="Up and to the left is better."><Frontier arms={arms} x="seconds" label="Seconds per run" format={num} /></Card>
        </div>
        <Card title="Is the difference real?" note="Declared before running. Paired by task and corrected for testing many at once."><Compare rows={held ? e.heldout_comparisons : e.comparisons} /></Card>
        <Card title="Every mode"><Arms rows={arms} /></Card>
        <Card title="Rescue and harm" note="Each step-in was replayed from the same moment, with and without it.">
          {causal.error ? <Problem error={causal.error} /> : !causal.data ? <Loading what="forks" /> : causal.data.length ? <RescueHarm rows={causal.data} /> : <p className="text-soft">No forks yet.</p>}</Card>
        <Card title="Oversight"><div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <Stat label="False alarms on clean runs" value={e.false_positives.clean_runs ? `${e.false_positives.would_have_stepped_in} of ${e.false_positives.clean_runs}` : "–"} note="Warden off, team never left the goal" />
          <Stat label="Pauses answered" value={e.oversight.pauses_resolved} /><Stat label="Pauses approved" value={pct(e.oversight.approve_rate)} />
          <Stat label="Step-ins made" value={e.oversight.interventions.filter((i) => i.applied).map((i) => `${words(i.type)} ${i.count}`).join(", ") || "0"} /></div></Card>
        <Card title="Task by task"><Table head={["Task", ...taskArms.flatMap((a) => [`${ARMS[a]}: goal met`, "wasted"])]}>{e.config.task_ids.map((t) => (
          <tr key={t}><td>{t.replace("task_", "Task ")}</td>{taskArms.map((a) => <Fragment key={a}><td>{pct(e.per_task[a][t]?.goal_completion)}</td><td>{pct(e.per_task[a][t]?.wasted_token_share)}</td></Fragment>)}</tr>))}</Table></Card>
        <Card title="Runs"><Table head={["Run", "Mode", "Status", "Goal met", "Tokens", "Judged steps"]}>{e.runs.map((r) => (
          <tr key={r.run_id}><td><Link className="underline-offset-4 hover:underline" href={`/runs/${r.run_id}`}>{r.task_id.replace("task_", "Task ")}, try {r.repeat + 1}</Link></td><td>{ARMS[r.arm]}</td><td><StatusChip status={r.status} /></td><td>{pct(r.goal_completion)}</td><td>{num(r.tokens_total)}</td><td>{pct(r.escalation_rate)}</td></tr>))}</Table></Card>
      </>}
    </Page>
  );
}
