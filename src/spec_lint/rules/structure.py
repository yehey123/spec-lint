"""Heading and acceptance-criteria structure checks for spec-lint."""

from __future__ import annotations

import re

from spec_lint.models import Finding
from spec_lint.rules.patterns import (
    _AC_ANCHOR_RE,
    _HEADING_RE,
    _REQUIRED_HEADINGS,
    _is_non_goal_heading,
)


def _check_headings(
    lines: list[str],
    masked: list[bool],
    file_path: str,
) -> tuple[list[Finding], tuple[int, int] | None]:
    headings: list[tuple[int, str]] = []
    for idx, line in enumerate(lines, start=1):
        if masked[idx - 1]:
            continue
        match = _HEADING_RE.match(line)
        if match:
            headings.append((idx, match.group(2)))

    findings: list[Finding] = []
    for label, pattern in _REQUIRED_HEADINGS:
        if label == "Goals":
            found = any(
                pattern.search(text) and not _is_non_goal_heading(text) for _, text in headings
            )
        else:
            found = any(pattern.search(text) for _, text in headings)
        if not found:
            findings.append(
                Finding(
                    file_path=file_path,
                    line=1,
                    col=1,
                    rule="SPEC001",
                    severity="error",
                    message=f"Missing required heading: {label}",
                )
            )

    ac_span = _find_ac_span(headings, len(lines))
    return findings, ac_span


def _find_ac_span(headings: list[tuple[int, str]], total_lines: int) -> tuple[int, int] | None:
    ac_pattern = _REQUIRED_HEADINGS[-1][1]
    for i, (line_no, text) in enumerate(headings):
        if ac_pattern.search(text):
            end_line = headings[i + 1][0] - 1 if i + 1 < len(headings) else total_lines
            return (line_no, end_line)
    return None


def _check_ac_section(
    lines: list[str],
    masked: list[bool],
    file_path: str,
    ac_span: tuple[int, int],
) -> list[Finding]:
    start, end = ac_span
    for idx in range(start + 1, end + 1):
        if masked[idx - 1]:
            continue
        stripped = lines[idx - 1].strip()
        is_item = stripped.startswith(("-", "*", "|")) or bool(re.match(r"^\d+\.", stripped))
        if is_item and _AC_ANCHOR_RE.search(stripped):
            return []
    return [
        Finding(
            file_path=file_path,
            line=start,
            col=1,
            rule="SPEC004",
            severity="error",
            message=(
                "Acceptance Criteria section needs at least one verifiable bullet or row "
                "with a command, number, path, HTTP code, or rule ID"
            ),
        )
    ]
