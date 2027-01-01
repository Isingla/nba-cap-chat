"""Compare the separate check's saved answers with what the daily job has. Nothing here changes an answer.

Each fact gets one of the words in STATUSES. serious is for the trial (#59): a wrong fact that the job calls confirmed,
or a move it missed. Something the check can't work out never counts as the same.
"""

import re
from collections import Counter
from dataclasses import dataclass, field

from .plain import Files, apart, dollars, plain, rows
from .work import GOES

SAME, DIFFERENT, ONLY_JOB, ONLY_CHECK = "same", "different", "only the job has it", "only the check has it"
CHECKING, NOT_CHECKED, PERSON = "being checked", "not checked", "for a person"
STATUSES = (SAME, DIFFERENT, ONLY_JOB, ONLY_CHECK, CHECKING, NOT_CHECKED, PERSON)
LATE = 2  # days that a move can take to show up in the log


@dataclass(frozen=True)
class Job:
    """What the daily job has. recorded is the league's name for each move in its records, with the record's day."""

    files: Files
    recorded: dict[str, str]
    asked: tuple[str, ...] = ()  # moves it left to a person, as its report says it
    log: str = ""  # the league's log as it was when the job last ran
    day: str = ""  # the day it last ran


@dataclass
class _Table:
    season: str
    start: Files
    job: Job
    found: list[dict] = field(default_factory=list)

    def add(self, about: list, name: str, status: str, job: object, check: object, note: str = "", *, serious=False):
        row = {"about": about, "name": name, "status": status, "job": job, "check": check, "note": note}
        self.found.append(row | {"serious": serious})


def _team(files: Files, player: str, season: str) -> str:
    mine = [row for row in rows(files, "salaries.csv") if (row["player_id"], row["season"]) == (player, season)]
    here = [row for row in mine if row["status"] != "waived"]
    return (
        " and ".join(f"{row['team']}, {'two-way' if row['status'] == 'two-way' else 'regular'}" for row in here) or GOES
    )


def _exception(row: dict[str, str]) -> tuple[str, str, str]:
    """A player's name can be spelled two ways, so only its plain form counts."""
    return row["team"], plain(row["detail"]), row["expires"]


def _exceptions(files: Files) -> dict[tuple, tuple[int | None, bool]]:
    """What is left of each trade exception, and if that is still being checked."""
    return {
        _exception(row): (dollars(row["amount"]) if row["status"] == "available" else 0, bool(row["unclear"]))
        for row in rows(files, "exceptions.csv")
        if row["exception"] == "trade"
    }


def _owed(files: Files) -> dict[tuple, tuple[int | None, bool]]:
    found: dict[tuple, tuple[int | None, bool]] = {}
    for row in rows(files, "salaries.csv"):
        if row["status"] == "waived":
            key = (row["team"], row["player_id"], row["season"])
            amount, checking = found.get(key, (0, False))
            mine = dollars(row["cap_hit"])
            total = None if None in (amount, mine) else amount + mine
            found[key] = total, checking or bool(row["checking"]) or "unless" in row["guaranteed"]
    return found


def _values(table: _Table, about: list) -> tuple[object, bool]:
    """What the job has for a fact, and if it says that's still being checked."""
    files, what = table.job.files, about[0]
    if what == "team":
        return _team(files, about[1], table.season), False
    if what == "waivers end":
        free = [row["free_from"] for row in rows(files, "free_agents.csv") if row["player_id"] == about[1]]
        return (free[0] if free else "nothing"), False
    if what == "owed":
        if _team(files, about[2], table.season).startswith(about[1]):
            return "he is still on the team", False
        return _owed(files).get(tuple(about[1:]), (0, False))
    if what == "trade exception":
        return _exceptions(files).get((about[1], plain(about[2]), about[3]), (0, False))
    pay = [row for row in rows(files, "salaries.csv") if [row["team"], row["player_id"], row["season"]] == about[1:]]
    return (dollars(pay[0]["cap_hit"]) if pay else None), bool(pay and pay[0]["checking"])


def _fits(one: object, other: object) -> bool:
    """Two ways to round can be a dollar apart."""
    numbers = isinstance(one, int) and isinstance(other, int)
    return abs(one - other) <= 1 if numbers else one == other


def _judge(table: _Table, fact: dict, missed: dict[str, str]) -> None:
    about, check = fact["about"], fact.get("value")
    job, checking = _values(table, about)
    add = lambda status, note="", **more: table.add(about, fact["name"], status, job, check, note, **more)  # noqa: E731
    if fact["move"] in missed and not (job == check and about[0] == "team"):
        add(ONLY_CHECK, missed[fact["move"]])
    elif why := fact.get("not_checked"):
        least, most = fact.get("could_be", (None, None))
        outside = (
            isinstance(job, int) and least is not None and (job < least - 1 or most is not None and job > most + 1)
        )
        if outside and not checking:
            add(DIFFERENT, f"it can only be from {least:,} to {most:,}", serious=True)
        else:
            add(NOT_CHECKED, why)
    elif checking:
        add(CHECKING, "the two have the same" if _fits(job, check) else "the two differ so far")
    elif not _fits(job, check):
        add(DIFFERENT, fact.get("how", ""), serious=True)
    elif waiting := fact.get("waiting"):
        add(DIFFERENT, f"the job calls it confirmed, but {waiting}", serious=True)
    else:
        add(SAME, fact.get("how", ""))


def _moves(table: _Table, answers: dict) -> dict[str, str]:
    """Every move in the log: did the job do it? Gives back the ones it didn't, with why that may be."""
    job, missed = table.job, {}
    for move in answers["moves"]:
        words, about = " ".join(move["words"]), ["move", move["id"]]
        if move["id"] in job.recorded:
            table.add(about, words, SAME, "recorded", "in the log")
            continue
        asked = any(re.match(rf"{re.escape(move['id'])}\b", one) for one in job.asked)
        new = job.log and f'"{move["id"]}"' not in job.log and job.day and apart(move["day"], job.day) <= LATE
        why = (
            "the job left this move to a person" if asked
            else "the log didn't have it yet when the job ran" if new
            else "the job doesn't have this move"
        )  # fmt: skip
        missed[move["id"]] = why
        table.add(
            about,
            words,
            ONLY_CHECK,
            "asked a person" if asked else "nothing",
            "in the log",
            why,
            serious=not asked and not new,
        )
    mine = {move["id"] for move in answers["moves"]}
    stories = {player for story in answers["outside_log"] for player in story["players"]}
    for id_, day in job.recorded.items():
        if id_ in mine or day < answers["start"]:
            continue
        by_hand = id_.startswith("Announced ")
        backed = by_hand and any(player in id_.split() for player in stories)
        note = (
            "a person added it" + (", and the check found a story" if backed else "")
            if by_hand
            else "it isn't in the log"
        )
        table.add(["move", id_], id_, SAME if backed else ONLY_JOB, "recorded", "nothing", note, serious=not by_hand)
    return missed


def _outside(table: _Table, answers: dict) -> None:
    """Moves in a story that the log doesn't have. The check only reads the title, so a person has to look."""
    for story in answers["outside_log"]:
        waived = bool(re.search(r"\bwaive|\brelease|\bpart(?:s|ed)? ways|\bb(?:uy|ought)", story["title"], re.I))
        where = {player: _team(table.job.files, player, table.season) for player in story["players"]}
        done = bool(where) and all(
            team == GOES if waived else bool(story["team"]) and team.startswith(story["team"])
            for team in where.values()
        )
        moved = any(_team(table.start, player, table.season) != team for player, team in where.items())
        note = f'{story["day"]}: "{story["title"]}" {story["link"]}'
        names = ", ".join(story["names"]) or "nobody we know"
        status = SAME if done and moved else ONLY_CHECK
        job = ", ".join(where.values()) or "nothing"
        table.add(["story", story["link"]], names, status, job, "a story, and not in the log", note)


def _only_the_job(table: _Table, answers: dict, names: dict[str, str]) -> None:
    """What the job changed that the check has nothing on."""
    facts = {tuple(fact["about"]): fact for fact in answers["facts"]}
    start, files, season = table.start, table.job.files, table.season
    for player in sorted({row["player_id"] for one in (start, files) for row in rows(one, "salaries.csv")}):
        before, now = _team(start, player, season), _team(files, player, season)
        if before != now and ("team", player) not in facts:
            table.add(
                ["team", player],
                names.get(player, player),
                ONLY_JOB,
                now,
                before,
                "no move of his is in the log",
                serious=True,
            )
    old, new = _owed(start), _owed(files)
    for key in sorted(old.keys() | new.keys()):
        if old.get(key, (0, False))[0] != new.get(key, (0, False))[0] and ("owed", *key) not in facts:
            amount, checking = new.get(key, (0, False))
            name, was = names.get(key[1], key[1]), old.get(key, (0, False))[0]
            table.add(
                ["owed", *key], name, ONLY_JOB, amount, was, "the check has no waiver for it", serious=not checking
            )
    mine = {
        (fact["about"][1], plain(fact["about"][2]), fact["about"][3])
        for fact in facts.values()
        if fact["about"][0] == "trade exception"
    }
    old, new = _exceptions(start), _exceptions(files)
    for key in sorted(old.keys() | new.keys()):
        if old.get(key, (0, False))[0] == new.get(key, (0, False))[0] or key in mine:
            continue
        (amount, checking), team = new.get(key, (0, False)), facts.get(("trade exceptions", key[0]), {})
        about, was = ["trade exception", *key], old.get(key, (0, False))[0]
        if why := team.get("not_checked"):
            table.add(about, "", NOT_CHECKED, amount, None, why)
        else:
            note = "the check worked this team's out, and this isn't one" if team else "the check has no move for it"
            table.add(about, "", CHECKING if checking else ONLY_JOB, amount, was, note, serious=not checking)


def _locks(table: _Table, answers: dict) -> None:
    """A hard cap is never settled by two answers that agree, so the check doesn't work one out. It only says when a
    trade may have brought one and the job has none that is as strict."""

    def them(files: Files) -> set[tuple]:
        return {
            (row["team"], row["hard_cap"], row["rule_id"], row["cause"], row["date"])
            for row in rows(files, "hard_caps.csv")
        }

    old, new = them(table.start), them(table.job.files)
    for team, cap, rule, cause, day in sorted(new - old):
        note = "a person has to confirm every new hard cap"
        table.add(["hard cap", team, rule, day], cause, PERSON, cap, None, note)
    for team in sorted({one[0] for one in old - new} - {one[0] for one in new - old}):
        table.add(
            ["hard cap", team], "", PERSON, "taken out", None, "a person has to confirm every change of a hard cap"
        )
    for team, cap, how in (
        (*one["about"][1:], one["how"]) for one in answers["facts"] if one["about"][0] == "may lock"
    ):
        has = {one[1] for one in new if one[0] == team}
        if not has & ({"first apron"} if cap == "first apron" else {"first apron", "second apron"}):
            note = f"the trade may have brought a {cap} hard cap, because {how}"
            table.add(["hard cap", team], "", PERSON, " and ".join(sorted(has)) or "nothing", None, note)


def compare(answers: dict, start: Files, job: Job) -> dict:
    """Every fact that either one has. rest counts the rows the job changed in files the check doesn't look at."""
    if answers["moves"] is None:
        return {"compared": False, "why": answers["not_read"], "facts": [], "counts": {}, "serious": [], "rest": {}}
    table = _Table(answers["season"], start, job)
    missed = _moves(table, answers)
    for fact in answers["facts"]:
        if fact["about"][0] not in ("trade exceptions", "may lock"):
            _judge(table, fact, missed)
        elif fact.get("not_checked"):
            table.add(fact["about"], "", NOT_CHECKED, None, None, fact["not_checked"])
    names = {row["player_id"]: row["name"] for files in (start, job.files) for row in rows(files, "players.csv")}
    _only_the_job(table, answers, names)
    _outside(table, answers)
    _locks(table, answers)
    looked_at = {"salaries.csv", "exceptions.csv", "hard_caps.csv", "league.json", "games.csv"}
    rest = {}
    for name in sorted((set(start) | set(job.files)) - looked_at):
        if name.endswith(".csv") and name in start:
            old, new = (Counter(tuple(row.values()) for row in rows(files, name)) for files in (start, job.files))
            if changed := (new - old).total() + (old - new).total():
                rest[name] = changed
    counts = Counter(row["status"] for row in table.found)
    found = {"compared": True, "facts": table.found, "counts": {one: counts[one] for one in STATUSES}}
    return found | {"serious": [row for row in table.found if row["serious"]], "rest": rest}


def in_words(found: dict) -> str:
    """Everything that isn't the same, and how many are."""
    if not found["compared"]:
        return "Nothing was compared, because the check couldn't read the log:\n" + "\n".join(
            f"- {one}" for one in found["why"]
        )
    lines = [", ".join(f"{count} {status}" for status, count in found["counts"].items())]
    for status in STATUSES[1:]:
        for row in (row for row in found["facts"] if row["status"] == status):
            about = " ".join(str(part) for part in row["about"])
            mark = "SERIOUS " if row["serious"] else ""
            values = f"the job has {_shown(row['job'])}, the check has {_shown(row['check'])}"
            lines.append(f"- {mark}{status}: {row['name']} ({about}): {values}. {row['note']}")
    if found["rest"]:
        rest = ", ".join(f"{count} in {name}" for name, count in found["rest"].items())
        lines.append(f"Rows the job changed that nothing here looks at: {rest}")
    return "\n".join(lines)


def _shown(value: object) -> str:
    return f"${value:,}" if isinstance(value, int) else "nothing" if value is None else str(value)
