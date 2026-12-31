"""Fail if STATUS.md and the notes beside it can't do their job: tell a new session where things stand.

Each piece of work writes its own note in NOTES, so two of them never edit the same lines. Every session loads that
folder by itself, because it is inside .claude/rules/. A later pull request folds the notes into STATUS.md.
"""

import re
import sys
from datetime import date, timedelta
from pathlib import Path

from files import ROOT, public_files

SECTIONS = ["## Order of work", "## Done", "## Next", "## Waiting on Ishaan"]
MAX_STATUS_LINES = 100
MAX_LOADED_LINES = 200  # CLAUDE.md plus STATUS.md. The notes come on top, with their own limits below
NOTES = ".claude/rules/status"
MAX_NOTE_LINES = 15
MAX_NOTES = 20  # docs/WORKFLOW.md says to fold them in at 8, so this only stops a pile nobody looked at


def current_step(root: Path = ROOT) -> int:
    match = re.search(r"^\*\*Current step: (\d+)\*\*", (root / "STATUS.md").read_text(), re.MULTILINE)
    if not match:
        raise ValueError("STATUS.md needs a line like **Current step: 1**")
    return int(match.group(1))


def has_date(text: str) -> bool:
    updated = re.search(r"^Updated: (\d{4}-\d{2}-\d{2})$", text, re.MULTILINE)
    try:
        day = date.fromisoformat(updated.group(1) if updated else "")
    except ValueError:
        return False
    return day <= date.today() + timedelta(days=1)  # it can be tomorrow already where it was written


def note_problems(root: Path) -> list[str]:
    paths = [p for p in public_files(root) if root / NOTES in p.parents]
    found = []
    for path in paths:
        name = path.relative_to(root)
        if path.suffix != ".md":
            found.append(f"{name} isn't a .md file, so no session would load it")
            continue
        text = path.read_text()
        if text.startswith("---"):
            found.append(f"{name} starts with settings, which can stop it from loading. Start with a title")
        if not has_date(text):
            found.append(f"{name} needs a line like Updated: 2026-12-26, not in the future")
        if len(text.splitlines()) > MAX_NOTE_LINES:
            found.append(f"{name} is over {MAX_NOTE_LINES} lines. Cut it")
        if "**Current step:" in text:
            found.append(f"{name} gives a current step. Only STATUS.md does")
    if len(paths) > MAX_NOTES:
        found.append(f"{len(paths)} notes in {NOTES}. Fold them into STATUS.md, as docs/WORKFLOW.md says")
    return found


def problems(root: Path = ROOT) -> list[str]:
    status_path, claude_path = root / "STATUS.md", root / "CLAUDE.md"
    if not status_path.exists():
        return ["STATUS.md is missing"]
    status, claude = status_path.read_text(), claude_path.read_text()
    found = [f"STATUS.md has no '{s}' section" for s in SECTIONS if s not in status]
    try:
        current_step(root)
    except ValueError as error:
        found.append(str(error))
    if not has_date(status):
        found.append("STATUS.md needs a line like Updated: 2026-12-26")
    if not re.search(r"^@STATUS\.md$", claude, re.MULTILINE):
        found.append("CLAUDE.md no longer loads STATUS.md")
    lines = len(status.splitlines())
    if lines > MAX_STATUS_LINES:
        found.append(f"STATUS.md is {lines} lines. Cut it to {MAX_STATUS_LINES}")
    if lines + len(claude.splitlines()) > MAX_LOADED_LINES:
        found.append(f"CLAUDE.md and STATUS.md together are over {MAX_LOADED_LINES} lines")
    return found + note_problems(root)


if __name__ == "__main__":
    found = problems()
    print("\n".join(found))
    sys.exit(1 if found else 0)
