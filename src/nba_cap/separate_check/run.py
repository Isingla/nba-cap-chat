"""Save the separate check's answers, and compare saved answers with the daily job's. Two steps on purpose.

The first step is given the starting point and the sites. It can't be given the job's folder. The second step reads
answers that are already saved. Both only write in the folder they're given, one folder for each time.
"""

import hashlib
import json
import subprocess
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from pathlib import Path

from . import SHARED, gather
from .compare import NOTHING, Job, compare
from .plain import Files
from .sites import NEW_YORK
from .work import work_out

ANSWERS, SOURCES, COMPARED = "answers.json", "sources.json", "compared.json"
CODE = Path(__file__).resolve().parents[3]


def version(code: Path = CODE) -> str:
    """Which saved version of this code runs. "changed" after it means that a file isn't what was saved."""

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=code, check=True, capture_output=True, text=True).stdout.strip()

    try:
        return git("rev-parse", "HEAD") + (" changed" if git("status", "--porcelain") else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def check(
    folder: Path, start: Files, now: datetime, read: Callable[[str], str], teams: Mapping[str, Mapping[str, str]]
) -> Path:
    """Read the sources, work everything out and save it. Gives back the folder of this time."""
    size, earlier, today = 0, {}, now.astimezone(NEW_YORK).date().isoformat()
    for path in folder.glob(f"*/*/{SOURCES}"):
        try:
            before = json.loads(path.read_text(encoding="utf-8"))
            size = max(size, before["log_size"])
            earlier |= before.get("earlier", {})
        except (ValueError, KeyError):  # a run that was stopped while it saved
            continue
    return keep(folder, start, now, gather.read_all(today, start, read, teams, log_size=size, earlier=earlier))


def keep(folder: Path, start: Files, now: datetime, found: dict) -> Path:
    """Work everything out from sources that were read, and save both."""
    answers, when = work_out(start, found), now.astimezone(NEW_YORK)
    while (mine := folder / when.date().isoformat() / when.strftime("%H%M%S")).exists():  # never over an earlier one
        when += timedelta(seconds=1)
    mine.mkdir(parents=True)
    _save(mine / SOURCES, found)
    about = {
        "saved_at": now.isoformat(timespec="seconds"),
        "code": version(),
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
    asked: list[str] = []
    log, day = "", ""
    for report in sorted((folder / "saved-days").glob("*/*/report.json")):
        asked = json.loads(report.read_text(encoding="utf-8"))["needs_owner"]  # it asks again in every run
        day, raw = report.parts[-3], report.with_name("nba-log.json")
        log = raw.read_text(encoding="utf-8") if raw.is_file() else ""
        if not log.lstrip().startswith("["):  # an error page that it saved and didn't use
            log = ""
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
    newer = _newer(answers, job)
    sources = json.loads((mine / SOURCES).read_text(encoding="utf-8"))
    found |= NOTHING | {"why": newer} if newer else compare(answers, start, job, sources)
    _save(mine / COMPARED, found)
    return found


def _newer(answers: dict, job: Job) -> list[str]:
    """Why one of the two can have seen something the other hasn't: another day, or a log with more moves."""
    mine = datetime.fromisoformat(answers["saved_at"]).astimezone(NEW_YORK).date().isoformat()
    if job.day and job.day != mine:
        return [f"the job ran on {job.day}, and the check on {mine}. Run both on one day"]
    if not job.log or answers["moves"] is None:
        return []
    lines = [row for row in json.loads(job.log) if row["TRANSACTION_DATE"][:10] >= answers["start"]]
    late = {row["GroupSort"] for row in lines} - {move["id"] for move in answers["moves"]}
    return [
        f"the job has read {one} in the log, and the check read it before that. Check again" for one in sorted(late)
    ]


def _save(path: Path, data: dict) -> None:
    whole = path.with_suffix(".part")
    whole.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    whole.replace(path)
