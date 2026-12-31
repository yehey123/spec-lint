"""Argument parser for spec-lint and the command line entry point that prints output."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from spec_lint.cli.check import _run_check
from spec_lint.cli.hook import _run_hook


def _dispatch_hook(args: argparse.Namespace) -> int:
    result = _run_hook(args.target, args.event)
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    return result.exit_code


def build_parser() -> argparse.ArgumentParser:
    """Construct the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="spec-lint",
        description="Zero-dependency specification linter and pre-code edit guard",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check_p = sub.add_parser("check", help="Lint REQUIREMENTS.md specification files")
    check_p.add_argument("paths", nargs="*", help="Files or directories to lint")
    check_p.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root")
    check_p.add_argument("--diff", dest="diff_ref", help="Only lint files changed since git ref")
    check_p.add_argument(
        "--format",
        choices=("text", "json", "github"),
        default="text",
        help="Output format",
    )
    check_p.set_defaults(func=_run_check)

    hook_p = sub.add_parser("hook", help="PreToolUse/PostToolUse edit guard hook")
    hook_p.add_argument(
        "--event",
        choices=("auto", "pre", "post"),
        default="auto",
        help="Hook lifecycle event",
    )
    hook_p.add_argument(
        "--target",
        choices=("auto", "claude", "agy"),
        default="auto",
        help="Hook host format",
    )
    hook_p.set_defaults(func=_dispatch_hook)

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)
    func = args.func
    return int(func(args))
