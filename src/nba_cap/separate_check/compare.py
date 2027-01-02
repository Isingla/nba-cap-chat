"""Compare the separate check's saved answers with what the daily job has. Nothing here changes an answer.

Each fact gets one of the words in STATUSES. serious is for the trial (#59): a wrong fact that the job calls confirmed,
or a move it missed. Something the check can't work out never counts as the same.
"""

import re
from collections import Counter
from dataclasses import dataclass
from functools import partial

from ..facts import HOUR_NOT_KNOWN
from .compare_rest import OURS, compare_rest, not_looked_at
from .gather import NEAR
from .plain import Files, after, apart, dollars, plain, rows
from .table import (
    ASKED,
    BY_A_PERSON,
    CHECKING,
    DIFFERENT,
    NOT_CHECKED,
    ONLY_CHECK,
    ONLY_JOB,
    PERSON,
    SAME,
    STATUSES,
    Job,
    Table,
    team_of,
)
from .work import GOES, SECOND, TERMS, work_out

MONEY = ("cap_hit", "unlikely_bonus", "min_top_up")
NOTHING = {"compared": False, "why": [], "facts": [], "counts": {}, "serious": [], "rest": {}}
CALLED = "the job calls an amount from before the moves confirmed now, and the check doesn't look for who says so"
DEAL = re.compile(r" to an? (.+?)\.?$")  # the log's words for the kind of deal
LATE = 2  # days that a move can take to show up in the log


def _exception(row: dict[str, str]) -> tuple[str, str, str]:
    """A player's name can be spelled two ways, so only its plain form counts."""
    return row["team"], plain(row["detail"]), row["expires"]


def _exceptions(files: Files) -> dict[tuple, tuple[int | None, bool]]:
    """What is left of each trade exception, and if that is still being checked."""
    found: dict[tuple, tuple[int | None, bool]] = {}
    for row in rows(files, "exceptions.csv"):
        if row["exception"] == "trade":  # one that is there twice counts twice, so that shows
            amount, checking = found.get(_exception(row), (0, False))
            mine = dollars(row["amount"]) if row["status"] == "available" else 0
            total = None if None in (amount, mine) else amount + mine
            found[_exception(row)] = total, checking or bool(row["unclear"])
    return found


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


def _values(table: Table, about: list) -> tuple[object, bool]:
    """What the job has for a fact, and if it says that's still being checked."""
    files, what = table.job.files, about[0]
    if what == "team":
        return team_of(files, about[1], table.season), False
    if what == "waivers end":
        free = [row for row in rows(files, "free_agents.csv") if row["player_id"] == about[1]]
        if not free:
            return "nothing", False
        return free[0]["free_from"], free[0].get("cleared", "").endswith(HOUR_NOT_KNOWN)
    if what == "cleared":
        free = [row.get("cleared", "") for row in rows(files, "free_agents.csv") if row["player_id"] == about[1]]
        return ("nothing" if not free or not free[0] else "yes" if free[0] == "yes" else "not yet"), False
    if what == "owed":
        here, owed = (
            team_of(files, about[2], table.season).startswith(about[1]),
            _owed(files),
        )
        back = str(table.where.get(about[2])).startswith(about[1])  # they let him go and signed him again
        if here and not back and tuple(about[1:]) not in owed:
            return "he is still on the team", False
        return owed.get(tuple(about[1:]), (0, False))
    if what == "trade exception":
        return _exceptions(files).get((about[1], plain(about[2]), about[3]), (0, False))
    pay = [row for row in rows(files, "salaries.csv") if [row["team"], row["player_id"], row["season"]] == about[1:]]
    return (dollars(pay[0]["cap_hit"]) if pay else None), bool(pay and pay[0]["checking"])


def _fits(one: object, other: object) -> bool:
    """Two ways to round can be a dollar apart."""
    numbers = isinstance(one, int) and isinstance(other, int)
    return abs(one - other) <= 1 if numbers else one == other


def _judge(table: Table, fact: dict, missed: dict[str, str]) -> None:
    about, check = fact["about"], fact.get("value")
    job, checking = _values(table, about)

    def add(status: str, note: str = "", *, serious: bool = False) -> None:
        table.add(about, fact["name"], status, job, check, note, serious=serious)

    if fact["move"] in missed and not (job == check and about[0] == "team"):
        add(ONLY_CHECK, missed[fact["move"]])
    elif why := fact.get("not_checked"):
        least, most = fact.get("could_be", (None, None))
        outside = (
            isinstance(job, int) and least is not None and (job < least - 1 or most is not None and job > most + 1)
        )
        if "one_of" in fact and job not in fact["one_of"]:
            add(DIFFERENT, f"it can only be {' or '.join(fact['one_of'])}", serious=True)
        elif outside and not checking:
            add(DIFFERENT, f"it can only be from {least:,} to {most:,}", serious=True)
        else:
            add(NOT_CHECKED, why)
    elif about[0] == "cleared" and job == "not yet":
        add(CHECKING, "the job says it isn't known yet")
    elif checking:
        add(CHECKING, "the two have the same" if _fits(job, check) else "the two differ so far")
    elif not _fits(job, check):
        add(DIFFERENT, fact.get("how", ""), serious=True)
    elif waiting := fact.get("waiting"):
        add(DIFFERENT, f"the job calls it confirmed, but {waiting}", serious=True)
    else:
        add(SAME, fact.get("how", ""))


@dataclass(frozen=True)
class _Added:
    """A move that a person wrote down because the log didn't have it, such as Announced waive 2026-12-30 PNH 9070."""

    id: str
    kind: str
    day: str
    team: str
    player: str
    deal: str  # such as Two-Way Contract. Only for a signing or a conversion

    def is_in(self, move: dict) -> bool:
        """Is it this move in the log, maybe on another day? A player can sign two deals with one team within days."""
        deals = {found[1] if (found := DEAL.search(words)) else "" for words in move["words"]}
        same = self.kind == move["kind"] and self.player in move["players"] and self.team in move["teams"]
        return same and apart(self.day, move["day"]) <= NEAR and (not self.deal or self.deal in deals)


def _added(job: Job) -> list[_Added]:
    found = [id_.split(maxsplit=5) for id_ in job.recorded if id_.startswith("Announced ")]
    return [_Added(" ".join(words), *words[1:5], "".join(words[5:])) for words in found if len(words) > 4]


def _by_hand(job: Job, move: dict) -> str:
    """The day a person wrote down for a move that got into the log later."""
    return next((one.day for one in _added(job) if one.is_in(move)), "")


def _moves(table: Table, answers: dict) -> dict[str, str]:
    """Every move in the log: did the job do it? Gives back the ones it didn't, with why that may be."""
    job, missed = table.job, {}
    for move in answers["moves"]:
        words, about = " ".join(move["words"]), ["move", move["id"]]
        if day := job.recorded.get(move["id"]):
            # A waiver and its claim that the job saw on one day are one record, under the day of the claim.
            claims = {
                one["day"] for one in answers["moves"] if one["kind"] == "claim" and one["players"] == move["players"]
            }
            if _by_hand(job, move) == day != move["day"]:
                table.add(about, words, PERSON, f"on {day}", f"on {move['day']}", f"{BY_A_PERSON} with another day")
                continue
            claims |= {one.day for one in _added(job) if one.kind == "claim" and one.player in move["players"]}
            right = day == move["day"] or move["kind"] == "waive" and day > move["day"] and day in claims
            if day == move.get("logged"):  # the days in his rows are compared by themselves
                note = "the job has it under the log's day, and his team announced it earlier"
                table.add(about, words, PERSON, f"on {day}", f"on {move['day']}", note)
                continue
            note, state = BY_A_PERSON if _by_hand(job, move) == day else "", SAME if right else DIFFERENT
            table.add(about, words, state, f"on {day}", f"on {move['day']}", note, serious=not right)
            continue
        if day := _by_hand(job, move):
            right = day == move["day"]
            note = BY_A_PERSON + ("" if right else ", and the log has another day")
            table.add(about, words, SAME if right else PERSON, f"on {day}", f"on {move['day']}", note)
            continue
        asked = any(re.match(rf"{re.escape(move['id'])}\b", one) for one in job.asked)
        # An empty log is one that the job couldn't read.
        new = job.day and f'"{move["id"]}"' not in job.log and move["day"] >= after(job.day, -LATE)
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
            ASKED if asked else "nothing",
            "in the log",
            why,
            serious=not asked and not new,
        )
    mine = {move["id"] for move in answers["moves"]}
    stories = {
        (kind, player) for story in answers["outside_log"] for player, said in story["players"].items() for kind in said
    }
    for id_, day in job.recorded.items():
        if id_ in mine or day < answers["start"]:
            continue
        by_hand = id_.startswith("Announced ")
        words = id_.split()  # such as Announced waive 2026-12-30 PNH 9070
        backed = by_hand and len(words) > 4 and (words[1], words[4]) in stories
        note = (
            "a person added it" + (", and the check found a story" if backed else "")
            if by_hand
            else "it isn't in the log"
        )
        table.add(["move", id_], id_, SAME if backed else ONLY_JOB, "recorded", "nothing", note, serious=not by_hand)
    return missed


def _outside(table: Table, answers: dict) -> None:
    """Moves in a story that the log doesn't have. The check only reads the title, so a person has to look."""
    for story in answers["outside_log"]:
        where = {player: team_of(table.job.files, player, table.season) for player in story["players"]}
        done = bool(where) and all(
            team == GOES
            if story["players"][player] == ["waive"]
            else bool(story["team"]) and team.startswith(story["team"])
            for player, team in where.items()
        )
        moved = any(team_of(table.start, player, table.season) != team for player, team in where.items())
        note = f'{story["day"]}: "{story["title"]}" {story["link"]}'
        names = ", ".join(story["names"]) or "nobody we know"
        status = SAME if done and moved else ONLY_CHECK
        job = ", ".join(where.values()) or "nothing"
        table.add(["story", story["link"]], names, status, job, "a story, and not in the log", note)


def _only_the_job(table: Table, answers: dict, names: dict[str, str]) -> None:
    """What the job changed that the check has nothing on."""
    facts = {tuple(fact["about"]): fact for fact in answers["facts"]}
    start, files, season = table.start, table.job.files, table.season
    for player in sorted({row["player_id"] for one in (start, files) for row in rows(one, "salaries.csv")}):
        before, now = team_of(start, player, season), team_of(files, player, season)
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
        if ("owed", *key) in facts:
            continue
        if old.get(key, (0, False))[0] == new.get(key, (0, False))[0]:
            if old.get(key, (0, False))[1] and not new.get(key, (0, False))[1]:
                table.add(
                    ["confirmed", "owed", *key], names.get(key[1], ""), ONLY_JOB, "confirmed", "being checked", CALLED
                )
        else:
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
    for row in rows(files, "exceptions.csv"):
        if row["season"] != season and row not in rows(start, "exceptions.csv"):
            about, note = ["exception", row["team"], row["exception"], row["season"]], "it's for another season"
            table.add(about, "", ONLY_JOB, row["season"], season, note, serious=True)
    old, new = _exceptions(start), _exceptions(files)
    for key in sorted(old.keys() | new.keys()):
        if key in mine:
            continue
        if old.get(key, (0, False))[0] == new.get(key, (0, False))[0]:
            if old.get(key, (0, False))[1] and not new.get(key, (0, False))[1]:
                table.add(["confirmed", *key], "", ONLY_JOB, "confirmed", "being checked", CALLED)
            continue
        (amount, checking), team = new.get(key, (0, False)), facts.get(("trade exceptions", key[0]), {})
        about, was = ["trade exception", *key], old.get(key, (0, False))[0]
        if why := team.get("not_checked"):
            table.add(about, "", NOT_CHECKED, amount, None, why)
        else:
            note = "the check worked this team's out, and this isn't one" if team else "the check has no move for it"
            table.add(about, "", CHECKING if checking else ONLY_JOB, amount, was, note, serious=not checking)


def _terms(files: Files, player: str, season: str) -> list[dict]:
    """His rows from this season on, apart from dead money."""
    mine = [row for row in rows(files, "salaries.csv") if row["player_id"] == player and row["season"] >= season]
    return sorted((row for row in mine if row["status"] != "waived"), key=lambda row: (row["season"], row["team"]))


def _contracts(table: Table, answers: dict, names: dict[str, str], missed: dict[str, str]) -> None:
    """Every season of every deal. One that was traded or claimed goes along as it is, and nobody else's changes."""
    facts = {tuple(fact["about"]): fact for fact in answers["facts"]}
    everyone = {row["player_id"] for files in (table.start, table.job.files) for row in rows(files, "salaries.csv")}
    for player in sorted(everyone):
        was, now = (_terms(files, player, table.season) for files in (table.start, table.job.files))
        fact, where = facts.get(("contract", player)), facts.get(("team", player))
        name = names.get(player, player)
        if (where or fact or {}).get("move") in missed:
            continue
        if fact is None and where is not None:  # a new deal, or he is gone
            gone = where.get("value") == GOES
            for row in now:
                if row["season"] > table.season:
                    about, note = ["pay", row["team"], player, row["season"]], "he is gone" if gone else SECOND
                    table.add(about, name, ONLY_JOB if gone else NOT_CHECKED, _deal(row), None, note, serious=gone)
            continue
        here = team_of(table.job.files, player, table.season)
        if here != (where.get("value") if where else team_of(table.start, player, table.season)):
            continue  # a wrong team has a row of its own
        want = [dict(zip(("season", *TERMS), one, strict=True)) for one in fact["value"]] if fact else was
        if fact or where:
            want = [row | {"team": here.partition(",")[0]} for row in want]
        _seasons(table, player, name, want, now, fact or {})


def _deal(row: dict) -> str:
    extra = "".join(f" + {row[part]}" for part in MONEY[1:] if row[part] not in ("", "0"))
    return f"{row['team']} {row['status']} {row['cap_hit'] or 'no amount'}{extra}"


def _seasons(table: Table, player: str, name: str, want: list[dict], now: list[dict], fact: dict) -> None:
    """One deal, season by season."""
    fine = True
    for season in sorted({row["season"] for row in (*want, *now)}):
        mine, theirs = ([row for row in part if row["season"] == season] for part in (want, now))

        def same(*columns: str, one: list = mine, other: list = theirs) -> bool:
            return [[row[part] for part in columns] for row in one] == [
                [row[part] for part in columns] for row in other
            ]

        add = partial(table.add, ["contract", player, season], name)
        values = " and ".join(map(_deal, theirs)) or "nothing", " and ".join(map(_deal, mine)) or "nothing"
        if same("team", "status", *MONEY, "option", "guaranteed"):
            if any(one["checking"] for one in mine) and not any(one["checking"] for one in theirs):
                about = ["confirmed", player, season]
                table.add(about, name, ONLY_JOB, "confirmed", "being checked", CALLED)
            continue
        open_option = bool(mine) and "option" in mine[0]["option"] and "picked up" not in mine[0]["option"]
        turned_down = not theirs and open_option
        if turned_down or same("team", "status", *MONEY):
            terms = (" and ".join(f"{r['option']} {r['guaranteed']}".strip() for r in part) for part in (theirs, mine))
            note = "an option or a guarantee changed, and the log never shows that"
            table.add(["terms", player, season], name, ONLY_JOB, *terms, note)
            continue
        fine = False
        if season > fact.get("new_after", "9999"):
            add(NOT_CHECKED, *values, "he signed an extension, and " + SECOND)
        elif not same("team", "status"):
            add(
                DIFFERENT if fact else ONLY_JOB,
                *values,
                "a season of his deal is missing, extra or with another team",
                serious=True,
            )
        elif why := fact.get("not_checked"):
            add(NOT_CHECKED, *values, why)
        elif any(row["checking"] for row in theirs):
            add(CHECKING, *values, "what the deal pays")
        else:
            add(DIFFERENT if fact else ONLY_JOB, *values, "what the deal pays", serious=True)
    if fact and fine:
        seasons = ", ".join(row["season"] for row in want)
        table.add(["contract", player], name, SAME, seasons, seasons, "every season of his deal")


def _others(table: Table, answers: dict) -> None:
    """Exceptions that don't come from trades. What a team used is for the second trial, but one without a move that
    could use any can't have less than before."""

    def them(files: Files) -> Counter:
        found = [row for row in rows(files, "exceptions.csv") if row["exception"] != "trade"]
        return Counter((r["team"], r["exception"], f"{r['status']} {r['amount']}".strip(), r["expires"]) for r in found)

    used = {fact["about"][1] for fact in answers["facts"] if fact["about"][0] in ("pay", "trade exceptions")}
    old, new = them(table.start), them(table.job.files)
    for team, kind in sorted({one[:2] for one in (new - old) + (old - new)}):
        job, check = (", ".join(one[2] for one in part.elements() if one[:2] == (team, kind)) for part in (new, old))
        about, maybe = ["exception", team, kind], team in used or kind == "disabled player"
        note = SECOND if team in used else "the team has no move that could use or change it"
        if kind == "disabled player":
            note = "the league gives these out, and the log never shows it"
        table.add(
            about, "", NOT_CHECKED if maybe else ONLY_JOB, job or "nothing", check or "nothing", note, serious=not maybe
        )


def _locks(table: Table, answers: dict) -> None:
    """A hard cap is never settled by two answers that agree, so the check doesn't work one out. It only says when a
    move may have brought one and the job has none that is as strict."""

    def them(files: Files) -> Counter:
        columns = ("team", "hard_cap", "rule_id", "cause", "date", "season")
        return Counter(tuple(row[part] for part in columns) for row in rows(files, "hard_caps.csv"))

    old, new = them(table.start), them(table.job.files)
    teams = {one[0] for one in new}
    for team, cap, rule, cause, day, season in sorted((new - old).elements()):
        about = ["hard cap", team, rule, day, season]
        table.add(about, cause, PERSON, cap, None, "a person has to confirm every new hard cap")
    for team, cap, rule, cause, day, season in sorted((old - new).elements()):
        if cap != "none" or team not in teams:
            about = ["hard cap", team, rule, day, season]
            table.add(about, cause, PERSON, "taken out", cap, "a person has to confirm every change of a hard cap")
    minimum = {row["player_id"] for row in rows(table.job.files, "trade_facts.csv") if row["minimum_deal"] == "yes"}
    for fact in answers["facts"]:
        what, team, *rest = fact["about"]
        if what == "may lock":
            cap, how = rest[0], fact["how"]
        elif what == "pay" and rest[0] not in minimum:
            cap, how = "first or second apron", f"{fact['name']} signed for more than the minimum, or nobody knows"
        else:
            continue
        has = {one[1] for one in new if one[0] == team}
        if not has & ({"first apron"} if cap == "first apron" else {"first apron", "second apron"}):
            note = f"the move may have brought a {cap} hard cap, because {how}"
            table.add(["hard cap", team], "", PERSON, " and ".join(sorted(has)) or "nothing", None, note)


def _with_what_a_person_added(answers: dict, start: Files, job: Job, sources: dict | None) -> tuple[dict, frozenset]:
    """The answers as they'd be if the log had the moves that only a person has added, and which facts that changes.

    Nothing here decides that such a move was made. But once it was, what it changes can be right or wrong."""
    added, log = [], sources["log"] if sources else []
    names = {row["player_id"]: row["name"] for row in rows(job.files, "players.csv")}
    for one in _added(job):
        same = [move for move in answers["moves"] if one.is_in(move)]
        if one.day < answers["start"] or any(move["day"] == one.day for move in same):
            continue
        if same:  # the log has it on another day. Then it's done once, on the person's day
            late = min(same, key=lambda move: apart(move["day"], one.day))["id"]
            log = [line for line in log if line["id"] != late]
        about = {"id": one.id, "day": one.day, "kind": one.kind, "team": one.team, "player": one.player}
        slug = plain(names.get(one.player, "")).replace(" ", "-") or one.player
        added.append(about | {"slug": slug, "words": f"Signed to a {one.deal}." if one.deal else ""})
    if not added:
        return answers, frozenset()
    if not sources:
        raise ValueError("a person added a move, so the check's saved sources are needed to compare")
    found = work_out(start, sources | {"log": [*log, *added]})
    was = {tuple(fact["about"]): fact for fact in answers["facts"]}
    asked = (fact for fact in found["facts"] if _says(fact) != _says(was.get(tuple(fact["about"]), {})))
    changed = frozenset(tuple(fact["about"]) for fact in asked)
    return answers | {one: found[one] for one in ("facts", "open_picks")}, changed


def _says(fact: dict) -> tuple:
    return fact.get("value"), fact.get("not_checked"), fact.get("waiting")


def compare(answers: dict, start: Files, job: Job, sources: dict | None = None) -> dict:
    """Every fact that either one has. rest counts the rows the job changed in files the check doesn't look at.
    sources is what the answers were worked out from. It's only needed if a person added a move that the log lacks."""
    if answers["moves"] is None:
        return NOTHING | {"why": answers["not_read"]}
    answers, by_hand = _with_what_a_person_added(answers, start, job, sources)
    where = {fact["about"][1]: fact.get("value") for fact in answers["facts"] if fact["about"][0] == "team"}
    table = Table(answers["season"], start, job, where, answers.get("open_picks", []), by_hand)
    missed = _moves(table, answers)
    for fact in answers["facts"]:
        what = fact["about"][0]
        if what == "trade exceptions" and fact.get("not_checked"):
            table.add(fact["about"], "", NOT_CHECKED, None, None, fact["not_checked"])
        elif what not in ("trade exceptions", "may lock", "contract", *OURS):
            _judge(table, fact, missed)
    names = {row["player_id"]: row["name"] for files in (start, job.files) for row in rows(files, "players.csv")}
    _only_the_job(table, answers, names)
    _contracts(table, answers, names, missed)
    _others(table, answers)
    _outside(table, answers)
    _locks(table, answers)
    if "today" in answers:  # answers from before #206 have nothing on these
        compare_rest(table, answers["facts"], missed, names, answers["today"])
    looked_at = {"salaries.csv", "exceptions.csv", "hard_caps.csv", "league.json"}
    rest = {}
    for name in sorted((set(start) | set(job.files)) - looked_at):
        if name.endswith(".csv") and name in start and (changed := not_looked_at(start, job.files, name, table.season)):
            rest[name] = changed
    counts = Counter(row["status"] for row in table.found)
    found = {"compared": True, "facts": table.found, "counts": {one: counts[one] for one in STATUSES}}
    return found | {"serious": [row for row in table.found if row["serious"]], "rest": rest}


def in_words(found: dict) -> str:
    """Everything that isn't the same, and how many are."""
    if not found["compared"]:
        return "Nothing was compared:\n" + "\n".join(f"- {one}" for one in found["why"])
    lines = [", ".join(f"{count} {status}" for status, count in found["counts"].items())]
    lines += [f"- NOT READ, so something can be missing here: {one}" for one in found.get("not_read", [])]
    for status in STATUSES[1:]:
        for row in (row for row in found["facts"] if row["status"] == status):
            about = " ".join(str(part) for part in row["about"])
            mark = "SERIOUS " if row["serious"] else ""
            values = f"the job has {_shown(row['job'])}, the check has {_shown(row['check'])}"
            lines.append(f"- {mark}{status}: {row['name']} ({about}): {values}. {row['note']}")
    if found["rest"]:
        rest = ", ".join(f"{count} in {name}" for name, count in found["rest"].items())
        lines.append(f"Rows the job changed that nothing here looks at: {rest}")
    if shared := found.get("shared_with_the_job"):
        lines.append("Both use these, so a mistake there is in both: " + "; ".join(shared))
    return "\n".join(lines)


def _shown(value: object) -> str:
    return f"${value:,}" if isinstance(value, int) else "nothing" if value is None else str(value)
