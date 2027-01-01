"""Fail if a file that would be public holds a key, a private word or paid data."""

import re
import sys
from pathlib import Path

from files import ROOT, public_files

PATTERNS = {
    "Anthropic key": r"sk-ant-[A-Za-z0-9_-]{16,}",
    "OpenAI-style key": r"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}",
    "GitHub token": r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})",
    "AWS key": r"\bAKIA[0-9A-Z]{16}\b",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "database password": r"\b(?:postgres(?:ql)?|mysql)://[^\s:/@]+:[^\s@]+@",
    "key in code": r"(?i)\b(?:api[_-]?key|secret|token|password)\b[\"']?\s*[:=]\s*[\"'][A-Za-z0-9_\-/+]{20,}[\"']",
    "home folder path": r"/Users/[A-Za-z0-9._-]+/",
}
PAID_DATA = re.compile(r"epm.*\.(?:json|csv|parquet|xlsx)$", re.IGNORECASE)


def private_words(root: Path) -> list[str]:
    """Words only this Mac knows. The list itself is never committed."""
    path = root / ".private-words"
    if not path.exists():
        return []
    return [w.strip() for w in path.read_text().splitlines() if w.strip() and not w.startswith("#")]


def checks_for(words: list[str]) -> list[tuple[str, re.Pattern]]:
    """What to look for. A word counts next to an underscore too, as in old_name_2."""
    checks = [(name, re.compile(p)) for name, p in PATTERNS.items()]
    if words:
        any_word = "|".join(re.escape(w) for w in words)
        checks.append(("private word", re.compile(rf"(?i)(?<![^\W_])(?:{any_word})(?![^\W_])")))
    return checks


def find_leaks(root: Path = ROOT) -> list[str]:
    checks = checks_for(private_words(root))
    leaks = []
    for path in public_files(root):
        rel = path.relative_to(root)
        if PAID_DATA.search(path.name):
            leaks.append(f"{rel}: looks like a paid EPM data file")
        text = path.read_bytes().decode("utf-8", errors="ignore")
        for number, line in enumerate(text.splitlines(), 1):
            # Name the problem without printing the secret.
            leaks += [f"{rel}:{number}: {name}" for name, pattern in checks if pattern.search(line)]
    return leaks


if __name__ == "__main__":
    leaks = find_leaks()
    print("\n".join(leaks))
    if not private_words(ROOT):
        print("note: no .private-words file here, so private words were not checked")
    sys.exit(1 if leaks else 0)
