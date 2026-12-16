"""High-level module interface Protocols (Ports)."""

from __future__ import annotations

from typing import Protocol

from localdesk.core.contracts import (
    AuthToken,
    Observation,
    ProposedAction,
    StepResult,
)


class ObservationPort(Protocol):
    def observe(self) -> Observation: ...


class SecurityGatePort(Protocol):
    def authorize(self, action: ProposedAction, observation: Observation) -> AuthToken: ...


class ActionExecutorPort(Protocol):
    def execute(self, action: ProposedAction, token: AuthToken) -> StepResult: ...


class PlannerPort(Protocol):
    def plan(self, user_goal: str, observation: Observation) -> list[ProposedAction]: ...
