"""Fail if STATUS.md can't do its job: tell a new session where things stand."""

import re
import sys
from datetime import date
from pathlib import Path

from files import ROOT

SECTIONS = ["## Order of work", "## Done", "## Next", "## Waiting on Ishaan"]
MAX_STATUS_LINES = 100
MAX_LOADED_LINES = 200  # CLAUDE.md plus STATUS.md, both read at the start of every session


def current_step(root: Path = ROOT) -> int:
    match = re.search(r"^\*\*Current step: (\d+)\*\*", (root / "STATUS.md").read_text(), re.MULTILINE)
    if not match:
        raise ValueError("STATUS.md needs a line like **Current step: 1**")
    return int(match.group(1))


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
    updated = re.search(r"^Updated: (\d{4}-\d{2}-\d{2})$", status, re.MULTILINE)
    try:
        date.fromisoformat(updated.group(1) if updated else "")
    except ValueError:
        found.append("STATUS.md needs a line like Updated: 2026-12-26")
    if not re.search(r"^@STATUS\.md$", claude, re.MULTILINE):
        found.append("CLAUDE.md no longer loads STATUS.md")
    lines = len(status.splitlines())
    if lines > MAX_STATUS_LINES:
        found.append(f"STATUS.md is {lines} lines. Cut it to {MAX_STATUS_LINES}")
    if lines + len(claude.splitlines()) > MAX_LOADED_LINES:
        found.append(f"CLAUDE.md and STATUS.md together are over {MAX_LOADED_LINES} lines")
    return found


if __name__ == "__main__":
    found = problems()
    print("\n".join(found))
    sys.exit(1 if found else 0)
