"""Requirement ID checks for spec-lint."""

from __future__ import annotations

from spec_lint.models import Finding
from spec_lint.rules.patterns import _ANCHOR_RE, _BAD_REQ_ID_RE, _REQ_DEF_LINE_RE, _REQ_ID_RE
from spec_lint.rules.structure import _check_ac_section


def _check_req_def_line(
    line: str,
    idx: int,
    file_path: str,
    defined_ids: dict[str, int],
) -> list[Finding]:
    findings: list[Finding] = []
    def_match = _REQ_DEF_LINE_RE.match(line)
    if not def_match:
        return findings
    req_id = def_match.group(1)
    if req_id in defined_ids:
        findings.append(
            Finding(
                file_path=file_path,
                line=idx,
                col=1,
                rule="SPEC003",
                severity="error",
                message=(
                    f"Duplicate requirement ID {req_id} "
                    f"(first defined on line {defined_ids[req_id]})"
                ),
            )
        )
    else:
        defined_ids[req_id] = idx

    line_without_id = _REQ_ID_RE.sub("", line, count=1)
    if not _ANCHOR_RE.search(line_without_id):
        findings.append(
            Finding(
                file_path=file_path,
                line=idx,
                col=1,
                rule="SPEC004",
                severity="error",
                message=(
                    f"Requirement {req_id} lacks a concrete anchor "
                    "(digit, backticked token, slash path, or unit)"
                ),
            )
        )
    return findings


def _check_requirements(
    lines: list[str],
    masked: list[bool],
    file_path: str,
    ac_span: tuple[int, int] | None,
) -> list[Finding]:
    findings: list[Finding] = []
    all_req_ids: list[str] = []
    defined_ids: dict[str, int] = {}

    for idx, line in enumerate(lines, start=1):
        if masked[idx - 1]:
            continue
        all_req_ids.extend(_REQ_ID_RE.findall(line))

        findings.extend(
            Finding(
                file_path=file_path,
                line=idx,
                col=bad.start() + 1,
                rule="SPEC003",
                severity="error",
                message=f"Malformed requirement ID '{bad.group(0)}'; expected REQ-NNN",
            )
            for bad in _BAD_REQ_ID_RE.finditer(line)
        )

        findings.extend(_check_req_def_line(line, idx, file_path, defined_ids))

    if not all_req_ids:
        findings.append(
            Finding(
                file_path=file_path,
                line=1,
                col=1,
                rule="SPEC002",
                severity="error",
                message="No stable requirement IDs (REQ-NNN) found",
            )
        )

    if ac_span is not None:
        findings.extend(_check_ac_section(lines, masked, file_path, ac_span))

    return findings
