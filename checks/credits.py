"""Fail if a commit names Claude as an author, in a credit line or anywhere in its message.

Files that need the name to work, such as CLAUDE.md, are not checked and can be named in a message.
"""

import re
import subprocess
import sys
from pathlib import Path

from files import ROOT

NAMES = re.compile(r"claude|anthropic", re.IGNORECASE)
FILES = re.compile(r"\bCLAUDE\.md\b|\.claude\b")


def find_credits(root: Path = ROOT, commits: str = "HEAD") -> list[str]:
    def git(*args) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)

    if git("rev-parse", "--is-shallow-repository").stdout.strip() != "false":
        return ["This needs the full git history. Run git fetch --unshallow"]
    log = git("log", "--format=%h%x1f%an <%ae>%x1f%cn <%ce>%x1f%B%x1e", commits)
    if log.returncode:
        return [f"Can't read the commits: {log.stderr.strip()}"]
    found = []
    for entry in filter(None, (e.strip() for e in log.stdout.split("\x1e"))):
        commit, author, committer, message = entry.split("\x1f")
        if NAMES.search(author + committer):
            found.append(f"{commit}: made as {author}. Run sh .githooks/setup.sh, then redo the commit")
        if NAMES.search(FILES.sub("", message)):
            found.append(f"{commit}: the message mentions Claude")
    return found


if __name__ == "__main__":
    found = find_credits()
    print("\n".join(found))
    sys.exit(1 if found else 0)
