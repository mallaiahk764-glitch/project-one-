"""Bounded working memory keeping active context within the 16 GB RAM num_ctx budget."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field


@dataclass
class StepMemoryEntry:
    step_index: int
    action_type: str
    summary: str
    verified: bool


@dataclass
class WorkingMemory:
    """Stores recent turns and completed steps capped by approximate token budget."""

    max_chars: int = 8000  # ~2000 tokens leaving room for system prompt & observation
    active_task_id: str | None = None
    active_goal: str = ""
    completed_steps: list[StepMemoryEntry] = field(default_factory=list)
    recent_turns: deque[tuple[str, str]] = field(default_factory=lambda: deque(maxlen=20))

    def start_task(self, task_id: str, goal: str) -> None:
        self.active_task_id = task_id
        self.active_goal = goal
        self.completed_steps.clear()

    def record_step(self, step_index: int, action_type: str, summary: str, verified: bool) -> None:
        self.completed_steps.append(
            StepMemoryEntry(
                step_index=step_index,
                action_type=action_type,
                summary=summary[:300],
                verified=verified,
            )
        )

    def add_turn(self, role: str, content: str) -> None:
        self.recent_turns.append((role, content[:1200]))

    def build_context_summary(self) -> str:
        lines: list[str] = []
        if self.active_goal:
            lines.append(f"Goal: {self.active_goal}")
        if self.completed_steps:
            lines.append("Completed steps:")
            for entry in self.completed_steps[-10:]:
                flag = "VERIFIED" if entry.verified else "UNVERIFIED"
                lines.append(f"  {entry.step_index}. {entry.action_type} [{flag}] {entry.summary}")
        text = "\n".join(lines)
        if len(text) > self.max_chars:
            text = text[-self.max_chars :]
        return text

    def clear_task(self) -> None:
        self.active_task_id = None
        self.active_goal = ""
        self.completed_steps.clear()
