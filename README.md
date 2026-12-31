# spec-lint

Zero-dependency specification linter and pre-code edit guard for `REQUIREMENTS.md`.

## Rules

- `SPEC001`: Required 8 headings (`Goals`, `Non-Goals`, `Hosting`/`Domain`, `Architecture`, `Content Inventory`, `Privacy`, `Lint Gates`, `Acceptance Criteria`).
- `SPEC002`: At least one `REQ-NNN` requirement ID defined.
- `SPEC003`: No duplicate `REQ-NNN` definitions and no malformed `REQ-1` or `REQ-12` IDs.
- `SPEC004`: Concrete verifiable anchors on `REQ-NNN` items and in `Acceptance Criteria`.
- `SPEC005`: Zero standalone `TBD`, `TODO`, `FIXME`, `XXX`, or `???` outside code spans.
- `SPEC006`: Zero unresolved decision locks (`OPEN QUESTION`, `UNDECIDED`, `PENDING LOCK`, `[ ] D1`..`[ ] D9`).
- `SPEC007`: Vague quality adjectives require a numeric threshold, unit, or backticked identifier on the same line.
- `SPEC008`: Minimum 15 non-blank lines, zero curly quotes, and zero decorative heading emojis.
- `SUPP001`: Malformed `<!-- spec-lint: ignore[RULE] -- reason -->` suppression comment.

## Usage

```bash
spec-lint check .
spec-lint hook --event pre --target agy
```
