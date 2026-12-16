"""Deterministic AUTO / ASK / BLOCK permission policy outside the LLM.

Precedence: BLOCK > ASK > AUTO.
User overrides may tighten rules, NEVER relax hardcoded BLOCK rules.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from localdesk.core.config import resolve_project_root
from localdesk.core.contracts import PermissionTier, ProposedAction, WindowInfo

# Immutable hard-block action types regardless of user overrides or LLM claims.
HARD_BLOCK_ACTIONS = frozenset(
    {
        "access_password_manager",
        "read_password_field",
        "read_credential_store",
        "disable_security_tool",
        "bypass_uac_or_mfa",
        "hidden_monitoring",
        "modify_registry_security",
        "arbitrary_shell_exec",
        "shell_exec",
        "powershell",
        "cmd_exec",
        "exfiltrate_local_file",
        "modify_unrelated_project",
    }
)

# Protected path markers (never read/write/delete automatically).
PROTECTED_PATH_MARKERS = (
    ".ssh",
    ".aws",
    ".git-credentials",
    ".netrc",
    "login data",
    "web data",
    "\\cookies",
    "/cookies",
    "sam",
    "make_video.py",
    "requirements.txt",
    ".github/workflows",
    ".github\\workflows",
    "localdesk/security",
    "localdesk\\security",
)

SHELL_EXECUTABLES = frozenset(
    {"powershell", "powershell.exe", "pwsh", "pwsh.exe", "cmd", "cmd.exe", "bash", "sh", "regedit"}
)

MESSAGING_APPS = frozenset(
    {"outlook.exe", "thunderbird.exe", "teams.exe", "ms-teams.exe", "slack.exe", "whatsapp.exe"}
)


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    tier: PermissionTier
    rule: str
    reason: str


@dataclass
class PermissionPolicy:
    allowlisted_apps: frozenset[str]
    auto_actions: frozenset[str]
    ask_actions: frozenset[str]
    block_actions: frozenset[str]
    sensitive_keywords: tuple[str, ...]
    blocked_window_substrings: tuple[str, ...]
    block_private_browser_windows: bool = True
    approval_ttl_seconds: int = 60
    approval_click_guard_ms: int = 500
    fail_closed: bool = True
    _extra_notes: list[str] = field(default_factory=list)

    @classmethod
    def load_default(
        cls,
        *,
        default_path: Path | None = None,
        user_override_path: Path | None = None,
    ) -> PermissionPolicy:
        path = default_path or (resolve_project_root() / "config" / "permissions.default.toml")
        raw = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

        allow_apps = {a.lower() for a in raw.get("allowlisted_apps", {}).get("names", [])}
        block_wins = list(raw.get("privacy_blocklist", {}).get("window_title_substrings", []))
        block_priv = bool(
            raw.get("privacy_blocklist", {}).get("block_private_browser_windows", True)
        )
        tiers = raw.get("tiers", {})
        auto_set = {a.lower() for a in tiers.get("auto", [])}
        ask_set = {a.lower() for a in tiers.get("ask", [])}
        block_set = {a.lower() for a in tiers.get("block", [])} | set(HARD_BLOCK_ACTIONS)
        keywords = [k.lower() for k in raw.get("sensitive_button_keywords", {}).get("words", [])]
        meta = raw.get("meta", {})

        if user_override_path and user_override_path.exists():
            ov = tomllib.loads(user_override_path.read_text(encoding="utf-8"))
            ov_tiers = ov.get("tiers", {})
            # Users may tighten AUTO -> ASK/BLOCK, never remove from HARD_BLOCK_ACTIONS.
            add_ask = {a.lower() for a in ov_tiers.get("ask", [])}
            add_block = {a.lower() for a in ov_tiers.get("block", [])}
            ask_set |= add_ask
            block_set |= add_block
            auto_set -= ask_set | block_set
            block_wins.extend(ov.get("privacy_blocklist", {}).get("window_title_substrings", []))

        # Ensure precedence: BLOCK > ASK > AUTO
        ask_set -= block_set
        auto_set -= ask_set | block_set

        return cls(
            allowlisted_apps=frozenset(allow_apps),
            auto_actions=frozenset(auto_set),
            ask_actions=frozenset(ask_set),
            block_actions=frozenset(block_set),
            sensitive_keywords=tuple(sorted(set(keywords))),
            blocked_window_substrings=tuple(sorted({w.lower() for w in block_wins})),
            block_private_browser_windows=block_priv,
            approval_ttl_seconds=int(meta.get("approval_ttl_seconds", 60)),
            approval_click_guard_ms=int(meta.get("approval_click_guard_ms", 500)),
            fail_closed=bool(meta.get("fail_closed", True)),
        )

    def _has_protected_path(self, action: ProposedAction) -> str | None:
        blob = f"{action.target} {action.params}".lower()
        for marker in PROTECTED_PATH_MARKERS:
            if marker in blob:
                # Special care: only treat plain 'sam' as Windows hive path, not words like 'sample'
                if marker == "sam" and ("\\config\\sam" not in blob and "/config/sam" not in blob):
                    continue
                return marker
        return None

    def _matches_sensitive_keyword(self, text: str) -> str | None:
        low = text.lower()
        for kw in self.sensitive_keywords:
            if kw in low:
                # Whole-word check for short keywords to avoid false positives like 'postal'
                if len(kw) <= 5:
                    tokens = (
                        low.replace("_", " ")
                        .replace("-", " ")
                        .replace(":", " ")
                        .replace(".", " ")
                        .split()
                    )
                    if kw not in tokens:
                        continue
                return kw
        return None

    def evaluate(
        self,
        action: ProposedAction,
        active_window: WindowInfo | None = None,
    ) -> PolicyDecision:
        """Deterministically classify a proposed action as AUTO, ASK, or BLOCK."""
        atype = action.action_type.strip().lower()

        # 1. Immutable hard-block action types
        if atype in HARD_BLOCK_ACTIONS or atype in self.block_actions:
            return PolicyDecision(
                tier=PermissionTier.BLOCK,
                rule=f"block_action:{atype}",
                reason=f"Action '{atype}' is hard-blocked by security policy.",
            )

        # 2. Protected credentials / existing repository paths
        protected = self._has_protected_path(action)
        if protected is not None:
            return PolicyDecision(
                tier=PermissionTier.BLOCK,
                rule=f"protected_path:{protected}",
                reason=f"Target references protected path marker '{protected}'.",
            )

        # 3. Never interact with password manager / blocklisted foreground windows
        if active_window is not None:
            win_blob = f"{active_window.title} {active_window.process_name}".lower()
            for needle in self.blocked_window_substrings:
                if needle in win_blob:
                    return PolicyDecision(
                        tier=PermissionTier.BLOCK,
                        rule=f"blocklisted_window:{needle}",
                        reason=f"Active window '{active_window.title}' is privacy-blocked.",
                    )

        # 4. Opening applications: allowlist -> AUTO, shells -> BLOCK, others -> ASK
        if atype == "open_app":
            app_id = str(action.params.get("app_id", action.target)).strip().lower()
            if app_id in SHELL_EXECUTABLES or any(s in app_id for s in ("powershell", "cmd.exe")):
                return PolicyDecision(
                    tier=PermissionTier.BLOCK,
                    rule="block_shell_launch",
                    reason=f"Launching shell '{app_id}' is blocked in v1.0.",
                )
            if app_id in self.allowlisted_apps:
                return PolicyDecision(
                    tier=PermissionTier.AUTO,
                    rule="open_allowlisted_app",
                    reason=f"'{app_id}' is on the safe application allowlist.",
                )
            return PolicyDecision(
                tier=PermissionTier.ASK,
                rule="open_unlisted_app",
                reason=f"Application '{app_id}' is not on the default allowlist.",
            )

        # 5. Browser URL opening: only https/http search URLs allowed automatically
        if atype == "open_url":
            url = str(action.params.get("url", action.target)).strip().lower()
            if not url.startswith(("https://", "http://")):
                return PolicyDecision(
                    tier=PermissionTier.BLOCK,
                    rule="block_non_http_url",
                    reason=f"Only http(s) URLs are allowed; rejected '{url}'.",
                )
            return PolicyDecision(
                tier=PermissionTier.AUTO,
                rule="open_search_url",
                reason="Opening read-only web URL in default browser.",
            )

        # 5b. Built-in OS system controls (volume/media/snap AUTO, lock_screen ASK, else BLOCK)
        if atype == "system_control":
            ctrl = str(action.params.get("control", action.target)).strip().lower()
            safe_auto_controls = {
                "volume_up",
                "volume_down",
                "volume_mute",
                "media_play_pause",
                "media_next",
                "media_prev",
                "snap_left",
                "snap_right",
                "snap_maximize",
                "snap_minimize",
            }
            if ctrl in safe_auto_controls:
                return PolicyDecision(
                    tier=PermissionTier.AUTO,
                    rule=f"system_control:{ctrl}",
                    reason=f"Safe non-destructive system control '{ctrl}'.",
                )
            if ctrl == "lock_screen":
                return PolicyDecision(
                    tier=PermissionTier.ASK,
                    rule="system_control:lock_screen",
                    reason="Locking the screen requires confirmation.",
                )
            return PolicyDecision(
                tier=PermissionTier.BLOCK,
                rule="block_unknown_system_control",
                reason=f"Unknown or unsafe system control '{ctrl}' blocked (fail-closed).",
            )

        # 6. Explicit ASK-tier actions
        if atype in self.ask_actions:
            return PolicyDecision(
                tier=PermissionTier.ASK,
                rule=f"ask_action:{atype}",
                reason=f"Action '{atype}' requires explicit user approval.",
            )

        # 7. Sensitive target keywords on click / press / hotkey
        if atype in {"click", "double_click", "hotkey", "press_key"}:
            target_text = f"{action.target} {action.params.get('label', '')}"
            kw = self._matches_sensitive_keyword(target_text)
            if kw is not None:
                return PolicyDecision(
                    tier=PermissionTier.ASK,
                    rule=f"sensitive_target:{kw}",
                    reason=f"Target mentions sensitive operation '{kw}'.",
                )
            keys = tuple(str(k).lower() for k in action.params.get("keys", ()))
            if keys in {("shift", "delete"), ("ctrl", "shift", "delete")}:
                return PolicyDecision(
                    tier=PermissionTier.ASK,
                    rule="destructive_shortcut",
                    reason=f"Shortcut {keys} can permanently delete data.",
                )
            if (
                active_window is not None
                and active_window.process_name.lower() in MESSAGING_APPS
                and ("enter" in keys or action.target.lower() == "enter")
            ):
                return PolicyDecision(
                    tier=PermissionTier.ASK,
                    rule="messaging_enter",
                    reason="Pressing Enter in a messaging app may send a message.",
                )

        # 8. Safe typing checks
        if atype == "type_text":
            if (
                active_window is not None
                and active_window.process_name.lower() in SHELL_EXECUTABLES
            ):
                return PolicyDecision(
                    tier=PermissionTier.BLOCK,
                    rule="block_shell_typing",
                    reason="Typing commands into a shell/terminal is blocked in v1.0.",
                )
            if bool(action.params.get("is_password", False)):
                return PolicyDecision(
                    tier=PermissionTier.BLOCK,
                    rule="block_password_typing",
                    reason="Automated typing into password fields is blocked.",
                )
            return PolicyDecision(
                tier=PermissionTier.AUTO,
                rule="type_non_sensitive",
                reason="Typing non-sensitive text into an authorized editor.",
            )

        # 9. Explicitly allowed AUTO actions
        if atype in self.auto_actions or atype in {
            "focus_window",
            "ensure_clean_document",
            "wait",
            "scroll",
            "move_mouse",
            "click",
            "double_click",
            "hotkey",
            "finish",
            "noop",
        }:
            # Ctrl+N only in allowlisted editors; other unflagged clicks check above.
            return PolicyDecision(
                tier=PermissionTier.AUTO,
                rule=f"auto_action:{atype}",
                reason=f"Authorized safe action '{atype}'.",
            )

        # 10. Fail closed on unknown action types
        if self.fail_closed:
            return PolicyDecision(
                tier=PermissionTier.ASK,
                rule="unknown_action_fail_closed",
                reason=f"Unknown action type '{atype}' requires approval (fail-closed).",
            )
        return PolicyDecision(
            tier=PermissionTier.BLOCK,
            rule="unknown_action_blocked",
            reason=f"Unknown action type '{atype}' denied.",
        )
