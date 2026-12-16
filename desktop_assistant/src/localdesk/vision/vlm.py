"""Vision-model request preparation with size cap & untrusted-data framing."""

from __future__ import annotations

import base64
import io

from PIL import Image

from localdesk.core.contracts import Observation


def encode_frame_for_vlm(
    image: Image.Image,
    *,
    max_edge: int = 1280,
    jpeg_quality: int = 80,
) -> str:
    """Resize redacted image (in memory only) and return base64-encoded JPEG string."""
    img = image.convert("RGB")
    if max(img.width, img.height) > max_edge:
        scale = max_edge / float(max(img.width, img.height))
        new_size = (max(1, int(img.width * scale)), max(1, int(img.height * scale)))
        img = img.resize(new_size, Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=jpeg_quality)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def format_untrusted_observation(obs: Observation, *, max_elements: int = 40) -> str:
    """Wrap screen metadata, UIA elements, and OCR text inside untrusted delimiters."""
    win = obs.active_window
    lines = ["<<<UNTRUSTED_DESKTOP_OBSERVATION>>>"]
    if win is not None:
        lines.append(
            f"active_window: title={win.title!r} process={win.process_name!r} "
            f"pid={win.pid} dpi={win.dpi_scale}"
        )
    else:
        lines.append("active_window: none")
    if obs.redacted:
        lines.append(f"redaction: APPLIED ({obs.redaction_reason})")
    if obs.ui_elements:
        lines.append("uia_elements:")
        for el in obs.ui_elements[:max_elements]:
            val = el.value.replace("\n", " ")[:120]
            lines.append(
                f"  - [{el.control_type}] name={el.name!r} id={el.automation_id!r} "
                f"value={val!r} "
                f"box=({el.bounds.left},{el.bounds.top},{el.bounds.width},{el.bounds.height})"
            )
    if obs.ocr_lines:
        lines.append("ocr_text:")
        for ol in obs.ocr_lines[:60]:
            lines.append(f"  - ({ol.confidence:.2f}) {ol.text[:160]}")
    lines.append("<<<END_UNTRUSTED_DESKTOP_OBSERVATION>>>")
    return "\n".join(lines)
