"""Audit logging facade supporting verification and JSONL export."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from localdesk.storage.repositories import AuditRepo


class AuditLogger:
    def __init__(self, repo: AuditRepo) -> None:
        self._repo = repo

    def record(self, event_type: str, actor: str, payload: dict[str, Any]) -> str:
        return self._repo.append(event_type, actor, payload)

    def verify(self) -> tuple[bool, int, str | None]:
        return self._repo.verify_chain()

    def recent(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._repo.list_recent(limit=limit)

    def export_jsonl(self, dest: Path, limit: int = 10000) -> int:
        rows = list(reversed(self._repo.list_recent(limit=limit)))
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        return len(rows)
