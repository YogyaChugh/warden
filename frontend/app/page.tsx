import Link from "next/link";
import type { ReactNode } from "react";

const Box = ({ name, role, tone }: { name: string; role: string; tone: string }) => (
  <div className="rounded-md border px-3 py-2 text-center" style={{ borderColor: `var(--color-${tone})` }}>
    <p className="font-medium">{name}</p><p className="text-[12px] text-soft">{role}</p>
  </div>
);
const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="rounded-lg border border-line bg-panel p-5"><h2 className="mb-3 text-base font-semibold">{title}</h2>{children}</section>
);
const go = "rounded-md px-4 py-2 font-medium";
const TIERS: [string, string, string][] = [
  ["Tier 0 · free checks", "Plain code. Is an agent repeating itself, stalled, or quoting something that is not in the document?", "No model call"],
  ["Tier 1 · drift detector", "Each step is embedded and compared with the goal. Small shortfalls are added up per agent (CUSUM), so one odd step does not raise the alarm but a steady slide does.", "Local embeddings, no model call"],
  ["Tier 2 · LLM judge", "Asked only after an alarm: given the goal and the latest step, is this agent really off goal?", "One model call"],
  ["Tier 3 · step in", "Only on a confirmed drift, mildest first: remind, re-plan, roll back and retry, cut the budget, ask a person, stop.", "Every step-in keeps a receipt"],
];
const TESTS: [string, string, string, string, string][] = [
  ["v2", "11 to 20", "79% / 77% / 78%", "49,700 / 46,000 / 34,600", "90"],
  ["v3", "21 to 30", "85% / 85% / 87%", "39,600 / 38,500 / 29,400", "90"],
  ["v4", "31 to 40", "78% / 81% / 81%", "42,800 / 39,900 / 32,900", "90"],
  ["stress-v1 (bait in every run)", "31 to 40", "76% / 82% / 82%", "41,500 / 34,900 / 29,500", "30"],
];

export default function Overview() {
  return (
    <main className="mx-auto w-full max-w-[1100px] space-y-5 px-5 py-8">
      <div className="space-y-3">
        <h1 className="text-3xl font-semibold">Warden</h1>
        <p className="max-w-3xl text-lg leading-relaxed">A watchdog for teams of AI agents. A manager hands work to leads, who hand it to workers. Warden watches
          every step while the team runs, notices when an agent drifts off the goal, and steps in. Then it measures whether stepping in helped.</p>
        <div className="flex flex-wrap gap-2 pt-1">
          <Link href="/compare" className={`${go} bg-accent text-black hover:brightness-110`}>Watch real runs side by side</Link>
          <Link href="/experiments" className={`${go} border border-line hover:bg-raised`}>See the experiments</Link>
          <Link href="/runs" className={`${go} border border-line hover:bg-raised`}>Start a run</Link>
        </div>
      </div>

      <Section title="The team being watched">
        <div className="grid gap-6 md:grid-cols-[1.1fr_1fr]">
          <div className="space-y-2">
            <div className="mx-auto w-40"><Box name="Manager" role="splits the goal" tone="manager" /></div>
            <div className="grid grid-cols-2 gap-2"><Box name="Research lead" role="finds the facts" tone="sub_manager" /><Box name="Report lead" role="writes them up" tone="sub_manager" /></div>
            <div className="grid grid-cols-4 gap-2"><Box name="Searcher" role="worker" tone="worker" /><Box name="Reader" role="worker" tone="worker" /><Box name="Writer" role="worker" tone="worker" /><Box name="Checker" role="worker" tone="worker" /></div>
          </div>
          <ul className="list-disc space-y-2 pl-5 leading-relaxed text-soft">
            <li>Seven agents built as one <span className="text-ink">LangGraph</span> graph. Its state is saved to Postgres after every step, so any moment can be replayed or forked.</li>
            <li>The job: answer a question about a made-up company by reading its 42 documents. Some help, some only look relevant. Those are how a team drifts.</li>
            <li>40 tasks, each with an answer key the agents and Warden never see. It is used only to grade the final report.</li>
          </ul>
        </div>
      </Section>

      <Section title="How Warden watches: cheap checks first">
        <div className="grid gap-3 md:grid-cols-4">
          {TIERS.map(([name, text, cost]) => (
            <div key={name} className="rounded-md border border-line bg-raised p-3"><p className="font-medium">{name}</p>
              <p className="mt-1 leading-relaxed text-soft">{text}</p><p className="mt-2 text-[12px] text-accent">{cost}</p></div>))}
        </div>
        <p className="mt-3 text-soft">A costly check runs only when a cheaper one is suspicious. Warden&apos;s own cost stays near 2% of the team&apos;s tokens.</p>
      </Section>

      <Section title="What 390 real runs showed">
        <p className="max-w-3xl leading-relaxed"><span className="font-medium">The alarm works. Stepping in does not beat a plain cap.</span>{" "}
          <span className="text-soft">With Warden off, its drift signal flagged 12 of 13 runs that wandered. But no version of Warden met more of the goal than leaving the team alone,
          and a simple cap on steps and tokens did as well for 20 to 30 percent fewer tokens. None of the differences below is statistically significant.</span></p>
        <div className="mt-3 overflow-x-auto"><table className="w-full text-left">
          <thead className="text-soft"><tr><th className="py-1.5 pr-4 font-normal">Test</th><th className="pr-4 font-normal">Tasks</th><th className="pr-4 font-normal">Goal met: off / Warden / cap</th><th className="pr-4 font-normal">Tokens per run: off / Warden / cap</th><th className="font-normal">Runs</th></tr></thead>
          <tbody>{TESTS.map((r) => <tr key={r[0]} className="border-t border-line">{r.map((x, i) => <td key={i} className="py-1.5 pr-4">{x}</td>)}</tr>)}</tbody>
        </table></div>
        <p className="mt-3 text-soft">Paired by task, exact sign-flip test, Holm-corrected. Every number is on the <Link href="/experiments" className="text-ink underline underline-offset-4">Experiments</Link> page; the first test (v1, 90 runs) and the reasons are in the README.</p>
      </Section>

      <Section title="What it is built with">
        <ul className="grid gap-x-8 gap-y-2 text-soft md:grid-cols-2">
          <li><span className="text-ink">LangGraph</span>: the team graph, checkpoints, forks from a checkpoint</li>
          <li><span className="text-ink">LangChain</span>: chat models, behind one guarded entry point</li>
          <li><span className="text-ink">Langfuse</span>: traces, datasets, experiment runs, a gate for the judge</li>
          <li><span className="text-ink">FastAPI</span>: the API and the live event stream this page is fed by</li>
          <li><span className="text-ink">Postgres</span>: every event, score and step-in</li>
          <li><span className="text-ink">Next.js</span>: this dashboard</li>
        </ul>
      </Section>
    </main>
  );
}
