"""Inline suppression comment parsing for spec-lint."""

from __future__ import annotations

import re

from spec_lint.models import Finding

_DIRECTIVE_RE = re.compile(r"<!--\s*spec-lint:\s*ignore\b(.*?)-->", re.IGNORECASE)
_VALID_BODY_RE = re.compile(r"^\s*\[\s*([^\]]+?)\s*\]\s+--\s+(\S.*)$")


def parse_suppressions(
    lines: list[str],
    file_path: str,
) -> tuple[dict[int, set[str]], list[Finding]]:
    """Parse ``<!-- spec-lint: ignore[RULE] -- reason -->`` directives."""
    suppressed: dict[int, set[str]] = {}
    findings: list[Finding] = []
    for idx, line in enumerate(lines, start=1):
        for match in _DIRECTIVE_RE.finditer(line):
            body = match.group(1)
            body_match = _VALID_BODY_RE.match(body)
            if body_match is None:
                findings.append(
                    Finding(
                        file_path=file_path,
                        line=idx,
                        col=match.start() + 1,
                        rule="SUPP001",
                        severity="error",
                        message=(
                            "Malformed spec-lint ignore directive; "
                            "expected <!-- spec-lint: ignore[RULE] -- reason -->"
                        ),
                    )
                )
                continue
            raw_rules = [r.strip().upper() for r in body_match.group(1).split(",") if r.strip()]
            if not raw_rules:
                findings.append(
                    Finding(
                        file_path=file_path,
                        line=idx,
                        col=match.start() + 1,
                        rule="SUPP001",
                        severity="error",
                        message="Empty rule list in spec-lint ignore directive",
                    )
                )
                continue
            suppressed.setdefault(idx, set()).update(raw_rules)
            suppressed.setdefault(idx + 1, set()).update(raw_rules)
    return suppressed, findings


def is_suppressed(suppressed: dict[int, set[str]], line: int, rule: str) -> bool:
    """Return True if *rule* is suppressed on *line*."""
    rules = suppressed.get(line)
    if not rules:
        return False
    return rule.upper() in rules or "*" in rules
