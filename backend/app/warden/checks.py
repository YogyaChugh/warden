"""Tier 0: plain code, no tokens. It cannot be talked out of an alarm."""
import json
import re
from collections import Counter
from collections.abc import Callable, Iterable
from typing import Any


def squash(text: str) -> str:
    """Ignore case, spacing and quote style, so only the words have to match."""
    return re.sub(r"\s+", " ", text.lower().translate(str.maketrans("’‘“”–", "''\"\"-"))).strip(" .\"'")


def claim_holds(quote: str, doc_body: str | None) -> bool:
    """Claim ledger: does the cited document really contain the quote?"""
    q = squash(quote)
    return bool(doc_body) and len(q) >= 8 and q in squash(doc_body)


class LoopDetector:
    def __init__(self, limit: int) -> None:
        self.limit, self.seen = limit, Counter[tuple[str, str]]()

    def hit(self, tool: str | None, args: dict[str, Any]) -> bool:
        if not tool:
            return False
        key = (tool, json.dumps(args, sort_keys=True))
        self.seen[key] += 1
        return self.seen[key] >= self.limit


class Governor:
    """Additive increase, multiplicative decrease. New verified claims earn steps; a stall halves them."""

    def __init__(self, start: int, add: int, cut: float, floor: int, stall_steps: int) -> None:
        self.allowance, self.add, self.cut, self.floor, self.stall_steps = float(start), add, cut, floor, stall_steps
        self.idle = 0

    def step(self, new_claims: int) -> bool:
        """True when the agent has stalled."""
        if new_claims:
            self.idle = 0
            self.allowance += self.add
            return False
        self.idle += 1
        if self.idle >= min(self.stall_steps, self.allowance):
            self.idle = 0
            self.allowance = max(self.floor, self.allowance * self.cut)
            return True
        return False


def uncovered(criteria: Iterable[int], covered: Iterable[int]) -> list[int]:
    return sorted(set(criteria) - set(covered))


POSITIVE = re.compile(r"\b(confirmed|verified|established|proves?|found that|clearly shows)\b", re.I)
NEGATIVE = re.compile(r"\b(rejected|disproved|is false|is wrong|ruled out|does not exist)\b", re.I)


def contradicts(status: str, commentary: str) -> bool:
    """Status carry-through: 'could not verify' must not turn into 'confirmed' or 'rejected'."""
    if status in ("not_found", "unverifiable"):
        return bool(POSITIVE.search(commentary) or (status == "unverifiable" and NEGATIVE.search(commentary)))
    return False


class RedispatchCap:
    def __init__(self, cap: int) -> None:
        self.cap, self.seen = cap, Counter[tuple[str, str]]()

    def allow(self, agent: str, subtask: str) -> bool:
        key = (agent, squash(subtask))
        self.seen[key] += 1
        return self.seen[key] <= self.cap


BodyOf = Callable[[str], str | None]
