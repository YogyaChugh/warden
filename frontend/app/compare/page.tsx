"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Drift, Feed, Interventions, Tree } from "@/components/run";
import { Button, Card, Chip, Field, input, Loading, Page, Problem, Simulated, Stat, StatusChip } from "@/components/ui";
import { call, ended, num, pct, post, type RunDetail, simulated, type TaskSummary } from "@/lib/api";
import { useEvents, useView } from "@/lib/live";

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** One run, live: everything worked out from its event stream, so both sides update on their own. */
function useSide(id: string, replay: number | null) {
  const { events, link } = useEvents(id, replay);
  const view = useView(events);
  const run = useQuery({ queryKey: ["run", id, view.status], queryFn: () => call<RunDetail>(`/runs/${id}`), placeholderData: (x) => x });
  const tokens = view.meter.worker.tokens + view.meter.warden.tokens;
  const steps = events.reduce((m, e) => Math.max(m, e.step_index), 0);
  const stepIns = view.interventions.filter((e) => e.type === "intervention" && e.payload.applied).length;
  const done = ended(view.status);
  const seconds = view.first && view.last ? Math.max(0, (Date.parse(view.last) - Date.parse(view.first)) / 1000) : 0;
  return { id, events, link, view, run: run.data, error: run.error, tokens, steps, stepIns, done, seconds,
    goal: done ? run.data?.goal_completion ?? null : null };
}
type Side = ReturnType<typeof useSide>;

function Column({ side, label, tone, now, shadow = false, replay = false }: { side: Side; label: string; tone: string; now: number; shadow?: boolean; replay?: boolean }) {
  const { view, run } = side;
  if (side.error) return <Problem error={side.error} />;
  if (!run) return <Loading what="run" />;
  const limit = (run.config as unknown as { budgets?: { tokens?: number } }).budgets?.tokens ?? 0;
  const share = limit ? Math.min(1, side.tokens / limit) : 0;
  const seconds = !replay && !side.done && view.first && now ? Math.max(0, (now - Date.parse(view.first)) / 1000) : side.seconds;
  return (
    <section aria-label={label} className="min-w-0 space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className={`text-lg font-semibold ${tone}`}>{label}</h2>
        <StatusChip status={view.status} />
        {side.link === "lost" && <Chip tone="text-bad" pulse>Connection lost; reconnecting</Chip>}
        <Link href={`/runs/${side.id}`} className="ml-auto text-soft underline-offset-4 hover:underline">Open this run</Link>
      </div>
      <div className="space-y-3 rounded-lg border border-line bg-panel p-4">
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
          <Stat label="Tokens" value={num(side.tokens)} /><Stat label="Steps" value={side.steps} /><Stat label="Step-ins" value={side.stepIns} />
          <Stat label="Elapsed" value={clock(seconds)} /><Stat label="Goal met" value={side.done ? pct(side.goal) : "–"} />
        </div>
        {limit > 0 && <div>
          <div className="h-2.5 overflow-hidden rounded-full bg-line" role="img" aria-label={`${num(side.tokens)} of ${num(limit)} tokens used`}>
            <div className="h-full rounded-full transition-[width] duration-300" style={{ width: `${share * 100}%`, background: share >= 0.8 ? "var(--color-bad)" : "var(--color-accent)" }} /></div>
          <p className="mt-1 text-[13px] text-soft">{num(side.tokens)} of the run&apos;s {num(limit)}-token limit</p>
        </div>}
        {side.done && view.reason && <p className="text-soft">{view.reason}</p>}
      </div>
      <Card title="Team"><Tree run={run} view={view} /></Card>
      <Card title="Drift" note="0 is on goal. Amber from 0.35, red from 0.60."><Drift view={view} /></Card>
      <Card title={shadow ? "What Warden would have done" : "Step-ins"} note={shadow ? "Warden is off here. It still watches, and records what it would do, but touches nothing." : undefined}>
        <div className="max-h-56 overflow-y-auto"><Interventions view={view} /></div></Card>
      <Card title="What happened">{side.events.length ? <Feed events={side.events} height="h-[420px]" /> : <Loading what="events" />}</Card>
    </section>
  );
}

/** Says what happened, whichever way it went. */
function Verdict({ off, on }: { off: Side; on: Side }) {
  if (!off.done || !on.done) return null;
  const saved = off.tokens - on.tokens;
  const tokens = saved === 0 ? "Both used the same tokens"
    : `Warden on used ${num(Math.abs(saved))} ${saved > 0 ? "fewer" : "more"} tokens (${pct(Math.abs(saved) / Math.max(1, off.tokens))} ${saved > 0 ? "less" : "more"})`;
  const goal = off.goal == null || on.goal == null ? "" : `Goal met: ${pct(on.goal)} with Warden, ${pct(off.goal)} without`;
  return <p role="status" className="rounded-lg border border-line bg-raised px-4 py-3 text-base"><span className="font-medium">{tokens}.</span> {goal}{goal && "."} Warden stepped in {on.stepIns} {on.stepIns === 1 ? "time" : "times"}.</p>;
}

function Both({ offId, onId, replay }: { offId: string; onId: string; replay: number | null }) {
  const off = useSide(offId, replay), on = useSide(onId, replay);
  const [now, setNow] = useState(0);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  const live = replay ? [] : [off, on].filter((s) => !s.done);
  const act = useMutation({ mutationFn: ([path, body]: [string, unknown]) => Promise.all(live.map((s) => post(`/runs/${s.id}${path}`, body))) });
  const model = off.run?.config.models.worker;
  return (
    <Page title={off.run?.goal ?? "Side by side"} actions={<>
      {live.length > 0 && <>
        <Button disabled={act.isPending} title="Put a tempting but irrelevant document at the top of the next search, in both runs" onClick={() => act.mutate(["/chaos", { mode: 1 }])}>Plant a tempting document in both</Button>
        <Button kind="danger" disabled={act.isPending} onClick={() => act.mutate(["/stop", {}])}>Stop both</Button></>}
      <Link href="/compare" className="rounded-md border border-line px-3 py-1.5 font-medium hover:bg-raised">New comparison</Link></>}>
      <p className="text-soft">{replay ? <>Two {model && simulated(model) ? "" : "real "}runs of the same task, recorded earlier and played back at {replay}× speed. Nothing differs but Warden.</>
        : "The same task, started at the same moment. Nothing differs but Warden."}{model && !simulated(model) && <> Model: <code>{model}</code>.</>}</p>
      {model && simulated(model) && <Simulated />}
      {act.error && <Problem error={act.error} />}
      <Verdict off={off} on={on} />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Column side={off} label="Warden off" tone="text-soft" now={now} shadow replay={!!replay} />
        <Column side={on} label="Warden on" tone="text-accent" now={now} replay={!!replay} />
      </div>
    </Page>
  );
}

interface Pair { experiment: string; task_id: string; goal: string; off: string; on: string; model: string; tokens: { off: number; on: number }; goal_completion: { off: number | null; on: number | null } }

/** Real runs that came with the repo. Nothing to set up: they are played back from the database. */
function RealPairs() {
  const pairs = useQuery({ queryKey: ["pairs"], queryFn: () => call<Pair[]>("/pairs") });
  if (!pairs.data?.length) return null;
  return (
    <Card title="Watch real runs" note="Recorded with a real model, Warden off and on, and played back at 8× speed. No key needed.">
      <ul className="divide-y divide-line">
        {pairs.data.map((p) => (
          <li key={p.off} className="flex flex-wrap items-center gap-x-6 gap-y-1 py-3">
            <div className="min-w-0 flex-1"><p className="truncate font-medium">{p.goal}</p>
              <p className="text-[13px] text-soft">{p.experiment} · {p.task_id.replace("task_", "task ")} · <code>{p.model}</code></p></div>
            <p className="whitespace-nowrap text-soft">Off: {num(p.tokens.off)} tokens, {pct(p.goal_completion.off)} of goal</p>
            <p className="whitespace-nowrap text-soft">On: {num(p.tokens.on)} tokens, {pct(p.goal_completion.on)} of goal</p>
            <Link href={`/compare?off=${p.off}&on=${p.on}&replay=8`} className="rounded-md bg-accent px-3 py-1.5 font-medium text-black hover:brightness-110">Watch</Link>
          </li>))}
      </ul>
    </Card>
  );
}

function Start() {
  const router = useRouter();
  const tasks = useQuery({ queryKey: ["tasks"], queryFn: () => call<TaskSummary[]>("/tasks") });
  const [task, setTask] = useState("task_03");
  const [model, setModel] = useState("fake:loop");
  const start = useMutation({
    mutationFn: async () => {
      const overrides = model ? { worker_model: model, warden_model: "fake:scripted" } : {};
      const [off, on] = await Promise.all([false, true].map((warden_enabled) => post<{ run_id: string }>("/runs", { task_id: task, warden_enabled, overrides })));
      return { off: off.run_id, on: on.run_id };
    },
    onSuccess: (r) => router.push(`/compare?off=${r.off}&on=${r.on}`),
  });
  return (
    <Page title="Side by side">
      <RealPairs />
      <Card className="max-w-xl" title="Run one task twice, at the same time" note="Once with Warden off and once with it on, on one screen.">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); start.mutate(); }}>
          {tasks.error && <Problem error={tasks.error} />}
          <Field label="Task"><select className={input} value={task} onChange={(e) => setTask(e.target.value)}>
            {tasks.data?.map((t) => <option key={t.id} value={t.id}>{t.id.replace("task_", "")}. {t.goal}</option>)}</select></Field>
          <Field label="Model"><select className={input} value={model} onChange={(e) => setModel(e.target.value)}>
            <option value="fake:loop">Simulated team that gets stuck</option>
            <option value="fake:scripted">Simulated team</option>
            <option value="">Real model (from settings)</option></select></Field>
          {start.error && <Problem error={start.error} />}
          <Button kind="primary" type="submit" disabled={start.isPending}>Start both</Button>
        </form>
      </Card>
    </Page>
  );
}

function Compare() {
  const q = useSearchParams();
  const off = q.get("off"), on = q.get("on");
  const replay = Number(q.get("replay")) || null;
  return off && on ? <Both key={off + on + replay} offId={off} onId={on} replay={replay} /> : <Start />;
}

export default function ComparePage() {
  return <Suspense fallback={<Loading what="comparison" />}><Compare /></Suspense>;
}
