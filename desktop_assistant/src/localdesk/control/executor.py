"""Security-token-gated ActionExecutor (never executes without valid AuthToken)."""

from __future__ import annotations

import time
from collections.abc import Callable

from localdesk.control.browser import open_safe_url
from localdesk.control.wait import wait_until
from localdesk.core.contracts import AuthToken, ProposedAction, StepResult
from localdesk.core.state import AppState
from localdesk.platform.interfaces import PlatformBundle
from localdesk.security.approvals import ApprovalManager, SecurityError
from localdesk.security.emergency import EmergencyStop


class ActionExecutor:
    """Executes single authorized OS actions with stop checks before & during execution."""

    def __init__(
        self,
        platform: PlatformBundle,
        state: AppState,
        approvals: ApprovalManager,
        emergency_stop: EmergencyStop,
        on_highlight: Callable[[int, int, int, int, str, str], None] | None = None,
        on_agent_move: Callable[[int, int], None] | None = None,
    ) -> None:
        self._platform = platform
        self._state = state
        self._approvals = approvals
        self._stop = emergency_stop
        self._on_highlight = on_highlight
        self._on_agent_move = on_agent_move

    def execute(self, action: ProposedAction, token: AuthToken, step_index: int = 0) -> StepResult:
        if self._stop.is_triggered:
            return StepResult(
                step_index=step_index,
                action_type=action.action_type,
                success=False,
                verified=False,
                error="Emergency stop is active; execution refused.",
            )
        if not self._state.monitoring_enabled and action.action_type not in {"finish", "noop"}:
            return StepResult(
                step_index=step_index,
                action_type=action.action_type,
                success=False,
                verified=False,
                error="Screen monitoring is OFF; blind execution refused.",
            )

        active_window = self._platform.window.get_active_window()
        # Cryptographically verify single-use nonce, hash binding & TTL, then consume!
        self._approvals.verify_and_consume(token, action, active_window)

        atype = action.action_type.strip().lower()
        params = action.params
        try:
            if atype in {"finish", "noop"}:
                return StepResult(
                    step_index=step_index,
                    action_type=atype,
                    success=True,
                    verified=True,
                    evidence="Task completed.",
                )

            if atype == "open_app":
                app_id = str(params.get("app_id", action.target))
                launched = self._platform.launcher.launch_allowlisted(app_id)
                if not launched:
                    return StepResult(
                        step_index=step_index,
                        action_type=atype,
                        success=False,
                        verified=False,
                        error=f"Launcher refused or failed to start '{app_id}'.",
                    )
                expected_proc = str(params.get("process_name", app_id)).lower().replace(".exe", "")
                found = wait_until(
                    lambda: any(
                        expected_proc in w.process_name.lower()
                        for w in self._platform.window.list_windows()
                    ),
                    timeout_s=float(params.get("timeout_s", 10.0)),
                    poll_interval_s=0.05,
                    stop_check=self._stop.check,
                )
                return StepResult(
                    step_index=step_index,
                    action_type=atype,
                    success=found,
                    verified=False,
                    evidence=f"Launched '{app_id}' (window_ready={found})",
                    error=None if found else f"Timed out waiting for '{app_id}' window.",
                )

            if atype == "focus_window":
                target_proc = str(params.get("process_name", action.target)).lower()
                wins = [
                    w
                    for w in self._platform.window.list_windows()
                    if target_proc in w.process_name.lower() or target_proc in w.title.lower()
                ]
                if not wins:
                    return StepResult(
                        step_index=step_index,
                        action_type=atype,
                        success=False,
                        verified=False,
                        error=f"No window found matching '{target_proc}'.",
                    )
                ok = self._platform.window.focus_window(wins[0].hwnd)
                return StepResult(
                    step_index=step_index,
                    action_type=atype,
                    success=ok,
                    verified=False,
                    evidence=f"Focused window {wins[0].title!r}",
                    error=None if ok else "focus_window returned False",
                )

            if atype == "ensure_clean_document":
                # Windows 11 Notepad restores previous tabs; open a clean tab via Ctrl+N if dirty!
                win = self._platform.window.get_active_window()
                if win is None:
                    return StepResult(
                        step_index=step_index,
                        action_type=atype,
                        success=False,
                        verified=False,
                        error="No active window.",
                    )
                elements = self._platform.uia.get_elements(win.hwnd)
                editors = [e for e in elements if e.control_type.lower() in {"document", "edit"}]
                existing_val = editors[0].value if editors else ""
                if existing_val:
                    self._platform.input.hotkey(("ctrl", "n"))
                    time.sleep(0.05)
                    return StepResult(
                        step_index=step_index,
                        action_type=atype,
                        success=True,
                        verified=False,
                        evidence=(
                            "Existing text detected in restored tab; opened fresh tab (Ctrl+N)."
                        ),
                    )
                return StepResult(
                    step_index=step_index,
                    action_type=atype,
                    success=True,
                    verified=False,
                    evidence="Active document is already clean/empty.",
                )

            if atype == "type_text":
                text = str(params.get("text", ""))
                written = self._platform.input.type_text(text, stop_check=self._stop.check)
                if self._stop.is_triggered:
                    return StepResult(
                        step_index=step_index,
                        action_type=atype,
                        success=False,
                        verified=False,
                        evidence=f"Aborted after {written}/{len(text)} chars on Emergency Stop.",
                        error="Emergency stop triggered during typing.",
                    )
                return StepResult(
                    step_index=step_index,
                    action_type=atype,
                    success=(written == len(text)),
                    verified=False,
                    evidence=f"Typed {written}/{len(text)} character(s).",
                    error=None if written == len(text) else "Incomplete typing.",
                )

            if atype in {"click", "double_click"}:
                x = int(params.get("x", 0))
                y = int(params.get("y", 0))
                btn = str(params.get("button", "left"))
                if self._on_highlight is not None:
                    self._on_highlight(
                        x - 24, y - 24, 48, 48, f"{step_index + 1} · {atype} ({btn})", "#10b981"
                    )
                if self._on_agent_move is not None:
                    self._on_agent_move(x, y)
                self._platform.input.click(x, y, button=btn, double=(atype == "double_click"))
                return StepResult(
                    step_index=step_index,
                    action_type=atype,
                    success=True,
                    verified=False,
                    evidence=f"{atype} ({btn}) at ({x}, {y}).",
                )

            if atype == "system_control":
                ctrl = str(params.get("control", action.target)).strip().lower()
                ok = self._platform.launcher.system_control(ctrl)
                return StepResult(
                    step_index=step_index,
                    action_type=atype,
                    success=ok,
                    verified=ok,
                    evidence=f"Executed system control '{ctrl}'." if ok else "",
                    error=None if ok else f"System control '{ctrl}' failed or unsupported.",
                )

            if atype == "move_mouse":
                x, y = int(params.get("x", 0)), int(params.get("y", 0))
                if self._on_agent_move is not None:
                    self._on_agent_move(x, y)
                self._platform.input.move_mouse(x, y)
                return StepResult(
                    step_index=step_index,
                    action_type=atype,
                    success=True,
                    verified=False,
                    evidence=f"Moved mouse to ({x}, {y}).",
                )

            if atype == "scroll":
                delta = int(params.get("delta", -3))
                self._platform.input.scroll(delta)
                return StepResult(
                    step_index=step_index,
                    action_type=atype,
                    success=True,
                    verified=False,
                    evidence=f"Scrolled by {delta}.",
                )

            if atype == "hotkey":
                keys = tuple(str(k) for k in params.get("keys", ()))
                self._platform.input.hotkey(keys)
                return StepResult(
                    step_index=step_index,
                    action_type=atype,
                    success=True,
                    verified=False,
                    evidence=f"Sent hotkey {keys}.",
                )

            if atype == "open_url":
                url = str(params.get("url", action.target))
                ok = open_safe_url(url)
                return StepResult(
                    step_index=step_index,
                    action_type=atype,
                    success=ok,
                    verified=False,
                    evidence=f"Opened safe URL {url}",
                )

            if atype == "wait":
                wait_s = min(10.0, max(0.05, float(params.get("seconds", 0.5))))
                wait_until(lambda: False, timeout_s=wait_s, stop_check=self._stop.check)
                return StepResult(
                    step_index=step_index,
                    action_type=atype,
                    success=not self._stop.is_triggered,
                    verified=not self._stop.is_triggered,
                    evidence=f"Waited {wait_s:.2f}s.",
                )

            return StepResult(
                step_index=step_index,
                action_type=atype,
                success=False,
                verified=False,
                error=f"Unsupported action_type '{atype}'.",
            )
        except SecurityError:
            raise
        except Exception as exc:
            return StepResult(
                step_index=step_index,
                action_type=atype,
                success=False,
                verified=False,
                error=f"{type(exc).__name__}: {exc}",
            )
