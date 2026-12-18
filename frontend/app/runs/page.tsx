"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Dialog, Empty, Field, input, Loading, Page, Problem, StatusChip, Table } from "@/components/ui";
import { ARMS, call, num, pct, post, type RunRow, simulated, type TaskSummary } from "@/lib/api";
import { driftTone } from "@/lib/live";

function NewRun({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const tasks = useQuery({ queryKey: ["tasks"], queryFn: () => call<TaskSummary[]>("/tasks") });
  const [task, setTask] = useState("task_01");
  const [on, setOn] = useState(true);
  const [model, setModel] = useState("");
  const start = useMutation({
    mutationFn: () => post<{ run_id: string }>("/runs", {
      task_id: task, warden_enabled: on, overrides: model ? { worker_model: model, warden_model: "fake:scripted" } : {},
    }),
    onSuccess: (r) => router.push(`/runs/${r.run_id}`),
  });
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); start.mutate(); }}>
      {tasks.error && <Problem error={tasks.error} />}
      <Field label="Task">
        <select className={input} value={task} onChange={(e) => setTask(e.target.value)}>
          {tasks.data?.map((t) => <option key={t.id} value={t.id}>{t.id.replace("task_", "")}. {t.goal}</option>)}
        </select>
      </Field>
      <Field label="Model">
        <select className={input} value={model} onChange={(e) => setModel(e.target.value)}>
          <option value="">Real model (from settings)</option>
          <option value="fake:scripted">Simulated team</option>
          <option value="fake:loop">Simulated team that gets stuck</option>
        </select>
      </Field>
      <label className="flex items-center gap-2"><input type="checkbox" checked={on} onChange={(e) => setOn(e.target.checked)} /> Warden on</label>
      {start.error && <Problem error={start.error} />}
      <div className="flex justify-end gap-2">
        <Button onClick={onClose}>Cancel</Button>
        <Button kind="primary" type="submit" disabled={start.isPending}>Start run</Button>
      </div>
    </form>
  );
}

export default function Runs() {
  const [open, setOpen] = useState(false);
  const [forks, setForks] = useState(false);
  const { data, error } = useQuery({ queryKey: ["runs"], queryFn: () => call<RunRow[]>("/runs"), refetchInterval: 5000 });
  const rows = data?.filter((r) => forks || !r.fork_branch);
  return (
    <Page title="Runs" actions={<>
      <label className="flex items-center gap-2 text-soft"><input type="checkbox" checked={forks} onChange={(e) => setForks(e.target.checked)} /> Show forks</label>
      <Button kind="primary" onClick={() => setOpen(true)}>New run</Button></>}>
      <Dialog open={open} onClose={() => setOpen(false)} title="New run"><NewRun onClose={() => setOpen(false)} /></Dialog>
      {error ? <Problem error={error} /> : !rows ? <Loading what="runs" /> : !rows.length ? <Empty>No runs yet. Start one with New run.</Empty> : (
        <Table head={["Goal", "Mode", "Status", "Goal met", "Tokens", "Drift peak", "Started"]}>
          {rows.map((r) => (
            <tr key={r.id} className="hover:bg-panel">
              <td className="max-w-[34rem]"><Link href={`/runs/${r.id}`} className="block truncate underline-offset-4 hover:underline">{r.goal}</Link></td>
              <td className="whitespace-nowrap">{r.fork_branch ? `Fork: ${r.fork_branch}` : ARMS[r.arm] ?? r.arm}{simulated(r.worker_model) && <span className="text-warn"> · simulated</span>}{r.saved && <span className="text-accent"> · real, came with the repo</span>}</td>
              <td><StatusChip status={r.status} /></td>
              <td>{pct(r.goal_completion)}</td><td>{num(r.tokens_total || null)}</td>
              <td className={driftTone(r.drift_peak)}>{r.drift_peak?.toFixed(2) ?? "–"}</td>
              <td className="whitespace-nowrap text-soft">{new Date(r.started_at).toLocaleString()}</td>
            </tr>
          ))}
        </Table>
      )}
    </Page>
  );
}
