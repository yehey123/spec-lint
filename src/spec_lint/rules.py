"""Specification lint rules SPEC001 through SPEC008."""

from __future__ import annotations

import re
from pathlib import Path

from spec_lint.models import Finding
from spec_lint.suppression import is_suppressed, parse_suppressions

_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_HEADING_RE = re.compile(r"^\s{0,3}(#{1,3})\s+(.+?)\s*$")
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")

_REQ_ID_RE = re.compile(r"\bREQ-\d{3}\b")
_BAD_REQ_ID_RE = re.compile(r"\bREQ-\d{1,2}\b(?!\d)")
_REQ_DEF_LINE_RE = re.compile(
    r"^\s*(?:[-*+]\s+|\d+\.\s+|#{1,6}\s+|\|\s*)(?:\*\*|`)?(REQ-\d{3})(?:\*\*|`)?\b"
)

_ANCHOR_RE = re.compile(r"(?:\d|`[^`\n]+`|/\S+|%|px\b|KB\b|MB\b|ms\b|\$0\b)", re.IGNORECASE)
_AC_ANCHOR_RE = re.compile(r"(?:`[^`\n]+`|\d|/\S+|\b[1-5]\d{2}\b|\b[A-Z]{2,8}\d{3}\b)")

_PLACEHOLDER_RE = re.compile(r"\b(?:TBD|TODO|FIXME|XXX)\b|\?\?\?")
_LOCK_RE = re.compile(
    r"(?:\bOPEN\s+QUESTION\b|\bUNDECIDED\b|\bPENDING\s+LOCK\b|\[\s*\]\s*D[1-9]\b)",
    re.IGNORECASE,
)

_VAGUE_ADJ_RE = re.compile(
    r"\b(?:fast|lightweight|modern|seamless|scalable|minimalist|blazing|performant)\b",
    re.IGNORECASE,
)
_VAGUE_THRESHOLD_RE = re.compile(
    r"(?:\d|`[^`\n]+`|\bpx\b|\bms\b|\bKB\b|\bMB\b|\bdvh\b|\bch\b|%|\$0\b|:1\b)",
    re.IGNORECASE,
)

_CURLY_QUOTES_RE = re.compile(r"[\u201c\u201d\u2018\u2019]")
_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]")

_REQUIRED_HEADINGS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Goals", re.compile(r"\bgoals\b(?!.*\bnon[- ]goals\b)", re.IGNORECASE)),
    ("Non-Goals / Out of Scope", re.compile(r"\b(?:non[- ]goals|out of scope)\b", re.IGNORECASE)),
    ("Hosting / Domain", re.compile(r"\b(?:hosting|domain)\b", re.IGNORECASE)),
    ("Architecture", re.compile(r"\barchitecture\b", re.IGNORECASE)),
    ("Content Inventory", re.compile(r"\bcontent(?:\s+inventory)?\b", re.IGNORECASE)),
    ("Privacy", re.compile(r"\bprivacy\b", re.IGNORECASE)),
    ("Lint Gates / Quality Gates", re.compile(r"\b(?:lint|quality)\s+gates\b", re.IGNORECASE)),
    ("Acceptance Criteria", re.compile(r"\bacceptance\s+criteria\b", re.IGNORECASE)),
)


def _mask_fenced_blocks(lines: list[str]) -> list[bool]:
    masked = [False] * len(lines)
    fence_char = ""
    fence_len = 0
    for idx, line in enumerate(lines):
        match = _FENCE_RE.match(line)
        if not fence_char:
            if match:
                fence_char = match.group(1)[0]
                fence_len = len(match.group(1))
                masked[idx] = True
        else:
            masked[idx] = True
            if match and match.group(1)[0] == fence_char and len(match.group(1)) >= fence_len:
                fence_char = ""
                fence_len = 0
    return masked


def _strip_inline_code(line: str) -> str:
    return _INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), line)


def _is_non_goal_heading(text: str) -> bool:
    return bool(re.search(r"\bnon[- ]goals\b", text, re.IGNORECASE))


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
