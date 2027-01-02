"""One morning of the trial: the daily job, then the separate check in a copy without the job's files, then the two
next to each other. The check's answers are saved in a commit of their own before they're compared.

It runs the private repo's own scripts, as save.py does, and only adds files in separate-check/ and trial/.
"""

import ast
import csv
import hashlib
import io
import json
import re
import shutil
from collections.abc import Callable, Iterator
from datetime import date, datetime
from pathlib import Path

from .. import save
from ..collect import today
from ..message import WRONG, in_words
from ..pages import NEW_YORK
from ..save import Failed
from ..separate_check import run as checking
from ..separate_check import sites
from ..separate_check.fetch import Unread
from ..separate_check.plain import after, rows
from . import words
from .record import (
    BY_HAND,
    FOLDER,
    LOOKED,
    LOOKED_COLUMNS,
    MISTAKE,
    POSSIBLE,
    RIGHT,
    SETTINGS,
    UNKNOWN,
    WORDING,
    Item,
    Official,
    Run,
    Standing,
    added_rows,
    already_there,
    cleared_now,
    every_info,
    every_run,
    looked_at,
    may_be_about,
    nameless,
    newest,
    says_it,
    settings,
    standing,
    to_look_at,
    without_a_story,
)

CHECKS = "separate-check"
REPORT = "report.md"
ROOTS = ("trial.py", "daily_update.py", "run_day.py", "separate_check.py", "check.py")
MOST_READ = 10  # stories to open for each move the finder missed
TRIES = 3

Read = Callable[[str], str]


def morning(repo: Path, now: datetime, ask: Callable, read: Read) -> tuple[str, bool]:
    """One run from start to finish: what to tell the owner, and if everything worked."""
    day = today(now)
    try:
        if save.setting(repo) != save.PRACTICE:
            raise Failed("The trial only runs on the practice copy, and daily.json says something else")
        with save._newest(repo) as copy:
            trial = settings(copy)
            if trial and (why := _changed(copy, trial)):
                raise Failed(f"The trial stopped, and nothing was run. {'. '.join(why)}")
            before, had = added_rows(_practice(copy)), _job_runs(copy)
    except Failed as error:
        return in_words(day, "trial", [(WRONG, [str(error)])]), False
    said = [save.daily(repo, now, ask) or ""]
    try:
        with save._newest(repo) as copy:
            job = max(_job_runs(copy) - had, default="")
            check, why = _check(repo, copy, day)
            outside = _outside_practice(copy, day) if job else []
            counting = trial if trial and day >= trial["first_day"] else None
            info = {"attempt": counting["attempt"] if counting else 0, "day": day, "saved": bool(job), "job": job}
            info |= {"at": now.isoformat(timespec="seconds"), "code": checking.version(), "check": check, "why": why}
            found, was = _write(copy, now, counting, before, info | {"outside": outside}, read)
            said.append(words.daily(found, was, counting=bool(counting)))
            if counting:
                _report(copy, found, counting)
            _keep(copy, f"Trial {day}")
            return "\n\n".join(filter(None, said)), found.runs[-1].counts
    except Exception as error:  # the job has already saved, so its message has to come out whatever happens here
        why = str(error) if isinstance(error, Failed) else f"The trial's own part broke: {error!r}"
        said.append(f"**Trial: today isn't saved, so it doesn't count**\n- {why}")
        return "\n\n".join(filter(None, said)), False


def _practice(copy: Path) -> dict[str, str]:
    """The practice copy's files, and the one beside it that a person fills in."""
    paths = [*(copy / save.PRACTICE).glob("*.csv"), *copy.glob(BY_HAND)]
    return {path.name: path.read_text(encoding="utf-8") for path in paths}


def _job_runs(copy: Path) -> set[str]:
    return {
        path.parent.relative_to(copy).as_posix() for path in (copy / save.PRACTICE).glob("saved-days/*/*/report.json")
    }


def _outside_practice(copy: Path, day: str) -> list[str]:
    """What the job's own commit touched besides the practice copy. That should be nothing."""
    mine = save._git(copy, "log", "-1", "--format=%H", f"--grep=^Daily update {day}$").strip()
    names = save._git(copy, "show", "--name-only", "--format=", mine).split("\n") if mine else []
    return [name for name in names if name and not name.startswith(f"{save.PRACTICE}/")]


def _report(copy: Path, found: Standing, trial: dict) -> None:
    (copy / FOLDER / REPORT).write_text(words.report(found, trial), encoding="utf-8")


def _check(repo: Path, copy: Path, day: str) -> tuple[str, list[str]]:
    """The separate check, in a copy that has nothing of the job's in it. Gives back its folder, or why not."""
    try:
        with save._newest(repo) as blind:
            for name in (save.PRACTICE, FOLDER, "moves", "saved-days"):
                shutil.rmtree(blind / name, ignore_errors=True)
            for path in blind.glob(f"{CHECKS}/*/*/{checking.COMPARED}"):  # these have the job's answers too
                path.unlink()
            had = {path.parent for path in blind.glob(f"{CHECKS}/*/*/{checking.ANSWERS}")}
            done = save._python(blind, "separate_check.py")
            new = {path.parent for path in blind.glob(f"{CHECKS}/*/*/{checking.ANSWERS}")} - had
            if not new:
                return "", [f"the separate check stopped before it was done. {save._end(done)}"]
            mine = max(new).relative_to(blind)
            shutil.copytree(blind / mine, copy / mine)
        save._git(copy, "add", "--", mine.as_posix())
        save._commit(copy, f"Separate check {day}", "Its answers, before they're compared with the job's")
        done = save._python(copy, "separate_check.py", "compare")
        return mine.as_posix(), [f"the comparison stopped. {save._end(done)}"] if done.returncode else []
    except Failed as error:
        return "", [str(error)]


def _write(
    copy: Path, now: datetime, trial: dict | None, before: dict[str, list[str]], info: dict, read: Read
) -> tuple[Standing, Standing]:
    """Save what this run found, and work out how the trial stands with and without it. trial is None for a practice
    run, and before is added_rows from before the job, for when no earlier run has its own."""
    last, older = newest(copy), every_run(copy, info["attempt"])
    files = _practice(copy)
    info |= {"cleared": [], "look": [], "missed": {}, "rows": added_rows(files)}
    run = Run(copy, info)
    records = [path.read_text(encoding="utf-8") for path in sorted((copy / save.PRACTICE).glob("moves/*.json"))]
    info["cleared"] = cleared_now(records, run.sources.get("log") or [])
    first, start = _began(trial, older or [run])
    old = {*start["moves"], *(move["id"] for one in older for move in one.moves)}
    seen = {
        *start["stories"],
        *(story["link"] for one in older for story in one.answers.get("outside_log", []) if nameless(story)),
    }
    info["look"] = to_look_at(before | (last["rows"] if last else {}), files, run, old, seen)
    names = {row["player_id"]: row["name"] for row in rows(files, "players.csv")}
    for one in standing(copy, [*older, run], first, start).official:
        if not one.found and one.why != WORDING and run.day <= (one.until or run.day):
            info["missed"][one.key] = _why_missed(one, run, names, read)
    path = copy / FOLDER / run.day / f"{now.astimezone(NEW_YORK):%H%M%S}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(info, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return standing(copy, [*older, run], first, start), standing(copy, older, first, start)


def _began(trial: dict | None, runs: list[Run]) -> tuple[str, dict]:
    """The first day and what was there before it. Practice runs go by the first of them."""
    return (trial["first_day"], trial["before"]) if trial else (runs[0].day, already_there(runs[0]))


def _why_missed(one: Official, run: Run, names: dict[str, str], read: Read) -> dict:
    """Open the stories on the team's page that could be about it. If all were read and none is, it wasn't on there."""
    near = may_be_about(one, run, names)
    unread = [f"{story['link']}: more than {MOST_READ} stories" for story in near[MOST_READ:]]
    unread += [f"{team}'s news page" for team in sorted(one.teams) if team not in run.pages]
    for story in near[:MOST_READ]:
        try:
            sentence = says_it(one, sites.team_story(read(story["link"])), names)
        except Unread as why:
            unread.append(f"{story['link']}: {why}")
            continue
        if sentence:
            return {"why": WORDING, "title": story["title"], "sentence": sentence, "link": story["link"]}
    return {"why": UNKNOWN if unread else without_a_story(one, run), "unread": unread}


def _keep(copy: Path, title: str) -> None:
    """Save it on main. It only adds files of its own, so it goes on top of whatever came in between."""
    save._git(copy, "add", "--", *(name for name in (CHECKS, FOLDER) if (copy / name).exists()))
    save._commit(copy, title, "[skip ci]")
    owner = save._settings(copy)
    me = ("-c", f"user.name={owner['name']}", "-c", f"user.email={owner['email']}")
    for left in reversed(range(TRIES)):
        try:
            save._git(copy, "push", "-q", "origin", f"HEAD:{save.MAIN}")
            return
        except Failed:
            if not left:
                raise
            save._git(copy, "fetch", "-q", "origin", save.MAIN)
            save._git(copy, *me, "rebase", "-q", "FETCH_HEAD")


# The version that is judged


def fingerprint(data: Path) -> dict[str, str]:
    """Every script of the private repo that the job or the check uses, and the format changes the data has."""
    scripts: dict[str, list[Path]] = {}
    for name in save._git(data, "ls-files", "*.py").splitlines():
        scripts.setdefault(Path(name).name, []).append(data / name)
    todo, used = [data / name for name in ROOTS], {}
    while todo:
        path = todo.pop()
        name = path.relative_to(data).as_posix()
        if name in used:
            continue
        text = path.read_text(encoding="utf-8")
        used[name] = hashlib.sha256(text.encode()).hexdigest()
        for wanted in _uses(text):
            todo += scripts.get(wanted, [])
    marks = sorted(path.name for path in data.glob("format-*.txt"))
    return dict(sorted(used.items())) | {"format changes": ", ".join(marks)}


def _uses(text: str) -> Iterator[str]:
    """Each script it imports or runs, by the name of its file. One that only has the same name counts too."""
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            yield from (f"{one.name.split('.')[0]}.py" for one in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield f"{node.module.split('.')[0]}.py"
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.endswith(".py"):
            yield Path(node.value).name


def _changed(copy: Path, trial: dict) -> list[str]:
    """Why this isn't what the trial started with."""
    found, mine = [], checking.version()
    if mine != trial["code"]:
        found.append(f"It began with version {trial['code']} of the public code, and this is {mine}")
    now = fingerprint(copy)
    changed = [
        name for name in sorted(trial["scripts"].keys() | now.keys()) if trial["scripts"].get(name) != now.get(name)
    ]
    if changed:
        found.append(f"These changed in the private repo since it began: {', '.join(changed)}")
    return found


# What a person types


def start(repo: Path, day: str) -> str:
    """Begin counting on this day, with the versions that are there now."""
    first = date.fromisoformat(day).isoformat()
    with save._newest(repo) as copy:
        if settings(copy):
            raise Failed("A trial is already being counted")
        code = checking.version()
        if not re.fullmatch(r"[0-9a-f]{7,40}", code):
            raise Failed(f"The public code has to be a saved version, and it is {code}")
        runs = every_run(copy, 0)
        if not runs or not runs[-1].counts:
            raise Failed("The newest practice run has to be saved and compared first")
        last = runs[-1]
        if last.info["code"] != code:
            raise Failed(f"The newest practice run was with version {last.info['code']}, and this is {code}")
        if first != after(last.day, 1):
            raise Failed(f"The newest practice run is from {last.day}, so it can only begin on the day after")
        known = standing(copy, runs, *_began(None, runs))
        wrong = [one for one in known.open if one.what == POSSIBLE] + [one for one in known.mistakes if one.now]
        if wrong:
            raise Failed(f"There are still possible mistakes:\n{words.still_open(wrong)}")
        path = copy / FOLDER / SETTINGS
        ended = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        earlier = [*ended["earlier"], {"first_day": ended["first_day"], "over": ended["over"]}] if ended else []
        found = {"attempt": len(earlier) + 1, "first_day": first, "over": "", "code": code, "earlier": earlier}
        found |= {"scripts": fingerprint(copy), "before": already_there(last)}
        path.write_text(json.dumps(found, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        _keep(copy, f"Start the trial on {first}")
    return f"Counting begins on {first}, with version {code}"


def _now(copy: Path) -> tuple[Standing | None, dict | None]:
    trial = settings(copy)
    if not (trial and (runs := every_run(copy, trial["attempt"]))):  # it can have been started and not begun yet
        trial, runs = None, every_run(copy, 0)
    return (standing(copy, runs, *_began(trial, runs)) if runs else None), trial


def still_open(repo: Path) -> str:
    with save._newest(repo) as copy:
        found, _ = _now(copy)
        return words.still_open(found.open if found else [])


def settle(repo: Path, code: str, verdict: str, why: str, link: str, now: datetime) -> str:
    """Write down what a person found. A mistake ends the trial, and the next one starts from zero."""
    if verdict not in (RIGHT, MISTAKE) or not why.strip():
        raise Failed(f'Say "{RIGHT}" or "{MISTAKE}", and why')
    with save._newest(repo) as copy:
        found, trial = _now(copy)
        one = next((one for one in found.items if one.code == code), None) if found else None
        if not one:
            raise Failed(f"{code} isn't one of the things to look at")
        if one.what == POSSIBLE and verdict == RIGHT and not link.startswith("https://"):
            raise Failed("Calling a possible mistake right needs a link that shows it")
        _look(copy, str(trial["attempt"] if trial else 0), one, verdict, why, link, today(now))
        if trial:
            if verdict == MISTAKE:
                trial["over"] = f"{today(now)}: {one.words}. {why}"
                text = json.dumps(trial, indent=1, ensure_ascii=False) + "\n"
                (copy / FOLDER / SETTINGS).write_text(text, encoding="utf-8")
            _report(copy, standing(copy, found.runs, *_began(trial, found.runs)), trial)
        _keep(copy, f"Look at {code}")
    if verdict == MISTAKE and trial:
        return "The trial is over. Save the day as a test, fix the cause and start again. trial/report.md has the rest"
    return f"{code} is {verdict}"


def _look(copy: Path, attempt: str, one: Item, verdict: str, why: str, link: str, day: str) -> None:
    """One line in looked.csv, in place of an older one about the same thing."""
    kept = [row for row in looked_at(copy) if (row["attempt"], row["code"]) != (attempt, one.code)]
    values = (attempt, one.code, verdict, why, link, day, one.words)
    text = io.StringIO()
    out = csv.DictWriter(text, LOOKED_COLUMNS, lineterminator="\n")
    out.writeheader()
    out.writerows([*kept, dict(zip(LOOKED_COLUMNS, values, strict=True))])
    (copy / FOLDER / LOOKED).write_text(text.getvalue(), encoding="utf-8")


def report(repo: Path) -> str:
    with save._newest(repo) as copy:
        found, trial = _now(copy)
        if not trial or not found:
            raise Failed("No trial is being counted, or it has no runs yet. An older one's report is trial/report.md")
        return words.report(found, trial)


def missed(repo: Path, now: datetime) -> str | None:
    """What to say if nothing that counts was saved today."""
    if said := save.missed(repo, now):
        return said
    day = today(now)
    with save._newest(repo) as copy:
        mine = [Run(copy, one) for one in every_info(copy)]
        if any(run.day == day and run.counts for run in mine):
            return None
        if not settings(copy) and not any(run.day in (day, after(day, -1)) for run in mine):
            return None  # nobody is trying the trial
        why = next((run.why_not for run in reversed(mine) if run.day == day), ["the trial's part wasn't saved"])
    return in_words(day, "trial", [(WRONG, [f"The daily update ran, but today doesn't count: {one}" for one in why])])


def main(repo: Path, args: list[str], now: datetime, ask: Callable, read: Read) -> int:
    """No words: a morning's run. The others are in trial.py in the private repo."""
    try:
        if not args:
            text, fine = morning(repo, now, ask, read)
            print(text)
            return 0 if fine else 1
        if args == ["missed"]:
            text = missed(repo, now)
            print(text or "Today's run was saved and compared")
            return 1 if text else 0
        if args == ["open"]:
            print(still_open(repo))
        elif args == ["report"]:
            print(report(repo))
        elif len(args) == 2 and args[0] == "start":
            print(start(repo, args[1]))
        elif len(args) in (4, 5) and args[0] == "settle":
            print(settle(repo, *args[1:4], args[4] if len(args) == 5 else "", now))
        else:
            print(
                'Use no words for a run, "start 2027-01-05", "open", "settle CODE right WHY LINK", "report" or "missed"'
            )
            return 2
    except (Failed, ValueError) as error:
        print(error)
        return 1
    return 0
