"""Specification lint rules SPEC001 through SPEC008."""

from __future__ import annotations

from pathlib import Path

from spec_lint.models import Finding
from spec_lint.rules.engine import _check_requirements
from spec_lint.rules.lines import _check_line_rules
from spec_lint.rules.patterns import _mask_fenced_blocks
from spec_lint.rules.structure import _check_headings
from spec_lint.suppression import is_suppressed, parse_suppressions


def check_text(text: str, file_path: str) -> list[Finding]:
    """Lint Markdown specification *text* and return sorted findings."""
    lines = text.splitlines()
    masked = _mask_fenced_blocks(lines)
    suppressed, findings = parse_suppressions(lines, file_path)

    heading_findings, ac_span = _check_headings(lines, masked, file_path)
    findings.extend(heading_findings)
    findings.extend(_check_requirements(lines, masked, file_path, ac_span))

    non_blank_count = sum(1 for line in lines if line.strip())
    if non_blank_count < 15:
        findings.append(
            Finding(
                file_path=file_path,
                line=1,
                col=1,
                rule="SPEC008",
                severity="error",
                message=f"Specification too short ({non_blank_count} non-blank lines; minimum 15)",
            )
        )

    for idx, line in enumerate(lines, start=1):
        if not masked[idx - 1]:
            findings.extend(_check_line_rules(line, idx, file_path))

    filtered = [
        f for f in findings if f.rule == "SUPP001" or not is_suppressed(suppressed, f.line, f.rule)
    ]
    return sorted(filtered, key=lambda f: (f.line, f.col, f.rule))


def check_file(path: Path) -> list[Finding]:
    """Read *path* as UTF-8 and run :func:`check_text`."""
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [
            Finding(
                file_path=str(path),
                line=1,
                col=1,
                rule="SPEC008",
                severity="error",
                message=f"Unable to read specification file: {exc}",
            )
        ]
    return check_text(content, str(path))
