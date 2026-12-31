"""File collection, git diff filter, reporters, and the check command for spec-lint."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from spec_lint.cli.constants import _EXCLUDE, MARKER_NAME, SPEC_FILENAME
from spec_lint.models import Finding
from spec_lint.rules import check_file


def _add_marked_root(
    root_dir: Path,
    seen_roots: set[Path],
    files: set[Path],
    missing_findings: list[Finding],
) -> None:
    if root_dir in seen_roots:
        return
    seen_roots.add(root_dir)
    req = root_dir / SPEC_FILENAME
    if req.is_file():
        files.add(req.resolve())
        return
    missing_findings.append(
        Finding(
            file_path=str(req),
            line=1,
            col=1,
            rule="SPEC008",
            severity="error",
            message=f"Missing {SPEC_FILENAME} in .spec-lint project root",
        )
    )


def _collect_targets(targets: list[Path]) -> tuple[list[Path], list[Finding]]:
    files: set[Path] = set()
    missing_findings: list[Finding] = []
    seen_roots: set[Path] = set()

    for target in targets:
        resolved = target.resolve()
        if not resolved.exists():
            continue
        if resolved.is_file():
            if resolved.suffix.lower() == ".md":
                files.add(resolved)
            continue

        if (resolved / MARKER_NAME).exists():
            _add_marked_root(resolved, seen_roots, files, missing_findings)

        for marker in resolved.rglob(MARKER_NAME):
            if not (set(marker.relative_to(resolved).parts) & _EXCLUDE):
                _add_marked_root(marker.parent.resolve(), seen_roots, files, missing_findings)

    return sorted(files), missing_findings


def _changed_files_from_git(repo_root: Path, ref: str) -> set[Path]:
    proc = subprocess.run(
        ["git", "diff", "--name-only", ref, "--diff-filter=ACMR"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"git diff failed for {ref}")
    changed: set[Path] = set()
    for line in proc.stdout.splitlines():
        rel = line.strip()
        if rel:
            changed.add((repo_root / rel).resolve())
    return changed


def _rel(path_str: str, root: Path) -> str:
    p = Path(path_str)
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def _format_findings(findings: list[Finding], root: Path, fmt: str) -> str:
    if fmt == "json":
        payload = [
            {
                "file": _rel(f.file_path, root),
                "line": f.line,
                "col": f.col,
                "rule": f.rule,
                "severity": f.severity,
                "message": f.message,
            }
            for f in findings
        ]
        return json.dumps(payload, indent=2)

    if fmt == "github":
        rows: list[str] = []
        for f in findings:
            msg = f.message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            rows.append(
                f"::{f.severity} file={_rel(f.file_path, root)},"
                f"line={f.line},col={f.col},title={f.rule}::{msg}"
            )
        return "\n".join(rows)

    lines = [
        f"{_rel(f.file_path, root)}:{f.line}:{f.col} "
        f"[{'ERROR' if f.severity == 'error' else 'WARN'}] {f.rule} {f.message}"
        for f in findings
    ]
    n_err = sum(1 for f in findings if f.severity == "error")
    n_warn = sum(1 for f in findings if f.severity == "warning")
    lines.append(f"spec-lint: {n_err} errors, {n_warn} warnings")
    return "\n".join(lines)


def _run_check(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    raw_paths = [Path(p) for p in args.paths] if args.paths else [root]
    targets = [p if p.is_absolute() else (root / p) for p in raw_paths]
    files, findings = _collect_targets(targets)

    if args.diff_ref:
        try:
            changed = _changed_files_from_git(root, args.diff_ref)
        except RuntimeError as exc:
            print(f"spec-lint git diff error: {exc}", file=sys.stderr)
            return 2
        files = [f for f in files if f in changed]

    for file_path in files:
        findings.extend(check_file(file_path))

    if findings or args.format in {"json", "text"}:
        output = _format_findings(findings, root, args.format)
        if output:
            print(output)

    return 1 if any(f.severity == "error" for f in findings) else 0
