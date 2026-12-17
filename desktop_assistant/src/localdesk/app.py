"""Application bootstrapping, lifecycle wiring, and graceful shutdown."""

from __future__ import annotations

import logging
import sys

from localdesk.core.config import load_config
from localdesk.core.contracts import AppMode
from localdesk.core.logging import configure_logging
from localdesk.core.orchestrator import Orchestrator

log = logging.getLogger(__name__)


def _init_dpi_awareness() -> None:
    """Best-effort Per-Monitor-V2 DPI setup on Windows before GUI/input imports."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        log.debug("SetProcessDpiAwarenessContext unavailable; falling back to Qt DPI policy")


def run_app(
    *,
    platform_override: str | None = None,
    headless_check: bool = False,
    start_in_background: bool | None = None,
) -> int:
    _init_dpi_awareness()
    config = load_config()
    if platform_override:
        updated_app = config.app.model_copy(update={"platform_mode": AppMode(platform_override)})
        config = config.model_copy(update={"app": updated_app})
    configure_logging(
        config.data_dir / "logs",
        level=config.app.log_level,
        redact=config.privacy.redact_logs,
    )

    orchestrator = Orchestrator(config)
    health = orchestrator.start()

    if headless_check:
        ok, count, err = orchestrator.verify_audit_chain()
        print(
            f"LocalDesk headless check OK | adapter={health.platform_adapter} | "
            f"monitoring={orchestrator.state.monitoring_enabled} | "
            f"ollama={health.ollama.status} | ram={health.ram_percent_used}% | "
            f"audit_chain={'OK' if ok else err} ({count} rows)"
        )
        orchestrator.shutdown()
        return 0

    from PySide6.QtWidgets import QApplication

    from localdesk.ui.main_window import MainWindow, load_stylesheet

    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName(config.app.name)
    qt_app.setOrganizationName("LocalDesk")
    qt_app.setStyleSheet(load_stylesheet())
    # Keep running in background when Dashboard is hidden to the floating icon/tray.
    qt_app.setQuitOnLastWindowClosed(False)

    window = MainWindow(orchestrator)
    use_bg = (
        orchestrator.config.app.start_in_background
        if start_in_background is None
        else start_in_background
    )
    window.show_startup(background=use_bg)

    try:
        exit_code = qt_app.exec()
    finally:
        orchestrator.shutdown()
    return int(exit_code)
