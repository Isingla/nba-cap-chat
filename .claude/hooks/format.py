"""After each edit: tidy the Python file with ruff. Does nothing until the project has ruff installed."""

import json
import os
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR", ".")).resolve()
    file = Path(json.load(sys.stdin).get("tool_input", {}).get("file_path", "")).resolve()
    ruff = root / ".venv" / "bin" / "ruff"
    if file.suffix == ".py" and file.is_file() and file.is_relative_to(root) and ruff.exists():
        subprocess.run([ruff, "check", "--fix", "--quiet", file], cwd=root, capture_output=True)
        subprocess.run([ruff, "format", "--quiet", file], cwd=root, capture_output=True)
