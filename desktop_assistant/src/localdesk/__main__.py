"""Module entrypoint: python -m localdesk."""

from __future__ import annotations

import argparse
import sys

from localdesk.app import run_app


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="localdesk",
        description="LocalDesk Assistant — local-first Windows 11 AI computer-control assistant.",
    )
    parser.add_argument(
        "--platform",
        choices=("auto", "windows", "mock"),
        default=None,
        help="Override platform adapter mode (use 'mock' for safe dry-run testing).",
    )
    parser.add_argument(
        "--headless-check",
        action="store_true",
        help="Initialize orchestrator, DB, and health checks without opening the GUI, then exit.",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--background",
        action="store_true",
        help="Start hidden in the background with the floating on-screen icon visible.",
    )
    mode_group.add_argument(
        "--dashboard",
        action="store_true",
        help="Open the full dashboard window on launch (floating icon stays available).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    bg_override: bool | None = None
    if args.background:
        bg_override = True
    elif args.dashboard:
        bg_override = False
    return run_app(
        platform_override=args.platform,
        headless_check=args.headless_check,
        start_in_background=bg_override,
    )


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
