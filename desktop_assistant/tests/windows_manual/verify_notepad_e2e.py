"""Live Windows 11 E2E verification for: 'Open Notepad and type Hello.'

Run explicitly on the target Windows 11 laptop ONLY (never in headless CI).
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from localdesk.core.config import AppConfig, AppSettings
from localdesk.core.contracts import AppMode
from localdesk.core.orchestrator import Orchestrator


def main() -> int:
    if sys.platform != "win32":
        print("Skipped: this manual test must run on Windows 11.")
        return 0
    with tempfile.TemporaryDirectory() as td:
        cfg = AppConfig(
            app=AppSettings(platform_mode=AppMode.WINDOWS, monitoring_on_startup=False),
            data_dir=Path(td),
        )
        orch = Orchestrator(cfg)
        orch.start()
        try:
            orch.set_monitoring(True)
            report = orch.submit_command("Open Notepad and type Hello.")
            print(f"Status: {report.status.value}")
            print(f"Planner: {report.planner_source}")
            print(f"Summary: {report.summary}")
            for sr in report.step_results:
                print(
                    f"  Step {sr.step_index + 1} [{sr.action_type}] "
                    f"verified={sr.verified} {sr.evidence}"
                )
            return 0 if report.status.value == "COMPLETED" else 1
        finally:
            orch.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
