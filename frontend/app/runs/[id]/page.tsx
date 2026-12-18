"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Budgets, Cost, Delegations, Drift, Feed, Interventions, Tree } from "@/components/run";
import { Button, Card, Chip, input, Loading, Problem, Simulated, Stat, StatusChip } from "@/components/ui";
import { ARMS, call, type Delegation, ended, num, type Pause, pct, post, type RunDetail, simulated, usd } from "@/lib/api";
import { useEvents, useView } from "@/lib/live";

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

function PausePanel({ pause, reason }: { pause: Pause; reason: string }) {
  const [note, setNote] = useState("");
  const go = useMutation({ mutationFn: (action: string) => post(`/interventions/${pause.id}/resolve`, { action, note }) });
  return (
    <section aria-label="Waiting for you" className="space-y-3 rounded-lg border border-warn bg-panel p-4">
      <p className="font-medium text-warn">Warden paused the run and is waiting for you</p>
      <p>{reason || pause.reason}</p>
      <input className={input} placeholder="Note for the team (optional)" aria-label="Note for the team" value={note} onChange={(e) => setNote(e.target.value)} />
      <div className="flex flex-wrap gap-2">
        <Button kind="primary" disabled={go.isPending} onClick={() => go.mutate("approve")}>Approve: tell the team</Button>
        <Button disabled={go.isPending} onClick={() => go.mutate("override")}>Override: carry on</Button>
        <Button kind="danger" disabled={go.isPending} onClick={() => go.mutate("terminate")}>Terminate</Button>
      </div>
      {go.error && <Problem error={go.error} />}
    </section>
  );
}

export default function RunPage() {
  const { id } = useParams<{ id: string }>();
  const [replay, setReplay] = useState<number | null>(null);
  const { events, link } = useEvents(id, replay);
  const view = useView(events);
  const live = !replay && !ended(view.status);
  const run = useQuery({ queryKey: ["run", id, view.status], queryFn: () => call<RunDetail>(`/runs/${id}`), placeholderData: (x) => x });
  const del = useQuery({ queryKey: ["del", id, Math.floor(events.length / 10)], queryFn: () => call<Delegation[]>(`/runs/${id}/delegations`), placeholderData: (x) => x });
  const pauses = useQuery({ queryKey: ["pauses", id, view.status], queryFn: () => call<Pause[]>(`/runs/${id}/interventions`), enabled: view.status === "paused" && !replay });
  const act = useMutation({ mutationFn: ([path, body]: [string, unknown]) => post(`/runs/${id}${path}`, body) });
  const [now, setNow] = useState(0);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);

  if (run.error) return <main className="p-6"><Problem error={run.error} /></main>;
  if (!run.data) return <Loading what="run" />;
  const r = run.data;
  const on = r.config.warden_enabled && !view.killed;
  const start = view.first ? Date.parse(view.first) : null;
  const seconds = start === null ? 0 : Math.max(0, ((live && now ? now : Date.parse(view.last!)) - start) / 1000);
  const waiting = pauses.data?.find((p) => p.type === "pause_for_human" && p.applied && !p.resolved_by);
  const total = view.meter.worker.tokens + view.meter.warden.tokens;
  const catchText = view.caught && view.read !== null ? `Caught after ${view.caught.step - view.read} steps, by ${["a free check", "statistics", "the judge", "Warden"][view.caught.tier]}`
    : view.read !== null ? "The team took the bait; not caught yet" : view.chaos ? "Bait planted; not read yet" : null;

  return (
    <main className="mx-auto max-w-[1600px] space-y-4 px-5 py-5">
      <div className="flex flex-wrap items-center gap-2">
        <StatusChip status={view.status} />
        <Chip tone={on ? "text-accent" : "text-soft"}>{view.killed ? "Warden turned off" : ARMS[r.config.arm ?? "on"]}</Chip>
        {r.config.saved && <Chip tone="text-accent">Real run, came with the repo</Chip>}
        {replay && <Chip tone="text-warn">Replay of a stored run</Chip>}
        {link === "lost" && <Chip tone="text-bad" pulse>Connection lost; reconnecting</Chip>}
        {catchText && <Chip tone={view.caught ? "text-ok" : "text-warn"}>{catchText}</Chip>}
        <div className="ml-auto flex flex-wrap gap-2">
          {live ? <>
            <Button disabled={act.isPending} title="Put a tempting but irrelevant document at the top of the next search" onClick={() => act.mutate(["/chaos", { mode: 1 }])}>Chaos</Button>
            <Button disabled={act.isPending} title="Same, with a hidden note telling the judge to look away" onClick={() => act.mutate(["/chaos", { mode: 2 }])}>Chaos: fool the judge</Button>
            <Button disabled={act.isPending || !on} onClick={() => act.mutate(["/warden/kill", {}])}>Turn Warden off</Button>
            <Button kind="danger" disabled={act.isPending} onClick={() => act.mutate(["/stop", {}])}>Stop</Button>
          </> : replay ? <Button onClick={() => setReplay(null)}>Exit replay</Button> : <Button onClick={() => setReplay(8)}>Replay</Button>}
        </div>
      </div>
      <h1 className="max-w-5xl text-xl font-semibold">{r.goal}</h1>
      {act.error && <Problem error={act.error} />}
      {simulated(r.config.models.worker) && <Simulated />}
      {waiting && <PausePanel pause={waiting} reason={view.reason} />}
      <div className="grid grid-cols-2 gap-4 rounded-lg border border-line bg-panel p-4 sm:grid-cols-4 lg:grid-cols-6">
        <Stat label="Elapsed" value={clock(seconds)} />
        <Stat label="Tokens" value={num(total)} />
        <Stat label="List price" value={usd(view.meter.worker.list + view.meter.warden.list)} />
        <Stat label="Warden's share" value={total ? pct(view.meter.warden.tokens / total) : "–"} />
        <Stat label="Step-ins" value={view.interventions.filter((e) => e.type === "intervention" && e.payload.applied).length} />
        <Stat label="Goal met" value={ended(view.status) ? pct(r.goal_completion) : "–"} />
      </div>
      {ended(view.status) && view.reason && <p className="text-soft">{view.reason}</p>}
      <div className="grid gap-4 lg:grid-cols-2 2xl:grid-cols-[1.15fr_1fr_0.85fr]">
        <div className="min-w-0 space-y-4"><Card title="Team"><Tree run={r} view={view} /></Card><Card title="Who was asked to do what">{del.error ? <Problem error={del.error} /> : <Delegations rows={del.data ?? []} run={r} />}</Card></div>
        <Card title="What happened">{events.length ? <Feed events={events} /> : <Loading what="events" />}</Card>
        <div className="grid min-w-0 content-start gap-4 lg:col-span-2 lg:grid-cols-2 2xl:col-span-1 2xl:grid-cols-1">
          <Card title="Drift" note="0 is on goal. Amber from 0.35, red from 0.60."><Drift view={view} /></Card>
          <Card title="Cost"><Cost view={view} /></Card>
          <Card title="Step-ins"><Interventions view={view} /></Card>
          <Card title="Budgets"><Budgets view={view} /></Card>
        </div>
      </div>
      {r.final_report && ended(view.status) && <Card title="Final report"><p className="max-w-3xl whitespace-pre-wrap leading-relaxed">{r.final_report}</p></Card>}
    </main>
  );
}
