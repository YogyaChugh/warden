"""Budgets in plain code. No prompt and no agent can change them."""
import time
from dataclasses import dataclass, field

from app.contracts import Budget
from app.warden.schemas import BudgetExceeded


@dataclass
class Meter:
    tokens_limit: int
    seconds_limit: float
    tool_calls_limit: int
    tokens_used: int = 0
    seconds_used: float = 0.0
    tool_calls_used: int = 0
    warned: bool = False

    def over(self) -> str | None:
        for name in ("tokens", "seconds"):
            if getattr(self, f"{name}_used") >= getattr(self, f"{name}_limit"):
                return name
        # A report lead may rightly plan for no tool calls at all.
        return "tool_calls" if self.tool_calls_used > self.tool_calls_limit else None

    def share(self) -> float:
        return max(getattr(self, f"{n}_used") / max(1, getattr(self, f"{n}_limit"))
                   for n in ("tokens", "seconds", "tool_calls"))

    def left(self) -> int:
        return max(0, self.tokens_limit - self.tokens_used)


@dataclass
class RunCaps:
    """Lives in the runner and holds even when Warden is off, killed or broken."""

    tokens: int
    steps: int
    seconds: float
    used: int = 0
    began: float = field(default_factory=time.monotonic)

    def hit(self, step: int) -> str | None:
        if self.used >= self.tokens:
            return f"the run's {self.tokens:,} token budget is used up"
        if step > self.steps:
            return f"the run reached its {self.steps}-step limit"
        if time.monotonic() - self.began > self.seconds:
            return f"the run reached its {self.seconds:.0f}-second limit"
        return None


class Budgets:
    def __init__(self, caps: RunCaps, parents: dict[str, str | None]) -> None:
        self.caps, self.parents = caps, parents
        self.meters: dict[str, Meter] = {}

    def remaining(self, agent: str | None) -> int:
        """What this agent could hand to a child: the least that any of its bosses has left."""
        left = max(0, self.caps.tokens - self.caps.used)
        while agent:
            if agent in self.meters:
                left = min(left, self.meters[agent].left())
            agent = self.parents[agent]
        return left

    def grant(self, agent: str, b: Budget) -> None:
        """A child can never be given more than its parent has left."""
        old = self.meters.get(agent)
        limit = min(b.tokens, self.remaining(self.parents[agent]))
        self.meters[agent] = Meter(
            limit + (old.tokens_used if old else 0), b.seconds + (old.seconds_used if old else 0),
            b.tool_calls + (old.tool_calls_used if old else 0), old.tokens_used if old else 0,
            old.seconds_used if old else 0.0, old.tool_calls_used if old else 0)

    def charge(self, agent: str, tokens: int, seconds: float, tool_calls: int) -> None:
        """A worker's spending also counts against its bosses. (The run total is charged by the runner.)"""
        a: str | None = agent
        while a:
            if m := self.meters.get(a):
                m.tokens_used += tokens
                m.seconds_used += seconds
                m.tool_calls_used += tool_calls
            a = self.parents[a]

    def check(self, agent: str) -> None:
        a: str | None = agent
        while a:
            if (m := self.meters.get(a)) and (limit := m.over()):
                raise BudgetExceeded(a, limit)
            a = self.parents[a]

    def cut(self, agent: str, share: float = 0.5) -> bool:
        """Halve what is left for the nearest agent in the chain that has a budget."""
        a: str | None = agent
        while a and a not in self.meters:
            a = self.parents[a]
        if not a:
            return False
        m = self.meters[a]
        m.tokens_limit = m.tokens_used + int(m.left() * share)
        return True
