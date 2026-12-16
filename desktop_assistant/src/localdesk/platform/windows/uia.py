"""Windows 11 UI Automation reader with COM STA safety and password redaction."""

from __future__ import annotations

import logging

from localdesk.core.contracts import Rect, UIElement

log = logging.getLogger(__name__)


class WindowsUIAReader:
    """Reads accessible controls via `uiautomation` (Apache-2.0), skipping password values."""

    def __init__(self, *, max_depth: int = 4, max_elements: int = 120) -> None:
        self._max_depth = max_depth
        self._max_elements = max_elements

    def get_elements(self, hwnd: int) -> list[UIElement]:
        try:
            import comtypes
            import uiautomation as auto
        except Exception as exc:
            log.warning("UIA libraries unavailable: %s", exc)
            return []

        elements: list[UIElement] = []
        comtypes.CoInitialize()
        try:
            root = auto.ControlFromHandle(hwnd)
            if root is None:
                return []

            def _walk(ctrl: object, depth: int) -> None:
                if depth > self._max_depth or len(elements) >= self._max_elements:
                    return
                try:
                    rect = ctrl.BoundingRectangle  # type: ignore[attr-defined]
                    is_pw = bool(getattr(ctrl, "IsPassword", False))
                    val = ""
                    if is_pw:
                        val = "[REDACTED_PASSWORD]"
                    else:
                        try:
                            vp = ctrl.GetValuePattern()  # type: ignore[attr-defined]
                            if vp is not None:
                                val = str(vp.Value or "")
                        except Exception:
                            try:
                                tp = ctrl.GetTextPattern()  # type: ignore[attr-defined]
                                if tp is not None:
                                    val = str(tp.DocumentRange.GetText(400) or "")
                            except Exception:
                                val = ""
                    bounds = Rect(
                        left=int(rect.left),
                        top=int(rect.top),
                        width=max(0, int(rect.right - rect.left)),
                        height=max(0, int(rect.bottom - rect.top)),
                    )
                    elements.append(
                        UIElement(
                            element_id=f"uia-{hwnd}-{len(elements)}",
                            control_type=str(getattr(ctrl, "ControlTypeName", "")),
                            name=str(getattr(ctrl, "Name", "") or ""),
                            automation_id=str(getattr(ctrl, "AutomationId", "") or ""),
                            value=val,
                            bounds=bounds,
                            is_enabled=bool(getattr(ctrl, "IsEnabled", True)),
                            is_password=is_pw,
                        )
                    )
                    for child in ctrl.GetChildren():  # type: ignore[attr-defined]
                        _walk(child, depth + 1)
                except Exception:
                    return

            _walk(root, 0)
        finally:
            try:
                comtypes.CoUninitialize()
            except Exception as exc:
                log.debug("CoUninitialize failed: %s", exc)
        return elements
