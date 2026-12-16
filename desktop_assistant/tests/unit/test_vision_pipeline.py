"""Unit tests for M2 vision pipeline: monitoring gate, redaction, diff, OCR & VLM framing."""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from localdesk.core.contracts import OCRLine, Rect, UIElement, WindowInfo
from localdesk.core.events import EventBus
from localdesk.core.state import AppState
from localdesk.platform.mock import build_mock_platform
from localdesk.security.privacy import PrivacyGuard
from localdesk.vision.diff import average_hash, frames_differ, mean_pixel_delta
from localdesk.vision.manager import MonitoringDisabledError, ObservationManager
from localdesk.vision.ocr import MockOCREngine
from localdesk.vision.redactor import FrameRedactor
from localdesk.vision.vlm import encode_frame_for_vlm, format_untrusted_observation


def test_observation_refused_when_monitoring_off() -> None:
    bus = EventBus()
    state = AppState(bus, monitoring_enabled=False)
    guard = PrivacyGuard()
    mgr = ObservationManager(build_mock_platform(), state, FrameRedactor(guard), MockOCREngine())
    with pytest.raises(MonitoringDisabledError):
        mgr.observe()
    assert mgr.capture_count == 0


def test_blocklist_and_password_masking() -> None:
    guard = PrivacyGuard(window_title_substrings=("Bitwarden",))
    redactor = FrameRedactor(guard)
    img = Image.new("RGB", (400, 300), (200, 200, 200))

    # Blocklisted window blanks entire image and strips elements
    bw_win = WindowInfo(
        hwnd=1,
        title="Bitwarden Vault",
        process_name="Bitwarden.exe",
        pid=999,
        bounds=Rect(left=0, top=0, width=400, height=300),
    )
    out_img, out_els, redacted, reason = redactor.redact_frame(img, bw_win, [])
    assert redacted is True
    assert reason is not None and "bitwarden" in reason
    assert out_els == []
    assert float(np.mean(np.asarray(out_img))) < 20.0

    # Password field rect blacked out & value replaced
    normal_win = WindowInfo(
        hwnd=2,
        title="Login Form",
        process_name="chrome.exe",
        pid=500,
        bounds=Rect(left=0, top=0, width=400, height=300),
    )
    pw_el = UIElement(
        element_id="pw1",
        control_type="Edit",
        name="Password",
        value="supersecret123",
        bounds=Rect(left=10, top=10, width=100, height=30),
        is_password=True,
    )
    masked_img, masked_els, pw_redacted, _ = redactor.redact_frame(img, normal_win, [pw_el])
    assert pw_redacted is True
    assert masked_els[0].value == "[REDACTED_PASSWORD]"
    assert masked_img.getpixel((20, 20)) == (0, 0, 0)
    assert masked_img.getpixel((300, 200)) == (200, 200, 200)


def test_diff_and_vlm_untrusted_framing() -> None:
    a = Image.new("RGB", (64, 64), (10, 10, 10))
    b = Image.new("RGB", (64, 64), (240, 240, 240))
    assert mean_pixel_delta(a, a) == 0.0
    assert frames_differ(a, a) is False
    assert frames_differ(a, b) is True
    assert len(average_hash(a)) == 16

    encoded = encode_frame_for_vlm(Image.new("RGB", (2000, 1000), (50, 90, 140)), max_edge=640)
    assert isinstance(encoded, str) and len(encoded) > 50

    bus = EventBus()
    state = AppState(bus, monitoring_enabled=True)
    ocr = MockOCREngine(
        [
            OCRLine(
                text="Hello World", bounds=Rect(left=0, top=0, width=80, height=20), confidence=0.98
            )
        ]
    )
    mgr = ObservationManager(build_mock_platform(), state, FrameRedactor(PrivacyGuard()), ocr)
    bundle = mgr.observe(run_ocr=True)
    fenced = format_untrusted_observation(bundle.observation)
    assert "<<<UNTRUSTED_DESKTOP_OBSERVATION>>>" in fenced
    assert "Hello World" in fenced
    assert "<<<END_UNTRUSTED_DESKTOP_OBSERVATION>>>" in fenced


def test_windows_media_ocr_platform_guard() -> None:
    from localdesk.vision.ocr import WindowsMediaOCREngine

    eng = WindowsMediaOCREngine(platform_override="linux")
    ok, msg = eng.is_available()
    assert ok is False and "Windows" in msg
    assert eng.extract(Image.new("RGB", (32, 32), (0, 0, 0))) == []
