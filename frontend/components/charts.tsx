"use client";
import { Bar, BarChart, CartesianGrid, Cell, ErrorBar, LabelList, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { ARMS, type ArmRow, type Causal, type CI, num, pct, usd, words } from "@/lib/api";
import { Table } from "./ui";

const axis = { stroke: "#a3a3a3", fontSize: 12, tickLine: false } as const;
const tip = { contentStyle: { background: "#222", border: "1px solid #2e2e2e" }, itemStyle: { color: "#efefef" }, cursor: { fill: "#ffffff0a" } };
// Warden gets the accent; everything it is compared with is grey.
export const armColor = (arm: string) => (arm === "on" ? "var(--color-accent)" : "#7a7a7a");

export function ArmBars({ arms, metric, format }: { arms: ArmRow[]; metric: "goal_completion" | "wasted_token_share" | "tokens_total" | "overhead_share" | "seconds"; format: (n: number) => string }) {
  const data = arms.filter((a) => a[metric]).map((a) => {
    const c: CI = a[metric];
    return { arm: a.arm, name: ARMS[a.arm], value: c.mean, err: [c.mean - c.low, c.high - c.mean] };
  });
  return (
    <div style={{ height: 40 + data.length * 36 }}>
      <ResponsiveContainer><BarChart layout="vertical" data={data} margin={{ left: 20, right: 64 }} barSize={16}>
        <CartesianGrid stroke="#2a2a2a" horizontal={false} />
        <XAxis type="number" {...axis} tickFormatter={(v) => format(v)} domain={[0, "auto"]} /><YAxis type="category" dataKey="name" width={130} {...axis} axisLine={false} />
        <Tooltip {...tip} formatter={(v, _n, p) => { const e = (p.payload as { err: number[] }).err; return [`${format(Number(v))} (95% range ${format(Number(v) - e[0])} to ${format(Number(v) + e[1])})`, "Mean"]; }} />
        <Bar dataKey="value" radius={[0, 4, 4, 0]} isAnimationActive={false}>
          {data.map((d) => <Cell key={d.arm} fill={armColor(d.arm)} />)}
          <ErrorBar dataKey="err" direction="x" stroke="#efefef" strokeWidth={1.5} width={6} />
        </Bar>
      </BarChart></ResponsiveContainer>
    </div>
  );
}

export function Frontier({ arms, x, label, format }: { arms: ArmRow[]; x: "cost_list_usd" | "cost_cached_usd" | "seconds"; label: string; format: (n: number) => string }) {
  const data = arms.filter((a) => a[x] && a.goal_completion).map((a) => ({ arm: a.arm, name: ARMS[a.arm], x: a[x].mean, y: a.goal_completion.mean })).sort((a, b) => a.x - b.x);
  return (
    <div className="h-72">
      <ResponsiveContainer><ScatterChart margin={{ left: 0, right: 90, top: 20, bottom: 20 }}>
        <CartesianGrid stroke="#2a2a2a" />
        <XAxis type="number" dataKey="x" {...axis} tickFormatter={(v) => format(v)} domain={[0, "auto"]} label={{ value: label, position: "bottom", fill: "#a3a3a3", fontSize: 12 }} />
        <YAxis type="number" dataKey="y" {...axis} tickFormatter={(v) => pct(v)} domain={[0, 1]} />
        <Tooltip {...tip} formatter={(v, n) => (n === "x" ? [format(Number(v)), label] : [pct(Number(v)), "Goal met"])} labelFormatter={() => ""} />
        <Scatter data={data} isAnimationActive={false}>
          {data.map((d) => <Cell key={d.arm} fill={armColor(d.arm)} stroke="#191919" strokeWidth={2} r={7} />)}
          {/* The arms often land close together, so labels are centred on their point at alternating heights, left to right. */}
          <LabelList dataKey="name" content={(p) => <text x={Number(p.x) + 7} y={Number(p.y) + [-10, 34, -28][(p.index ?? 0) % 3]} textAnchor="middle" fill="#efefef" fontSize={12}>{p.value}</text>} />
        </Scatter>
      </ScatterChart></ResponsiveContainer>
    </div>
  );
}

export function RescueHarm({ rows }: { rows: Causal[] }) {
  return (
    <>
      <ul className="space-y-3">{rows.map((r) => (
        <li key={r.type}>
          <div className="mb-1 flex flex-wrap justify-between gap-x-3"><span>{words(r.type)} <span className="text-soft">· {r.pairs} pairs from {r.forks} {r.forks === 1 ? "moment" : "moments"}</span></span>
            <span className="tabular-nums">Net {pct(r.net)} <span className="text-soft">(95% range {pct(r.net_low)} to {pct(r.net_high)})</span></span></div>
          <div className="flex h-5 gap-0.5">{([["rescue", "var(--color-ok)", "rescued"], ["no_change", "#4a4a4a", "no change"], ["harm", "var(--color-bad)", "harmed"]] as const).map(([k, c, t]) =>
            r[k] > 0 && <div key={k} title={`${r[k]} ${t}`} className="rounded-sm" style={{ width: `${(r[k] / r.pairs) * 100}%`, background: c }} />)}</div>
        </li>
      ))}</ul>
      <div className="mt-4"><Table head={["Step-in", "Rescued", "Harmed", "No change", "Tokens saved", "Verdict"]}>{rows.map((r) => (
        <tr key={r.type}><td>{words(r.type)}</td><td>{r.rescue}</td><td>{r.harm}</td><td>{r.no_change}</td><td>{num(-r.token_difference.mean)}</td><td>{r.keep ? "Keep" : "Turn off: harm is not below rescue"}</td></tr>
      ))}</Table></div>
    </>
  );
}
export { usd };
