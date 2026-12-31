"""Run the daily job, check the result and save it as one commit. It gives back what to tell the owner.

It works in a second copy of the private repo that is thrown away, so nothing is saved unless every check passed. What
runs is the private repo's own run_day.py and check.py. docs/DATA-FORMAT.md, "Saving a run", has the settings.
"""

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

from .collect import TOLD, today
from .links import FILE as LINKS
from .message import NEEDS_YOU, WRONG, in_words
from .standings import FILE as GAMES

SETTINGS = "daily.json"
PRACTICE, APPROVAL, REAL = "practice", "approval", "real"  # the one setting: where a run is saved
WHERE = {PRACTICE: "practice copy", APPROVAL: "waits for your approval", REAL: "real data"}
MAIN, WAITING = "main", "daily-update"  # a change that waits for approval is on a branch of its own
OURS = ("saved-days/", TOLD, GAMES)  # what the job keeps for itself. It isn't a change to anyone's contract
CODE = Path(__file__).resolve().parents[2]
MINUTES = 30
LONGEST = 600  # letters of why something failed


class Failed(Exception):
    """Something that stopped the run. Nothing was saved."""


def folder(repo: Path) -> Path:
    """Where the job works, by the setting."""
    return repo / "practice" if setting(repo) == PRACTICE else repo


def setting(repo: Path) -> str:
    where = _settings(repo)["saves_to"]
    if where not in WHERE:
        raise Failed(f"saves_to in {SETTINGS} is {where!r}. It has to be one of: {', '.join(WHERE)}")
    return where


def _settings(repo: Path) -> dict[str, str]:
    try:
        found = json.loads((repo / SETTINGS).read_text(encoding="utf-8"))
        return {name: found[name] for name in ("saves_to", "name", "email")}
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise Failed(f"{SETTINGS} can't be read: {error!r}") from None


def _commit(copy: Path, title: str, text: str) -> None:
    """In the owner's name, whoever's computer this is."""
    owner = _settings(copy)
    me = ("-c", f"user.name={owner['name']}", "-c", f"user.email={owner['email']}")
    _git(copy, *me, "commit", "-q", "-m", title, "-m", text)


def daily(repo: Path, now: datetime, ask: Callable[[Path, str, str], str]) -> str | None:
    """One run from start to finish. None if there is nothing to say. ask opens a request for approval and gives its
    link."""
    day = today(now)
    try:
        for last_try in (False, True):
            with _newest(repo) as copy:
                where = setting(copy)
                if where == APPROVAL:
                    _what_was_told(copy)
                report = _report(copy)
                sections = [(title, lines) for title, lines in report["news"]]
                if not _git(copy, "status", "--porcelain"):  # only a run that stopped at once leaves nothing
                    return in_words(day, "nothing was saved", sections)
                _check(copy)
                _git(copy, "add", "-A")
                waits = where == APPROVAL and _changes_the_league(copy)
                text = in_words(day, WHERE[where], sections)
                _commit(copy, f"Daily update {day}", text.replace("**", ""))
                if waits:
                    _git(copy, "push", "--force", "origin", f"HEAD:refs/heads/{WAITING}")
                    link = ask(copy, f"Daily update {day}", text)
                    return in_words(day, WHERE[where], sections, f"Nothing is saved until you merge this: {link}")
                if _pushed(copy, last_try):
                    _nothing_waits(copy)
                    return text if sections or where == PRACTICE else None
    except Failed as error:
        return in_words(day, "nothing was saved", [(WRONG, [str(error)])])
    raise AssertionError("the last try either saves or fails")


def undo(repo: Path, day: str, now: datetime) -> str:
    """Take one day's moves out again, as a commit of its own."""
    try:
        for last_try in (False, True):
            with _newest(repo) as copy:
                gone = _run(copy, "run_day.py", "--undo", day).strip()
                _check(copy)
                _git(copy, "add", "-A")
                _commit(copy, f"Undo {day}", gone)
                if _pushed(copy, last_try):
                    return f"{day} is undone, and the job leaves these out from now on:\n{gone}"
    except Failed as error:
        return in_words(today(now), "nothing was undone", [(WRONG, [str(error)])])
    raise AssertionError("the last try either saves or fails")


def missed(repo: Path, now: datetime) -> str | None:
    """What to say if today has no saved run. It only looks at what was saved, so it works when the job doesn't."""
    day = today(now)
    try:
        _git(repo, "fetch", "-q", "origin", MAIN)
        days = _run_days(repo)
        waiting = _git(repo, "ls-remote", "origin", f"refs/heads/{WAITING}")
        if waiting:
            _git(repo, "fetch", "-q", "origin", WAITING)
            days |= _run_days(repo)
    except Failed as error:
        return in_words(day, "check for a missed run", [(WRONG, [f"The check itself didn't work. {error}"])])
    if day in days:
        return None
    last = f"The last one is from {max(days)}" if days else "There has never been one"
    said = f"No run of the daily update was saved today. {last}. If a message today said why, this is the same problem"
    return in_words(day, "missed run", [(NEEDS_YOU, [said])])


def _run_days(repo: Path) -> set[str]:
    """The days with a saved run, in what was fetched last."""
    found = set()
    names = _git(repo, "ls-tree", "-d", "--name-only", "FETCH_HEAD", "practice/saved-days/", "saved-days/")
    for name in names.splitlines():
        try:
            found.add(date.fromisoformat(name.rsplit("/", 1)[1]).isoformat())
        except ValueError:
            continue
    return found


@contextmanager
def _newest(repo: Path) -> Iterator[Path]:
    """The newest saved version, in a folder of its own that is gone afterwards."""
    _git(repo, "fetch", "-q", "origin", MAIN)
    with tempfile.TemporaryDirectory() as holder:
        copy = Path(holder) / "data"
        _git(repo, "worktree", "add", "-q", "--detach", str(copy), "FETCH_HEAD")
        try:
            yield copy
        finally:
            _git(repo, "worktree", "remove", "--force", str(copy))


def _what_was_told(copy: Path) -> None:
    """The last message went out even if its change still waits. So nothing is said twice, and the days count on. What
    the sources said is kept too, because the weekly comparison looks back at it."""
    if _git(copy, "ls-remote", "origin", f"refs/heads/{WAITING}"):
        _git(copy, "fetch", "-q", "origin", WAITING)
        for name in _git(copy, "ls-tree", "--name-only", "FETCH_HEAD", TOLD, "saved-days").split():
            _git(copy, "checkout", "-q", "FETCH_HEAD", "--", name)


def _changes_the_league(copy: Path) -> bool:
    """Is there something in this run to approve? Links alone aren't saved, because the next run makes them again."""
    changed = [name for name in _git(copy, "diff", "--cached", "--name-only", "-z").split("\0") if name]
    changed = [name for name in changed if not name.startswith(OURS)]
    if changed == [LINKS]:
        _git(copy, "checkout", "-q", "HEAD", "--", LINKS)
        return False
    return bool(changed)


def _nothing_waits(copy: Path) -> None:
    """An older change that still waits is out of date by now. GitHub closes its request once nothing is left in it."""
    if _git(copy, "ls-remote", "origin", f"refs/heads/{WAITING}"):
        _git(copy, "push", "-q", "--force", "origin", f"HEAD:refs/heads/{WAITING}")


def _pushed(copy: Path, last_try: bool) -> bool:
    """False if it has to be done again, because someone else saved something in between."""
    try:
        _git(copy, "push", "-q", "origin", f"HEAD:{MAIN}")
        return True
    except Failed as error:
        mine = _git(copy, "rev-parse", "HEAD").strip()
        _git(copy, "fetch", "-q", "origin", MAIN)
        if mine in _git(copy, "rev-list", "-20", "FETCH_HEAD").split():  # it arrived, and only the answer got lost
            return True
        if last_try:
            raise Failed(f"It couldn't be saved. {error}") from None
        return False


def _report(copy: Path) -> dict:
    """run_day.py prints its report even when something in it failed."""
    done = _python(copy, "run_day.py")
    try:
        report = json.loads(done.stdout)
        if isinstance(report["news"], list):
            return report
    except (ValueError, KeyError, TypeError):
        pass
    raise Failed(f"The job stopped before it was done. {_end(done)}")


def _check(copy: Path) -> None:
    done = _python(copy, "check.py")
    if done.returncode:
        said = [line for line in (done.stdout + done.stderr).splitlines() if not line.startswith("PASS")]
        failed = [line.removeprefix("FAIL").strip() for line in said if line.startswith("FAIL")]
        why = " ".join(" ".join(line for line in said if not line.startswith("FAIL")).split())
        raise Failed(f"A check failed: {', '.join(failed) or 'check.py'}. {why[:LONGEST]}")


def _run(copy: Path, *args: str) -> str:
    done = _python(copy, *args)
    if done.returncode:
        raise Failed(_end(done))
    return done.stdout


def _python(copy: Path, *args: str) -> subprocess.CompletedProcess:
    settings = os.environ | {"NBA_CAP_CODE": str(CODE), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        return subprocess.run(
            [sys.executable, *args], cwd=copy, env=settings, capture_output=True, text=True, timeout=MINUTES * 60
        )
    except subprocess.TimeoutExpired:
        raise Failed(f"{args[0]} took more than {MINUTES} minutes") from None


def _end(done: subprocess.CompletedProcess) -> str:
    """The end of what a program said. The start of a long one is rarely what went wrong."""
    return " ".join((done.stderr.strip() or done.stdout.strip() or "It didn't say why")[-LONGEST:].split())


def _git(where: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=where, capture_output=True, text=True)
    if done.returncode:
        raise Failed(f"git {'commit' if 'commit' in args else args[0]} failed. {_end(done)}")
    return done.stdout


def ask_on_github(copy: Path, title: str, text: str) -> str:
    """Open a pull request for the change that waits, or bring the open one up to date."""
    owner, name = _git(copy, "remote", "get-url", "origin").strip().removesuffix(".git").split("/")[-2:]
    pulls = f"repos/{owner}/{name}/pulls"
    about = ["-f", f"title={title}", "-f", f"body={text}"]
    waiting = json.loads(_gh(f"{pulls}?state=open&head={owner}:{WAITING}"))
    if waiting:
        return json.loads(_gh("-X", "PATCH", f"{pulls}/{waiting[0]['number']}", *about))["html_url"]
    return json.loads(_gh(pulls, *about, "-f", f"head={WAITING}", "-f", f"base={MAIN}"))["html_url"]


def _gh(*args: str) -> str:
    try:
        done = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    except OSError as error:
        raise Failed(f"The change is on the branch {WAITING}, but we couldn't ask for approval. {error}") from None
    if done.returncode:
        raise Failed(f"The change is on the branch {WAITING}, but we couldn't ask for approval. {_end(done)}")
    return done.stdout


def main(repo: Path, args: list[str]) -> int:
    """No words: a run. "undo DAY": take a day out. "missed": say if today has no run, and fail."""
    now = datetime.now(UTC)
    if args == ["missed"]:
        said = missed(repo, now)
        print(said or "Today's run was saved")
        return 1 if said else 0
    if len(args) == 2 and args[0] == "undo":
        print(undo(repo, args[1], now))
    elif not args:
        print(daily(repo, now, ask_on_github) or "NOTHING TO SAY")
    else:
        print('Use no words for a run, "undo 2027-01-05" or "missed"')
        return 2
    return 0
