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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return run_app(platform_override=args.platform, headless_check=args.headless_check)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
