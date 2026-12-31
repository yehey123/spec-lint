"""Data models for spec-lint findings."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Finding:
    """Single lint diagnostic emitted by spec-lint."""

    file_path: str
    line: int
    col: int
    rule: str
    severity: str
    message: str
