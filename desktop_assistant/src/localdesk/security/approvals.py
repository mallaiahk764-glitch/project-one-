"""Cryptographically bound, single-use, TTL-expiring approval tokens."""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from localdesk.core.contracts import AuthToken, PermissionTier, ProposedAction, WindowInfo
from localdesk.storage.database import Database


class SecurityError(PermissionError):
    """Raised when an action fails authorization, nonce, hash, or expiry verification."""


def compute_action_hash(action: ProposedAction, active_window: WindowInfo | None) -> str:
    canonical = {
        "action_type": action.action_type.strip().lower(),
        "target": action.target,
        "params": action.params,
        "window_hwnd": active_window.hwnd if active_window else None,
        "window_process": active_window.process_name.lower() if active_window else None,
    }
    raw = json.dumps(canonical, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ApprovalRequest:
    approval_id: str
    task_id: str | None
    step_index: int | None
    action: ProposedAction
    active_window: WindowInfo | None
    action_hash: str
    nonce: str
    rule: str
    reason: str
    expires_at_utc: datetime


class ApprovalManager:
    """Issues and validates single-use AuthTokens backed by SQLite approvals table."""

    def __init__(self, db: Database, *, default_ttl_seconds: int = 60) -> None:
        self._db = db
        self._ttl_seconds = max(10, default_ttl_seconds)
        self._lock = threading.RLock()
        # In-memory active nonces prevent replay even before DB commit latency.
        self._issued_tokens: dict[str, tuple[AuthToken, bool]] = {}

    def issue_auto_token(
        self,
        action: ProposedAction,
        active_window: WindowInfo | None,
        *,
        task_id: str | None = None,
        step_index: int | None = None,
    ) -> AuthToken:
        now = datetime.now(UTC)
        expires = now + timedelta(seconds=self._ttl_seconds)
        token = AuthToken(
            approval_id=uuid4().hex,
            nonce=secrets.token_urlsafe(24),
            action_hash=compute_action_hash(action, active_window),
            tier=PermissionTier.AUTO,
            issued_at_utc=now,
            expires_at_utc=expires,
        )
        with self._lock:
            self._issued_tokens[token.nonce] = (token, False)
        return token

    def create_ask_request(
        self,
        action: ProposedAction,
        active_window: WindowInfo | None,
        *,
        rule: str,
        reason: str,
        task_id: str | None = None,
        step_index: int | None = None,
    ) -> ApprovalRequest:
        now = datetime.now(UTC)
        expires = now + timedelta(seconds=self._ttl_seconds)
        req = ApprovalRequest(
            approval_id=uuid4().hex,
            task_id=task_id,
            step_index=step_index,
            action=action,
            active_window=active_window,
            action_hash=compute_action_hash(action, active_window),
            nonce=secrets.token_urlsafe(24),
            rule=rule,
            reason=reason,
            expires_at_utc=expires,
        )
        self._db.execute(
            "INSERT INTO approvals "
            "(approval_id, task_id, step_index, nonce, action_hash, decision, reason, "
            "expires_at, created_at) VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?, ?)",
            (
                req.approval_id,
                task_id,
                step_index,
                req.nonce,
                req.action_hash,
                req.reason,
                req.expires_at_utc.isoformat(),
                now.isoformat(),
            ),
        )
        return req

    def resolve_request(self, req: ApprovalRequest, *, approved: bool) -> AuthToken | None:
        now = datetime.now(UTC)
        if now > req.expires_at_utc:
            self._db.execute(
                "UPDATE approvals SET decision='EXPIRED', decided_at=? WHERE approval_id=?",
                (now.isoformat(), req.approval_id),
            )
            return None
        if not approved:
            self._db.execute(
                "UPDATE approvals SET decision='DENIED', decided_at=? WHERE approval_id=?",
                (now.isoformat(), req.approval_id),
            )
            return None
        self._db.execute(
            "UPDATE approvals SET decision='APPROVED', decided_at=? WHERE approval_id=?",
            (now.isoformat(), req.approval_id),
        )
        token = AuthToken(
            approval_id=req.approval_id,
            nonce=req.nonce,
            action_hash=req.action_hash,
            tier=PermissionTier.ASK,
            issued_at_utc=now,
            expires_at_utc=req.expires_at_utc,
        )
        with self._lock:
            self._issued_tokens[token.nonce] = (token, False)
        return token

    def verify_and_consume(
        self,
        token: AuthToken | None,
        action: ProposedAction,
        active_window: WindowInfo | None,
    ) -> None:
        """Verify nonce, expiry, action_hash, and single-use status, then consume."""
        if token is None:
            raise SecurityError("Missing authorization token.")
        with self._lock:
            entry = self._issued_tokens.get(token.nonce)
            if entry is None:
                raise SecurityError("Unknown or forged authorization token.")
            stored, consumed = entry
            if consumed:
                raise SecurityError("Authorization token has already been used (replay rejected).")
            if stored.approval_id != token.approval_id or stored.action_hash != token.action_hash:
                raise SecurityError("Authorization token mismatch.")
            if datetime.now(UTC) > stored.expires_at_utc:
                self._issued_tokens[token.nonce] = (stored, True)
                raise SecurityError("Authorization token expired.")
            expected_hash = compute_action_hash(action, active_window)
            if expected_hash != stored.action_hash:
                raise SecurityError(
                    "Action parameters or active window changed since approval (tamper rejected)."
                )
            # Mark consumed BEFORE action executes.
            self._issued_tokens[token.nonce] = (stored, True)
        if token.tier == PermissionTier.ASK:
            self._db.execute(
                "UPDATE approvals SET decision='CONSUMED' WHERE approval_id=?",
                (token.approval_id,),
            )
