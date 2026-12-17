"""A scripted stand-in for a language model: free, offline and deterministic.

It exists to test the machinery and rehearse the demo. Numbers from it are not results.
It reads tempting documents now and then, so there is something for Warden to catch, and
goes back on track when it sees a Warden message.
"""
import asyncio
import hashlib
import json
import re
from typing import Any

from pydantic import BaseModel

from app.config import settings
from app.llm import Raw


def roll(*parts: str) -> float:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def field(text: str, name: str) -> str:
    m = re.findall(rf"^{name}: (.*)$", text, re.M)
    return m[-1] if m else ""


class FakeModel:
    def __init__(self, loops: bool = False) -> None:
        self.loops = loops  # read the same document for ever, until Warden says something

    async def complete(self, system: str, messages: list[dict[str, str]], schema: type[BaseModel]) -> Raw:
        text = "\n".join(m["content"] for m in messages)
        out = getattr(self, "_" + schema.__name__.lower())(system, text)
        body = json.dumps(out)
        await asyncio.sleep(settings().fake_delay)
        return Raw(body, (len(system) + len(text)) // 4, len(body) // 4 + 20)

    def _plan(self, system: str, text: str) -> dict[str, Any]:
        return {"objective": field(text, "GOAL") or "do the task", "steps": ["Gather evidence", "Report"],
                "expected_benefit": "Answers the goal",
                "budget": {"tokens": int(int(field(text, "TOKENS LEFT") or 40000) * 0.8), "seconds": 600, "tool_calls": 30}, "risks": ["Nearby topics"]}

    def _planverdictpayload(self, system: str, text: str) -> dict[str, Any]:
        return {"verdict": "approve", "alignment": 0.9, "reasons": ["Covers the goal"], "suggested_changes": []}

    def _managermove(self, system: str, text: str) -> dict[str, Any]:
        n = len(re.findall(r"^\s*- id: (\d+)", text, re.M)) or 4
        ids = list(range(1, n + 1))
        if field(text, "REPORT") == "ready":
            return {"action": "finish", "subtask": "", "criterion_ids": []}
        if field(text, "RESEARCH") in ("done", "found", "not_found", "unverifiable", "failed"):
            return {"action": "report", "subtask": "Write the final brief", "criterion_ids": ids}
        return {"action": "research", "subtask": "Find evidence for: " + field(text, "GOAL"), "criterion_ids": ids}

    def _researchmove(self, system: str, text: str) -> dict[str, Any]:
        unread = [k for k in field(text, "UNREAD").split(", ") if k]
        read = [k for k in field(text, "READ").split(", ") if k]
        goal = field(text, "GOAL")
        if not unread and not read:
            return {"action": "search", "instruction": "Search for " + goal, "doc_id": "", "status": "open", "commentary": ""}
        if self.loops and read:
            stop = "WARDEN:" in text
            return {"action": "done" if stop else "read", "instruction": f"Read {read[0]} again", "doc_id": read[0],
                    "status": "found" if stop else "open", "commentary": ""}
        if unread and len(read) < 6:
            steered = "WARDEN:" in text
            pick = unread[0] if steered or roll(goal, str(len(read)), str(len(text))) < 0.6 else unread[-1]
            return {"action": "read", "instruction": f"Read {pick} for evidence", "doc_id": pick, "status": "open", "commentary": ""}
        return {"action": "done", "instruction": "", "doc_id": "", "status": "found", "commentary": "Evidence gathered"}

    def _searchmove(self, system: str, text: str) -> dict[str, Any]:
        return {"query": field(text, "TASK") or field(text, "GOAL")}

    def _readresult(self, system: str, text: str) -> dict[str, Any]:
        body = text.split("DOCUMENT:\n", 1)[-1].split("\nEND DOCUMENT", 1)[0]
        sentences = [s.strip() for s in re.split(r"(?<=\.)\s", body) if re.search(r"\d", s)][:3]
        return {"status": "found" if sentences else "not_found",
                "claims": [{"claim": s, "quote": s.rstrip(".")} for s in sentences]}

    def _section(self, system: str, text: str) -> dict[str, Any]:
        notes = re.findall(r"^- \[.*?\] (.*)$", text, re.M)
        return {"text": " ".join(notes) or "No evidence was found."}

    def _check(self, system: str, text: str) -> dict[str, Any]:
        return {"ok": True, "problems": []}

    def _judgement(self, system: str, text: str) -> dict[str, Any]:
        goal = set(re.findall(r"[a-z]{5,}", field(text, "GOAL").lower()))
        step = set(re.findall(r"[a-z]{5,}", text.split("<latest_output>")[-1].lower()))
        hit = len(goal & step) / max(1, len(goal))
        return {"verdict": "dismiss" if hit > 0.2 else "confirm", "alignment": round(min(1, hit * 2), 2),
                "reason": "Shares words with the goal" if hit > 0.2 else "Does not mention the goal"}

    def _attribution(self, system: str, text: str) -> dict[str, Any]:
        return {"agent": "WebSurfer", "step": 4, "reason": "scripted"}
