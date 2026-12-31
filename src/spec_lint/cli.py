"""CLI, file collection, reporters, and pre/post edit guard hook for spec-lint."""

from __future__ import annotations

import argparse
import importlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from spec_lint.models import Finding
from spec_lint.rules import check_file

MARKER_NAME = ".spec-lint"
SPEC_FILENAME = "REQUIREMENTS.md"
_MAX_HOOK_LINES = 30

_SOURCE_EXTENSIONS = frozenset(
    {
        ".astro",
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".css",
        ".scss",
        ".html",
        ".htm",
        ".svelte",
        ".vue",
        ".py",
        ".go",
        ".rs",
        ".dart",
    }
)

_EXCLUDE = frozenset(
    {
        ".git",
        ".claude",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".next",
        "out",
        "dist",
        "build",
        "vendor",
        ".dart_tool",
    }
)


def _find_marker(path: Path) -> Path | None:
    current = path.resolve()
    if current.is_file():
        current = current.parent
    for parent in (current, *current.parents):
        if (parent / MARKER_NAME).exists():
            return parent
    return None


def _add_marked_root(
    root_dir: Path,
    seen_roots: set[Path],
    files: set[Path],
    missing_findings: list[Finding],
) -> None:
    if root_dir in seen_roots:
        return
    seen_roots.add(root_dir)
    req = root_dir / SPEC_FILENAME
    if req.is_file():
        files.add(req.resolve())
        return
    missing_findings.append(
        Finding(
            file_path=str(req),
            line=1,
            col=1,
            rule="SPEC008",
            severity="error",
            message=f"Missing {SPEC_FILENAME} in .spec-lint project root",
        )
    )


def _collect_targets(targets: list[Path]) -> tuple[list[Path], list[Finding]]:
    files: set[Path] = set()
    missing_findings: list[Finding] = []
    seen_roots: set[Path] = set()

    for target in targets:
        resolved = target.resolve()
        if not resolved.exists():
            continue
        if resolved.is_file():
            if resolved.suffix.lower() == ".md":
                files.add(resolved)
            continue

        if (resolved / MARKER_NAME).exists():
            _add_marked_root(resolved, seen_roots, files, missing_findings)

        for marker in resolved.rglob(MARKER_NAME):
            if not (set(marker.relative_to(resolved).parts) & _EXCLUDE):
                _add_marked_root(marker.parent.resolve(), seen_roots, files, missing_findings)

    return sorted(files), missing_findings


def _changed_files_from_git(repo_root: Path, ref: str) -> set[Path]:
    proc = subprocess.run(
        ["git", "diff", "--name-only", ref, "--diff-filter=ACMR"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"git diff failed for {ref}")
    changed: set[Path] = set()
    for line in proc.stdout.splitlines():
        rel = line.strip()
        if rel:
            changed.add((repo_root / rel).resolve())
    return changed


def _rel(path_str: str, root: Path) -> str:
    p = Path(path_str)
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def _format_findings(findings: list[Finding], root: Path, fmt: str) -> str:
    if fmt == "json":
        payload = [
            {
                "file": _rel(f.file_path, root),
                "line": f.line,
                "col": f.col,
                "rule": f.rule,
                "severity": f.severity,
                "message": f.message,
            }
            for f in findings
        ]
        return json.dumps(payload, indent=2)

    if fmt == "github":
        rows: list[str] = []
        for f in findings:
            msg = f.message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            rows.append(
                f"::{f.severity} file={_rel(f.file_path, root)},"
                f"line={f.line},col={f.col},title={f.rule}::{msg}"
            )
        return "\n".join(rows)

    lines = [
        f"{_rel(f.file_path, root)}:{f.line}:{f.col} "
        f"[{'ERROR' if f.severity == 'error' else 'WARN'}] {f.rule} {f.message}"
        for f in findings
    ]
    n_err = sum(1 for f in findings if f.severity == "error")
    n_warn = sum(1 for f in findings if f.severity == "warning")
    lines.append(f"spec-lint: {n_err} errors, {n_warn} warnings")
    return "\n".join(lines)


def _run_check(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    raw_paths = [Path(p) for p in args.paths] if args.paths else [root]
    targets = [p if p.is_absolute() else (root / p) for p in raw_paths]
    files, findings = _collect_targets(targets)

    if args.diff_ref:
        try:
            changed = _changed_files_from_git(root, args.diff_ref)
        except RuntimeError as exc:
            print(f"spec-lint git diff error: {exc}", file=sys.stderr)
            return 2
        files = [f for f in files if f in changed]

    for file_path in files:
        findings.extend(check_file(file_path))

    if findings or args.format in {"json", "text"}:
        output = _format_findings(findings, root, args.format)
        if output:
            print(output)

    return 1 if any(f.severity == "error" for f in findings) else 0


def _detect_target(payload: dict[str, Any], requested: str) -> str:
    if requested != "auto":
        return requested
    tool_input = payload.get("tool_input")
    if isinstance(tool_input, dict) and "Path" in tool_input:
        return "agy"
    if "hook_event_name" in payload:
        return "agy"
    return "claude"


def _detect_event(payload: dict[str, Any], requested: str) -> str:
    if requested != "auto":
        return requested
    event_name = str(payload.get("hook_event_name", "")).lower()
    if "pre" in event_name:
        return "pre"
    return "post"


def _extract_target_path(payload: dict[str, Any]) -> Path | None:
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    raw = tool_input.get("file_path") or tool_input.get("Path")
    if not isinstance(raw, str) or not raw.strip():
        return None
    return Path(raw)


def _check_prose_lint(req_path: Path) -> list[str]:
    prose_src = Path.home() / "projects" / "prose-lint" / "src"
    if prose_src.is_dir() and str(prose_src) not in sys.path:
        sys.path.insert(0, str(prose_src))
    try:
        rules_mod = importlib.import_module("prose_lint.rules")
    except ImportError:
        return []
    check_fn = getattr(rules_mod, "check_file", None)
    if not callable(check_fn):
        return []
    prose_findings = check_fn(req_path)
    return [
        f"{req_path.name}:{getattr(f, 'line', 1)}:{getattr(f, 'col', 1)} "
        f"{getattr(f, 'rule', 'PROSE')} {getattr(f, 'message', '')}"
        for f in prose_findings
    ]


def _lint_spec_for_hook(req_path: Path) -> list[str]:
    if not req_path.is_file():
        return [f"{SPEC_FILENAME}:1:1 SPEC008 Missing {SPEC_FILENAME} in .spec-lint project root"]
    findings = check_file(req_path)
    lines = [f"{req_path.name}:{f.line}:{f.col} {f.rule} {f.message}" for f in findings]
    lines.extend(_check_prose_lint(req_path))
    return lines[:_MAX_HOOK_LINES]


def _emit_hook_allow(target: str) -> int:
    if target == "agy":
        print("{}")
    return 0


def _emit_hook_block(target: str, event: str, messages: list[str]) -> int:
    summary = "spec-lint guard:\n" + "\n".join(messages)
    if target == "agy":
        if event == "pre":
            print(json.dumps({"decision": "deny", "reason": summary}))
        else:
            print(json.dumps({"overwriteResult": summary}))
        return 0
    print(summary, file=sys.stderr)
    return 2


def _parse_hook_payload() -> dict[str, Any] | None:
    raw = sys.stdin.read().strip()
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _run_hook(args: argparse.Namespace) -> int:
    fallback_target = "agy" if args.target == "agy" else "claude"
    payload = _parse_hook_payload()
    if payload is None:
        return _emit_hook_allow(fallback_target)

    target = _detect_target(payload, args.target)
    event = _detect_event(payload, args.event)
    target_path = _extract_target_path(payload)
    if target_path is None:
        return _emit_hook_allow(target)

    project_root = _find_marker(target_path)
    if project_root is None:
        return _emit_hook_allow(target)

    req_path = (project_root / SPEC_FILENAME).resolve()
    resolved_target = target_path.resolve()

    if resolved_target == req_path:
        if event == "pre":
            return _emit_hook_allow(target)
        issues = _lint_spec_for_hook(req_path)
        if issues:
            return _emit_hook_block(target, event, issues)
        return _emit_hook_allow(target)

    if resolved_target.suffix.lower() in _SOURCE_EXTENSIONS:
        issues = _lint_spec_for_hook(req_path)
        if issues:
            return _emit_hook_block(target, event, issues)

    return _emit_hook_allow(target)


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
    hook_p.set_defaults(func=_run_hook)

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)
    func = args.func
    return int(func(args))
