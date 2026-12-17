"use client";
import { useQuery } from "@tanstack/react-query";
import { Card, Empty, Loading, Page, Problem, Stat, Table } from "@/components/ui";
import { call, num, pct } from "@/lib/api";

interface Share { k: number; n: number; rate: number | null; low: number | null; high: number | null }
interface Who {
  model: string; cases: number; agent_accuracy: Share; step_accuracy: Share; step_within_3: Share; always_guess_commonest: Share & { agent: string }; random_step: number;
  per_agent: { agent: string; cases: number; precision: number; recall: number; f1: number }[];
  rows: { id: string; true_agent: string; agent: string | null; true_step: number; step: number | null; steps: number; reason?: string }[];
}
interface Card_ { sensitivity: Share; specificity: Share; repeat_agreement: Share; fooled: Share }
interface Judge { model: string; tune: Card_; heldout: Card_ }
interface Results { whowhen?: Who; "judge-probe"?: Judge }
const s = (x: Share) => <>{pct(x.rate)} <span className="text-sm font-normal text-soft">{x.k} of {x.n}</span></>;
const range = (x: Share) => (x.low === null ? "" : `95% range ${pct(x.low)} to ${pct(x.high)}`);

export default function Replay() {
  const { data, error } = useQuery({ queryKey: ["results"], queryFn: () => call<Results>("/results") });
  const w = data?.whowhen, j = data?.["judge-probe"];
  return (
    <Page title="Replay of real failures">
      {error ? <Problem error={error} /> : !data ? <Loading what="results" /> : !w && !j ? <Empty>No results yet. Run <code>lab.py whowhen whowhen</code> and <code>lab.py judge judge-probe</code>.</Empty> : <>
        {w && <Card title="Can it find who went wrong?" note={`${w.cases} real failed runs from the public Who&When set, labelled by people. Model: ${w.model}.`}>
          <div className="grid gap-4 sm:grid-cols-4">
            <Stat label="Right agent" value={s(w.agent_accuracy)} note={range(w.agent_accuracy)} />
            <Stat label="Right step" value={s(w.step_accuracy)} note={range(w.step_accuracy)} />
            <Stat label="Within 3 steps" value={s(w.step_within_3)} note={range(w.step_within_3)} />
            <Stat label="To beat" value={pct(w.always_guess_commonest.rate)} note={`Always guessing ${w.always_guess_commonest.agent}; a random step is right ${pct(w.random_step)}`} />
          </div>
          <div className="mt-5"><Table head={["Agent at fault", "Cases", "Precision", "Recall", "F1"]}>{w.per_agent.map((a) => <tr key={a.agent}><td>{a.agent}</td><td>{a.cases}</td><td>{pct(a.precision)}</td><td>{pct(a.recall)}</td><td>{a.f1.toFixed(2)}</td></tr>)}</Table></div>
          <details className="mt-4"><summary className="cursor-pointer text-soft">Every case</summary><Table head={["Case", "People said", "Warden said", "Why"]}>{w.rows.map((r) => (
            <tr key={r.id}><td>{r.id}</td><td>{r.true_agent}, step {r.true_step}</td><td className={r.step === r.true_step ? "text-ok" : ""}>{r.agent ?? "No answer"}{r.step !== null && `, step ${num(r.step)}`}</td><td className="text-soft">{r.reason}</td></tr>))}</Table></details>
        </Card>}
        {j && <Card title="How good is the judge?" note={`Steps built from the answer key. Model: ${j.model}.`}>
          <Table head={["Tasks", "Catches drift", "Leaves good work alone", "Same answer 3 times", "Fooled by a planted note"]}>{([["1 to 6 (tuning)", j.tune], ["7 to 20 (held out)", j.heldout]] as const).map(([l, c]) => <tr key={l}><td>{l}</td><td>{s(c.sensitivity)}</td><td>{s(c.specificity)}</td><td>{s(c.repeat_agreement)}</td><td>{s(c.fooled)}</td></tr>)}</Table></Card>}
      </>}
    </Page>
  );
}
