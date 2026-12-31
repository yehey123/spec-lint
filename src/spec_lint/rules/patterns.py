"""Regex patterns and Markdown masking helpers for spec-lint rules."""

from __future__ import annotations

import re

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
