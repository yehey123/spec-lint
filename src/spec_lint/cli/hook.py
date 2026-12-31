"""Pre and post edit guard hook logic for spec-lint. Returns results; prints nothing."""

from __future__ import annotations

import importlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from spec_lint.cli.constants import _MAX_HOOK_LINES, _SOURCE_EXTENSIONS, MARKER_NAME, SPEC_FILENAME
from spec_lint.rules import check_file


def _find_marker(path: Path) -> Path | None:
    current = path.resolve()
    if current.is_file():
        current = current.parent
    for parent in (current, *current.parents):
        if (parent / MARKER_NAME).exists():
            return parent
    return None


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


@dataclass(frozen=True)
class HookResult:
    """Exit code plus the text the hook caller must print."""

    exit_code: int
    stdout: str = ""
    stderr: str = ""


def _emit_hook_allow(target: str) -> HookResult:
    if target == "agy":
        return HookResult(0, stdout="{}")
    return HookResult(0)


def _emit_hook_block(target: str, event: str, messages: list[str]) -> HookResult:
    summary = "spec-lint guard:\n" + "\n".join(messages)
    if target == "agy":
        if event == "pre":
            return HookResult(0, stdout=json.dumps({"decision": "deny", "reason": summary}))
        return HookResult(0, stdout=json.dumps({"overwriteResult": summary}))
    return HookResult(2, stderr=summary)


def _parse_hook_payload() -> dict[str, Any] | None:
    raw = sys.stdin.read().strip()
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _run_hook(requested_target: str, requested_event: str) -> HookResult:
    fallback_target = "agy" if requested_target == "agy" else "claude"
    payload = _parse_hook_payload()
    if payload is None:
        return _emit_hook_allow(fallback_target)

    target = _detect_target(payload, requested_target)
    event = _detect_event(payload, requested_event)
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
