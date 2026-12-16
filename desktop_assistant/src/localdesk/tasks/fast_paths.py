"""Safe deterministic fast-path planners for verified Windows apps & system controls."""

from __future__ import annotations

import re

from localdesk.control.browser import build_safe_search_url
from localdesk.core.contracts import ProposedAction

_OPEN_AND_TYPE_RE = re.compile(
    r"^\s*(?:please\s+)?(?:open|launch|start)\s+(notepad)\s+and\s+"
    r"(?:type|write)\s+(.+?)\s*[.]?\s*$",
    re.IGNORECASE,
)
_OPEN_ONLY_RE = re.compile(
    r"^\s*(?:please\s+)?(?:open|launch|start)\s+"
    r"(notepad|calculator|calc|paint|explorer|file explorer|files|"
    r"photos|photo|settings|camera|clock|snipping tool|snip|"
    r"chrome|google chrome|edge|microsoft edge|vs code|vscode|"
    r"word|excel|powerpoint|vlc)\s*[.]?\s*$",
    re.IGNORECASE,
)
_SEARCH_WEB_RE = re.compile(
    r"^\s*(?:please\s+)?search(?:\s+the\s+web|\s+online)?\s+for\s+(.+?)\s*[.]?\s*$",
    re.IGNORECASE,
)

_SYSTEM_CONTROL_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(r"^\s*(?:please\s+)?(?:volume\s+up|increase\s+volume|louder)\s*[.]?\s*$", re.I),
        "volume_up",
        "Increase system volume",
    ),
    (
        re.compile(
            r"^\s*(?:please\s+)?(?:volume\s+down|decrease\s+volume|"
            r"quieter|lower\s+volume)\s*[.]?\s*$",
            re.I,
        ),
        "volume_down",
        "Decrease system volume",
    ),
    (
        re.compile(r"^\s*(?:please\s+)?(?:mute|unmute|toggle\s+mute)\s*[.]?\s*$", re.I),
        "volume_mute",
        "Toggle audio mute",
    ),
    (
        re.compile(
            r"^\s*(?:please\s+)?(?:play\s+pause|play/pause|"
            r"pause\s+music|resume\s+music)\s*[.]?\s*$",
            re.I,
        ),
        "media_play_pause",
        "Toggle media playback",
    ),
    (
        re.compile(r"^\s*(?:please\s+)?(?:next\s+track|skip\s+song|next\s+song)\s*[.]?\s*$", re.I),
        "media_next",
        "Skip to next media track",
    ),
    (
        re.compile(
            r"^\s*(?:please\s+)?(?:previous\s+track|prev\s+song|previous\s+song)\s*[.]?\s*$",
            re.I,
        ),
        "media_prev",
        "Return to previous media track",
    ),
    (
        re.compile(r"^\s*(?:please\s+)?snap(?:\s+window)?\s+left\s*[.]?\s*$", re.I),
        "snap_left",
        "Snap active window to the left half",
    ),
    (
        re.compile(r"^\s*(?:please\s+)?snap(?:\s+window)?\s+right\s*[.]?\s*$", re.I),
        "snap_right",
        "Snap active window to the right half",
    ),
    (
        re.compile(r"^\s*(?:please\s+)?maximize(?:\s+window)?\s*[.]?\s*$", re.I),
        "snap_maximize",
        "Maximize active window",
    ),
    (
        re.compile(r"^\s*(?:please\s+)?minimize(?:\s+window)?\s*[.]?\s*$", re.I),
        "snap_minimize",
        "Minimize active window",
    ),
    (
        re.compile(r"^\s*(?:please\s+)?lock(?:\s+my|\s+the)?\s+screen\s*[.]?\s*$", re.I),
        "lock_screen",
        "Lock Windows workstation (requires confirmation)",
    ),
)


def _strip_quotes(text: str) -> str:
    t = text.strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in {'"', "'"}:
        return t[1:-1]
    return t


def try_fast_path_plan(goal: str) -> list[ProposedAction] | None:
    """Return a deterministic verified plan for well-known safe goals, or None."""
    clean = goal.strip()

    for pattern, control, rationale in _SYSTEM_CONTROL_PATTERNS:
        if pattern.match(clean):
            return [
                ProposedAction(
                    action_type="system_control",
                    target=control,
                    params={"control": control},
                    rationale=rationale,
                    expected_verification="always_ok",
                ),
                ProposedAction(
                    action_type="finish",
                    target="",
                    params={},
                    rationale=f"Completed {control}",
                    expected_verification="always_ok",
                ),
            ]

    m_nt = _OPEN_AND_TYPE_RE.match(clean)
    if m_nt:
        text_to_type = _strip_quotes(m_nt.group(2))
        if not text_to_type:
            return None
        return [
            ProposedAction(
                action_type="open_app",
                target="notepad",
                params={"app_id": "notepad", "process_name": "Notepad.exe"},
                rationale="Launch Notepad",
                expected_verification="window_exists:Notepad.exe",
            ),
            ProposedAction(
                action_type="focus_window",
                target="Notepad.exe",
                params={"process_name": "Notepad.exe"},
                rationale="Ensure Notepad is the active foreground window",
                expected_verification="foreground_process:Notepad.exe",
            ),
            ProposedAction(
                action_type="ensure_clean_document",
                target="Notepad.exe",
                params={},
                rationale="Open a fresh tab via Ctrl+N if Win11 restored prior user text",
                expected_verification="uia_text_empty",
            ),
            ProposedAction(
                action_type="type_text",
                target="document_editor",
                params={"text": text_to_type},
                rationale=f"Type {text_to_type!r} into clean Notepad document",
                expected_verification=f"text_present:{text_to_type}",
            ),
            ProposedAction(
                action_type="finish",
                target="",
                params={},
                rationale="Complete verified task",
                expected_verification="always_ok",
            ),
        ]

    m_open = _OPEN_ONLY_RE.match(clean)
    if m_open:
        raw_app = m_open.group(1).lower()
        app_map = {
            "notepad": ("notepad", "Notepad.exe"),
            "calculator": ("calc", "Calculator"),
            "calc": ("calc", "Calculator"),
            "paint": ("mspaint", "mspaint"),
            "explorer": ("explorer", "explorer.exe"),
            "file explorer": ("explorer", "explorer.exe"),
            "files": ("explorer", "explorer.exe"),
            "photos": ("photos", "Photos"),
            "photo": ("photos", "Photos"),
            "settings": ("settings", "Settings"),
            "camera": ("camera", "Camera"),
            "clock": ("clock", "Clock"),
            "snipping tool": ("snippingtool", "Snipping"),
            "snip": ("snippingtool", "Snipping"),
            "chrome": ("chrome", "Chrome"),
            "google chrome": ("chrome", "Chrome"),
            "edge": ("edge", "Edge"),
            "microsoft edge": ("edge", "Edge"),
            "vs code": ("vscode", "Visual Studio Code"),
            "vscode": ("vscode", "Visual Studio Code"),
            "word": ("word", "Word"),
            "excel": ("excel", "Excel"),
            "powerpoint": ("powerpoint", "PowerPoint"),
            "vlc": ("vlc", "VLC"),
        }
        app_id, proc = app_map[raw_app]
        return [
            ProposedAction(
                action_type="open_app",
                target=app_id,
                params={"app_id": app_id, "process_name": proc},
                rationale=f"Launch application {app_id}",
                expected_verification=f"window_exists:{proc}",
            ),
            ProposedAction(
                action_type="finish",
                target="",
                params={},
                rationale="Complete app launch",
                expected_verification="always_ok",
            ),
        ]

    m_search = _SEARCH_WEB_RE.match(clean)
    if m_search:
        query = _strip_quotes(m_search.group(1))
        url = build_safe_search_url(query)
        return [
            ProposedAction(
                action_type="open_url",
                target=url,
                params={"url": url},
                rationale=f"Search web safely for {query!r}",
                expected_verification="always_ok",
            ),
            ProposedAction(
                action_type="finish",
                target="",
                params={},
                rationale="Opened search results in default browser",
                expected_verification="always_ok",
            ),
        ]

    return None
