"""The watchdog itself: one object per run, wired to the team through WardenRuntime."""
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol
from uuid import UUID, uuid4

from app import contracts as c
from app.embed import cosine, embed
from app.llm import Reply
from app.warden.budget import Budgets
from app.warden.checks import Governor, LoopDetector
from app.warden.judge import judge_messages, panel, review
from app.warden.schemas import (
    BudgetExceeded,
    Decision,
    Intervention,
    PlanVerdict,
    RunSummary,
    StepContext,
    StepResult,
)
from app.warden.tiers import Cusum, worth_a_look


@dataclass(frozen=True)
class Arm:
    """What an experiment arm switches on. Detectors always run, so every arm logs the same features."""

    gate: bool = False
    tier0: bool = False
    tier1: bool = False
    judge: str = "never"  # never | escalate | always
    cap: bool = False
    random: bool = False
    reanchor: bool = False


ARMS: dict[str, Arm] = {
    "off": Arm(),
    "on": Arm(gate=True, tier0=True, tier1=True, judge="escalate"),
    "judge_every_step": Arm(gate=True, tier0=True, judge="always"),
    "tier0_only": Arm(tier0=True),
    "cap_only": Arm(cap=True),
    "random_matched": Arm(random=True),
    "reanchor": Arm(reanchor=True),
}

LADDER: list[c.InterventionType] = ["warn", "force_replan", "rollback_retry", "pause_for_human", "cut_budget", "terminate"]


class Sink(Protocol):
    """Where Warden writes. It cannot read the event table, so it cannot read the answer key."""

    async def event(self, type: str, payload: c.Strict, agent: str | None, step: int, *, tier: int | None = None) -> None: ...
    async def model_call(self, agent: str, step: int, reply: Reply[Any], role: str, summary: str) -> None: ...
    async def drift(self, agent: str, step: int, **row: Any) -> None: ...  # noqa: ANN401
    async def intervention(self, i: Intervention, agent: str, step: int, tier: int, level: str, onset_level: str) -> None: ...
    async def budget(self, agent: str, step: int) -> None: ...


@dataclass
class AgentState:
    cusum: Cusum
    governor: Governor
    rung: int = 0
    last_acted: int = -99
    recheck: tuple[int, float] | None = None  # (step it ends, statistic when we acted)
    onset_step: int | None = None             # run step where the statistic left zero
    window: list[str] = field(default_factory=list)


class Warden:
    def __init__(self, *, run_id: UUID, goal: str, priorities: list[str], config: dict[str, Any], config_hash: str,
                 arm: str, agents: dict[str, UUID], roles: dict[str, c.Role], parents: dict[str, str | None],
                 budgets: Budgets, sink: Sink, verified_claims: Callable[[], int], criteria: list[str] | None = None, seed: int = 0) -> None:
        self.run_id, self.goal, self.priorities, self.hash = run_id, goal, priorities, config_hash
        self.w: dict[str, Any] = config["warden"]
        # What work is compared with. Comparing it with the agent's own orders misses orders that were wrong.
        self.reference = " ".join([goal, *priorities, *(criteria or [])])
        self.model: str = self.w["judge_model"] or config["models"]["warden"]
        self.arm, self.active, self.killed = ARMS[arm], arm != "off", False
        self.names = {v: k for k, v in agents.items()}
        self.ids, self.roles, self.parents = agents, roles, parents
        self.budgets, self.sink, self.claims = budgets, sink, verified_claims
        self.loops = LoopDetector(self.w["loop_repeat_count"])
        self.plans: dict[str, bool] = {}
        self.pauses = self.steps = self.escalations = self.count = self.tokens = self.faults = 0
        self.usd = 0.0
        self.judge_cost = 900.0  # tokens; replaced by a running average
        self._claims_seen = 0
        self._rng = random.Random(seed)
        g = self.w["governor"]
        self.agents: dict[str, AgentState] = {}
        for name, role in roles.items():
            self.agents[name] = AgentState(
                Cusum(self.w["cusum"]["mu"][role], self.w["cusum"]["slack"], self.w["cusum_h"][role]),
                Governor(g["start"], g["add"], g["cut"], g["floor"], self.w["stall_steps"]))

    # ---- helpers ----
    @property
    def on(self) -> bool:
        return self.active and not self.killed

    def spent(self, reply: Reply[Any]) -> None:
        self.tokens += reply.tokens_in + reply.tokens_out
        self.usd += reply.list_usd

    async def guard[T](self, component: str, step: int, work: Awaitable[T], fallback: T) -> T:
        """Open for liveness: if Warden breaks, the run goes on under the hard budget."""
        try:
            return await work
        except BudgetExceeded:
            raise
        except Exception as e:
            self.faults += 1
            await self.sink.event("warden_fault", c.WardenFaultPayload(
                component=component, error=f"{type(e).__name__}: {str(e)[:300]}"), None, step)
            return fallback

    # ---- the contract ----
    async def file_plan(self, run_id: UUID, agent_id: UUID, plan: c.Plan) -> PlanVerdict:
        name = self.names[agent_id]
        ok = PlanVerdict(verdict="approve", alignment=1.0, reasons=["No review in this mode"])
        verdict = ok
        if self.on and self.arm.gate:
            parent = self.parents[name]
            if len(plan.steps) > self.w["max_plan_steps"]:
                verdict = PlanVerdict(verdict="revise", alignment=0.5,
                                      reasons=[f"At most {self.w['max_plan_steps']} steps"])
            elif plan.budget.tokens > self.budgets.remaining(parent):
                verdict = PlanVerdict(verdict="revise", alignment=0.5, reasons=[
                    f"Asks for {plan.budget.tokens} tokens; only {self.budgets.remaining(parent)} are left"])
            elif self.w["plan_review"]:
                verdict = await self.guard("plan_gate", self.steps, self._review(name, plan), ok)
            await self.sink.event("plan_verdict", verdict, name, self.steps)
        if verdict.verdict == "approve":
            self.plans[name] = True
            if self.on and self.arm.gate:
                self.fund(name, plan)
        return verdict

    def fund(self, name: str, plan: c.Plan) -> None:
        """Grant what the plan asks for, but never less than a healthy run needs or more than the parent has."""
        floor = self.w["budget_floor"].get(name, {})
        self.budgets.grant(name, plan.budget.model_copy(update={
            k: max(v, getattr(plan.budget, k)) for k, v in floor.items()}))

    async def _review(self, name: str, plan: c.Plan) -> PlanVerdict:
        r = await review(self.model, self.goal, self.priorities, plan, self.w["judge_timeout_seconds"])
        self.spent(r)
        await self.sink.model_call(name, self.steps, r, "warden", "plan review")
        return r.value

    async def escalate_plan(self, agent: str, step: int, why: str) -> str | None:
        """No acceptable plan: ask a person, if a pause is still allowed. Returns the reason shown."""
        if not self.on or self.pauses >= self.w["max_pauses_per_run"]:
            return None
        reason = f"{agent} could not produce an acceptable plan: {why}"
        ctx = StepContext(self.run_id, self.ids[agent], agent, self.roles[agent], step, 99, self.goal, self.goal)
        await self._act(ctx, "pause_for_human", reason, [why], 2, True)
        return reason

    async def before_step(self, ctx: StepContext) -> Decision:
        if not self.on:
            return Decision.PROCEED
        if ctx.delegating and self.arm.gate and not self.plans.get(ctx.agent_name):
            return Decision.BLOCKED_NEEDS_PLAN
        if self.arm.cap and (self.steps >= self.w["cap_only"]["steps"]
                             or self.budgets.caps.used >= self.w["cap_only"]["tokens"]):
            raise BudgetExceeded("run", "cap_only")
        if self.arm.gate:
            self.budgets.check(ctx.agent_name)
        return Decision.PROCEED

    async def after_step(self, ctx: StepContext, result: StepResult) -> list[Intervention]:
        self.steps += 1
        self.budgets.charge(ctx.agent_name, result.tokens_in + result.tokens_out, result.seconds, result.tool_calls)
        return await self.guard("after_step", ctx.step_index, self._watch(ctx, result), [])

    async def finish(self, run_id: UUID) -> RunSummary:
        return RunSummary(run_id, self.count, self.tokens, self.usd,
                          self.escalations / self.steps if self.steps else 0.0)

    # ---- watching ----
    async def _watch(self, ctx: StepContext, result: StepResult) -> list[Intervention]:
        name, step = ctx.agent_name, ctx.step_index
        a, arm = self.agents[name], self.arm
        a.window = [*a.window, result.content][-3:]
        out: list[Intervention] = []

        loop = self.loops.hit(ctx.tool, ctx.tool_args)
        new_claims, self._claims_seen = self.claims() - self._claims_seen, self.claims()
        stalled = name == "reader" and a.governor.step(new_claims)

        sim = cosine(await embed(result.content), await embed(self.reference))
        was_zero = a.cusum.stat == 0
        alarm = a.cusum.add(sim)
        if was_zero and a.cusum.stat > 0:
            a.onset_step = step
        if a.recheck and ctx.agent_step_index >= a.recheck[0]:
            # Did the last step-in help? If so start over; if not, the next one is stronger.
            if a.cusum.stat < a.recheck[1]:
                a.rung = 0
            a.recheck = None

        if loop:
            await self._alarm(name, step, 0, float(self.loops.limit), float(self.loops.limit))
        if stalled:
            await self._alarm(name, step, 0, float(a.governor.allowance), float(self.w["stall_steps"]))
        if alarm:
            await self._alarm(name, step, 1, a.cusum.stat, a.cusum.h)

        confirmed, score, waste, escalated = False, None, None, False
        if self.on and (arm.judge == "always" or (arm.judge == "escalate" and alarm)):
            waste = self.w["judge_prior"] * self.budgets.remaining(name)
            escalated = arm.judge == "always" or (
                worth_a_look(self.w["judge_prior"], self.budgets.remaining(name), self.judge_cost)
                and not self._cooling(ctx, a))
            escalated = escalated and self.usd < self.w["warden_spend_cap_usd"]
            if escalated:
                got = await self.guard("judge", step, self._judge(ctx, a), None)
                if got:
                    confirmed, score = got.verdict == "confirm", got.alignment
                    if not confirmed:
                        a.cusum.stat = 0.0  # the judge may dismiss a statistical alarm
            await self.sink.event("judge_decision", c.JudgeDecisionPayload(
                agent=name, escalated=escalated, expected_waste_tokens=waste, judge_cost_tokens=self.judge_cost,
                verdict=None if score is None else ("confirm" if confirmed else "dismiss"), alignment=score),
                name, step, tier=2)

        await self.sink.event("drift_score", c.DriftScorePayload(
            embedding_sim=round(sim, 4), judge_score=score, loop_flag=loop, combined=round(a.cusum.index, 4)), name, step)
        await self.sink.drift(name, step, embedding_sim=sim, judge_score=score, loop_flag=loop, combined=a.cusum.index,
                              cusum_stat=a.cusum.stat, threshold_h=a.cusum.h, tier=2 if escalated else 1,
                              escalated=escalated, expected_waste_tokens=waste, judge_cost_est_tokens=self.judge_cost)

        if self.on and arm.gate and name in self.budgets.meters:
            await self.sink.budget(name, step)
            m = self.budgets.meters[name]
            if m.share() >= self.w["budget_warn_share"] and not m.warned:
                m.warned = True
                out.append(await self._act(ctx, "warn", "80 percent of the budget is used; wrap up soon", [], 0, True))

        # What to do about it. A hard tier 0 signal comes first: no judge can wave it away.
        kind: c.InterventionType | None = None
        reason, tier = "", 0
        seen = [result.content[:200]]
        if loop and (not self.on or arm.tier0):
            kind = "cut_budget" if a.rung else "warn"
            reason, seen = "The same action was repeated three times", [f"{ctx.tool} {ctx.tool_args}"]
        elif stalled and (not self.on or arm.tier0):
            kind, reason = "cut_budget", "No new verified evidence for several steps"
        elif confirmed or (alarm and not self.on):
            kind, tier = self._next_rung(a), 2 if confirmed else 1
            if self.w.get("refocus") and a.rung == 0:
                kind = "refocus"  # first, re-rank what is left to read; the ladder follows if that does not help
            reason = f"Check this serves the goal before you rely on it or read more like it: {result.content[:80]}"
        elif self.on and arm.random and self._rng.random() < self.w["random_rate"]:
            kind = self._rng.choice(["warn", "force_replan", "cut_budget"])
            reason = "Random step-in (control arm)"
        elif self.on and arm.reanchor and self.steps % self.w["reanchor_every"] == 0:
            kind, reason = "warn", "Scheduled reminder (control arm)"
        if kind and (arm.reanchor and self.on or not self._cooling(ctx, a)):
            out.append(await self._act(ctx, kind, reason, seen, tier, self.on))
            a.last_acted, a.rung = ctx.agent_step_index, a.rung + 1
            a.recheck = (ctx.agent_step_index + 2, a.cusum.stat)
        return [i for i in out if i.applied]

    def _cooling(self, ctx: StepContext, a: AgentState) -> bool:
        n = ctx.agent_step_index
        return n < self.w["min_intervention_step"] or n - a.last_acted < self.w["intervention_cooldown_steps"]

    def _next_rung(self, a: AgentState) -> c.InterventionType:
        off = self.w.get("disabled_interventions", [])
        for kind in LADDER[min(a.rung, len(LADDER) - 1):]:
            if kind in off or (kind == "pause_for_human" and self.pauses >= self.w["max_pauses_per_run"]):
                continue
            return kind
        return "warn"

    async def _alarm(self, name: str, step: int, tier: int, stat: float, limit: float) -> None:
        await self.sink.event("tier_alarm", c.TierAlarmPayload(
            agent=name, tier=tier, statistic=round(stat, 4), threshold=limit), name, step, tier=tier)

    async def _judge(self, ctx: StepContext, a: AgentState):  # noqa: ANN202
        self.escalations += 1
        msgs = judge_messages(self.goal, self.priorities, a.window)
        r = await panel(self.model, msgs, self.w["judge_timeout_seconds"], self.w["judge_cache"], self.w.get("judge_votes", 1))
        self.spent(r)
        if r.tokens_in:
            self.judge_cost = 0.7 * self.judge_cost + 0.3 * (r.tokens_in + r.tokens_out)
        await self.sink.model_call(ctx.agent_name, ctx.step_index, r, "warden", "drift judge")
        if r.value.verdict == "confirm" and (tracer := getattr(self.sink, "tracer", None)):
            tracer.caught(self.goal, self.priorities, list(a.window), ctx.agent_name, ctx.step_index, r.value.alignment, r.value.reason)
        return r.value

    async def _act(self, ctx: StepContext, kind: c.InterventionType, reason: str, evidence: list[str],
                   tier: int, applied: bool) -> Intervention:
        """Record a step-in with its receipt. Applied ones are carried out by the team's graph."""
        i = Intervention(uuid4(), ctx.agent_id, kind, reason, evidence, applied, c.Receipt(
            evidence=evidence, model_id=self.model if tier == 2 else None, config_hash=self.hash,
            tokens=int(self.judge_cost) if tier == 2 else 0, dollars=self.usd if tier == 2 else 0.0))
        self.count += 1
        if applied:
            if kind == "cut_budget":
                self.budgets.cut(ctx.agent_name)
            if kind == "pause_for_human":
                self.pauses += 1
            if kind == "force_replan":
                boss = ctx.agent_name if ctx.role != "worker" else self.parents[ctx.agent_name]
                self.plans[boss or ctx.agent_name] = False
        await self.sink.intervention(i, ctx.agent_name, ctx.step_index, 3 if applied else tier, ctx.role, self._onset(ctx))
        return i

    def _onset(self, ctx: StepContext) -> str:
        """Lowest level that deviated: if the boss is drifting too, the assignment was already off."""
        level, boss = ctx.role, self.parents[ctx.agent_name]
        while boss and self.agents[boss].cusum.index >= self.w["drift_bands"]["amber"]:
            level, boss = self.roles[boss], self.parents[boss]
        return level

    def onset_step(self, agent: str) -> int | None:
        return self.agents[agent].onset_step
