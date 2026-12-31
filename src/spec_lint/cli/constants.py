"""Constants shared by the spec-lint command line modules."""

from __future__ import annotations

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
