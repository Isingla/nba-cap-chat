"""Offer the practice copy's real moves for the main data, and put them there once a person says yes.

It runs after the daily update, while that only saves to its practice copy. It works in a copy that is thrown away, and
what it offers waits on a branch of its own. The daily update's code is only used here, never changed: the trial judges
it (#59). docs/DATA-FORMAT.md, "Real moves for the main data", has the rules.
"""

import hashlib
import json
import os
import re
import subprocess
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Protocol

from . import main_words, records, save
from .collect import today
from .data import BadData, League, load
from .main_moves import GONE, Change, Found, Records, compare, moves_of, names, put_in
from .main_words import day_in_words
from .save import MAIN, PRACTICE, Failed
from .standings import FILE as GAMES

WAITING = "main-data"  # the branch. The daily update has one of its own, and pushes over that
TAKEN = "from_practice.json"
TITLE = "Real moves for the main data"
# What the newest run still asks for. None of it is in the practice copy either.
MISSING = {"needs_owner": "", "announcements": "", "ahead_of_the_log": "Not in the NBA's log: "}
BUTTON = "Use that command, not the merge button. It runs the checks again and only saves what was shown."
COMMAND = "python3 main_data.py yes"
OFF = f"{save.SETTINGS} doesn't say {PRACTICE} any more, so the daily update brings its moves in itself."
UNDONE = "It was undone on"  # the daily update's words for a move in undone.json
MISFIT = "It doesn't fit what is there."
LETTERS = 7  # of a commit's name, at least


class Requests(Protocol):
    """Where a person says yes."""

    def link(self, repo: Path) -> str | None:
        """The open request, if there is one."""

    def ask(self, repo: Path, title: str, text: str) -> str:
        """Open one, or bring the open one up to date. Gives its link."""


def offer(repo: Path, now: datetime, requests: Requests) -> tuple[str | None, bool]:
    """Ask for a yes to everything the main data doesn't have yet. Gives what to say, and if it went well."""
    day = today(now)
    heading = f"**For the main data, {day_in_words(day)}**"
    said: list[str] = []
    try:
        with save._newest(repo) as copy:
            if save.setting(copy) != PRACTICE:
                link = requests.link(copy)
                old = f"{OFF} Close this old request: {link}"
                return (f"{heading}\n\n{old}" if link else None), True
            if missed := save.missed(repo, now):
                said = [missed, ""]
            _only_ours(copy, requests)
            text, trouble = _prepare(copy)
            if trouble:
                said += [*trouble, ""]
            if not text or not save._git(copy, "status", "--porcelain"):
                _nothing_waits(copy)
                body = [*said, *text] if said or text else []
                return ("\n".join([heading, "", *body]).strip() if body else None), True
            save._check(copy)
            save._git(copy, "add", "-A")
            save._commit(copy, f"{TITLE}, {day}", "\n".join(text).replace("**", ""))
            commit = save._git(copy, "rev-parse", "HEAD").strip()
            waits = f"Nothing is in the main data until someone says yes. After a yes: `{COMMAND} {commit[:10]}`"
            ask = f"{TITLE}, {day}", "\n".join([*text, "", waits, BUTTON])
            # The words of an open request change first. If the rest then fails, it never has a move nobody can read.
            link = requests.ask(copy, *ask) if requests.link(copy) else None
            save._git(copy, "push", "-q", "--force", "origin", f"HEAD:refs/heads/{WAITING}")
            link = link or requests.ask(copy, *ask)
            return "\n".join([heading, "", *said, *text, "", waits, link]), True
    except (Failed, BadData) as error:
        why = str(error) if isinstance(error, Failed) else " ".join(error.problems)
        return "\n".join([heading, "", *said, f"Nothing was offered, and nothing changed. {why}"]), False


def approve(repo: Path, commit: str, requests: Requests) -> tuple[str, bool]:
    """Put what was offered in the main data, after a person's yes. commit is the one they said yes to."""
    try:
        for last_try in (False, True):
            with save._newest(repo) as copy:
                if save.setting(copy) != PRACTICE:
                    raise Failed(OFF)
                if not requests.link(copy):
                    raise Failed("Nothing waits for a yes")
                save._git(copy, "fetch", "-q", "origin", WAITING)
                waits = save._git(copy, "rev-parse", "FETCH_HEAD").strip()
                if len(commit) < LETTERS or not waits.startswith(commit):
                    raise Failed(f"What waits is {waits[:10]} now, not {commit}. Look at the newest request first")
                owner = save._settings(copy)
                me = ("-c", f"user.name={owner['name']}", "-c", f"user.email={owner['email']}")
                before = save._git(copy, "rev-parse", "HEAD").strip()
                try:
                    save._git(copy, *me, "merge", "-q", "--no-ff", "-m", f"{TITLE}, approved", waits)
                except Failed:
                    raise Failed("The main data changed since. Run python3 main_data.py and look again") from None
                if not save._git(copy, "diff", "--name-only", before, "HEAD"):
                    raise Failed("It's in the main data already")
                save._check(copy)
                if save._pushed(copy, last_try):
                    return f"{waits[:10]} is in the main data, and its checks pass", True
    except Failed as error:
        return f"Nothing changed. {error}", False
    raise AssertionError("the last try either saves or fails")


def _prepare(copy: Path) -> tuple[list[str], list[str]]:
    """Put everything new in the copy, built. Gives the words for it, and what went wrong in the newest run."""
    main, practice = (moves_of(records.read(copy / folder)) for folder in ("moves", "practice/moves"))
    taken = _taken(copy)
    found = compare(main, practice, taken)
    was = json.loads((copy / "league.json").read_text(encoding="utf-8"))["as_of"]
    after, left = put_in(main, practice, found.offered, lambda moves: _builds(copy, moves))
    if left and (problem := _builds(copy, main)):
        raise Failed(f"The main data can't be built as it is. {problem}")
    good, trouble = _newest_run(copy)
    missing = left or found.owed or _since(was, good, after)
    # A day without moves says that nothing is missing up to then.
    if good and good["through"] > max([was, *after]) and not missing:
        after = after | {good["through"]: []}
    if (left or after != main) and (problem := _builds(copy, after)):
        raise Failed(problem)
    league = load(copy)
    text: list[str] = []
    out = {id(change) for change, _ in left}
    offered = [change for change in found.offered if id(change) not in out]
    if offered:
        text += ["Moves:", *(line for change in offered for line in main_words.offered(change, league)), ""]
    shown = [line for change in found.by_hand for line in main_words.by_hand(change, league)]
    if shown:
        text += ["Changed by hand in the main data, so it stays. The practice copy has something else:", *shown, ""]
    asks = [
        f"- {day_in_words(change.day)}: {change.move['what']}. "
        + (f"{main_words.UNDONE}, but it stays for now: {why}" if change.kind == GONE else f"{MISFIT} {why}")
        for change, why in left
    ]
    asks += [
        f"- {day_in_words(change.day)}: {change.move['what']}. A person changed what came before it in the main data, "
        f"so a person has to add this too, with the log's name: {', '.join(names(change.move))}"
        for change in found.owed
    ]
    asks += _asked(copy, good, offered, after, league)
    if asks:
        text += ["Not in it, or for a person to look at:", *asks, ""]
    text += _games(copy, taken, found)
    now = json.loads((copy / "league.json").read_text(encoding="utf-8"))["as_of"]
    if now != was:
        quiet = "" if offered else "No new moves. "
        text.append(f"{quiet}The data's date goes from {day_in_words(was)} to {day_in_words(now)}.")
    elif good and good["through"] > was and missing:
        text.append(f"The data's date stays at {day_in_words(was)} until what is missing is in.")
    _remember(copy, taken, found, left)
    while text and not text[-1]:
        text.pop()
    return text, trouble


def _builds(copy: Path, moves: Records) -> str:
    """Write the records and build the league with the private repo's own script. Gives why it can't be built."""
    folder = copy / "moves"
    for path in folder.glob("*.json"):
        if path.stem not in moves:
            path.unlink()
    for day, ours in moves.items():
        path = folder / f"{day}.json"
        if not path.is_file() or json.loads(path.read_text(encoding="utf-8"))["moves"] != ours:
            path.write_text(json.dumps({"moves": ours}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    try:
        save._run(copy, "build_league.py")
    except Failed as why:
        return str(why).removeprefix("Nothing was written. Fix these first: ")
    return ""


def _taken(copy: Path) -> dict[str, str]:
    path = copy / TAKEN
    try:
        taken = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        if isinstance(taken, dict):
            return taken
    except ValueError:
        pass
    raise Failed(f"{TAKEN} can't be read")


def _remember(copy: Path, taken: dict[str, str], found: Found, left: list[tuple[Change, str]]) -> None:
    """What doesn't fit isn't taken, so it's offered again the next day."""
    for change, _ in left:
        for name in names(change.move):
            found.taken.pop(name, None)
            if name in taken:
                found.taken[name] = taken[name]
    if found.taken != taken:
        text = json.dumps(dict(sorted(found.taken.items())), indent=1, ensure_ascii=False) + "\n"
        (copy / TAKEN).write_text(text, encoding="utf-8")


def _newest_run(copy: Path) -> tuple[dict | None, list[str]]:
    """The newest run that read the whole log without a problem, and what to say if the very newest one had one. That
    log is complete through the day before, because the day itself isn't over."""
    trouble: list[str] = []
    for number, path in enumerate(sorted((copy / "practice" / "saved-days").glob("*/*/report.json"), reverse=True)):
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
            read = json.loads(path.with_name("evidence.json").read_text(encoding="utf-8"))["log"]
            failed = [] if read else ["The NBA's log wasn't read"]
            failed += report["failed"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            failed = [f"It can't be read: {error!r}"]
        if failed and not number:
            trouble = [f"The daily update's run of {day_in_words(path.parts[-3])} had a problem. {' '.join(failed)}"]
        if not failed:
            before = date.fromisoformat(path.parts[-3]) - timedelta(days=1)
            return report | {"through": before.isoformat()}, trouble
    return None, trouble


def _asked(copy: Path, good: dict | None, offered: list[Change], after: Records, league: League) -> list[str]:
    """What the daily update asks a person about these moves, and the moves it couldn't do."""
    try:
        told = json.loads((copy / "practice" / save.TOLD).read_text(encoding="utf-8"))["said"]["to_check"]
    except (OSError, ValueError, KeyError, TypeError):
        told = []
    starts = {name for change in offered for name in change.move.get("log", [])}
    about = [change.move["what"] for change in offered]
    about += [f"{name}'s " for change in offered for name in main_words.players(change.move, league)]
    asks = [f"- {one}" for one in told if one.split(", ")[0] in starts or one.startswith(tuple(about))]
    waived = {league.players[salary.player].name for salary in league.salaries if salary.status == "waived"}
    for part, why in MISSING.items():
        new = _not_in(good, part, after)
        if part == "ahead_of_the_log":  # a person can have put a waiver in before the log has it
            new = [one for one in new if not any(name in one for name in waived)]
        asks += [f"- {why}{one}" for one in new]
    return asks


def _since(was: str, good: dict | None, after: Records) -> list[str]:
    """The official moves after that day that the newest run knows of and couldn't do. One that someone undid on purpose
    isn't missing."""
    known = [*_not_in(good, "needs_owner", after), *_not_in(good, "announcements", after)]
    days = [(re.search(r"\d{4}-\d{2}-\d{2}", one), one) for one in known if UNDONE not in one]
    return [one for day, one in days if day and day[0] > was]


def _not_in(good: dict | None, part: str, after: Records) -> list[str]:
    """What the newest run says under part, without the moves the main data has by now. Each starts with the league's
    name for the move."""
    known = {name for moves in after.values() for move in moves for name in move.get("log", [])}
    return [one for one in (good or {}).get(part, []) if one.split(", ")[0] not in known]


def _games(copy: Path, taken: dict[str, str], found: Found) -> list[str]:
    """The results, which no record holds. One that a person changed or added here stays."""
    here, there = copy / GAMES, copy / "practice" / GAMES
    if not there.is_file() or not here.is_file():
        return []
    ours, theirs = (path.read_text(encoding="utf-8") for path in (here, there))
    if GAMES in taken:
        found.taken[GAMES] = taken[GAMES]
    if ours == theirs or taken.get(GAMES) == _mark(theirs):
        return []
    found.taken[GAMES] = _mark(theirs)
    mine, new = _by_game(ours), _by_game(theirs)
    stay = {} if taken.get(GAMES) == _mark(ours) else {game: row for game, row in mine.items() if new.get(game) != row}
    rows = new | stay
    head, last = theirs.splitlines()[0], [line for line in theirs.splitlines()[1:] if "none" in line.split(",")]
    text = "\n".join([head, *(rows[game] for game in sorted(rows, key=lambda game: game[0])), *last, ""])
    here.write_text(text if stay else theirs, encoding="utf-8", newline="")
    said = []
    if count := sum(mine.get(game) != row for game, row in rows.items()):
        said.append(f"Game results that are new or corrected: {count}.")
    if stay:
        said.append(
            f"Game results that stay as they are in the main data, because the practice copy differs: {len(stay)}."
        )
    return [*said, ""] if said else []


def _by_game(text: str) -> dict[tuple[str, ...], str]:
    """Each game's line, by its day and teams. One line isn't a game: it says through which day they are complete."""
    lines = [line for line in text.splitlines()[1:] if "none" not in line.split(",")]
    return {tuple(line.split(",")[:3]): line for line in lines}


def _mark(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _only_ours(copy: Path, requests: Requests) -> None:
    """A request that a person added to isn't written over."""
    if save._git(copy, "ls-remote", "origin", f"refs/heads/{WAITING}") and (link := requests.link(copy)):
        save._git(copy, "fetch", "-q", "origin", WAITING)
        every = save._git(copy, "log", "--no-merges", "--format=%s", "HEAD..FETCH_HEAD").splitlines()
        if any(not one.startswith(TITLE) for one in every):
            raise Failed(f"Someone added to the open request by hand. Say yes to it or close it first: {link}")


def _nothing_waits(copy: Path) -> None:
    """Someone put everything in by hand. GitHub closes the old request once nothing is left in it."""
    if save._git(copy, "ls-remote", "origin", f"refs/heads/{WAITING}"):
        save._git(copy, "push", "-q", "--force", "origin", f"HEAD:refs/heads/{WAITING}")


class GitHub:
    """The private repo's pull requests."""

    def link(self, repo: Path) -> str | None:
        waiting = self._waiting(repo)
        return waiting["html_url"] if waiting else None

    def ask(self, repo: Path, title: str, text: str) -> str:
        about = ["-f", f"title={title}", "-f", f"body={text}"]
        if waiting := self._waiting(repo):
            return self._gh("-X", "PATCH", f"{self._pulls(repo)}/{waiting['number']}", *about)["html_url"]
        return self._gh(self._pulls(repo), *about, "-f", f"head={WAITING}", "-f", f"base={MAIN}")["html_url"]

    def _waiting(self, repo: Path) -> dict | None:
        pulls = self._pulls(repo)
        found = self._gh(f"{pulls}?state=open&head={pulls.split('/')[1]}:{WAITING}")
        return found[0] if found else None

    def _pulls(self, repo: Path) -> str:
        owner, name = save._git(repo, "remote", "get-url", "origin").strip().removesuffix(".git").split("/")[-2:]
        return f"repos/{owner}/{name}/pulls"

    def _gh(self, *args: str) -> list | dict:
        try:
            done = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
        except OSError as error:
            raise Failed(f"GitHub couldn't be asked. {error}") from None
        if done.returncode:
            raise Failed(f"GitHub couldn't be asked. {save._end(done)}")
        return json.loads(done.stdout)


def main(repo: Path, args: list[str]) -> int:
    """No words: offer what is new. "yes COMMIT": put what was offered there in the main data."""
    os.environ.pop("NBA_CAP_LINKED_FIRSTS", None)  # only for check.py's own scripts
    if not args:
        said, well = offer(repo, datetime.now(UTC), GitHub())
    elif len(args) == 2 and args[0] == "yes":
        said, well = approve(repo, args[1], GitHub())
    else:
        print('Use no words to offer what is new, or "yes" and the commit that was offered')
        return 2
    print(said or "NOTHING TO SAY")
    return 0 if well else 1
