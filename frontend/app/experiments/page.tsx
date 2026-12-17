"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Card, Empty, Field, input, Loading, Page, Problem, StatusChip, Table } from "@/components/ui";
import { ARMS, call, type Experiment, post, simulated, type TaskSummary } from "@/lib/api";

export default function Experiments() {
  const router = useRouter();
  const list = useQuery({ queryKey: ["experiments"], queryFn: () => call<Experiment[]>("/experiments"), refetchInterval: 10_000 });
  const tasks = useQuery({ queryKey: ["tasks"], queryFn: () => call<TaskSummary[]>("/tasks") });
  const [name, setName] = useState("");
  const [which, setWhich] = useState("all");
  const [repeats, setRepeats] = useState(1);
  const [arms, setArms] = useState(["off", "on"]);
  const [bait, setBait] = useState(0);
  const ids = (tasks.data ?? []).map((t) => t.id).filter((t) => which === "all" || (which === "tune") === (Number(t.slice(5)) <= 6));
  const start = useMutation({
    mutationFn: () => post<{ experiment_id: string }>("/experiments", { name, task_ids: ids, repeats, arms, bait }),
    onSuccess: (r) => router.push(`/experiments/${r.experiment_id}`),
  });
  return (
    <Page title="Experiments">
      <div className="grid items-start gap-5 lg:grid-cols-[1fr_22rem]">
        <Card>{list.error ? <Problem error={list.error} /> : !list.data ? <Loading what="experiments" /> : !list.data.length ? <Empty>No experiments yet. Start one with the form.</Empty> : (
          <Table head={["Name", "Status", "Size", "Started"]}>{list.data.map((e) => (
            <tr key={e.id}><td><Link className="underline-offset-4 hover:underline" href={`/experiments/${e.id}`}>{e.name}</Link>{simulated(e.config.worker_model) && <span className="text-warn"> · simulated</span>}{e.saved && <span className="text-soft"> · saved results</span>}</td>
              <td><StatusChip status={e.status} /></td><td>{e.config.task_ids.length} tasks × {e.config.arms.length} modes × {e.config.repeats}{e.config.bait ? ` · bait ${e.config.bait}` : ""}</td><td className="text-soft">{new Date(e.created_at).toLocaleString()}</td></tr>
          ))}</Table>)}</Card>
        <Card title="Start an experiment">
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); start.mutate(); }}>
            <Field label="Name"><input required maxLength={80} className={input} value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label="Tasks"><select className={input} value={which} onChange={(e) => setWhich(e.target.value)}><option value="all">All tasks</option><option value="tune">1 to 6 (tuning)</option><option value="heldout">7 to 20 (held out)</option></select></Field>
            <Field label="Repeats"><input type="number" min={1} max={5} className={input} value={repeats} onChange={(e) => setRepeats(Number(e.target.value))} /></Field>
            <fieldset className="space-y-1"><legend className="mb-1 text-[13px] text-soft">Modes to compare</legend>{Object.entries(ARMS).map(([k, v]) => (
              <label key={k} className="flex items-center gap-2"><input type="checkbox" checked={arms.includes(k)} onChange={(e) => setArms(e.target.checked ? [...arms, k] : arms.filter((a) => a !== k))} />{v}</label>))}</fieldset>
            <Field label="Stress test: tempting documents planted in every run"><input type="number" min={0} max={3} className={input} value={bait} onChange={(e) => setBait(Number(e.target.value))} /></Field>
            {start.error && <Problem error={start.error} />}
            <Button kind="primary" type="submit" disabled={start.isPending || !arms.length || !ids.length}>Start {ids.length * repeats * arms.length} runs</Button>
          </form>
        </Card>
      </div>
    </Page>
  );
}
