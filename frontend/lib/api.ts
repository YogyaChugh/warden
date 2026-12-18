import type { ResolveIntervention, StartExperiment, StartRun, TaskSummary, WardenEvent } from "./contracts";

const base = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const API = (base === "same-origin" ? "" : base) + "/api";

export async function call<T>(path: string, body?: unknown, method = body === undefined ? "GET" : "POST"): Promise<T> {
  let r: Response;
  try {
    r = await fetch(API + path, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error(`Can't reach the Warden server at ${API}. Is it running?`);
  }
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new Error(data?.error?.message ?? `The server answered ${r.status}`);
  return data as T;
}

export const post = <T,>(path: string, body: unknown = {}) => call<T>(path, body, "POST");

export type Status = "queued" | "running" | "paused" | "done" | "failed" | "stopped";
export const ended = (s?: string) => s === "done" || s === "failed" || s === "stopped";

export interface RunRow {
  id: string; task_id: string; goal: string; status: Status; started_at: string; ended_at: string | null;
  tokens_total: number; goal_completion: number | null; cost_list_usd: number; warden_enabled: boolean;
  arm: string; worker_model: string; drift_peak: number | null; fork_branch: string | null; split: string | null; saved?: boolean;
}
export interface RunDetail extends RunRow {
  config: {
    arm?: string; warden_enabled: boolean; models: { worker: string; warden: string }; saved?: { file: string; experiment?: string };
    warden: { drift_bands: { amber: number; red: number } };
    metrics?: { onset_step: number | null; catch_steps: number | null };
  };
  config_hash: string; final_report: string | null; escalation_rate: number | null; first_catch_tier: number | null;
  cache_hit_share: number | null;
  agents: { id: string; name: string; role: Level; parent_agent_id: string | null }[];
}
export type Level = "manager" | "sub_manager" | "worker";
export interface Pause { id: string; type: string; reason: string; applied: boolean; resolved_by: string | null }
export interface Delegation { id: string; subtask_id: string; parent_subtask_id: string | null; agent_id: string; assigned_by_agent_id: string; subtask_text: string; status: string }

export interface CI { mean: number; low: number; high: number }
export interface ArmRow {
  arm: string; tasks: number; runs: number; goal_completion: CI; wasted_token_share: CI; tokens_total: CI; overhead_share: CI;
  seconds: CI; cost_list_usd: CI; cost_cached_usd: CI; escalation_rate: number; cache_hit_share: number; drifted: number; caught: number;
  median_catch_steps: number | null; first_catch_tier: Record<string, number>;
}
export interface Comparison { arm: string; metric: string; tasks: number; difference: CI; p: number; p_holm: number; verdict: string }
export interface Experiment { id: string; name: string; status: string; created_at: string; saved?: string; config: { task_ids: string[]; repeats: number; arms: string[]; worker_model: string; bait?: number } }
export interface Summary extends Experiment {
  simulated: boolean; progress: { done: number; total: number }; arms: ArmRow[]; heldout: ArmRow[];
  comparisons: Comparison[]; heldout_comparisons: Comparison[];
  per_task: Record<string, Record<string, Record<string, number>>>;
  oversight: { interventions: { type: string; applied: boolean; count: number }[]; pauses_resolved: number; approve_rate: number | null };
  false_positives: { clean_runs: number; would_have_stepped_in: number; rate: number | null };
  runs: { run_id: string; task_id: string; arm: string; repeat: number; status: string; goal_completion: number | null; tokens_total: number; escalation_rate: number | null }[];
}
export interface Causal {
  type: string; forks: number; pairs: number; rescue: number; harm: number; no_change: number; net: number; net_low: number; net_high: number;
  token_difference: CI; keep: boolean;
}
export type { ResolveIntervention, StartExperiment, StartRun, TaskSummary, WardenEvent };

export const ARMS: Record<string, string> = {
  off: "Warden off", on: "Warden on", judge_every_step: "Judge every step", tier0_only: "Free checks only",
  cap_only: "Step and token cap", random_matched: "Random step-ins", reanchor: "Goal reminders",
};
export const num = (n: number | null | undefined) => (n == null ? "–" : Math.round(n).toLocaleString("en-US"));
export const pct = (n: number | null | undefined, d = 0) => (n == null ? "–" : `${(n * 100).toFixed(d)}%`);
export const usd = (n: number | null | undefined) => (n == null ? "–" : `$${n < 0.1 ? n.toFixed(4) : n.toFixed(2)}`);
export const words = (s: string) => { const t = s.replaceAll("_", " "); return t[0].toUpperCase() + t.slice(1); };
export const simulated = (m: string) => m.startsWith("fake:");
