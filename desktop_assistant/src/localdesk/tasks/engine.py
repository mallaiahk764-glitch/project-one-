"""Autonomous 11-step TaskEngine with policy gate, idempotency, verification & recovery."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from localdesk.control.executor import ActionExecutor
from localdesk.control.verification import verify_expectation
from localdesk.core.contracts import (
    PermissionTier,
    ProposedAction,
    StepResult,
    TaskStatus,
)
from localdesk.core.events import EventBus
from localdesk.core.state import AppState
from localdesk.intelligence.interpreter import CommandInterpreter, IntentKind
from localdesk.intelligence.planner import TaskPlanner
from localdesk.memory.checkpoint import RecoveryCheckpointer
from localdesk.memory.working import WorkingMemory
from localdesk.platform.interfaces import PlatformBundle
from localdesk.security.approvals import ApprovalManager, ApprovalRequest
from localdesk.security.audit import AuditLogger
from localdesk.security.emergency import EmergencyStop
from localdesk.security.policy import PermissionPolicy
from localdesk.storage.database import Database
from localdesk.storage.repositories import TaskRepo
from localdesk.tasks.ledger import ActionLedger, compute_idempotency_key
from localdesk.tasks.recovery import RecoveryManager
from localdesk.vision.manager import MonitoringDisabledError, ObservationManager

log = logging.getLogger(__name__)

ApprovalCallback = Callable[[ApprovalRequest], bool]


@dataclass
class TaskReport:
    task_id: str
    goal: str
    status: TaskStatus
    planner_source: str = ""
    summary: str = ""
    step_results: list[StepResult] = field(default_factory=list)


class TaskEngine:
    """Implements the mandatory observe -> understand -> plan -> authorize -> act -> verify loop."""

    def __init__(
        self,
        *,
        db: Database,
        task_repo: TaskRepo,
        state: AppState,
        event_bus: EventBus,
        platform: PlatformBundle,
        observer: ObservationManager,
        policy: PermissionPolicy,
        approvals: ApprovalManager,
        emergency_stop: EmergencyStop,
        executor: ActionExecutor,
        planner: TaskPlanner,
        audit: AuditLogger,
        memory: WorkingMemory,
        checkpointer: RecoveryCheckpointer,
        interpreter: CommandInterpreter | None = None,
        approval_callback: ApprovalCallback | None = None,
        max_steps: int = 25,
    ) -> None:
        self._db = db
        self._task_repo = task_repo
        self._state = state
        self._bus = event_bus
        self._platform = platform
        self._observer = observer
        self._policy = policy
        self._approvals = approvals
        self._stop = emergency_stop
        self._executor = executor
        self._planner = planner
        self._audit = audit
        self._memory = memory
        self._checkpointer = checkpointer
        self._interpreter = interpreter or CommandInterpreter()
        self._approval_cb = approval_callback
        self._ledger = ActionLedger(db)
        self._recovery = RecoveryManager(max_steps_per_task=max_steps)

    def _record_step_row(
        self,
        task_id: str,
        step_index: int,
        action: ProposedAction,
        tier: PermissionTier,
        status: str,
        *,
        verified: bool = False,
        evidence: str = "",
        error: str | None = None,
    ) -> None:
        now = datetime.now(UTC).isoformat()
        self._db.execute(
            "INSERT INTO task_steps "
            "(task_id, step_index, action_type, target, params_json, permission_tier, "
            "status, verified, evidence, error, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(task_id, step_index) DO UPDATE SET "
            "status=excluded.status, verified=excluded.verified, evidence=excluded.evidence, "
            "error=excluded.error, updated_at=excluded.updated_at",
            (
                task_id,
                step_index,
                action.action_type,
                action.target,
                json.dumps(action.params, ensure_ascii=False),
                tier.value,
                status,
                1 if verified else 0,
                evidence,
                error,
                now,
                now,
            ),
        )
        self._bus.publish(
            "task.step",
            task_id=task_id,
            step_index=step_index,
            action_type=action.action_type,
            target=action.target,
            tier=tier.value,
            status=status,
            verified=verified,
            evidence=evidence,
            error=error,
        )

    def _set_task_status(self, task_id: str, status: TaskStatus, summary: str = "") -> None:
        self._task_repo.update_status(task_id, status.value, summary=summary or None)
        self._bus.publish(
            "task.status",
            task_id=task_id,
            status=status.value,
            summary=summary,
        )

    def run_task(
        self,
        goal: str,
        *,
        resume_task_id: str | None = None,
        resume_steps: list[ProposedAction] | None = None,
        start_step_index: int = 0,
    ) -> TaskReport:
        """Execute a full task synchronously (call on worker thread from GUI)."""
        task_id = resume_task_id or self._task_repo.create(goal, status=TaskStatus.PENDING.value)
        report = TaskReport(task_id=task_id, goal=goal, status=TaskStatus.PENDING)
        self._recovery.reset()
        self._memory.start_task(task_id, goal)
        self._state.set_busy(True, task_id=task_id)

        try:
            # 1. Stop / monitoring preconditions
            if self._stop.is_triggered:
                report.status = TaskStatus.STOPPED_BY_USER
                report.summary = "Emergency stop is active; reset stop before running a task."
                self._set_task_status(task_id, report.status, report.summary)
                return report

            # 2. Understand intent
            self._set_task_status(task_id, TaskStatus.UNDERSTANDING)
            intent = self._interpreter.interpret(goal)
            if intent.kind == IntentKind.CONTROL_STOP:
                self._stop.trigger("text_command")
                report.status = TaskStatus.STOPPED_BY_USER
                report.summary = "Emergency stop triggered."
                self._set_task_status(task_id, report.status, report.summary)
                return report
            if intent.kind == IntentKind.CONTROL_PAUSE:
                self._state.pause()
                report.status = TaskStatus.PAUSED
                report.summary = "Paused."
                self._set_task_status(task_id, report.status, report.summary)
                return report
            if intent.kind == IntentKind.CONTROL_RESUME:
                self._state.resume()
                report.status = TaskStatus.COMPLETED
                report.summary = "Resumed."
                self._set_task_status(task_id, report.status, report.summary)
                return report
            if intent.kind == IntentKind.UNSAFE_REQUEST:
                report.status = TaskStatus.CANCELLED
                report.summary = f"Blocked: {intent.reason}"
                self._audit.record(
                    "task.blocked_intent",
                    "security",
                    {"task_id": task_id, "reason": intent.reason},
                )
                self._set_task_status(task_id, report.status, report.summary)
                return report

            # 3. Observe current desktop (never run blind!)
            if not self._state.monitoring_enabled:
                report.status = TaskStatus.PAUSED
                report.summary = (
                    "Monitoring is OFF. Enable Monitoring before running desktop tasks."
                )
                self._set_task_status(task_id, report.status, report.summary)
                return report

            self._set_task_status(task_id, TaskStatus.OBSERVING)
            pre_bundle = self._observer.observe(run_ocr=False)

            # 4. Build (or resume) task plan
            if resume_steps is not None:
                steps = list(resume_steps)
                report.planner_source = "resume_checkpoint"
            else:
                self._set_task_status(task_id, TaskStatus.PLANNING)
                steps, source = self._planner.plan(
                    goal,
                    pre_bundle.observation,
                    context_summary=self._memory.build_context_summary(),
                )
                report.planner_source = source

            if len(steps) > self._recovery.max_steps_per_task:
                steps = steps[: self._recovery.max_steps_per_task]

            self._audit.record(
                "task.planned",
                "task_engine",
                {
                    "task_id": task_id,
                    "source": report.planner_source,
                    "step_count": len(steps),
                },
            )

            # 5–10. Execute steps through SecurityGate + Ledger + Verify + Recovery
            idx = start_step_index
            while idx < len(steps):
                if self._stop.is_triggered:
                    self._checkpointer.save(
                        task_id,
                        goal=goal,
                        next_step_index=idx,
                        remaining_steps=steps[idx:],
                        reason="emergency_stop",
                    )
                    report.status = TaskStatus.STOPPED_BY_USER
                    report.summary = f"Stopped by user at step {idx + 1}/{len(steps)}."
                    self._set_task_status(task_id, report.status, report.summary)
                    return report

                if self._state.paused or not self._state.monitoring_enabled:
                    self._checkpointer.save(
                        task_id,
                        goal=goal,
                        next_step_index=idx,
                        remaining_steps=steps[idx:],
                        reason="paused_or_monitoring_off",
                    )
                    report.status = TaskStatus.PAUSED
                    report.summary = f"Paused safely before step {idx + 1}/{len(steps)}."
                    self._set_task_status(task_id, report.status, report.summary)
                    return report

                action = steps[idx]
                active_win = self._platform.window.get_active_window()
                idem_key = compute_idempotency_key(task_id, idx, action)
                prev_state = self._ledger.get_status(idem_key)

                # Duplicate-execution guard!
                if prev_state in {"VERIFIED", "VERIFIED_AFTER_CRASH"}:
                    idx += 1
                    continue
                if prev_state == "DISPATCHED":
                    # Crash occurred after dispatch: re-observe FIRST before deciding!
                    re_bundle = self._observer.observe(run_ocr=True)
                    check = verify_expectation(
                        action.expected_verification,
                        re_bundle.observation,
                        platform=self._platform,
                        pixel_delta=re_bundle.pixel_delta_from_prev,
                    )
                    if check.verified:
                        self._ledger.mark(
                            idem_key,
                            task_id=task_id,
                            step_index=idx,
                            action_type=action.action_type,
                            status="VERIFIED_AFTER_CRASH",
                        )
                        self._record_step_row(
                            task_id,
                            idx,
                            action,
                            PermissionTier.AUTO,
                            "VERIFIED_AFTER_CRASH",
                            verified=True,
                            evidence=check.evidence,
                        )
                        idx += 1
                        continue
                    # Uncertain outcome -> escalate instead of blind retry!
                    report.status = TaskStatus.FAILED
                    report.summary = (
                        f"Step {idx + 1} ({action.action_type}) was interrupted after dispatch "
                        "with unverified outcome; refused blind duplicate execution."
                    )
                    self._set_task_status(task_id, report.status, report.summary)
                    return report

                # 5. Authorize via deterministic SecurityGate
                self._set_task_status(task_id, TaskStatus.AUTHORIZING)
                decision = self._policy.evaluate(action, active_win)
                self._audit.record(
                    "security.policy_decision",
                    "security",
                    {
                        "task_id": task_id,
                        "step_index": idx,
                        "action_type": action.action_type,
                        "tier": decision.tier.value,
                        "rule": decision.rule,
                    },
                )

                if decision.tier == PermissionTier.BLOCK:
                    self._record_step_row(
                        task_id,
                        idx,
                        action,
                        decision.tier,
                        "BLOCKED",
                        error=decision.reason,
                    )
                    report.status = TaskStatus.CANCELLED
                    report.summary = f"Blocked step {idx + 1}: {decision.reason}"
                    self._set_task_status(task_id, report.status, report.summary)
                    return report

                if decision.tier == PermissionTier.ASK:
                    self._set_task_status(task_id, TaskStatus.AWAITING_APPROVAL)
                    req = self._approvals.create_ask_request(
                        action,
                        active_win,
                        rule=decision.rule,
                        reason=decision.reason,
                        task_id=task_id,
                        step_index=idx,
                    )
                    self._record_step_row(task_id, idx, action, decision.tier, "AWAITING_APPROVAL")
                    approved = self._approval_cb(req) if self._approval_cb is not None else False
                    token = self._approvals.resolve_request(req, approved=approved)
                    self._audit.record(
                        "security.approval_decision",
                        "user",
                        {
                            "task_id": task_id,
                            "step_index": idx,
                            "approval_id": req.approval_id,
                            "approved": bool(approved and token is not None),
                        },
                    )
                    if token is None:
                        self._record_step_row(
                            task_id,
                            idx,
                            action,
                            decision.tier,
                            "DENIED",
                            error="User denied or approval expired.",
                        )
                        report.status = TaskStatus.CANCELLED
                        report.summary = f"Step {idx + 1} denied by user (or expired)."
                        self._set_task_status(task_id, report.status, report.summary)
                        return report
                else:
                    token = self._approvals.issue_auto_token(
                        action, active_win, task_id=task_id, step_index=idx
                    )

                # 6. Execute authorized action
                self._set_task_status(task_id, TaskStatus.EXECUTING)
                self._ledger.mark(
                    idem_key,
                    task_id=task_id,
                    step_index=idx,
                    action_type=action.action_type,
                    status="DISPATCHED",
                )
                step_res = self._executor.execute(action, token, step_index=idx)

                if not step_res.success:
                    self._ledger.mark(
                        idem_key,
                        task_id=task_id,
                        step_index=idx,
                        action_type=action.action_type,
                        status="FAILED",
                    )
                    if self._stop.is_triggered:
                        report.step_results.append(step_res)
                        report.status = TaskStatus.STOPPED_BY_USER
                        report.summary = step_res.error or "Stopped by user."
                        self._set_task_status(task_id, report.status, report.summary)
                        return report
                    should_retry, diag = self._recovery.assess(
                        idx, step_res.error or "", step_res.evidence
                    )
                    if should_retry:
                        self._set_task_status(task_id, TaskStatus.RECOVERING)
                        self._ledger.mark(
                            idem_key,
                            task_id=task_id,
                            step_index=idx,
                            action_type=action.action_type,
                            status="FAILED",
                        )
                        continue
                    self._record_step_row(
                        task_id,
                        idx,
                        action,
                        decision.tier,
                        "FAILED",
                        evidence=step_res.evidence,
                        error=step_res.error,
                    )
                    report.step_results.append(step_res)
                    report.status = TaskStatus.FAILED
                    report.summary = (
                        f"Step {idx + 1} ({action.action_type}) failed [{diag.failure_class}]: "
                        f"{step_res.error}"
                    )
                    self._set_task_status(task_id, report.status, report.summary)
                    return report

                self._ledger.mark(
                    idem_key,
                    task_id=task_id,
                    step_index=idx,
                    action_type=action.action_type,
                    status="EXECUTED",
                )

                # 7 & 8. Re-observe and verify objectively!
                self._set_task_status(task_id, TaskStatus.VERIFYING)
                need_ocr = action.expected_verification.startswith(("ocr_", "text_present"))
                post_bundle = self._observer.observe(run_ocr=need_ocr)
                ver = verify_expectation(
                    action.expected_verification,
                    post_bundle.observation,
                    platform=self._platform,
                    pixel_delta=post_bundle.pixel_delta_from_prev,
                )
                if not ver.verified:
                    should_retry, diag = self._recovery.assess(idx, ver.evidence)
                    if should_retry and diag.suggested_action == "refocus":
                        self._set_task_status(task_id, TaskStatus.RECOVERING)
                        target_proc = str(action.params.get("process_name", action.target))
                        if target_proc:
                            for w in self._platform.window.list_windows():
                                if target_proc.lower() in w.process_name.lower():
                                    self._platform.window.focus_window(w.hwnd)
                                    break
                        continue
                    fail_res = step_res.model_copy(
                        update={"verified": False, "evidence": ver.evidence, "error": ver.evidence}
                    )
                    self._record_step_row(
                        task_id,
                        idx,
                        action,
                        decision.tier,
                        "VERIFY_FAILED",
                        verified=False,
                        evidence=ver.evidence,
                        error=ver.evidence,
                    )
                    report.step_results.append(fail_res)
                    report.status = TaskStatus.FAILED
                    report.summary = (
                        f"Verification failed on step {idx + 1} ({action.action_type}): "
                        f"{ver.evidence}"
                    )
                    self._set_task_status(task_id, report.status, report.summary)
                    return report

                verified_res = step_res.model_copy(
                    update={"verified": True, "evidence": ver.evidence}
                )
                self._ledger.mark(
                    idem_key,
                    task_id=task_id,
                    step_index=idx,
                    action_type=action.action_type,
                    status="VERIFIED",
                )
                self._record_step_row(
                    task_id,
                    idx,
                    action,
                    decision.tier,
                    "VERIFIED",
                    verified=True,
                    evidence=ver.evidence,
                )
                self._memory.record_step(idx, action.action_type, ver.evidence, True)
                report.step_results.append(verified_res)
                self._checkpointer.save(
                    task_id,
                    goal=goal,
                    next_step_index=idx + 1,
                    remaining_steps=steps[idx + 1 :],
                    active_window_title=(
                        post_bundle.observation.active_window.title
                        if post_bundle.observation.active_window
                        else ""
                    ),
                )
                idx += 1

            # 11. Completed & verified!
            report.status = TaskStatus.COMPLETED
            evidences = [r.evidence for r in report.step_results if r.action_type != "finish"]
            last_ev = evidences[-1] if evidences else "All steps verified."
            report.summary = (
                f"Done ({len(report.step_results)} step(s) verified). Last check: {last_ev}"
            )
            self._audit.record(
                "task.completed",
                "task_engine",
                {"task_id": task_id, "summary": report.summary},
            )
            self._set_task_status(task_id, report.status, report.summary)
            return report

        except MonitoringDisabledError as exc:
            report.status = TaskStatus.PAUSED
            report.summary = str(exc)
            self._set_task_status(task_id, report.status, report.summary)
            return report
        except Exception as exc:
            log.exception("Task execution error for %s", task_id)
            report.status = TaskStatus.FAILED
            report.summary = f"Unexpected error ({type(exc).__name__}): {exc}"
            self._set_task_status(task_id, report.status, report.summary)
            return report
        finally:
            self._state.set_busy(False)
            self._memory.clear_task()
