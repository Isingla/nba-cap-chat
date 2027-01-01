"""Remember that a full run passed, so the push right after it doesn't run the slow checks on the same files again.

It's saved outside the repo, for exactly these files in this repo and the private data (files not committed yet too),
this day, Python and settings. Only a run where nothing failed is saved. GitHub never uses it, nor does run.py --fresh.
"""

import hashlib
import json
import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from private import SETTING

SETTINGS = ("NBA_CAP", "PYTHON", "PYTEST", "RUFF", "TZ", "UV_")  # a setting that starts like this can change an answer


def today() -> str:
    """Here and in New York, whose day the command line uses."""
    return f"{date.today()} {datetime.now(ZoneInfo('America/New_York')).date()}"


def files(folder: Path) -> list[Path]:
    """Every file .gitignore doesn't name, so also the ones only this computer ignores, which files.py leaves out."""
    asked = ["git", "ls-files", "-co", "--exclude-per-directory=.gitignore", "-z"]
    names = subprocess.run(asked, cwd=folder, capture_output=True, text=True, check=True).stdout.split("\0")
    return [path for name in sorted(set(names)) if name and (path := folder / name).is_file()]


def python(root: Path) -> list[str]:
    """This Python, and the one uv made for the checks, with every package in it. uv's can be another version."""
    config = root / ".venv" / "pyvenv.cfg"
    packages = (path.as_posix() for path in (root / ".venv").glob("lib/*/site-packages/*.dist-info"))
    return [sys.version, config.read_text() if config.is_file() else "", *sorted(packages)]


def key(root: Path) -> str | None:
    """A code for everything the checks read. None if we can't be sure of that, and then nothing is remembered."""
    data = os.environ.get(SETTING)
    folders = [root, *([Path(data).resolve()] if data else [])]
    if os.environ.get("CI") or not all((folder / ".git").exists() for folder in folders):
        return None
    settings = {name: value for name, value in os.environ.items() if name.startswith(SETTINGS)}
    code = hashlib.sha256(json.dumps([today(), python(root), sorted(settings.items())]).encode())
    for folder in folders:
        for path in files(folder):
            content = hashlib.sha256(path.read_bytes()).hexdigest()
            runs = os.access(path, os.X_OK)
            changed = path.stat().st_ctime_ns  # so a file changed during a run and then put back counts as a change
            name = path.relative_to(folder).as_posix()
            code.update(json.dumps([str(folder), name, runs, changed, content]).encode())
    return code.hexdigest()


def _file(root: Path) -> Path:
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return cache / "askgm-checks" / f"{hashlib.sha256(str(root).encode()).hexdigest()[:16]}.json"


def recall(root: Path, now: str | None) -> dict[str, str]:
    """What each check printed when it passed on these files, by its id."""
    try:
        saved = json.loads(_file(root).read_text())
        return saved["passed"] if now and saved["key"] == now else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def forget(root: Path) -> None:
    """Done before a run, so one that fails or is stopped leaves no earlier pass behind."""
    _file(root).unlink(missing_ok=True)


def remember(root: Path, now: str | None, outputs: dict[str, str]) -> None:
    """Save them, unless a file changed while the checks ran."""
    if now and key(root) == now:
        path = _file(root)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"key": now, "passed": outputs}))
