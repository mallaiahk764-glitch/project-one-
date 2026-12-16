"""Synthetic Pillow screen capture adapter backed by FakeDesktop."""

from __future__ import annotations

from PIL import Image, ImageDraw

from localdesk.core.contracts import Rect
from localdesk.platform.mock.desktop import FakeDesktop


class MockCapture:
    def __init__(self, desktop: FakeDesktop, width: int = 1280, height: int = 720) -> None:
        self._desktop = desktop
        self._width = width
        self._height = height

    def capture_primary(self) -> Image.Image:
        img = Image.new("RGB", (self._width, self._height), (22, 26, 34))
        draw = ImageDraw.Draw(img)
        for win in self._desktop.list_windows():
            b = win.bounds
            border = (76, 175, 255) if win.is_foreground else (90, 98, 114)
            draw.rectangle(
                [b.left, b.top, b.right, b.bottom],
                fill=(38, 44, 56),
                outline=border,
                width=2,
            )
            draw.text(
                (b.left + 12, b.top + 10),
                f"{win.title} ({win.process_name})",
                fill=(235, 240, 248),
            )
            if win.process_name.lower() == "notepad.exe":
                txt = self._desktop.get_notepad_text(win.hwnd)
                if txt:
                    draw.text((b.left + 16, b.top + 72), txt, fill=(255, 255, 255))
        return img

    def capture_region(self, rect: Rect) -> Image.Image:
        full = self.capture_primary()
        box = (
            max(0, rect.left),
            max(0, rect.top),
            min(full.width, rect.right),
            min(full.height, rect.bottom),
        )
        if box[2] <= box[0] or box[3] <= box[1]:
            return Image.new("RGB", (1, 1), (0, 0, 0))
        return full.crop(box)
