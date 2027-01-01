"""Save the separate check's answers, and compare saved answers with the daily job's. Two steps on purpose.

The first step is given the starting point and the sites. It can't be given the job's folder. The second step reads
answers that are already saved. Both only write in the folder they're given, one folder for each time.
"""

import hashlib
import json
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path

from . import SHARED, gather
from .compare import Job, compare
from .plain import Files
from .sites import NEW_YORK
from .work import work_out

ANSWERS, SOURCES, COMPARED = "answers.json", "sources.json", "compared.json"


def check(
    folder: Path,
    start: Files,
    now: datetime,
    read: Callable[[str], str],
    teams: Mapping[str, Mapping[str, str]],
    stories_since: str = "",
) -> Path:
    """Read the sources, work everything out and save it. Gives back the folder of this time."""
    local = now.astimezone(NEW_YORK)
    last = max(
        (json.loads(path.read_text(encoding="utf-8"))["log_size"] for path in folder.glob(f"*/*/{SOURCES}")), default=0
    )
    found = gather.read_all(local.date().isoformat(), start, read, teams, log_size=last, stories_since=stories_since)
    answers = work_out(start, found)
    mine = folder / local.date().isoformat() / local.strftime("%H%M%S")
    mine.mkdir(parents=True)  # never over an earlier one
    _save(mine / SOURCES, found)
    about = {
        "saved_at": now.isoformat(timespec="seconds"),
        "season": found["season"],
        "shared_with_the_job": list(SHARED),
    }
    _save(mine / ANSWERS, about | {"not_read": found["not_read"]} | answers)
    return mine


def newest(folder: Path) -> Path | None:
    return max((path.parent for path in folder.glob(f"*/*/{ANSWERS}")), default=None)


def job_in(folder: Path) -> Job:
    """What the daily job has in its folder: its files, its records, and its last run."""
    files = {
        path.name: path.read_text(encoding="utf-8") for path in folder.iterdir() if path.suffix in (".csv", ".json")
    }
    recorded = {}
    for path in sorted((folder / "moves").glob("*.json")):
        for move in json.loads(path.read_text(encoding="utf-8"))["moves"]:
            recorded |= dict.fromkeys(move.get("log", []), path.stem)
    asked: dict[str, None] = {}
    log, day = "", ""
    for report in sorted((folder / "saved-days").glob("*/*/report.json")):
        asked |= dict.fromkeys(json.loads(report.read_text(encoding="utf-8"))["needs_owner"])
        day, raw = report.parts[-3], report.with_name("nba-log.json")
        log = raw.read_text(encoding="utf-8") if raw.is_file() else ""
    return Job(files, recorded, tuple(asked), log, day)


def compare_saved(mine: Path, start: Files, job: Job, now: datetime) -> dict:
    """Compare saved answers, and save how it came out next to them with which answers they were."""
    text = (mine / ANSWERS).read_text(encoding="utf-8")
    answers = json.loads(text)
    if now < datetime.fromisoformat(answers["saved_at"]):
        raise ValueError("these answers were saved after this comparison")
    about = {"compared_at": now.isoformat(timespec="seconds"), "answers_saved_at": answers["saved_at"]}
    about |= {"answers": hashlib.sha256(text.encode()).hexdigest(), "job_ran_on": job.day}
    found = about | {"shared_with_the_job": answers["shared_with_the_job"], "not_read": answers["not_read"]}
    found |= compare(answers, start, job)
    _save(mine / COMPARED, found)
    return found


def _save(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
