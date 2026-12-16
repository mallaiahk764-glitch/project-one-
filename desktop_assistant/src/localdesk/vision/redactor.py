"""Privacy redaction for screenshots, UIA elements, and OCR text before processing."""

from __future__ import annotations

from PIL import Image, ImageDraw

from localdesk.core.contracts import OCRLine, UIElement, WindowInfo
from localdesk.security.privacy import PrivacyGuard


class FrameRedactor:
    """Applies blocklist blanking and password-field black-box masking."""

    def __init__(self, guard: PrivacyGuard) -> None:
        self._guard = guard

    def redact_frame(
        self,
        image: Image.Image,
        active_window: WindowInfo | None,
        ui_elements: list[UIElement],
    ) -> tuple[Image.Image, list[UIElement], bool, str | None]:
        """Return (redacted_image, redacted_elements, was_redacted, reason)."""
        blocked, reason = self._guard.check_window_blocked(active_window)
        if blocked:
            blank = Image.new("RGB", image.size, (10, 12, 16))
            draw = ImageDraw.Draw(blank)
            draw.text(
                (24, 24),
                f"[REDACTED: {reason or 'BLOCKLISTED WINDOW'}]",
                fill=(248, 113, 113),
            )
            return blank, [], True, reason

        redacted = False
        safe_elements: list[UIElement] = []
        working = image
        draw_ctx: ImageDraw.ImageDraw | None = None

        for el in ui_elements:
            if el.is_password and self._guard.mask_password_fields:
                redacted = True
                if working is image:
                    working = image.copy()
                    draw_ctx = ImageDraw.Draw(working)
                assert draw_ctx is not None
                b = el.bounds
                x1 = max(0, b.left)
                y1 = max(0, b.top)
                x2 = min(working.width, b.right)
                y2 = min(working.height, b.bottom)
                if x2 > x1 and y2 > y1:
                    draw_ctx.rectangle([x1, y1, x2, y2], fill=(0, 0, 0))
                safe_elements.append(el.model_copy(update={"value": "[REDACTED_PASSWORD]"}))
            else:
                safe_elements.append(
                    el.model_copy(update={"value": self._guard.scrub_text(el.value)})
                )

        return working, safe_elements, redacted, ("password_field_masked" if redacted else None)

    def redact_ocr_lines(self, lines: list[OCRLine]) -> list[OCRLine]:
        return [
            line.model_copy(update={"text": self._guard.scrub_text(line.text)}) for line in lines
        ]
