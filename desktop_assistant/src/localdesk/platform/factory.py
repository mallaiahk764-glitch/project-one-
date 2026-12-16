"""Platform adapter factory selecting real Windows 11 adapters or mock/ dry-run."""

from __future__ import annotations

import logging
import sys

from localdesk.core.contracts import AppMode
from localdesk.platform.interfaces import AudioPort, PlatformBundle
from localdesk.platform.mock import build_mock_platform
from localdesk.platform.mock.audio import MockAudio

log = logging.getLogger(__name__)


def _build_windows_platform() -> PlatformBundle:
    from localdesk.platform.windows.apps import WindowsAppLauncher
    from localdesk.platform.windows.capture import WindowsMSSCapture
    from localdesk.platform.windows.dpi import init_per_monitor_dpi
    from localdesk.platform.windows.hotkey import WindowsGlobalHotkey
    from localdesk.platform.windows.input import WindowsInputController
    from localdesk.platform.windows.uia import WindowsUIAReader
    from localdesk.platform.windows.window import WindowsWindowManager

    # Always initialize DPI awareness before MSS/PyAutoGUI imports.
    init_per_monitor_dpi()
    audio: AudioPort = MockAudio()
    return PlatformBundle(
        name="windows",
        capture=WindowsMSSCapture(),
        window=WindowsWindowManager(),
        uia=WindowsUIAReader(),
        input=WindowsInputController(),
        launcher=WindowsAppLauncher(),
        hotkey=WindowsGlobalHotkey(),
        audio=audio,
    )


def build_platform(mode: AppMode = AppMode.AUTO) -> PlatformBundle:
    if mode == AppMode.MOCK:
        return build_mock_platform()

    if mode == AppMode.WINDOWS:
        if sys.platform != "win32":
            raise RuntimeError(
                "platform_mode='windows' requested on non-Windows host "
                f"({sys.platform}). Use platform_mode='mock' or 'auto'."
            )
        return _build_windows_platform()

    # AUTO mode: prefer real Windows adapters on Win11 when extras are installed.
    if sys.platform == "win32":
        try:
            import win32gui  # noqa: F401

            return _build_windows_platform()
        except ImportError:
            log.warning(
                "Windows automation extras missing (install .[windows]); "
                "falling back to safe mock adapter."
            )
            return build_mock_platform(name="mock-win-fallback")
    return build_mock_platform(name="mock")
