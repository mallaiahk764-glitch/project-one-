"""ObservationManager gating ALL screen captures behind monitoring_enabled."""

from __future__ import annotations

import threading
from dataclasses import dataclass

from PIL import Image

from localdesk.core.contracts import Observation
from localdesk.core.state import AppState
from localdesk.platform.interfaces import PlatformBundle
from localdesk.vision.diff import exact_frame_hash, mean_pixel_delta
from localdesk.vision.ocr import OCRPort
from localdesk.vision.redactor import FrameRedactor


class MonitoringDisabledError(RuntimeError):
    """Raised when observation is attempted while screen monitoring is OFF."""


@dataclass(slots=True)
class ObservationBundle:
    """In-memory-only bundle pairing redacted PIL frame with structured Observation DTO."""

    observation: Observation
    frame: Image.Image
    pixel_delta_from_prev: float = 0.0


class ObservationManager:
    """Single authorized gateway for desktop capture, UIA read, redaction & OCR."""

    def __init__(
        self,
        platform: PlatformBundle,
        state: AppState,
        redactor: FrameRedactor,
        ocr: OCRPort,
    ) -> None:
        self._platform = platform
        self._state = state
        self._redactor = redactor
        self._ocr = ocr
        self._lock = threading.RLock()
        self._last_frame: Image.Image | None = None
        self._last_obs: Observation | None = None
        self.capture_count = 0

    def clear(self) -> None:
        """Immediately purge cached in-memory frames (called when monitoring turns OFF)."""
        with self._lock:
            self._last_frame = None
            self._last_obs = None

    @property
    def last_observation(self) -> Observation | None:
        with self._lock:
            return self._last_obs

    def observe(self, *, run_ocr: bool = False, allow_blocked: bool = True) -> ObservationBundle:
        """Capture and analyze desktop ONLY when monitoring_enabled is True."""
        if not self._state.monitoring_enabled:
            self.clear()
            raise MonitoringDisabledError("Screen monitoring is OFF; capture refused.")

        raw_frame = self._platform.capture.capture_primary()
        active_window = self._platform.window.get_active_window()
        raw_elements = (
            self._platform.uia.get_elements(active_window.hwnd) if active_window is not None else []
        )
        safe_frame, safe_elements, redacted, reason = self._redactor.redact_frame(
            raw_frame, active_window, raw_elements
        )
        ocr_lines = []
        if run_ocr and (allow_blocked or not redacted) and not (redacted and not safe_elements):
            ocr_lines = self._redactor.redact_ocr_lines(self._ocr.extract(safe_frame))

        with self._lock:
            delta = (
                mean_pixel_delta(self._last_frame, safe_frame)
                if self._last_frame is not None
                else 0.0
            )
            obs = Observation(
                active_window=active_window,
                ui_elements=safe_elements,
                ocr_lines=ocr_lines,
                frame_hash=exact_frame_hash(safe_frame),
                redacted=redacted,
                redaction_reason=reason,
                source=self._platform.name,
            )
            self._last_frame = safe_frame
            self._last_obs = obs
            self.capture_count += 1

        return ObservationBundle(
            observation=obs,
            frame=safe_frame,
            pixel_delta_from_prev=delta,
        )

    def ocr_existing_bundle(
        self, bundle: ObservationBundle, *, allow_blocked: bool = True
    ) -> ObservationBundle:
        """Attach OCR lines to an already-captured bundle without re-capturing or re-walking UIA."""
        obs = bundle.observation
        if obs.ocr_lines:
            return bundle
        if not (allow_blocked or not obs.redacted):
            return bundle
        if obs.redacted and not obs.ui_elements:
            return bundle
        ocr_lines = self._redactor.redact_ocr_lines(self._ocr.extract(bundle.frame))
        updated_obs = obs.model_copy(update={"ocr_lines": ocr_lines})
        with self._lock:
            self._last_obs = updated_obs
        return ObservationBundle(
            observation=updated_obs,
            frame=bundle.frame,
            pixel_delta_from_prev=bundle.pixel_delta_from_prev,
        )
