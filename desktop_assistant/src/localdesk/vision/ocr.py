"""OCR port and lazy RapidOCR v3.x CPU adapter (replaces unmaintained rapidocr-onnxruntime)."""

from __future__ import annotations

import logging
from typing import Any, Protocol

import numpy as np
from PIL import Image

from localdesk.core.contracts import OCRLine, Rect

log = logging.getLogger(__name__)


class OCRPort(Protocol):
    @property
    def name(self) -> str: ...
    def is_available(self) -> tuple[bool, str]: ...
    def extract(self, image: Image.Image) -> list[OCRLine]: ...


class RapidOCREngine:
    """Lazy-loaded RapidOCR (Apache-2.0, ONNX CPU) adapter."""

    def __init__(self) -> None:
        self._engine: Any = None
        self._load_error: str | None = None

    @property
    def name(self) -> str:
        return "rapidocr"

    def _ensure_loaded(self) -> Any:
        if self._engine is not None:
            return self._engine
        if self._load_error is not None:
            return None
        try:
            from rapidocr import RapidOCR

            self._engine = RapidOCR()
            return self._engine
        except Exception as exc:
            self._load_error = f"RapidOCR unavailable ({type(exc).__name__}): install .[ocr]"
            log.info(self._load_error)
            return None

    def is_available(self) -> tuple[bool, str]:
        try:
            import importlib.util

            if importlib.util.find_spec("rapidocr") is None:
                return False, "rapidocr not installed (optional extra: .[ocr])"
            return True, "RapidOCR ready (lazy-loaded on first OCR request)"
        except Exception as exc:
            return False, str(exc)

    def extract(self, image: Image.Image) -> list[OCRLine]:
        engine = self._ensure_loaded()
        if engine is None:
            return []
        rgb = np.asarray(image.convert("RGB"))
        result = engine(rgb)
        lines: list[OCRLine] = []
        # Support RapidOCR v3 structured result or legacy tuple (items, elapsed)
        txts = getattr(result, "txts", None)
        scores = getattr(result, "scores", None)
        boxes = getattr(result, "boxes", None)
        if txts is not None and boxes is not None:
            score_list = list(scores) if scores is not None else [1.0] * len(txts)
            for box, text, score in zip(boxes, txts, score_list, strict=False):
                xs = [int(pt[0]) for pt in box]
                ys = [int(pt[1]) for pt in box]
                rect = Rect(
                    left=min(xs),
                    top=min(ys),
                    width=max(0, max(xs) - min(xs)),
                    height=max(0, max(ys) - min(ys)),
                )
                lines.append(
                    OCRLine(
                        text=str(text),
                        bounds=rect,
                        confidence=max(0.0, min(1.0, float(score))),
                    )
                )
            return lines
        raw_items = result[0] if isinstance(result, tuple) and result else []
        if not raw_items:
            return []
        for item in raw_items:
            if len(item) < 3:
                continue
            box, text, score = item[0], item[1], item[2]
            xs = [int(pt[0]) for pt in box]
            ys = [int(pt[1]) for pt in box]
            lines.append(
                OCRLine(
                    text=str(text),
                    bounds=Rect(
                        left=min(xs),
                        top=min(ys),
                        width=max(0, max(xs) - min(xs)),
                        height=max(0, max(ys) - min(ys)),
                    ),
                    confidence=max(0.0, min(1.0, float(score))),
                )
            )
        return lines


class MockOCREngine:
    """Deterministic OCR fake reading preset text lines for headless tests."""

    def __init__(self, preset_lines: list[OCRLine] | None = None) -> None:
        self.preset_lines = list(preset_lines or [])
        self.calls = 0

    @property
    def name(self) -> str:
        return "mock_ocr"

    def is_available(self) -> tuple[bool, str]:
        return True, "Mock OCR active (tests/dry-run)"

    def extract(self, image: Image.Image) -> list[OCRLine]:
        self.calls += 1
        return list(self.preset_lines)
