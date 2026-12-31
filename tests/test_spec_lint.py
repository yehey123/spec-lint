"""Unit tests for spec-lint rules, suppressions, CLI check, and edit guard hook."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from spec_lint.cli import main
from spec_lint.models import Finding
from spec_lint.rules import check_text

_VALID_SPEC = """# Project Requirements

## Goals
- REQ-001: Serve static site under 200ms p95 from `/index.html`.

## Non-Goals
- No server-side user accounts or database.

## Hosting & Domain
- Hosted on Cloudflare Pages at `$0` tier.

## Architecture
- Static Astro build outputting to `dist/`.

## Content Inventory
- `/` landing page and `/about` page.

## Privacy
- Zero analytics cookies and zero third-party trackers.

## Lint Gates
- `web-lint check .` and `prose-lint check README.md`.

## Acceptance Criteria
- `curl -s -o /dev/null -w "%{http_code}" https://example.com` returns 200.
"""


def _rules(findings: Sequence[Finding]) -> set[str]:
    return {getattr(f, "rule", "") for f in findings}


def test_valid_spec_passes() -> None:
    assert check_text(_VALID_SPEC, "REQUIREMENTS.md") == []


def test_spec001_missing_headings_and_goals_vs_nongoals() -> None:
    text = "## Non-Goals\n- Nothing\n" + "\n".join(f"- line {i}" for i in range(15))
    findings = check_text(text, "REQUIREMENTS.md")
    msgs = [f.message for f in findings if f.rule == "SPEC001"]
    assert any("Goals" in m for m in msgs)
    assert any("Acceptance Criteria" in m for m in msgs)


def test_spec002_missing_req_id() -> None:
    text = _VALID_SPEC.replace("REQ-001", "Item 1")
    assert "SPEC002" in _rules(check_text(text, "REQUIREMENTS.md"))


def test_spec003_duplicate_and_malformed_req_id() -> None:
    text = _VALID_SPEC + "\n- REQ-001: Duplicate `foo`.\n- REQ-12: Bad ID `bar`.\n"
    spec003 = [f for f in check_text(text, "REQUIREMENTS.md") if f.rule == "SPEC003"]
    assert len(spec003) == 2


def test_spec004_missing_anchors() -> None:
    text = _VALID_SPEC.replace(
        "Serve static site under 200ms p95 from `/index.html`.", "Serve site."
    )
    text = text.replace(
        '`curl -s -o /dev/null -w "%{http_code}" https://example.com` returns 200.',
        "Site works properly.",
    )
    spec004 = [f for f in check_text(text, "REQUIREMENTS.md") if f.rule == "SPEC004"]
    assert len(spec004) == 2


def test_spec005_placeholders_and_fenced_masking() -> None:
    text = _VALID_SPEC + "\n- Fix TBD later.\n```md\nTODO inside fence\n```\n- `TODO` inline.\n"
    spec005 = [f for f in check_text(text, "REQUIREMENTS.md") if f.rule == "SPEC005"]
    assert len(spec005) == 1


def test_spec006_decision_locks() -> None:
    text = _VALID_SPEC + "\n- [ ] D1: OPEN QUESTION on CDN.\n"
    assert "SPEC006" in _rules(check_text(text, "REQUIREMENTS.md"))


def test_spec007_vague_adjectives() -> None:
    text = _VALID_SPEC + "\n- The UI must be fast and modern.\n"
    assert "SPEC007" in _rules(check_text(text, "REQUIREMENTS.md"))

    ok_text = _VALID_SPEC + "\n- The UI must be fast with `< 100ms` latency.\n"
    assert "SPEC007" not in _rules(check_text(ok_text, "REQUIREMENTS.md"))


def test_spec008_short_curly_and_emoji_heading() -> None:
    text = _VALID_SPEC + "\n## \U0001f680 Launch\n- \u201cHello\u201d\n"
    assert "SPEC008" in _rules(check_text(text, "REQUIREMENTS.md"))
    assert "SPEC008" in _rules(check_text("# Short\n- REQ-001 `a`\n", "REQUIREMENTS.md"))


def test_suppression_valid_and_malformed() -> None:
    suppressed_text = (
        _VALID_SPEC + "\n<!-- spec-lint: ignore[SPEC005] -- tracked in issue 42 -->\n- TBD item.\n"
    )
    assert "SPEC005" not in _rules(check_text(suppressed_text, "REQUIREMENTS.md"))

    bad_supp = _VALID_SPEC + "\n<!-- spec-lint: ignore SPEC005 -->\n"
    assert "SUPP001" in _rules(check_text(bad_supp, "REQUIREMENTS.md"))


def test_cli_check_missing_requirements_in_marked_dir(tmp_path: Path) -> None:
    (tmp_path / ".spec-lint").write_text("", encoding="utf-8")
    rc = main(["check", str(tmp_path), "--format", "json"])
    assert rc == 1


def test_hook_pre_and_post_agy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".spec-lint").write_text("", encoding="utf-8")
    req = tmp_path / "REQUIREMENTS.md"
    src = tmp_path / "app.ts"

    payload_src = json.dumps({"tool_input": {"Path": str(src)}})
    monkeypatch.setattr("sys.stdin", io.StringIO(payload_src))
    assert main(["hook", "--event", "pre", "--target", "agy"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["decision"] == "deny"

    payload_req = json.dumps({"tool_input": {"Path": str(req)}})
    monkeypatch.setattr("sys.stdin", io.StringIO(payload_req))
    assert main(["hook", "--event", "pre", "--target", "agy"]) == 0
    assert json.loads(capsys.readouterr().out) == {}

    req.write_text(_VALID_SPEC, encoding="utf-8")
    monkeypatch.setattr("sys.stdin", io.StringIO(payload_src))
    assert main(["hook", "--event", "pre", "--target", "agy"]) == 0
    assert json.loads(capsys.readouterr().out) == {}


def test_hook_claude_blocks_on_bad_spec(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".spec-lint").write_text("", encoding="utf-8")
    req = tmp_path / "REQUIREMENTS.md"
    req.write_text("# Incomplete\n", encoding="utf-8")
    payload = json.dumps({"tool_input": {"file_path": str(req)}})
    monkeypatch.setattr("sys.stdin", io.StringIO(payload))
    assert main(["hook", "--event", "post", "--target", "claude"]) == 2


def test_module_entry_points_print_help(tmp_path: Path) -> None:
    env = {
        "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
        "PATH": os.environ["PATH"],
    }
    for argv in (
        ["-m", "spec_lint.cli", "check", "--help"],
        ["-m", "spec_lint", "check", "--help"],
    ):
        proc = subprocess.run(
            [sys.executable, *argv],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        assert "usage: spec-lint check" in proc.stdout
