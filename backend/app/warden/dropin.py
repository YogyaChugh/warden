"""Warden's detectors around any LangGraph graph, not only the team in this repo.

    watch = Watch("Why did checkout slow down in March?", judge_model="anthropic:claude-haiku-5-5")
    async for node, update, finding in watch.astream(graph, {"messages": [...]}):
        ...
    print(watch.stopped)   # why Warden stopped the graph, or None

It reads what each node returns, and for every step runs the free loop check, the drift
detector and, only on an alarm, the judge. It can stop the graph; it does not re-plan or
cut budgets, which need a graph built for them (see app/target_team/graph.py).

The drift thresholds are the ones calibrated for this repo's workers and embedding model.
On another graph, run it with stop_on=None first and look at the similarities it reports.
"""
import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any, Literal

from app.embed import cosine, embed
from app.warden.checks import LoopDetector
from app.warden.judge import judge_messages, panel
from app.warden.tiers import Cusum


@dataclass(frozen=True)
class Finding:
    """What Warden saw at one step."""

    node: str
    step: int
    similarity: float           # of this step's text to the goal, 0 to 1
    drift: float                # the node's drift index, 0 to 1
    loop: bool                  # the same node returned the same thing `loop_limit` times
    alarm: bool                 # the drift detector crossed its threshold
    verdict: Literal["confirm", "dismiss"] | None = None  # the judge's answer, if it was asked
    reason: str = ""

    @property
    def off_goal(self) -> bool:
        return self.loop or self.verdict == "confirm"


def text_of(update: Any) -> str:  # noqa: ANN401
    """The words a node produced: the last message if the state has messages, else its values."""
    if isinstance(update, dict) and update.get("messages"):
        last = update["messages"][-1] if isinstance(update["messages"], list) else update["messages"]
        content = getattr(last, "content", None) or (last.get("content") if isinstance(last, dict) else None) or last
        return content if isinstance(content, str) else json.dumps(content, default=str)
    if isinstance(update, dict):
        return " ".join(v if isinstance(v, str) else json.dumps(v, default=str) for v in update.values())
    return str(update)


class Watch:
    def __init__(self, goal: str, priorities: list[str] | None = None, *, judge_model: str | None = None,
                 stop_on: Literal["off_goal", "alarm"] | None = "off_goal", mu: float = 0.773, slack: float = 0.03,
                 h: float = 0.118, loop_limit: int = 3, votes: int = 1, judge_timeout: float = 180,
                 text: Callable[[Any], str] = text_of, on_finding: Callable[[Finding], None] | None = None) -> None:
        """stop_on: "off_goal" stops on a loop or a drift the judge confirms; "alarm" also stops on an alarm
        nobody judged (use it without a judge_model); None only reports."""
        self.goal, self.priorities, self.judge_model = goal, priorities or [], judge_model
        self.stop_on, self.votes, self.judge_timeout, self.text, self.on_finding = stop_on, votes, judge_timeout, text, on_finding
        self._cusum = lambda: Cusum(mu, slack, h)
        self.nodes: dict[str, Cusum] = {}
        self.windows: dict[str, list[str]] = {}
        self.loops = LoopDetector(loop_limit)
        self.findings: list[Finding] = []
        self.judge_tokens = 0
        self.stopped: str | None = None

    async def step(self, node: str, update: Any) -> Finding:  # noqa: ANN401
        said = self.text(update)
        cusum = self.nodes.setdefault(node, self._cusum())
        self.windows[node] = [*self.windows.get(node, []), said][-3:]
        loop = self.loops.hit(node, {"said": said})
        sim = cosine(await embed(said), await embed(" ".join([self.goal, *self.priorities])))
        alarm = cusum.add(sim)
        verdict, reason = None, ""
        if alarm and self.judge_model:
            r = await panel(self.judge_model, judge_messages(self.goal, self.priorities, self.windows[node]),
                            self.judge_timeout, False, self.votes)
            self.judge_tokens += r.tokens_in + r.tokens_out
            verdict, reason = r.value.verdict, r.value.reason
            if verdict == "dismiss":
                cusum.stat = 0.0
        f = Finding(node, len(self.findings) + 1, round(sim, 4), round(cusum.index, 4), loop, alarm, verdict, reason)
        self.findings.append(f)
        if self.on_finding:
            self.on_finding(f)
        return f

    def _why(self, f: Finding) -> str | None:
        if self.stop_on is None:
            return None
        if f.loop:
            return f"{f.node} returned the same thing {self.loops.limit} times"
        if f.verdict == "confirm":
            return f"{f.node} went off goal at step {f.step}: {f.reason}"
        if self.stop_on == "alarm" and f.alarm and f.verdict is None:
            return f"{f.node} drifted from the goal at step {f.step} (similarity {f.similarity})"
        return None

    async def astream(self, graph: Any, input: Any, config: dict[str, Any] | None = None) -> AsyncIterator[tuple[str, Any, Finding]]:  # noqa: ANN401
        """Run the graph, yielding each node's update with what Warden made of it. Stops the graph if told to.

        With a checkpointer the graph can be resumed from where it was stopped.
        """
        stream = graph.astream(input, config, stream_mode="updates")
        try:
            async for chunk in stream:
                for node, update in chunk.items():
                    if node.startswith("__"):  # interrupts and other graph bookkeeping
                        continue
                    f = await self.step(node, update)
                    yield node, update, f
                    if why := self._why(f):
                        self.stopped = why
                        return
        finally:
            await stream.aclose()
