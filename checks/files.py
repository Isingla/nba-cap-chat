"""List the files that would be public if this folder were committed."""

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", ".venv", "data", "node_modules", ".next", "__pycache__", ".pytest_cache", ".ruff_cache"}
SKIP_FILES = {".DS_Store", ".private-words", "settings.local.json", "CLAUDE.local.md", ".env"}


def public_files(root: Path = ROOT) -> list[Path]:
    if (root / ".git").exists():
        out = subprocess.run(
            ["git", "ls-files", "-co", "--exclude-standard", "-z"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        return sorted(p for name in out.split("\0") if name and (p := root / name).is_file())
    # Before the repo exists, stand in for .gitignore.
    found = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            env = name.startswith(".env.") and name != ".env.example"
            if name not in SKIP_FILES and not env:
                found.append(Path(folder) / name)
    return sorted(found)
