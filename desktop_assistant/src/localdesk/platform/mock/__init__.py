"""Headless mock platform package for Linux CI and safe dry-run mode."""

from localdesk.platform.interfaces import PlatformBundle
from localdesk.platform.mock.audio import MockAudio
from localdesk.platform.mock.capture import MockCapture
from localdesk.platform.mock.desktop import FakeDesktop
from localdesk.platform.mock.input import MockAppLauncher, MockHotkey, MockInput


def build_mock_platform(name: str = "mock") -> PlatformBundle:
    desktop = FakeDesktop()
    return PlatformBundle(
        name=name,
        capture=MockCapture(desktop),
        window=desktop,
        uia=desktop,
        input=MockInput(desktop),
        launcher=MockAppLauncher(desktop),
        hotkey=MockHotkey(),
        audio=MockAudio(),
    )


__all__ = ["FakeDesktop", "build_mock_platform"]
