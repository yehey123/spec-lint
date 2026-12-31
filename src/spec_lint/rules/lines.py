"""Per-line placeholder, lock, vagueness, and style checks for spec-lint."""

from __future__ import annotations

from spec_lint.models import Finding
from spec_lint.rules.patterns import (
    _CURLY_QUOTES_RE,
    _EMOJI_RE,
    _HEADING_RE,
    _LOCK_RE,
    _PLACEHOLDER_RE,
    _VAGUE_ADJ_RE,
    _VAGUE_THRESHOLD_RE,
    _strip_inline_code,
)


def _check_line_rules(line: str, idx: int, file_path: str) -> list[Finding]:
    findings: list[Finding] = []
    plain = _strip_inline_code(line)

    findings.extend(
        Finding(
            file_path=file_path,
            line=idx,
            col=match.start() + 1,
            rule="SPEC005",
            severity="error",
            message=f"Unresolved placeholder '{match.group(0)}'",
        )
        for match in _PLACEHOLDER_RE.finditer(plain)
    )

    findings.extend(
        Finding(
            file_path=file_path,
            line=idx,
            col=match.start() + 1,
            rule="SPEC006",
            severity="error",
            message=f"Unresolved decision lock '{match.group(0)}'",
        )
        for match in _LOCK_RE.finditer(plain)
    )

    vague = _VAGUE_ADJ_RE.search(plain)
    if vague and not _VAGUE_THRESHOLD_RE.search(line):
        findings.append(
            Finding(
                file_path=file_path,
                line=idx,
                col=vague.start() + 1,
                rule="SPEC007",
                severity="error",
                message=(
                    f"Vague adjective '{vague.group(0)}' requires a numeric threshold, "
                    "unit, or backticked identifier on the same line"
                ),
            )
        )

    findings.extend(_check_line_style(line, idx, file_path))
    return findings


def _check_line_style(line: str, idx: int, file_path: str) -> list[Finding]:
    findings: list[Finding] = []
    curly = _CURLY_QUOTES_RE.search(line)
    if curly:
        findings.append(
            Finding(
                file_path=file_path,
                line=idx,
                col=curly.start() + 1,
                rule="SPEC008",
                severity="error",
                message="Curly/smart quotes are not allowed; use straight ASCII quotes",
            )
        )

    if _HEADING_RE.match(line):
        emoji = _EMOJI_RE.search(line)
        if emoji:
            findings.append(
                Finding(
                    file_path=file_path,
                    line=idx,
                    col=emoji.start() + 1,
                    rule="SPEC008",
                    severity="error",
                    message="Decorative emojis are not allowed in Markdown headings",
                )
            )
    return findings
