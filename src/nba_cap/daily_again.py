"""Moves with a fact that is still being checked, and what happens when a later run looks at one again.

The whole move is worked out again from the day before it, with what the sources say now. The new version replaces the
old one only if it's at least as good: everything that was confirmed is still there, and no number has a weaker source.
"""

import copy
import json
import re
from collections import defaultdict
from collections.abc import Callable, Collection
from dataclasses import dataclass

from . import league_days, waivers_end
from .assets import CLEARED, INJURED_PLAYER, ONCE_OWNED
from .data import UNLESS_CLAIMED, UNSURE_UNLESS_CLAIMED, BadData, League, Salary
from .day import Done, rows
from .dead_money import NOT_CLEARED
from .facts import DAYS_ON_WAIVERS
from .judge import ROUNDING, SOURCES
from .records import build
from .required_offers import FILE as OFFERS
from .unconfirmed import printed_off_by

CHECKING = "being checked"
EXTENSIONS = "rookie_extensions.csv"
# A fact's row, and the column that says it isn't sure. Only these files can say so.
ROWS = {
    "salaries.csv": (("player_id", "season", "cap_hit"), "checking"),
    "exceptions.csv": (("team", "season", "exception"), "unclear"),
    "picks.csv": (("team", "year", "round"), "unclear"),
    "free_agents.csv": (("player_id", "waived"), "cleared"),
}
MISS = re.compile(r"\w+ had \$[\d,]+, and the confirmed amount is .* we allow for")  # what too_far_off says
ABOUT_THE_CHECK = ("state", "sources", "checked", "rule", "note")  # the rest of a fact is what it changes


@dataclass(frozen=True)
class Open:
    """One recorded move that isn't settled. number is its place in that day's record."""

    day: str
    number: int
    move: dict
    facts: list[dict]

    @property
    def log(self) -> list[str]:
        return self.move.get("log", [])


def still_open(files: dict[str, str], records: dict[str, str], also: Collection[str] = ()) -> list[Open]:
    """The moves with a fact that is still being checked, and that no later move has replaced. And the ones in also, by
    their name in the log."""
    found = []
    for day, text in sorted(records.items()):
        for number, move in enumerate(json.loads(text)["moves"]):
            if move.get("note") == league_days.OURS:  # the job looks at guarantees by itself, and they have no amount
                continue
            facts = [fact for fact in move["facts"] if fact["state"] == CHECKING and _row(fact, files)]
            if facts or set(move.get("log", [])) & set(also):
                found.append(Open(day, number, move, facts))
    return found


def _written(fact: dict) -> dict[str, str]:
    cells = fact.get("add") or fact.get("change", {}) | fact.get("to", {})
    return {column: str(value) for column, value in cells.items()}


def _row(fact: dict, files: dict[str, str]) -> dict[str, str] | None:
    """The row that still says what this fact wrote, or None. A record by hand can name a row by only some columns."""
    if fact["file"] == "hard_caps.csv" and "remove" in fact:  # the team stopped showing as having none
        gone = {column: str(value) for column, value in fact["remove"].items() if column in ("team", "season")}
        return gone if "team" in gone and not rows(files, "hard_caps.csv", **gone) else None
    if fact["file"] not in ROWS or "remove" in fact:
        return None
    columns, flag = ROWS[fact["file"]]
    if fact["file"] == "free_agents.csv" and not _not_cleared(fact):
        return None
    cells = _written(fact)
    fits = rows(files, fact["file"], **{column: cells[column] for column in columns if column in cells})
    # Pay that nobody knows has no source, so an empty amount says it isn't settled.
    blank = [row for row in fits if row.get("cap_hit") == "" and row["status"] != "two-way"]
    return next((row for row in fits if row[flag] and cells.get(flag, "") in row[flag]), (blank or [None])[0])


def in_words(one: Open, files: dict[str, str], league: League) -> tuple[list[str], int]:
    """What is still being checked in a move, and how many picks. There can be dozens of those."""
    found, picks = [], 0
    for fact in one.facts:
        row = _row(fact, files) or {}
        if fact["file"] == "picks.csv":
            picks += 1
            continue
        team = league.teams[row["team"]].name if "team" in row else ""
        if fact["file"] == "salaries.csv":
            amount = f"${int(row['cap_hit']):,} from {row['checking']}" if row["cap_hit"] else "no amount yet"
            name = league.players[row["player_id"]].name
            said = f"{name}'s {row['season']} pay from the {team}, {amount}"
        elif fact["file"] == "free_agents.csv":
            said = f"If {league.players[row['player_id']].name} cleared waivers"
        elif fact["file"] == "exceptions.csv":
            said = f"The {row['exception']} exception of the {team}"
        else:
            said = f"If the {team} are locked under an apron"
        found.append(". ".join(filter(None, [said, fact.get("note")])))
    return found, picks


def look_again(
    one: Open, start: dict[str, str], records: dict[str, str], redo: Callable[[dict[str, str]], Done | None]
) -> tuple[dict[str, str], Done] | None:
    """The records with a better version of this move, or None if there isn't one. redo works the move out from the
    records before it. Raises BadData if the better version is there and a later move rests on the old one."""
    moves = json.loads(records[one.day])["moves"]
    before = {day: text for day, text in records.items() if day < one.day}
    if one.number:
        before[one.day] = as_record(moves[: one.number])
    done, had = redo(before), one.move
    if done is not None:
        had = _on_the_right_day(one.move, done)
        _keep_cash(had, done.move)
        _keep_let_go(had, done.move)
        _keep_departures(had, done.move)
        _keep_required_offer(had, done.move, records)
        _keep_waiting(had, done, build(start, before))
        _keep_clearing(had, done)
        _keep_extension(had, done.move)
    if done is None or _same(one.move, done.move) or not _better(had, done.move):
        return None
    done.move["log"] = one.log
    keep_misses(one.move, done.move)
    moves[one.number] = done.move
    after = records | {one.day: as_record(moves)}
    try:
        build(start, after)
    except BadData:  # his pay may have been guaranteed since, and the job works that out again
        who = {
            fact[part]["player_id"]
            for fact in one.facts
            for part in ("add", "change")
            if "player_id" in fact.get(part, {})
        }
        after = league_days.undone(after, who, one.day)
        build(start, after)
    return after, done


def _on_the_right_day(old: dict, done: Done) -> dict:
    """The old record of a waiver as it would be with the day his waivers end that is known now, to compare the new one
    with. An amount that only fits another day goes, so it can't win from the right one."""
    if not (waiver := done.waiver):
        return old
    facts = []
    before = {
        fact["add"].get("free_from") for fact in old["facts"] if fact["file"] == "free_agents.csv" and "add" in fact
    }
    moved = bool(before - {waiver.first})
    for fact in copy.deepcopy(old["facts"]):
        row = fact.get("add", {})
        if fact["file"] == "free_agents.csv" and "free_from" in row:
            row["free_from"] = waiver.first
            row["waived"] = done.about["day"]  # the log can have it later than his team announced it
            fact["sources"] = list(dict.fromkeys([*fact["sources"], *waiver.links]))
            if _not_cleared(fact):
                row["cleared"] = waivers_end.goes_by(row["cleared"], waiver.known)
            else:
                fact["state"] = "confirmed" if waiver.confirmed else CHECKING
        elif fact["file"] == "departures.csv" and row:
            row["day"] = done.about["day"]
        elif fact["file"] == "let_go.csv" and "ended" in row:
            row["ended"] = waiver.first
            if not row["going_by"]:
                fact["state"] = "confirmed" if waiver.confirmed else CHECKING
        elif fact["file"] == "salaries.csv" and waiver.day_matters:
            if not (amount := _written(fact).get("cap_hit")):  # it takes a later season away
                facts.append(fact)
                continue
            new = any(_same_season(fact, one) for one in done.move["facts"])
            fits = [one is not None and abs(int(amount) - one) <= ROUNDING for one in waiver.this_season]
            if waiver.known:
                right = waiver.days(done.about["day"]) - DAYS_ON_WAIVERS
                wrong = fits[1 - right] and not fits[right] or moved and None in waiver.this_season
                if wrong and new:
                    continue
            elif any(fits) and _waits(fact):  # it counted on one of the two
                (fact.get("to") or row)["guaranteed"] = UNSURE_UNLESS_CLAIMED
        facts.append(fact)
    return old | {"facts": facts}


def _keep_cash(old: dict, new: dict) -> None:
    """Carry over the cash a person added, and the lock it brought. The log never shows cash."""

    def lock(fact: dict, part: str) -> dict:
        return fact.get(part, {}) if fact["file"] == "hard_caps.csv" else {}

    paid = {lock(fact, "add").get("team") for fact in old["facts"] if lock(fact, "add").get("rule_id") == "M4"} - {None}
    kept = [_changes(fact) for fact in new["facts"]]
    for fact in old["facts"]:
        by_hand = fact["file"] == "cash.csv" or lock(fact, "add").get("rule_id") == "M4"
        if (by_hand or lock(fact, "remove").get("team") in paid) and _changes(fact) not in kept:
            new["facts"].append(fact)


def _keep_let_go(old: dict, new: dict) -> None:
    """Carry over what a person filled in about a buyout or a stretch in the job's own record. No source says it."""

    def row(fact: dict) -> dict:
        return fact.get("add", {}) if fact["file"] == "let_go.csv" else {}

    said = {tuple(row(fact)[c] for c in ("team", "player_id", "ended")): fact for fact in old["facts"] if row(fact)}
    for i, fact in enumerate(new["facts"]):
        if row(fact) and (by_hand := said.get(tuple(row(fact)[c] for c in ("team", "player_id", "ended")))):
            if row(by_hand).get("bought_out") or row(by_hand).get("stretched"):
                new["facts"][i] = by_hand


def _keep_departures(old: dict, new: dict) -> None:
    """The same for what his contract guaranteed, which a person can look up too. Only an amount that is confirmed now
    and wasn't before takes its place."""

    def about(fact: dict) -> tuple | None:
        row = fact.get("add", {}) if fact["file"] == "departures.csv" else {}
        return tuple(str(row[column]) for column in ("team", "player_id", "day", "how")) if row else None

    had = {about(fact): fact for fact in old["facts"] if about(fact)}
    for i, fact in enumerate(new["facts"]):
        if was := had.get(about(fact)):
            settled = was["state"] != CHECKING and was["add"]["guaranteed"] != ""
            if settled or fact["state"] == CHECKING or fact["add"]["guaranteed"] == "":
                new["facts"][i] = was


def _keep_required_offer(old: dict, new: dict, records: dict[str, str]) -> None:
    """Keep what the first run said about a second-round pick's required offer, unless that was still being checked and
    it's confirmed now and no person has changed it. If it asked a person, the answer is in a move of its own, and a row
    from the job would be there twice."""
    was, now = (next((fact for fact in move["facts"] if fact["file"] == OFFERS), None) for move in (old, new))
    if was and was["state"] == CHECKING and now and now["state"] != CHECKING and not _changed(was, records):
        return
    new["facts"] = [fact for fact in new["facts"] if fact["file"] != OFFERS] + ([was] if was else [])


def _changed(was: dict, records: dict[str, str]) -> bool:
    """Does a later record change the row this fact added?"""
    moves = (move for text in records.values() for move in json.loads(text)["moves"])
    facts = (fact for move in moves for fact in move["facts"] if fact["file"] == was["file"])
    return any(fact["change"].items() <= was["add"].items() for fact in facts if "change" in fact)


def _keep_extension(old: dict, new: dict) -> None:
    """Carry over what a person looked up about a new rookie extension: its trade bonus, or that it's a maximum deal,
    which is then written as a percent. A row that a person confirmed stays as it is."""
    was, now = (next((f for f in move["facts"] if f["file"] == EXTENSIONS and "add" in f), None) for move in (old, new))
    if not was or not now:
        return
    if was["state"] != CHECKING and now["state"] == CHECKING:
        new["facts"][new["facts"].index(now)] = was
        return
    row = was["add"]
    if "%" in f"{row['first_pay']}{row['total']}":
        now["add"] |= {"first_pay": row["first_pay"], "total": row["total"]}
    now["add"] |= {
        column: row.get(column, "") for column, value in now["add"].items() if value == "" and column != "going_by"
    }


def _extension_as_good(old: dict, new: dict) -> bool:
    """Is it the same extension, with nothing left out and no weaker source?"""
    if new["file"] != EXTENSIONS or "add" not in new:
        return False
    was, now = _written(old), _written(new)
    if (was["player_id"], was["starts"]) != (now["player_id"], now["starts"]):
        return False
    if any(value and not now[column] for column, value in was.items() if column != "going_by"):
        return False
    rank = {"": -1} | {name: place for place, name in enumerate(SOURCES)}
    return not was["total"] or rank.get(now["going_by"], len(rank)) <= rank.get(was["going_by"], len(rank))


def _not_cleared(fact: dict) -> bool:
    """Is it the row of a waived player that says it isn't confirmed that he cleared waivers?"""
    return fact["file"] == "free_agents.csv" and _written(fact).get("cleared", "") not in ("", CLEARED)


def _keep_clearing(old: dict, done: Done) -> None:
    """Keep what we had in his row that today's sources don't say. The same for whether he cleared waivers, unless it's
    confirmed now: a source that said so can be gone the next day, and the day on which the log had no claim would be
    another one in every run. And for who traded him away: a person may have put that right, so it's told and not
    changed."""

    def his_row(move: dict) -> dict | None:
        return next((fact for fact in move["facts"] if fact["file"] == "free_agents.csv" and "add" in fact), None)

    was, now = his_row(old), his_row(done.move)
    had, gives = (fact["add"].get("traded_away_by", "") if fact else "" for fact in (was, now))
    if had and gives and had != gives:
        now["add"]["traded_away_by"] = had
        done.to_check.append(
            f"{done.about['what']}: who traded him away this season. His row in free_agents.csv has {had!r}, and the "
            f"trades we know of give {gives!r}. Change the row if that's right (rule L13)"
        )
    if was and now:  # a person can have filled in his years or pay, and a source can be down today
        now["add"] |= {column: was["add"].get(column, "") for column, value in now["add"].items() if value == ""}
    if was and now and now["state"] == CHECKING and ("cleared" not in now["add"] or _not_cleared(now)):
        if "cleared" in was["add"]:
            now["add"]["cleared"] = was["add"]["cleared"]
        now |= {part: was[part] for part in ("state", "sources", "checked")}
    elif was and now:  # its links are also for his years and last season's pay, which a person may have looked up
        now["sources"] = list(dict.fromkeys([*was["sources"], *now["sources"]]))


def _waits(fact: dict) -> bool:
    """Is it what a team owes a player who hadn't cleared waivers?"""
    return fact["file"] == "salaries.csv" and _written(fact).get("guaranteed", "").startswith(UNLESS_CLAIMED)


def _keep_waiting(old: dict, new: Done, files: dict[str, str]) -> None:
    """What he is owed while he hadn't cleared waivers. Today's sources can have less to say than the ones we had, such
    as a story that only a person reads. Then the amount we had stays, and it stops waiting once he has cleared.
    files are from before the move."""
    facts = new.move["facts"]
    for was in filter(_waits, old["facts"]):
        cells = _written(was)
        at = next((i for i, one in enumerate(facts) if _same_season(was, one)), None)
        now = None if at is None else facts[at]
        sure_but_for_a_claim = cells["guaranteed"] == UNLESS_CLAIMED
        if now and ("remove" in now or now["state"] != CHECKING or _written(now).get("guaranteed") == UNLESS_CLAIMED):
            continue
        if now and not sure_but_for_a_claim and _as_good(was, now):
            continue
        kept = was if new.cleared is None else _once_cleared(was, files, sure_but_for_a_claim, new)
        if now:
            facts[at] = kept
        else:
            facts.append(kept)
        said = {
            "season": cells["season"],
            "now": int(amount) if (amount := _before_and_after(was, files).get("cap_hit")) else None,
            "state": kept["state"],
            "source": _before_and_after(was, files)["checking"],
            "notes": [kept["note"]] if kept.get("note") else [],
        }
        for pay in new.about["pay"]:
            if pay["season"] == cells["season"]:
                pay |= said


def _same_season(was: dict, now: dict) -> bool:
    if now["file"] != "salaries.csv":
        return False
    cells = _changes(now).get("remove") or _changes(now).get("from", {}) | _written(now)
    return all(_written(was)[column] == cells.get(column) for column in ("team", "season", "player_id"))


def _row_before(fact: dict, files: dict[str, str]) -> dict[str, str]:
    """The row that a change started from."""
    (row,) = rows(files, "salaries.csv", **{column: str(value) for column, value in fact["change"].items()})
    return row


def _before_and_after(fact: dict, files: dict[str, str]) -> dict[str, str]:
    """His row after this fact. A change only has the cells that aren't what they were, so a player who is owed exactly
    what he was paid has no amount in it."""
    return _written(fact) if "add" in fact else _row_before(fact, files) | _written(fact)


def _once_cleared(was: dict, files: dict[str, str], sure: bool, new: Done) -> dict:
    """The same amount without the claim that could have made it $0."""
    note = ". ".join(filter(None, was.get("note", "").replace(NOT_CLEARED, "").split(". ")))
    fact = {part: held for part, held in was.items() if part != "note"} | ({"note": note} if note else {})
    fact["checked"] = new.move["facts"][0]["checked"]
    fact["sources"] = list(dict.fromkeys([*was.get("sources", []), *new.cleared]))
    says = {"guaranteed": "yes"}
    if sure:
        fact["state"], says = "confirmed", says | {"checking": "", "just_changed": ""}
    if "add" in was:
        return fact | {"add": was["add"] | says}
    row = _row_before(was, files)
    cells = {column: value for column, value in (was["to"] | says).items() if str(value) != row[column]}
    return fact | {"from": {column: was["from"].get(column, row[column]) for column in cells}, "to": cells}


def only_cleared(old: dict, new: dict) -> bool:
    """Is all that's new that he cleared waivers, with the amount as unsure as it was?"""

    def rest(fact: dict) -> tuple:
        changes = _changes(fact)
        for part in ("add", "from", "to"):
            for column in ("guaranteed", "cleared"):
                changes.get(part, {}).pop(column, None)
        return fact["state"] if fact["file"] != "free_agents.csv" else "", changes

    waited = any(map(_waits, old["facts"])) and not any(map(_waits, new["facts"]))
    return waited and [rest(fact) for fact in old["facts"]] == [rest(fact) for fact in new["facts"]]


def keep_misses(old: dict, new: dict) -> None:
    """Carry over what with_notes wrote. The pay is confirmed by now, so nothing would write it again."""

    def about(fact: dict) -> tuple:
        cells = _written(fact)
        return fact["file"], cells.get("player_id"), cells.get("season"), cells.get("status")

    misses = {about(fact): found[0] for fact in old["facts"] if (found := MISS.search(fact.get("note", "")))}
    for fact in new["facts"]:
        if (miss := misses.get(about(fact))) and not MISS.search(fact.get("note", "")):
            fact["note"] = ". ".join(filter(None, [fact.get("note"), miss]))


def too_far_off(before: League, after: League) -> dict[tuple[str, str], str]:
    """Pay that is confirmed now and wasn't before, and was further off than unconfirmed.py allows for. By player and
    season, in words. Each one is a reason to look at that range again."""

    def by_deal(league: League) -> dict[tuple[str, ...], list[Salary]]:
        deals = defaultdict(list)
        for s in league.salaries:
            deals[s.player, s.season, s.status, s.team if s.status == "waived" else ""].append(s)
        return deals

    was, found = by_deal(before), {}
    for key, deals in by_deal(after).items():
        if len(deals) > 1 or len(was[key]) != 1:
            continue  # several short deals with one team, and nothing says which is which
        (old,), (now,) = was[key], deals
        if now.checking or None in (old.cap_hit, now.cap_hit) or (most := printed_off_by(before, old)) is None:
            continue
        if abs(now.cap_hit - old.cap_hit) > most:
            found[now.player, now.season] = (
                f"{old.checking} had ${old.cap_hit:,}, and the confirmed amount is ${now.cap_hit:,}. "
                f"That is further off than the ${most:,} we allow for"
            )
    return found


def with_notes(records: dict[str, str], one: Open, notes: dict[tuple[str, str], str]) -> dict[str, str]:
    """The records with these notes on that move's pay, by player and season, so they can be counted later."""
    moves = json.loads(records[one.day])["moves"]
    for fact in moves[one.number]["facts"]:
        cells = _written(fact)
        if fact["file"] == "salaries.csv" and (note := notes.get((cells.get("player_id"), cells.get("season")))):
            fact["note"] = ". ".join(filter(None, [fact.get("note"), note]))
    return records | {one.day: as_record(moves)}


def as_record(moves: list[dict]) -> str:
    return json.dumps({"moves": moves}, indent=2, ensure_ascii=False) + "\n"


def _same(old: dict, new: dict) -> bool:
    ours, theirs = (
        sorted(
            json.dumps([fact["state"], _changes(fact), waivers_end.DISPUTED in fact.get("note", "")], sort_keys=True)
            for fact in move["facts"]
        )
        for move in (old, new)
    )
    return ours == theirs


def _better(old: dict, new: dict) -> bool:
    """Is there nothing in the old one that the new one lacks or is less sure of? They aren't the same."""
    ours = [_changes(fact) for fact in old["facts"]]
    sure, unsure = ([fact for fact in new["facts"] if (fact["state"] == CHECKING) == open_] for open_ in (False, True))
    for fact in old["facts"]:
        if fact["state"] != CHECKING:
            good = any(_same_or_filled(fact, other) for other in sure)
        elif fact["file"] == "let_go.csv":  # a person wrote it, and the job never knows it
            good = any(_same_or_filled(fact, other) for other in unsure)
        elif fact["file"] == "salaries.csv":
            good = any(_as_good(fact, other) for other in new["facts"])
        elif fact["file"] == "free_agents.csv":
            good = any(_same_or_filled(fact, other, but="cleared") for other in new["facts"])
        elif fact["file"] == EXTENSIONS and "add" in fact:
            good = any(_extension_as_good(fact, other) for other in new["facts"])
        elif "add" in fact:  # an exception from a trade
            good = any(other["file"] == fact["file"] and "add" in other for other in new["facts"])
        else:
            good = True
        if not good:
            return False
    # Outside pay we can't tell which of two unsure versions is weaker, so nothing unsure may be new.
    # A record from before once_owned lacks that column. One where a person filled it in is different, and stays.
    return all(
        _changes(fact) in ours
        or _without(ONCE_OWNED, _changes(fact)) in ours
        or _without(INJURED_PLAYER, _changes(fact)) in ours
        or fact["file"] in ("free_agents.csv", "departures.csv", EXTENSIONS)
        for fact in unsure
        if fact["file"] != "salaries.csv"
    )


def _without(left_out: str, change: dict) -> dict:
    return {
        part: {column: value for column, value in cells.items() if column != left_out}
        if isinstance(cells, dict)
        else cells
        for part, cells in change.items()
    }


def _changes(fact: dict) -> dict:
    """What a fact does to the data, with every value as text."""
    return {
        part: {column: str(value) for column, value in cells.items()} if isinstance(cells, dict) else cells
        for part, cells in fact.items()
        if part not in ABOUT_THE_CHECK
    }


def _same_or_filled(old: dict, new: dict, but: str = "") -> bool:
    """Does the new fact do the same, apart from cells that were empty and aren't any more? but is a column that can
    be different. A record from before injured_player lacks that column, and the job never fills it in."""
    was, now = (_without(INJURED_PLAYER, _changes(fact)) for fact in (old, new))
    for part in ("add", "to"):
        if part in was and part in now:
            blank = [column for column, value in was[part].items() if value == "" and column in now[part]]
            now[part] |= dict.fromkeys(blank, "")
            for cells in (was[part], now[part]):
                cells.pop(but, None)
    return was == now


def _as_good(old: dict, new: dict) -> bool:
    """Is it the same season of his pay, with nothing left out and no weaker source?"""
    if new["file"] != old["file"] or "remove" in new:
        return False
    # A change only has the columns that aren't what they were, so the rest are what the old one started from.
    was, now = _changes(new).get("from", {}) | _written(old), _changes(old).get("from", {}) | _written(new)
    if any(was.get(column) != now.get(column) for column in ("player_id", "season", "team")):
        return False
    sure = not now.get("checking") or now.get("guaranteed") == UNLESS_CLAIMED
    leaves = ("checking", "just_changed") if sure else ("checking",)  # the mark goes once it's confirmed
    if any(value and not now.get(column) for column, value in was.items() if column not in leaves):
        return False
    source = {"": -1} | {name: place for place, name in enumerate(SOURCES)}
    if not was.get("cap_hit"):  # any number is better than none
        return True
    return source[now.get("checking", "")] <= source[was.get("checking", "")]
