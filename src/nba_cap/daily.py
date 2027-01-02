"""The daily job's core. It takes a day, what each source said that day and the data so far, and gives back the new data
and a report. It never goes online and never sends or saves anything. docs/DATA-FORMAT.md describes a saved day.

It does waived players itself. Trades are in daily_trades.py, signings, 10-day and two-way deals in daily_signings.py,
waiver claims in daily_claims.py and extensions in daily_extensions.py. league_days.py has what changes on a known day,
and rosters.py compares every roster. A line it can't work out goes to the owner.
"""

import json
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from functools import partial
from pathlib import Path
from types import MappingProxyType

from . import (
    announced,
    daily_again,
    daily_claims,
    daily_extensions,
    daily_signings,
    daily_trades,
    league_days,
    rosters,
    team_news,
    waivers_end,
)
from .assets import CLEARED as CLEARED_WAIVERS
from .assets import LOCKED_UNDER, UNUSED_OPTION, WAIVED, TradeFacts, in_a_cell
from .daily_again import CHECKING, as_record
from .daily_deals import departure, off_waivers, required_offer, traded_away_once_waived, waived_after_trade
from .data import UNLESS_CLAIMED, UNSURE_UNLESS_CLAIMED, BadData, League, Salary, why_far_off
from .dates import deal_ends, in_season
from .day import (
    AskOwner,
    Done,
    Evidence,
    Line,
    Now,
    Payroll,
    PickSaid,
    RightsTrade,
    Rosters,
    Said,
    Term,
    Waiver,
    pay_report,
    rows,
    without_later,
)
from .dead_money import NOT_CLEARED, dead_money
from .facts import DAYS_ON_WAIVERS, LATE_DAYS, day_in_words, figures, season_of
from .judge import ROUNDING, SITES, STORY, Claim, Judged, Limits, judge, site
from .pages import CLEARED, DEAD_MONEY, KINDS, LOCKS, PICK, SALARY, TERMS, TOTAL, TRADE_EXCEPTION, is_term
from .records import build, league_of
from .required_offers import FILE as OFFERS
from .ten_days import Length, is_ten_day, length, noted

PARTS = (
    *("changed", "looked_again", "to_check", "needs_owner", "ahead_of_the_log", "payrolls", "locks", "rosters"),
    *("announcements", "unmatched", "not_read", "failed", "open"),
)
ENDS = "the end of {}"  # the league has no name for the end of a 10-day deal
# Without a claim in the log this many days after his waivers end, he counts as cleared. Hoops Rumors' lists have 55
# claims since October 2018, and the log has them all, on the same day. A late waiver ends a day later: 3 of the log's
# 73 claims since 2015. How late one can show up isn't known. Ishaan agreed to it on 2026-12-31 (#159).
QUIET_DAYS = 2
HOW_HE_LEFT = ("let_go.csv", "departures.csv", OFFERS)  # a person can fill these in after the job did
PASSED_ON = ("unmatched", "not_read")  # what went wrong while the day was read. It only has to reach the owner


@dataclass(frozen=True)
class Outcome:
    """The records and the league files made from them. files is None if the data was already broken before this run."""

    records: dict[str, str]
    files: dict[str, str] | None
    report: dict


class _Unusable(Exception):
    """Evidence that wasn't read properly. Nothing may change because of it."""


def read_day(path: Path) -> dict:
    """A saved day from its file. One that can't be read comes back empty, and run then says so and changes nothing."""
    try:
        evidence = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return evidence if isinstance(evidence, dict) else {}


def run(
    day: str,
    evidence: dict,
    start: dict[str, str],
    records: dict[str, str],
    undone: Mapping[str, str] = MappingProxyType({}),
) -> Outcome:
    """start is the starting point's files and records is every day's record so far, both as text by name. undone has
    the moves a person took out, by the league's name, with the day of that. They stay out."""
    report = {"day": day} | {part: [] for part in PARTS}
    for part in PASSED_ON:
        if isinstance(evidence.get(part), list):
            report[part] = [str(one) for one in evidence[part]]
    try:
        files = build(start, records)
    except BadData as error:
        return Outcome(records, None, report | {"failed": error.problems})
    try:
        seen = _read(evidence)
    except _Unusable as error:
        return Outcome(records, files, report | {"failed": [f"{error}, so nothing was changed"]})

    logged = [
        {"id": x.id, "day": x.day, "kind": x.kind, "team": x.team, "player_id": x.player, "text": x.text}
        for x in seen.lines
    ]
    records = announced.caught_up(records, [one for one in logged if not announced.ID.fullmatch(one["id"])])
    told_before = {one["id"]: one["announced"] for one in evidence["log"]["lines"] if one.get("announced")}
    begins, counted = json.loads(start["league.json"])["as_of"], waivers_end.days(records)
    seen = replace(seen, lines=tuple(_from_his_day(line, evidence, counted, begins) for line in seen.lines))
    # A day his waivers end that was counted from another day isn't right any more.
    on = {line.id: line.day for line in seen.lines}
    ends = {id_: days for id_, days in waivers_end.recorded(records).items() if counted.get(id_) == on.get(id_)}
    seen = replace(seen, lengths=_lengths(seen, records), recorded_ends=ends)
    for line in [one for one in seen.lines if one.id in seen.lengths and seen.lengths[one.id].read]:
        files, records = _new_end(line, start, files, records, seen, day, report)
    again, corrected = evidence.get("again", []), waivers_end.corrected(records, seen.waivers_end, _free_now(files))
    for one in daily_again.still_open(files, records, corrected):
        if set(one.log) & {*again, *corrected}:
            files, records = _look_again(one, start, files, records, seen, day, report)

    is_new = new_since(start, records, day)
    new = {line.id: line for line in reversed(seen.lines) if is_new(line.id, line.day)}
    report["needs_owner"] += [
        f"{line.id}, {line.day}: {line.text} It's from before our data starts, on {begins}, so fix it there"
        for line in seen.lines
        if line.link and line.day < begins
    ]
    over = [line for line in daily_signings.last_days(seen.lines, seen.lengths) if begins <= line.day <= day]
    for line in sorted([*over, *new.values()], key=_in_order):
        base, now_files = records, files
        try:
            if line.kind == daily_signings.ENDED and (line.id in undone or ENDS.format(line.id) in undone):
                continue
            if line.id in undone:
                raise AskOwner(f"It was undone on {undone[line.id]}, so the job leaves it out")
            if line.kind != daily_signings.ENDED:  # that one is never late, and it's looked at in every run
                base, now_files = _before_guarantee(start, records, files, seen, line)
            done = _move(line, _now(start, base, now_files, seen, line, day))
            if done is None:
                continue
            added = base | {line.day: _with(base.get(line.day), done.move)}
            files, records = build(start, added), added
            report["changed"].append(done.about)
            report["to_check"] += [f"{line.id}, {line.day}: {one}" for one in done.to_check]
            if announced_on := told_before.get(line.id):
                report["to_check"].append(
                    f"{line.id}, {line.day}: it was announced on {announced_on}, and we can't count from then. So the "
                    "day his waivers end can be a day too late (rule S16)"
                )
        except AskOwner as why:
            files, records = now_files, base  # he may be gone, so his pay isn't sure any more either
            report["needs_owner"].append(f"{line.id}, {line.day}: {line.text} {why}")
        except BadData as error:
            report["failed"] += [f"{line.id}, {line.day}: {line.text} {problem}" for problem in error.problems]
    for id_, ends in waivers_end.corrected(records, seen.waivers_end, _free_now(files)).items():
        report["to_check"].append(
            f"{id_}: {waivers_end.FILE} says his waivers end on {ends}. If this is still here once his sources can be "
            "read, change his record by hand"
        )
    left = {one.id for one in new.values()} - _known(records)
    unsure = {one.player for one in seen.lines if one.id in left}
    for when, move, about in league_days.guaranteed(league_of(files), files, records, day, unsure, seen.log_link):
        if move["what"] in undone:
            continue
        when = max(when, begins)  # a record can't be from before the start
        try:
            added = records | {when: _with(records.get(when), move)}
            files, records = build(start, added), added
            report["changed"].append(about)
        except BadData as error:
            report["failed"] += error.problems
    early = [daily_claims.traded_early(line, seen.lines) for line in seen.lines if line.id in new]
    report["to_check"] += list(dict.fromkeys(filter(None, early)))
    report["rosters"] = _rosters(league_of(files), seen, day)
    report["announcements"] = _announcements(league_of(files), seen, evidence, day)
    report["ahead_of_the_log"] = _ahead(league_of(files), seen)
    report["payrolls"] = _payrolls(league_of(files), seen)
    report["locks"] = _locks(league_of(files), seen)
    league = league_of(files)
    for one in daily_again.still_open(files, records):
        facts, picks = daily_again.in_words(one, files, league)
        about = {"log": one.log, "day": one.day, "what": one.move["what"], "facts": facts, "picks": picks}
        report["open"].append(about)
    return Outcome(records, files, report)


def _from_his_day(line: Line, evidence: dict, counted: Mapping[str, str], begins: str) -> Line:
    """A waiver from the day he was waived, if the log has it later. Once it's recorded, its day stays."""
    if line.kind != "waive" or line.link:
        return line
    told = next((one.get("waived", "") for one in evidence["log"]["lines"] if one["id"] == line.id), "")
    day = next((one for one in (counted.get(line.id, ""), told) if begins <= one < line.day), "")
    return replace(line, day=day, logged=line.day) if day else line


def _new_end(
    line: Line,
    start: dict[str, str],
    files: dict[str, str],
    records: dict[str, str],
    seen: Evidence,
    day: str,
    report: dict,
) -> tuple[dict[str, str], dict[str, str]]:
    """The files and records after comparing the end we wrote down for a 10-day deal with today's schedule. If it
    moved, what he's paid does too. If he was taken off the roster on another day, that is taken back."""
    moves = {when: json.loads(text)["moves"] for when, text in records.items()}
    found = [(when, n) for when, those in moves.items() for n, one in enumerate(those) if line.id in one.get("log", [])]
    if not found:
        return files, records
    (when, number), now = found[0], seen.lengths[line.id]
    move = moves[when][number]
    was = noted(move.get("note", ""))
    if was is None:  # a person wrote the record
        return files, records
    links = tuple(f"#{id_.replace(' ', '-')}" for id_ in move["log"])
    after, wrong_day = dict(records), False
    for over, those in moves.items():
        kept = [one for one in those if one.get("log") or not any(link.endswith(links) for link in one["official"])]
        if len(kept) < len(those) and over != now.over:
            after[over], wrong_day = as_record(kept), True
    if was == (now.ends, True) and not wrong_day:
        return files, records

    name = league_of(files).players[line.player].name
    about, deal = f"{line.id}, {line.day}: ", f"{name}'s 10-day deal"
    line = replace(line, day=when)  # an announced move can be in the log under another day
    done, asked = None, filter(None, [daily_signings.same_day_game(line, now, name)])
    try:
        if was[0] != now.ends:
            before = {d: text for d, text in records.items() if d < when} | {when: as_record(moves[when][:number])}
            done = _move(line, _now(start, before, build(start, before), seen, line, day))
            asked = done.to_check
            moves[when][number] = done.move | {"log": move["log"]}
        else:
            moves[when][number] = move | {"note": now.note}
        kept = json.loads(after[when])["moves"]
        after[when] = as_record([moves[when][number] if line.id in one.get("log", []) else one for one in kept])
        new_files = build(start, after)
        now_on = rows(new_files, "salaries.csv", player_id=line.player, season=league_of(new_files).season)
        twice = len([row for row in now_on if row["status"] != "waived"]) > 1
        if twice or daily_signings.signed_before(line, now.over, seen.lines):
            raise BadData([f"{name} has signed again since"])
    except (AskOwner, BadData) as why:
        reason = str(why) if isinstance(why, AskOwner) else f"A later move rests on it. {' '.join(why.problems)}"
        report["to_check"].append(f"{about}by the newest schedule {deal} ends on {now.ends}. {reason}")
        # The rest of the run goes by the end we keep.
        seen.lengths[line.id] = replace(length(when, None, was), read=True)
        return files, records
    if done:
        report["to_check"].append(
            f"{about}the end of {deal} moved from {was[0]} to {now.ends}, by the newest schedule (rule L14)"
            + (". The CBA doesn't say if a moved game changes a deal that is already signed" if was[1] else "")
        )
        still = any((o.day, o.number) == (when, number) for o in daily_again.still_open(new_files, after))
        report["looked_again"].append(done.about | {"settled": not still})
    elif wrong_day:
        report["to_check"].append(f"{about}{deal} ends on {now.ends}, and we ended it on another day (rule L14)")
    report["to_check"] += [about + one for one in asked]
    return new_files, after


def _free_now(files: dict[str, str]) -> str:
    return files["free_agents.csv"] + files.get("let_go.csv", "")


def _look_again(
    one: daily_again.Open,
    start: dict[str, str],
    files: dict[str, str],
    records: dict[str, str],
    seen: Evidence,
    day: str,
    report: dict,
) -> tuple[dict[str, str], dict[str, str]]:
    """The files and records after looking again at a move that isn't settled. A source that has nothing better to say
    changes nothing."""

    def redo(before: dict[str, str]) -> Done | None:
        then = build(start, before)
        for id_ in reversed(one.log):  # a claim's record has the waiver too, and the claim does both
            line = next((line for line in seen.lines if line.id == id_), None)
            if line and (done := _move(line, _now(start, before, then, seen, line, day))):
                return done
        return None

    try:
        better = daily_again.look_again(one, start, records, redo)
    except AskOwner:  # it went in before, so what's missing is only missing today
        return files, records
    except BadData as error:
        report["to_check"].append(
            f"{one.move['what']}, {one.day}: the sources say more now, and a later move rests on what we had. "
            + " ".join(error.problems)
        )
        return files, records
    if not better:
        return files, records
    records, done = better
    before, files = league_of(files), build(start, records)
    if misses := daily_again.too_far_off(before, league_of(files)):
        records = daily_again.with_notes(records, one, misses)
        names = {player: before.players[player].name for player, _ in misses}
        report["to_check"] += [f"{names[player]}'s {season} pay: {why}" for (player, season), why in misses.items()]
    settled = not any((o.day, o.number) == (one.day, one.number) for o in daily_again.still_open(files, records))
    only_cleared = daily_again.only_cleared(one.move, done.move)
    report["looked_again"].append(done.about | {"settled": settled, "only_cleared": only_cleared})
    report["to_check"] += [f"{one.log[-1]}, {one.day}: {what}" for what in done.to_check]
    return files, records


def _now(
    start: dict[str, str], records: dict[str, str], files: dict[str, str], seen: Evidence, line: Line, day: str
) -> Now:
    """The league just before a move. A move that was announced has its own link in place of the log's."""
    said = replace(seen, log_link=line.link or seen.log_link)
    return Now(
        *(files, league_of(files), said, day, partial(_without, start, records), _known(records), start),
        in_writing=partial(league_days.in_writing, start, records),
    )


def _before_guarantee(
    start: dict[str, str], records: dict[str, str], files: dict[str, str], seen: Evidence, line: Line
) -> tuple[dict[str, str], dict[str, str]]:
    """The records and files to work out a move from. A late one can be from before his pay was guaranteed."""
    who = {one.player for one in seen.lines if one.id == line.id}
    base = league_days.undone(records, who, line.day)
    if base == records:
        return records, files
    try:
        return base, build(start, base)
    except BadData:
        raise AskOwner(
            "It's from before his pay was guaranteed, and moves after that are in our data already"
        ) from None


def _in_order(line: Line) -> tuple[str, bool, str, int, str]:
    """A 10-day deal that is over goes first, because it makes room for the day's other moves. The league numbers each
    kind of move by itself, so Trade 9 comes before Trade 10."""
    number = re.search(r"\d+$", line.id)
    return line.day, line.kind != daily_signings.ENDED, line.kind, int(number[0]) if number else 0, line.id


def new_since(
    start: dict[str, str], records: dict[str, str], today: str, undone: Collection[str] = ()
) -> Callable[[str, str], bool]:
    """Tells if a move is new: after the start, in no record and not undone. It takes the league's name for it and its
    day."""
    known = _known(records) | set(undone)
    begins = json.loads(start["league.json"])["as_of"]
    return lambda id_, day: begins <= day <= today and id_ not in known


def names_of(move: dict) -> list[str]:
    """What the job knows a recorded move by: the league's names for it. Two kinds aren't in the log. A guarantee goes
    by what it says, and the end of a 10-day deal by the link to that deal."""
    if move.get("note") == league_days.OURS:
        return [move["what"]]
    ends = [re.search(r"#([A-Za-z]+)-(\d+)$", link) for link in move["official"]]
    return move.get("log") or [ENDS.format(f"{end[1]} {end[2]}") for end in ends if end]


def _lengths(seen: Evidence, records: dict[str, str]) -> dict[str, Length]:
    """How long each 10-day deal in the log lasts, by the league's name for it. It goes by the day of its record."""
    recorded = {
        id_: (day, noted(move.get("note", "")))
        for day, text in records.items()
        for move in json.loads(text)["moves"]
        for id_ in move.get("log", [])
    }
    found = {}
    for one in seen.lines:
        if one.kind == "signing" and is_ten_day(one.text):
            day, known = recorded.get(one.id, (one.day, None))
            lasts = length(day, seen.schedules.get(one.team), known)
            found[one.id] = replace(lasts, link=seen.schedule_links.get(one.team, ""))
    return found


def _known(records: dict[str, str]) -> set[str]:
    """The league's names for the moves in the records."""
    return {one for text in records.values() for move in json.loads(text)["moves"] for one in move.get("log", [])}


def _without(start: dict[str, str], records: dict[str, str], id_: str) -> dict[str, str] | None:
    """The files as they'd be without the record of one move. None if it's in no record, or later ones rest on it.

    What a person said since about how that team let him go rests on it too, and goes with it (rules L9 and L14).
    """
    for day, text in records.items():
        moves = json.loads(text)["moves"]
        kept = [move for move in moves if id_ not in move.get("log", [])]
        if len(kept) < len(moves):
            gone = [
                fact["add"] for move in moves if move not in kept for fact in move["facts"] if _adds_how_he_left(fact)
            ]
            left = records | {day: json.dumps({"moves": kept})}
            try:
                return build(start, {name: _no_answers(text, gone) for name, text in left.items()} if gone else left)
            except BadData:
                return None
    return None


def _adds_how_he_left(fact: dict) -> bool:
    return fact["file"] in HOW_HE_LEFT and "add" in fact


def _no_answers(record: str, gone: list[dict]) -> str:
    """A record without the changes to these rows of the files in HOW_HE_LEFT."""
    moves = json.loads(record)["moves"]
    for move in moves:
        move["facts"] = [
            fact
            for fact in move["facts"]
            if fact["file"] not in HOW_HE_LEFT
            or "change" not in fact
            or not any(fact["change"].items() <= row.items() for row in gone)
        ]
    return json.dumps({"moves": moves})


def _with(record: str | None, move: dict) -> str:
    return as_record([*(json.loads(record)["moves"] if record else []), move])


def _links_of(files: dict[str, str], player: str) -> dict[str, list[str]]:
    """Where the pay in each season of his contract comes from."""
    mine = rows(files, "salaries.csv", player_id=player, status="active")
    return {row["season"]: [link for link in row["source"].split() if site(link)] for row in mine}


def _move(line: Line, now: Now) -> Done | None:
    """What to do for each kind of move. None if there is nothing to do any more."""
    kinds = {
        "waive": _waiver,
        "claim": daily_claims.claim,
        "trade": daily_trades.traded,
        "signing": daily_extensions.extension if _extends(line) else daily_signings.signing,
        "conversion": daily_signings.signing,
        daily_signings.ENDED: daily_signings.ended,
    }
    if line.kind not in kinds:
        raise AskOwner("The job doesn't handle this kind of move yet")
    done = kinds[line.kind](line, now)
    return done and without_later(done, now.files)


def _extends(line: Line) -> bool:
    return line.text.endswith((f"{daily_extensions.VETERAN}.", f"{daily_extensions.ROOKIE}."))


def _waiver(line: Line, now: Now) -> Done | None:
    if daily_claims.claim_of(line, now):
        return None  # the claim is one move with it
    league, seen, today, links = now.league, now.seen, now.today, _links_of(now.files, line.player)
    if line.player not in league.players:
        raise AskOwner("He isn't in players.csv")
    contract = now.contract(line.player)
    if not contract or contract[0].team != line.team:
        raise AskOwner("He isn't on that team in our data")
    if contract[0].status == "active" and daily_signings.on_10_days(now, line):
        raise AskOwner("He's on a 10-day deal, which ends without waivers and still counts in full")
    if season_of(date.fromisoformat(line.day)) != league.season:
        raise AskOwner("It's from another season than our data")
    if any(s.player == line.player and s.team == line.team and s.status == "waived" for s in league.salaries):
        raise AskOwner("They already have dead money for him, and a site can't show which deal a number is for")
    ends = waivers_end.of(line, seen, today)
    facts, pay, cleared = [], [], _cleared(line, now, ends)
    this_season, day_matters = (None, None), False
    checked = {"sources": [seen.log_link], "checked": today}
    if contract[0].status == "two-way":
        for row in contract:
            gone = {"team": line.team, "season": row.season, "player_id": line.player, "status": "two-way"}
            facts.append({"file": "salaries.csv", "remove": gone, "state": "confirmed", "rule": "M2"} | checked)
    else:
        found, this_season, day_matters = _judged(line, contract, now, ends)
        for season, row, judged in found:
            guaranteed = "yes"
            if cleared is None and judged.amount:
                guaranteed = UNLESS_CLAIMED if judged.confirmed else UNSURE_UNLESS_CLAIMED
                judged = replace(judged, confirmed=False, notes=(*judged.notes, NOT_CLEARED))
            fact = _pay_fact(line, season, row, _top_up(row, judged, league), judged, checked, guaranteed)
            if cleared and judged.amount and judged.confirmed:
                fact["sources"] = list(dict.fromkeys([*fact["sources"], *cleared]))
            if "remove" in fact:  # what the contract says is the other half of why nothing counts
                fact["sources"] = [*links[season], *(link for link in checked["sources"] if link not in links[season])]
            facts.append(fact)
            pay.append(pay_report(season, row.cap_hit if row else None, judged))
    if line.player in league.trade_facts:
        gone = {"player_id": line.player}
        facts.append({"file": "trade_facts.csv", "remove": gone, "state": "confirmed", "rule": "S17"} | checked)
    for bonus in (bonus for bonus in league.bonuses if bonus.player == line.player):
        gone = {"player_id": line.player, "season": bonus.season, "amount": bonus.amount, "condition": bonus.condition}
        facts.append({"file": "bonuses.csv", "remove": gone, "state": "confirmed", "rule": "S17"} | checked)
    clears = ends.first
    facts.append(_can_be_signed(line, now, contract[0], ends, cleared))
    about = {"state": "confirmed", "rule": "S16"} | checked
    facts += [{"file": "on_waivers.csv", "remove": row} | about for row in off_waivers(line.player, now)]
    for row in _on_waivers(line, now):
        state = "being checked" if row["checking"] else "confirmed"
        facts.append({"file": "on_waivers.csv", "add": row} | about | {"state": state})
    if change := waived_after_trade(line.player, line.team, line.day, contract, now):
        facts.append({"file": "last_trades.csv", **change, "state": "confirmed", "rule": "L13"} | checked)
    row, sure, to_check = departure(now, replace(league, day=date.fromisoformat(line.day)), contract, WAIVED)
    facts.append({"file": "departures.csv", "add": row} | about)
    facts[-1] |= {"state": "confirmed" if sure else CHECKING, "rule": "L14"}
    offer, asks = required_offer(now, league, contract, checked)
    facts += offer
    to_check += asks
    if contract[0].status == "active":  # a two-way deal has nothing to buy out or stretch
        last = {"team": line.team, "player_id": line.player, "ended": clears}
        last["deal_ends"] = deal_ends(contract) or contract[-1].season + UNUSED_OPTION
        last |= dict.fromkeys(("stretched", "bought_out", "going_by"), "")
        state = "confirmed" if ends.confirmed else CHECKING
        facts.append({"file": "let_go.csv", "add": last} | about | {"state": state})
        if not ends.known and day_matters:
            to_check.append(
                f"If he was waived after 5 PM ET. Then his waivers end on {ends.last}, not {ends.first}, and what he "
                f"is owed changes. A line in {waivers_end.FILE} settles it (rule S17)"
            )
        ask = (
            f"Did the {league.teams[line.team].name} buy {league.players[line.player].name} out, or stretch what they "
        )
        ask += "owe him? Until let_go.csv says so, we can't tell if they can get him back (rule L9)"
        to_check.append(ask)
    if line.logged:
        say = f"The log has this waiver on {line.logged}, and it was announced on {line.day}. We go by {line.day}"
        by_log = [row for row in seen.waivers_end if (row["player_id"], row["waived"]) == (line.player, line.logged)]
        if by_log:
            say += f". His row in {waivers_end.FILE} has the log's day, so it isn't used. Change it to {line.day}"
        to_check.append(say)
    if "traded_away_by" in league.trade_facts.get(line.player, TradeFacts()).unknown:
        to_check.append("whether the team that traded him away has to wait to get him back (rule L13)")
    what = f"The {league.teams[line.team].name} waived {league.players[line.player].name}"
    move = {"what": what, "log": [line.id], "official": [seen.log_link], "facts": facts}
    if pay and today <= ends.last:
        until = clears if ends.known else f"{clears}, or {ends.last} if he was waived after 5 PM ET"
        move["note"] = f"He is on waivers until {until}. If a team claims him, his old team owes nothing"
    about = {"what": what, "day": line.day, "team": line.team, "player": line.player, "pay": pay}
    if cleared:
        about["parts"] = [{"what": "He cleared waivers", "amount": None, "state": "confirmed"}]
    return Done(
        move,
        about,
        to_check,
        cleared,
        Waiver(ends.first, ends.last, ends.links, this_season, day_matters, ends.confirmed),
    )


def _cleared(line: Line, now: Now, ends: waivers_end.Ends) -> tuple[str, ...] | None:
    """The links that show nobody claimed him, or None if we don't know that yet. A source says so, he signs as a free
    agent, or the log stays quiet."""
    for one in now.seen.terms:
        if (one.player, one.team, one.what, one.says) == (line.player, line.team, CLEARED, line.day):
            return (one.claim.link,)
    quiet = date.fromisoformat(line.day) + timedelta(days=ends.days(line.day)[1] + QUIET_DAYS)
    if now.today >= quiet.isoformat():  # _waiver has looked for a claim
        return (now.seen.log_link,)
    after = [one for one in now.seen.lines if one.player == line.player and one.id != line.id]
    signed = any(one.kind == "signing" and line.day < one.day <= now.today for one in after)
    return (now.seen.log_link,) if signed else None


def _can_be_signed(line: Line, now: Now, row: Salary, ends: waivers_end.Ends, cleared: tuple[str, ...] | None) -> dict:
    """His new row in the list of players who can be signed. What the day's sources don't say stays empty. Until it's
    confirmed that nobody claimed him, signing him is only "likely legal", so the row says what we go by."""
    league = now.league
    last = league.trade_facts.get(line.player, TradeFacts()).pay_last_season
    about = {
        "player_id": line.player,
        "years": now.years(line.player),
        "pay_last_season": "" if last is None else last,
    }
    about |= {"waived": line.day, "free_from": ends.first}
    about["old_salary"] = "two-way" if row.status == "two-way" else "" if row.cap_hit is None else row.cap_hit
    about["traded_away_by"] = in_a_cell(traded_away_once_waived(now, line, line.team, now.files))
    today = day_in_words(date.fromisoformat(now.today))
    so_far = waivers_end.goes_by(f"the NBA's log, with no claim on {today}", ends.known)
    about["cleared"] = CLEARED_WAIVERS if cleared else so_far
    sure = cleared and ends.confirmed
    fact = {"file": "free_agents.csv", "add": about, "state": "confirmed" if sure else CHECKING, "rule": "S16"}
    links = list(dict.fromkeys([now.seen.log_link, *ends.links, *(cleared or ())]))
    return fact | {"sources": links, "checked": now.today, "note": ends.note}


def _on_waivers(line: Line, now: Now) -> list[dict]:
    """His contract as it was, which a team that claims him takes over (rule S16)."""
    rows_now = [
        row
        for row in now.rows("salaries.csv", player_id=line.player, team=line.team)
        if row["status"] != "waived" and row["season"] >= now.league.season
    ]
    about = next(iter(now.rows("trade_facts.csv", player_id=line.player)), {})
    facts = {column: about.get(column, "") for column in ("minimum_deal", "likely_bonus", "two_way_ends")}
    blank = dict.fromkeys(facts, "")
    return [
        {column: value for column, value in row.items() if column != "source"}
        | (facts if row["season"] == now.league.season else blank)
        for row in rows_now
    ]


def _judged(
    line: Line, contract: list[Salary], now: Now, ends: waivers_end.Ends
) -> tuple[list[tuple], tuple[int | None, int | None], bool]:
    """What he counts in each season: the season, his row and the judged amount. And what this season comes to with two
    and with three days on waivers, where the pay rules leave one amount, and if the days matter for it."""
    league, seen = now.league, now.seen
    trade_facts = league.trade_facts.get(line.player, TradeFacts())
    waived = date.fromisoformat(line.day)
    later: dict[str, int] = {}
    for bonus in league.bonuses:
        if bonus.player == line.player and bonus.counts:
            later[bonus.season] = later.get(bonus.season, 0) + bonus.amount
    early, late = (
        dead_money(
            contract,
            trade_facts,
            waived,
            signed=_signed(line, seen.lines),
            years=now.sure_years(line.player),
            later_bonuses=later,
            days=days,
        )
        for days in (DAYS_ON_WAIVERS, LATE_DAYS)
    )
    limits = early
    rows = {salary.season: salary for salary in contract}
    said: dict[str, list[Claim]] = {}
    for one in seen.said:
        if (one.player, one.team, one.what) == (line.player, line.team, DEAD_MONEY) and one.season >= league.season:
            said.setdefault(one.season, []).append(one.claim)
    found = []
    for season in sorted(rows.keys() | said.keys()):
        claims, limit, notes = said.get(season, []), limits.get(season, Limits()), ()
        if season == league.season:
            limit, claims, notes = _by_the_hour(line, ends, limit, late[season], claims)
        least = limit.least if season == league.season else None
        judged = judge(claims, limit, least)
        if (
            season == league.season
            and judged.confirmed
            and _rests_on_the_hour(line, judged, ends, early[season], late[season])
        ):
            judged = replace(judged, confirmed=False, by_rule=False)
        found.append((season, rows.get(season), replace(judged, notes=(*judged.notes, *notes))))
    now_early, now_late = early[league.season], late[league.season]
    return found, (now_early.only, now_late.only), _day_matters(now_early, now_late)


def _day_matters(early: Limits, late: Limits) -> bool:
    """Does what he counts depend on how long he was on waivers? Not if more than that was guaranteed."""
    return early != late and (early.most is None or early.most != late.most)


def _rests_on_the_hour(line: Line, judged: Judged, ends: waivers_end.Ends, early: Limits, late: Limits) -> bool:
    """Is this amount only right for one number of days, and doesn't anything but the same story say which? Two sites
    that print it don't settle that, because both can have counted two days by habit."""
    if not _day_matters(early, late):
        return False
    if not ends.known:
        return True
    if late.only is None and ends.days(line.day)[0] == LATE_DAYS:  # we can't tell if they counted the third day
        return True
    return judged.by_rule and ends.one_site and {*map(site, judged.links)} <= {*map(site, ends.links)}


def _by_the_hour(
    line: Line, ends: waivers_end.Ends, early: Limits, late: Limits, claims: list[Claim]
) -> tuple[Limits, list[Claim], tuple[str, ...]]:
    """What the pay rules allow this season, the amounts that can be right, and what to say about the others."""
    if (early.least, early.most) == (late.least, late.most):
        return early, claims, ()
    if not ends.known:  # no single amount follows from the rules, so one source is never enough
        notes = ()
        if early.only is not None and late.most is not None:
            or_else = f"${late.only:,}" if late.only is not None else f"up to ${late.most:,}"
            notes = (f"It's ${early.only:,}, or {or_else} if he was waived after 5 PM ET, and we don't know",)
        return replace(early, most=late.most, slack=0), claims, notes
    days = ends.days(line.day)[0]
    his, other = (early, late) if days == DAYS_ON_WAIVERS else (late, early)
    his, wrong_days = replace(his, slack=0), DAYS_ON_WAIVERS + LATE_DAYS - days
    wrong = [
        one for one in claims if other.only is not None and not his.allow(one.amount) and other.settles(one.amount)
    ]
    notes = tuple(
        f"{one.named} says ${one.amount:,}, which is for {wrong_days} days on waivers, and he has {days}"
        for one in wrong
    )
    return his, [one for one in claims if one not in wrong], tuple(dict.fromkeys(notes))


def _signed(line: Line, lines: Sequence[Line]) -> date | None:
    """The day his deal began, if the log has it. An extension doesn't start a new one, and neither does a trade."""
    days = [
        other.day
        for other in lines
        if other.player == line.player
        and other.kind in ("signing", "conversion")
        and other.day <= line.day
        and "extension" not in other.text.lower()
    ]
    return date.fromisoformat(max(days)) if days else None


def _top_up(row: Salary | None, judged: Judged, league: League) -> int | str:
    """What the tax adds for a cheap minimum deal. It shrinks with his pay."""
    if row is None or row.min_top_up is None:
        return ""
    whole = (row.cap_hit or 0) - (league.trade_facts.get(row.player, TradeFacts()).likely_bonus or 0)
    if judged.amount is None or whole <= 0:
        return row.min_top_up
    return round(row.min_top_up * judged.amount / whole)


def _pay_fact(
    line: Line, season: str, row: Salary | None, top_up: int | str, judged: Judged, checked: dict, guaranteed: str
) -> dict:
    about = {"team": line.team, "season": season, "player_id": line.player}
    fact = {"file": "salaries.csv", "state": "confirmed" if judged.confirmed else "being checked"} | checked
    fact |= {"sources": list(judged.links)} if judged.links else {}
    fact |= {"rule": "S17"} if judged.by_rule else {}
    fact |= {"note": ". ".join(judged.notes)} if judged.notes else {}
    amount = "" if judged.amount is None else judged.amount
    checking = "" if judged.confirmed else judged.source
    if row is None:
        blank = {"unlikely_bonus": "", "min_top_up": "", "option": "", "guaranteed": guaranteed, "just_changed": ""}
        return fact | {"add": about | {"status": "waived", "cap_hit": amount} | blank | {"checking": checking}}
    if judged.amount == 0 and judged.confirmed and judged.by_rule and not judged.links:
        return fact | {"remove": about | {"status": "active"}}
    old = {
        "status": "active",
        "cap_hit": row.pay_cell if row.cap_hit is None else row.cap_hit,
        "unlikely_bonus": "" if row.unlikely_bonus is None else row.unlikely_bonus,
        "min_top_up": "" if row.min_top_up is None else row.min_top_up,
        "option": row.option,
        "guaranteed": row.guaranteed,
        "checking": row.checking,
        "just_changed": row.just_changed,
    }
    new = {
        "status": "waived",
        "cap_hit": amount,
        "unlikely_bonus": 0 if row.unlikely_bonus else old["unlikely_bonus"],
        "min_top_up": top_up,
        "option": "",
        "guaranteed": guaranteed,
        "checking": checking,
        "just_changed": why_far_off(row) if checking and guaranteed != UNLESS_CLAIMED else "",
    }
    changed = [column for column in new if new[column] != old[column]]
    return fact | {
        "change": about | {"status": "active"},
        "from": {column: old[column] for column in changed},
        "to": {column: new[column] for column in changed},
    }


def _ahead(league: League, seen: Evidence) -> list[str]:
    """Players a site shows as waived by a team that the league still has them on. They stay on that team."""
    playing = {(s.player, s.team) for s in league.salaries if s.season == league.season and s.status != "waived"}
    known = {(s.player, s.team, s.season) for s in league.salaries if s.status == "waived"}
    return list(
        dict.fromkeys(
            f"{one.claim.source} shows dead money for {league.players[one.player].name} "
            f"on the {league.teams[one.team].name}"
            for one in seen.said
            if one.what == DEAD_MONEY
            and (one.player, one.team) in playing
            and (one.player, one.team, one.season) not in known
        )
    )


def _rosters(league: League, seen: Evidence, day: str) -> list[str]:
    """Players a site has somewhere else than we do, once that has been so on two days."""
    if not (site := seen.rosters):
        return []
    lines = [*seen.lines, *daily_signings.last_days(seen.lines, seen.lengths)]
    moved = rosters.just_moved(((line.player, line.day) for line in lines), day)
    found = []
    for who, what in rosters.different(league, site.source, site.rows, moved).items():
        if who in site.before:
            story = site.stories.get(who)
            newest = f'. Newest story about him: "{story["title"]}" {story["link"]}' if story else ""
            theirs = next((one for one in seen.news.get("stories", []) if _is_about(one, who)), None)
            said = f'. His team announced: "{theirs["title"]}" {theirs["link"]}' if theirs else ""
            found.append(what + said + newest)
    return found


def _is_about(story: dict, player: str) -> bool:
    return any(one["player"] == player for one in story["moves"])


def _announcements(league: League, seen: Evidence, evidence: dict, day: str) -> list[str]:
    """Moves a team announced that the log and announced.csv don't have, once that has been so on two days."""
    if not seen.news:
        return []
    lines = [*evidence["log"]["lines"], *evidence.get("announced", [])]
    names = {player.id: player.name for player in league.players.values()}
    found = []
    for key, (story, move) in team_news.missing(seen.news, lines).items():
        if key in seen.news["before"]:
            team = league.teams.get(story.get("team", ""))
            called = (team.name, team.full_name) if team else ("", "")
            when = date.fromisoformat(team_news.day_of(story["published"]))
            season = in_season(when, figures(season_of(when)))
            found.append(team_news.in_words(story, move, *called, season, names))
    return found


def _payrolls(league: League, seen: Evidence) -> list[str]:
    """Teams whose total isn't what a site prints. Its total is its own rows added up, so this never confirms an amount.
    It only shows that a player is missing, extra or at another amount."""
    found = []
    for page in seen.payrolls:
        ours, theirs = {}, {}
        for row in league.salaries:
            if (row.team, row.season) == (page.team, league.season) and row.status != "two-way":
                ours[row.player] = ours.get(row.player, 0) + (row.cap_hit or 0)
        for one in page.rows:
            theirs[one.player] = theirs.get(one.player, 0) + one.claim.amount
        more = page.total - sum(ours.values())
        if abs(more) <= max(len(ours), len(theirs)):  # each amount can round by a dollar
            continue
        why = []
        for player in sorted(ours.keys() | theirs.keys(), key=int):
            name = league.players[player].name if player in league.players else f"player {player}"
            if player not in ours:
                why.append(f"it has {name} at ${theirs[player]:,} and we don't have him there")
            elif player not in theirs:
                why.append(f"we have {name} at ${ours[player]:,} and couldn't find him on its page")
            elif abs(ours[player] - theirs[player]) > ROUNDING:
                why.append(f"it has {name} at ${theirs[player]:,} and we have ${ours[player]:,}")
        side = "more" if more > 0 else "less"
        team = league.teams[page.team].name
        total = f"{page.source} has the {team} at ${page.total:,}, which is ${abs(more):,} {side} than ours"
        found.append(f"{total}: {'; '.join(why)}")
    return found


def _locks(league: League, seen: Evidence) -> list[str]:
    """Teams a site shows locked under another apron than we do. The log never shows cash, which locks a team."""
    found = []
    for source, team, theirs in seen.locks:
        ours = {cap.line for cap in league.hard_caps if (cap.team, cap.season) == (team, league.season)}
        if not ours:
            continue
        line = next((name for name in LOCKS if LOCKED_UNDER[name] in ours), None)
        if line != theirs:
            says = {"none": "not locked under an apron"}
            has, have = (says.get(one, f"locked under the {one}") for one in (theirs, line))
            found.append(f"{source} has the {league.teams[team].name} {has}, and we have them {have}")
    return found


# Reading a saved day. A source that changed its page must stop the run, never look like a day with no news.


def _read(evidence: dict) -> Evidence:
    log = evidence.get("log")
    if not isinstance(log, dict) or not _link(log.get("link")):
        raise _Unusable("the NBA's log wasn't read")
    lines = _list(log, "lines")
    if not lines:
        raise _Unusable("the NBA's log is empty")
    every = [_line(one, number) for number, one in enumerate(lines, 1)]
    said, payrolls, picks, locks = [], [], [], []
    for story in _list(evidence, "stories"):
        said += _claims(story, STORY, "claims", "claim")
        picks += _picks(story)
    for page in _list(evidence, "pages"):
        source = page.get("source") if isinstance(page, dict) else None
        if source not in SITES or source == STORY:
            raise _Unusable(f"a page's source is {source!r}")
        rows = _claims(page, source, "rows", f"{source} row")
        said += rows
        if "total" in page:
            if not _whole(page["total"]) or not isinstance(page.get("team"), str):
                raise _Unusable(f"a {source} total needs a team and a whole amount")
            counted = tuple(row for row in rows if isinstance(row, Said) and row.what != TRADE_EXCEPTION)
            payrolls.append(Payroll(source, page["team"], page["total"], counted))
        if "locked" in page:
            if page["locked"] not in LOCKS or not isinstance(page.get("team"), str):
                raise _Unusable(f"a {source} page's locked has to be one of {', '.join(LOCKS)}, with its team")
            locks.append((source, page["team"], page["locked"]))
    again = evidence.get("again", [])
    if not isinstance(again, list) or not all(isinstance(one, str) for one in again):
        raise _Unusable("again has to be a list of the league's names for moves")
    missed = _list(evidence, "announced") if "announced" in evidence else []
    if not all(isinstance(one, dict) and _link(one.get("link")) for one in missed):
        raise _Unusable("an announced move has no link")
    told = [(one, _line(one, number)) for number, one in enumerate(missed, 1)]
    kept = [one["id"] for one in announced.not_in_log(missed, lines)]
    years = evidence.get("experience", {})
    if not isinstance(years, dict) or not all(_whole(count) for count in years.values()):
        raise _Unusable("experience has to be whole years for each player")
    schedules = _schedules(evidence)
    return Evidence(
        log["link"],
        (*every, *(replace(line, link=one["link"]) for one, line in told if line.id in kept)),
        tuple(one for one in said if isinstance(one, Said)),
        tuple(payrolls),
        years,
        terms=tuple(one for one in said if isinstance(one, Term)),
        picks=tuple(picks),
        locks=tuple(locks),
        rosters=_all_rosters(evidence["rosters"]) if "rosters" in evidence else None,
        rights_trades=tuple(
            map(_rights_trade, _list(evidence, "rights_trades") if "rights_trades" in evidence else [])
        ),
        waivers_end=_looked_up(evidence),
        news=_news(evidence["team_news"]) if "team_news" in evidence else {},
        schedules={team: tuple(one["games"]) for team, one in schedules.items()},
        schedule_links={team: one["link"] for team, one in schedules.items()},
    )


def _schedules(evidence: dict) -> dict[str, dict]:
    """Each team's schedule. A team without a schedule isn't in it."""
    found = {}
    for one in _list(evidence, "schedules") if "schedules" in evidence else []:
        good = isinstance(one, dict) and isinstance(one.get("team"), str) and _link(one.get("link"))
        good = good and isinstance(one.get("games"), list) and bool(one["games"])
        if not good or not all(isinstance(day, str) and _is_day(day) for day in one["games"]):
            raise _Unusable("a schedule needs team, link and games, a list of days like 2026-12-26")
        found[one["team"]] = one
    return found


def _looked_up(evidence: dict) -> tuple[dict[str, str], ...]:
    found = _list(evidence, "waivers_end") if "waivers_end" in evidence else []
    for one in found:
        good = isinstance(one, dict) and all(isinstance(one.get(part), str) for part in waivers_end.COLUMNS)
        good = good and _is_day(one["waived"]) and one["ends"] in waivers_end.both(one["waived"]) and _link(one["link"])
        if not good:
            raise _Unusable(f"waivers_end needs {', '.join(waivers_end.COLUMNS)}, and ends two or three days later")
    return tuple(found)


def _is_day(text: str) -> bool:
    try:
        return date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def _rights_trade(one: object) -> RightsTrade:
    columns = ("player_id", "team", "traded_to", "day")
    good = isinstance(one, dict) and all(isinstance(one.get(column), str) and one[column] for column in columns)
    if not good or not _is_day(one["day"]):
        raise _Unusable(f"a trade of draft rights needs {', '.join(columns)}, a day like 2026-06-24")
    return RightsTrade(*(one[column] for column in columns))


def _all_rosters(one: object) -> Rosters:
    columns = {"player_id", "name", "team"}
    good = isinstance(one, dict) and isinstance(one.get("source"), str) and isinstance(one.get("stories", {}), dict)
    good = good and all(isinstance(one.get(name), list) for name in ("rows", "before"))
    if not good or not one["rows"] or not all(isinstance(row, dict) and columns <= row.keys() for row in one["rows"]):
        raise _Unusable(f"rosters needs source, before and rows with {', '.join(sorted(columns))}")
    return Rosters(one["source"], tuple(one["rows"]), frozenset(one["before"]), one.get("stories", {}))


def _news(one: object) -> dict:
    """Announcements only go in the report, but one that isn't written right still means the day wasn't read."""
    try:
        for story in (*one["stories"], *one["elsewhere"]):
            team_news.day_of(story["published"])
            good = _link(story["link"]) and isinstance(story["title"], str)
            good = good and all(isinstance(team_news.Move(**move), team_news.Move) for move in story["moves"])
            if not good:
                raise ValueError
        good = all(isinstance(story["team"], str) for story in one["stories"]) and isinstance(one["before"], list)
    except (KeyError, TypeError, ValueError):
        good = False
    if not good:
        raise _Unusable("team_news needs stories, elsewhere and before, and each story its title, link, day and moves")
    return one


def _list(holder: dict, name: str) -> list:
    if not isinstance(holder.get(name), list):
        raise _Unusable(f"{name} has to be a list")
    return holder[name]


def _whole(value: object) -> bool:
    return type(value) is int and value >= 0


def _link(value: object) -> bool:
    return isinstance(value, str) and value.startswith("https://")


def _line(one: dict, number: int) -> Line:
    columns = ("id", "day", "kind", "team", "player_id", "text")
    if not isinstance(one, dict) or not all(isinstance(one.get(column), str) and one[column] for column in columns):
        raise _Unusable(f"log line {number} needs {', '.join(columns)}")
    if not _is_day(one["day"]):
        raise _Unusable(f"log line {number}: day is {one['day']!r}")
    if one["kind"] not in KINDS.values():
        raise _Unusable(f"log line {number}: kind is {one['kind']!r}")
    for about in ("waived", "announced"):
        if one.get(about) and not _is_day(one[about]):
            raise _Unusable(f"log line {number}: {about} is {one[about]!r}")
    giver = one.get("from", "")
    if not isinstance(giver, str):
        raise _Unusable(f"log line {number}: from is {giver!r}")
    return Line(*(one[column] for column in columns), giver)


def _claims(holder: dict, source: str, name: str, called: str) -> list[Said | Term]:
    if not isinstance(holder, dict) or not _link(holder.get("link")):
        raise _Unusable(f"a {source} has no link")
    found = []
    for number, one in enumerate(_list(holder, name), 1):
        if source == STORY and isinstance(one, dict) and one.get("what") == PICK:
            continue
        about = ("player_id", "team", "season")
        good = isinstance(one, dict) and all(isinstance(one.get(column), str) for column in about)
        good = good and isinstance(one.get("credits", []), list)
        if not good or not all(isinstance(name, str) for name in one.get("credits", [])):
            raise _Unusable(f"{called} {number} needs {', '.join(about)}, what and a whole amount")
        who, what, credits = [one[column] for column in about], one.get("what"), tuple(one.get("credits", []))
        if what in TERMS:
            if not isinstance(one.get("says"), str) or not is_term(what, one["says"]):
                raise _Unusable(f"{called} {number}: {what} is {one.get('says')!r}")
            found.append(Term(*who, what, one["says"], Claim(source, holder["link"], 0, credits=credits)))
            continue
        good = (
            what in (DEAD_MONEY, SALARY, TOTAL, TRADE_EXCEPTION)
            and _whole(one.get("amount"))
            and _whole(one.get("rounded_to", 0))
        )
        if not good or (what == TOTAL and not one.get("seasons")) or not _whole(one.get("seasons", 0)):
            raise _Unusable(f"{called} {number} needs {', '.join(about)}, what and a whole amount")
        claim = Claim(source, holder["link"], one["amount"], one.get("rounded_to", 0), credits)
        found.append(Said(*who, what, claim, one.get("seasons", 1)))
    return found


def _picks(story: dict) -> list[PickSaid]:
    """The picks a story says were traded. _claims has already checked that the story has a link and a list."""
    found = []
    for number, one in enumerate(story["claims"], 1):
        if one["what"] != PICK:
            continue
        good = all(isinstance(one.get(column), str) for column in ("team", "from", "to"))
        if not good or not _whole(one.get("year")) or one.get("round") not in (1, 2):
            raise _Unusable(f"claim {number} is about a pick, so it needs team, year, round, from and to")
        found.append(PickSaid(one["team"], one["year"], one["round"], one["from"], one["to"], story["link"]))
    return found
