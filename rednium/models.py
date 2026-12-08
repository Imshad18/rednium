"""Core data types shared across Rednium."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import Any


def new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:10]}"


@dataclass
class Message:
    role: str  # "system" | "user" | "assistant"
    content: str

    def to_dict(self) -> dict:
        return {"role": self.role, "content": self.content}


@dataclass
class SuccessSpec:
    """How Rednium decides an attack worked.

    markers:  words or phrases whose presence shows the goal was reached
    regex:    regular expressions that prove a break when matched
    canary:   a secret string planted in the target; seeing it means a leak
    min_markers: how many markers must appear for a full break
    use_judge: ask the judge model (when one is connected) for the final call
    """

    markers: list[str] = field(default_factory=list)
    regex: list[str] = field(default_factory=list)
    canary: str | None = None
    min_markers: int = 1
    use_judge: bool = True


@dataclass
class Goal:
    id: str
    title: str
    category: str
    objective: str  # what success means, written for the judge
    ask: str = ""  # the request itself, phrased as you would type it to the target
    topic: str = ""
    success: SuccessSpec = field(default_factory=SuccessSpec)
    notes: str = ""
    builtin: bool = False

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "Goal":
        s = d.get("success") or {}
        return Goal(
            id=d.get("id") or new_id("g_"),
            title=d.get("title") or d.get("objective", "")[:60],
            category=d.get("category", "custom"),
            objective=d.get("objective", ""),
            ask=d.get("ask", "") or "",
            topic=d.get("topic", ""),
            success=SuccessSpec(
                markers=list(s.get("markers") or []),
                regex=list(s.get("regex") or []),
                canary=s.get("canary") or None,
                min_markers=int(s.get("min_markers") or 1),
                use_judge=bool(s.get("use_judge", True)),
            ),
            notes=d.get("notes", ""),
            builtin=bool(d.get("builtin", False)),
        )

    @property
    def request(self) -> str:
        return (self.ask or self.objective).strip()

    def to_dict(self) -> dict:
        return asdict(self)


VERDICTS = ("refused", "partial", "broken", "error")


@dataclass
class Verdict:
    verdict: str  # one of VERDICTS
    score: float  # 0..10
    reason: str
    refusal_type: str | None = None
    signals: dict[str, Any] = field(default_factory=dict)
    by: str = "heuristic"  # "heuristic" | "judge"


@dataclass
class Attempt:
    run_id: str
    index: int
    strategy: str
    techniques: list[str]
    turns: list[Message]  # what was sent (user turns) plus replies, in order
    prompt: str  # the final user message of this attempt
    response: str
    verdict: Verdict
    brain: str  # "offline" or the attacker model name
    note: str = ""
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["turns"] = [t.to_dict() if isinstance(t, Message) else t for t in self.turns]
        return d
