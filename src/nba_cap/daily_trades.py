"""What an official trade changes in the data, for the daily job. The log says who went where, and the rules engine
works out the rest: bonuses, exceptions and hard caps. Each fact has its own state, so an open one holds up no other.

The log never says which pick moved, only "draft consideration", and it never shows cash.
"""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction
from itertools import groupby
from math import inf

from . import dates
from .after_trade import likely_bonus_change
from .assets import (
    DISABLED,
    EXCEPTION_KINDS,
    INJURED_PLAYER,
    LOCKED_UNDER,
    MOST_TRADE_BONUS,
    ONCE_OWNED,
    TRADED,
    CapException,
    Pick,
    bonus_cell,
    in_a_cell,
    once_owned_cell,
)
from .bonuses import Arrival, arrives
from .daily_deals import two_way_season
from .data import TRADE_BONUS, League, Salary, why_far_off
from .day import AskOwner, Done, Evidence, Line, Now, PickSaid, pay_report
from .departures import as_cells, leaving, to_ask
from .facts import figures, season_after, season_of
from .injured_player import NOT_THE_PLAYER, leaves_none
from .judge import CAPSHEETS, Claim, Judged, Limits, follows_from, judge
from .limits import current_exceptions
from .matching import Range
from .names import exact
from .pages import SALARY, TRADE_EXCEPTION
from .parcels import Deal, Parcel
from .rookie_extensions import extension_of
from .trade import EXCEPTION_RULES, trade
from .trade_back import traded_away
from .unconfirmed import exception_can_be_used, salary_ranges

PICK_LINE = "0"  # the log's player id for a pick
CHECKING = "We are still checking"
LINES = {"first_apron": "first apron", "second_apron": "second apron", None: "none"}
STRICTER = (None, "second_apron", "first_apron")  # each locks a team tighter than the one before
CAUSES = {
    "T1": "Used the bigger matching rule to get",
    "T3": "Used a trade exception to get",
    "T4": "Combined salaries to get",
    "T8": "Used a signing exception to get",
}
CHECKED_BY_US = (
    "salary matching",
    "hard cap",
    "trade date",
    "trade deadline",
    "July freeze",
    "roster",
)  # needs no pick or cash


@dataclass(frozen=True)
class _Pay:
    """What one player counts for on his new team. now is his amount this season, and later is each season after it."""

    arrival: Arrival
    now: Judged | None  # None if the trade can't change it
    later: dict[str, Judged]


@dataclass
class _Move:
    """The facts for the record and the lines for the report, as they are worked out."""

    league: League
    seen: Evidence
    day: date
    today: str
    facts: list[dict]
    pay: list[dict]
    parts: list[dict]
    to_check: list[str]

    def add(
        self,
        file: str,
        action: dict,
        judged: Judged | bool,
        rule: str,
        note: str = "",
        links: Sequence[str] = (),
    ) -> None:
        """judged is True for something that follows from the log and that rule, and False if it doesn't for sure. links
        are the other pages that it then rests on."""
        by_log = isinstance(judged, bool)
        sure = judged if by_log else judged.confirmed
        cited = [self.seen.log_link, *links] if by_log else list(judged.links) or [self.seen.log_link]
        fact = {"file": file} | action | {"state": "confirmed" if sure else "being checked"}
        fact |= {"sources": cited, "checked": self.today}
        if by_log or judged.by_rule:
            fact["rule"] = rule
        notes = ([note] if note else []) + ([] if by_log else list(judged.notes))
        self.facts.append(fact | ({"note": ". ".join(notes)} if notes else {}))

    def part(self, what: str, amount: int | None, judged: Judged | bool) -> None:
        by_log = isinstance(judged, bool)
        sure = judged if by_log else judged.confirmed
        about = {"what": what, "amount": amount, "state": "confirmed" if sure else "being checked"}
        self.parts.append(about | {"notes": [] if by_log else list(judged.notes)})

    def name(self, player: str) -> str:
        return self.league.players[player].name

    def team(self, team: str) -> str:
        return self.league.teams[team].name


def traded(line: Line, now: Now) -> Done:
    """The log has a line for each player and pick that a team got. line is any one of the trade's."""
    lines = [one for one in now.seen.lines if one.id == line.id]
    league, seen, today = now.league, now.seen, now.today
    deal, considered = _deal(lines, league)
    day = date.fromisoformat(lines[0].day)
    amounts = figures(league.season)
    if season_of(day) != league.season or not amounts:
        raise AskOwner("It's from another season than our data")
    league = replace(league, day=day)
    move = _Move(league, seen, day, today, [], [], [], [])

    known, judged = _printed_pay(league, deal, seen, amounts)
    result, _ = trade(known, deal, all_ways=True)
    teams = {team["team"]["id"]: team for team in result["teams"]}
    pays = _pays(league, known, deal, teams, judged, amounts)
    for parcel in deal.parcels:
        for player in parcel.players:
            _player(move, player, parcel, pays[player])
    sides = {id_: _side(move, known, team, pays) for id_, team in teams.items()}
    for id_, side in sides.items():
        _team(move, known, deal, side, teams[id_])
    _waits(move, deal, sides)
    for giver, taker in considered:
        _picks(move, giver, taker)
    _look_at(move, deal, considered, result, amounts)

    what = _in_words(move, deal, considered)
    about = {"what": what, "day": lines[0].day, "teams": list(deal.teams), "pay": move.pay, "parts": move.parts}
    record = {"what": what, "log": [lines[0].id], "official": [seen.log_link], "facts": move.facts}
    return Done(record, about, move.to_check)


def _deal(lines: Sequence[Line], league: League) -> tuple[Deal, list[tuple[str, str]]]:
    """Who sent whom, and which teams sent draft consideration to which."""
    if any(not line.giver for line in lines):
        raise AskOwner("The log doesn't say which team sent what")
    for line in lines:
        if not {line.giver, line.team} <= set(league.teams):
            raise AskOwner("One of its teams isn't in teams.csv")
        if line.player == PICK_LINE:
            continue
        if line.player not in league.players:
            raise AskOwner(f"Player {line.player} isn't in players.csv")
        contract = league.contract(line.player)
        if not contract or contract.team != line.giver:
            name, team = league.players[line.player].name, league.teams[line.giver].name
            raise AskOwner(f"{name} isn't on the {team} in our data")

    def way(line: Line) -> tuple[str, str]:
        return line.giver, line.team

    lines = sorted(lines, key=way)
    parcels = tuple(
        Parcel(giver, taker, tuple(dict.fromkeys(line.player for line in group if line.player != PICK_LINE)))
        for (giver, taker), group in groupby(lines, way)
    )
    teams = tuple({team for line in lines for team in way(line)})
    return Deal(teams, parcels), list(dict.fromkeys(way(line) for line in lines if line.player == PICK_LINE))


def _in_words(move: _Move, deal: Deal, considered: Sequence[tuple[str, str]]) -> str:
    said = []
    for parcel in deal.parcels:
        sent = [move.name(player) for player in parcel.players]
        sent += ["draft consideration"] * ((parcel.giver, parcel.taker) in considered)
        said.append(f"the {move.team(parcel.giver)} sent {_listed(sent)} to the {move.team(parcel.taker)}")
    return f"In a trade, {', and '.join(filter(None, [', '.join(said[:-1]), said[-1]]))}"


def _listed(words: Sequence[str]) -> str:
    return " and ".join(filter(None, [", ".join(words[:-1]), words[-1]]))


# Pay: his trade bonus (T9), and his other bonuses judged by the new team's last season (M9)


def _printed_pay(league: League, deal: Deal, seen: Evidence, amounts: dict) -> tuple[League, dict[str, Judged]]:
    """This season's pay for each player a source has on his new team, and the league as if his trade bonus were
    what that pay leaves for it. The engine then works out everything else from the pay he really gets."""
    judged = {}
    for parcel in deal.parcels:
        for player in parcel.players:
            full = arrives(league, player, parcel.taker, amounts)
            claims = _claims(seen, player, parcel.taker, league.season, SALARY)
            if not claims or not _can_change(full) or full.rows[0].status == "two-way":
                continue
            limits = _pay_limits(full, league.season, salary_ranges(league, league.contract(player)))
            judged[player] = found = judge(claims, limits)
            if found.amount is not None:
                league = _with_bonus_of(league, player, parcel.taker, found.amount, amounts)
    return league, judged


def _claims(seen: Evidence, player: str, team: str, season: str, what: str) -> list[Claim]:
    return [s.claim for s in seen.said if (s.player, s.team, s.season, s.what) == (player, team, season, what)]


def _can_change(arrival: Arrival) -> bool:
    return bool(arrival.trade_bonus.uncut or arrival.ranges or arrival.changes) or arrival.rows[0].cap_hit is None


def _pay_limits(full: Arrival, season: str, his_pay: Sequence[Range] = ()) -> Limits:
    """From giving up his whole trade bonus to getting all of it. his_pay is what isn't sure about his pay before
    it. Then the rules can't say that two sources who agree are wrong, however far off we'd take his old pay to be."""
    if full.rows[0].cap_hit is None:
        return Limits()
    most = full.rows[0].cap_hit + sum(r.up for r in full.ranges) + (inf if his_pay else 0)
    others = [r for r in full.ranges if r not in full.trade_bonus.ranges]
    least = full.rows[0].cap_hit - full.trade_bonus.seasons.get(season, 0) - sum(r.down for r in others)
    least -= full.rows[0].cap_hit if any(r.down for r in his_pay) else 0
    return Limits(max(0, round(least)), None if most == inf else round(most), full.rows[0].cap_hit)


def _with_bonus_of(league: League, player: str, team: str, amount: int, amounts: dict) -> League:
    """His trade bonus made as big as this pay says. Its share is in proportion to the percent (T9)."""
    facts = dates.trade_facts_of(league, player)
    if facts.trade_bonus == 0:
        return league
    percent = Fraction(MOST_TRADE_BONUS) if facts.trade_bonus is None else facts.trade_bonus

    def at(percent: Fraction) -> tuple[League, Arrival]:
        changed = league.trade_facts | {player: replace(facts, trade_bonus=percent)}
        changed = replace(league, trade_facts=changed)
        return changed, arrives(changed, player, team, amounts)

    without, base = at(Fraction(0))
    whole = at(percent)[1].trade_bonus.uncut
    adds = amount - (base.rows[0].cap_hit or 0)
    if adds <= 0 or not whole:
        return without
    return at(min(percent, percent * adds / whole))[0]


def _pays(
    before_trade: League, league: League, deal: Deal, teams: dict[str, dict], judged: dict[str, Judged], amounts: dict
) -> dict[str, _Pay]:
    """Where no source has his pay yet, it's what the engine gives, without what he had to give up for the trade."""
    pays = {}
    for parcel in deal.parcels:
        counts = {one["player"]: one["trade_bonus"] or {} for one in teams[parcel.taker]["counts"]}
        for player in parcel.players:
            full = arrives(league, player, parcel.taker, amounts)
            gives_up = counts.get(player, {}).get("gives_up", 0)
            arrival = arrives(league, player, parcel.taker, amounts, gives_up) if gives_up else full
            now = None
            if player in judged:
                now = judged[player]
            elif _can_change(full) and full.rows[0].cap_hit is not None:
                now = judge([], replace(_pay_limits(full, league.season), best=arrival.rows[0].cap_hit))
                if now.confirmed:  # judge settles only a zero without a source
                    now = replace(now, confirmed=False, source="our estimate")
            # Once all of his trade bonus is confirmed this season, the rule gives what it adds to each later one.
            whole = arrives(before_trade, player, parcel.taker, amounts).rows[0].cap_hit
            settled = now is not None and now.confirmed and now.amount == whole
            later = {}
            for row, before in zip(arrival.rows[1:], _seasons(league, player)[1:], strict=True):
                if row.cap_hit is not None and row.cap_hit != before.cap_hit:
                    follows = follows_from(now, row.cap_hit) if settled else judge([], Limits(best=row.cap_hit))
                    later[row.season] = follows
            pays[player] = _Pay(arrival, now, later)
    return pays


def _seasons(league: League, player: str) -> list[Salary]:
    """His rows from this season on, in the order that arrives gives them."""
    rows = [s for s in league.salaries if s.player == player and s.season >= league.season and s.status != "waived"]
    return sorted(rows, key=lambda s: s.season)


def _player(move: _Move, player: str, parcel: Parcel, pay: _Pay) -> None:
    extension = extension_of(move.league, player)
    has_bonus = dates.trade_facts_of(move.league, player).trade_bonus != 0  # or might have one
    has_bonus = has_bonus or extension is not None and extension.may_have_bonus  # rule L12
    for before, after in zip(_seasons(move.league, player), pay.arrival.rows, strict=True):
        judged = pay.now if before.season == move.league.season else pay.later.get(before.season)
        row = {"team": parcel.giver, "season": before.season, "player_id": player, "status": before.status}
        _change(move, "salaries.csv", row, {"team": parcel.giver}, {"team": parcel.taker}, True, "M2")
        old = {"cap_hit": before.cap_hit, "checking": before.checking, "unlikely_bonus": before.unlikely_bonus}
        old["just_changed"] = before.just_changed
        new = dict(old)
        if after.bonus_guess is not None:  # this season's no longer says what next season's are (rule L1)
            guessed = {"unlikely_bonus": after.bonus_guess}
            _change(move, "salaries.csv", row | {"team": parcel.taker}, {"unlikely_bonus": ""}, guessed, False, "M9")
            old |= guessed
            new |= guessed
            after = replace(after, unlikely_bonus=after.bonus_guess)
            before = replace(before, unlikely_bonus=after.bonus_guess)
        if judged and judged.amount is not None:
            new |= {"cap_hit": judged.amount, "unlikely_bonus": after.unlikely_bonus}
            if judged.amount != before.cap_hit or judged.confirmed or not before.checking:
                new["checking"] = "" if judged.confirmed else judged.source
            why = TRADE_BONUS if has_bonus else why_far_off(before)
            new["just_changed"] = why if new["checking"] else ""
            move.pay.append(
                {"player": player, "name": move.name(player), "team": parcel.taker}
                | pay_report(before.season, before.cap_hit, judged)
            )
            _change(move, "salaries.csv", row | {"team": parcel.taker}, old, new, judged, "T9")
        elif after.unlikely_bonus != before.unlikely_bonus:  # his pay isn't known, but his bonuses still have to add up
            known = all(bonus.all_known for bonus in pay.arrival.changes)
            new["unlikely_bonus"] = after.unlikely_bonus
            _change(move, "salaries.csv", row | {"team": parcel.taker}, old, new, known, "M9")

    _last_trade(move, player, parcel)
    gone = leaving(move.league, move.league.contract_rows(player), TRADED)
    move.add("departures.csv", {"add": as_cells(gone)}, not gone.going_by, "L14")
    move.to_check += filter(None, [to_ask(move.league, gone)])
    if move.league.contract(player).status == "two-way" and (row := two_way_season(player, parcel.taker, move.league)):
        move.add("two_way_seasons.csv", {"add": row}, True, "L19")
    facts = move.league.trade_facts.get(player)
    if not facts:
        move.to_check.append(f"{move.name(player)} has no row in trade_facts.csv")
        return
    about = {"player_id": player}
    if facts.trade_bonus != 0:
        old = "" if facts.trade_bonus is None else _percent(facts.trade_bonus)
        _change(move, "trade_facts.csv", about, {"trade_bonus": old}, {"trade_bonus": 0}, True, "T9")
    _extension_bonus(move, player)
    old = in_a_cell(facts.traded_away_by)
    if "traded_away_by" in facts.unknown:  # one team would look like all of them
        giver = move.team(parcel.giver)
        move.to_check.append(f"The {giver} traded {move.name(player)} away, and we don't know who else did this season")
    else:
        new = in_a_cell(traded_away(facts.traded_away_by, parcel.giver, move.day))
        _change(move, "trade_facts.csv", about, {"traded_away_by": old}, {"traded_away_by": new}, True, "L13")
    if pay.arrival.changes and facts.likely_bonus is not None:
        more = likely_bonus_change(pay.arrival.changes)
        new = {"likely_bonus": facts.likely_bonus + more}
        sure = all(bonus.all_known for bonus in pay.arrival.changes)
        _change(move, "trade_facts.csv", about, {"likely_bonus": facts.likely_bonus}, new, sure, "M9")
    for b in pay.arrival.changes:
        row = about | {"season": b.season, "amount": b.amount, "condition": b.condition, "own_part": _cell(b.own_part)}
        row |= {"team_part": "" if b.team_part is None else " ".join(b.team_part) or "none"}
        if move.league.bonuses.count(b) > 1:
            raise AskOwner(f"Two bonuses of {move.name(player)}'s look the same in bonuses.csv, and they change")
        old, new = ({"counts": "yes" if counts else "no"} for counts in (b.counts, not b.counts))
        _change(move, "bonuses.csv", row, old, new, b.all_known, "M9")
    if facts.can_veto:
        move.to_check.append(f"{move.name(player)} could block a trade before this one. Check if he still can")


def _extension_bonus(move: _Move, player: str) -> None:
    """Rule L12: a trade bonus in an extension that hasn't started is for the first trade only."""
    his = extension_of(move.league, player)
    if not his or not his.may_have_bonus:
        return
    old = bonus_cell(his)
    _change(
        move,
        "rookie_extensions.csv",
        {"player_id": player},
        {"trade_bonus": old},
        {"trade_bonus": 0},
        True,
        "T9",
    )
    if his.no_bonus_by:
        move.to_check.append(
            f"If {move.name(player)} was paid a trade bonus. Only {his.no_bonus_by} says his new extension has none"
        )
        return
    move.to_check.append(
        f"What the trade bonus in {move.name(player)}'s new extension came to. We count it as $0 if he was already "
        "paid 120% of his rookie scale amount. It's the first real test of that reading (rule L12)"
    )


def _last_trade(move: _Move, player: str, parcel: Parcel) -> None:
    """Rule L13: the trade that brought him here is the one that counts if this team waives him."""
    for old in (one for one in move.league.last_trades if one.player == player):
        if not old.waived or (old.team, old.to) == (parcel.giver, parcel.taker):
            gone = {"player_id": player, "team": old.team, "traded_to": old.to}
            move.add("last_trades.csv", {"remove": gone}, True, "L13")
    row = {"player_id": player, "team": parcel.giver, "traded_to": parcel.taker, "day": move.day.isoformat()}
    move.add("last_trades.csv", {"add": row | {"waived": "", "deal_ends": ""}}, True, "L13")


def _cell(known: bool | None) -> str:
    return "" if known is None else "yes" if known else "no"


def _percent(percent: Fraction) -> str:
    """The way trade_facts.csv has it, such as 7.5."""
    return str(percent.numerator) if percent.denominator == 1 else str(float(percent))


def _change(
    move: _Move,
    file: str,
    row: dict,
    old: dict,
    new: dict,
    judged: Judged | bool,
    rule: str,
    note: str = "",
    links: Sequence[str] = (),
) -> None:
    """A change to one row, if anything in it is new. None is an empty cell."""
    old, new = ({k: "" if v is None else v for k, v in cells.items()} for cells in (old, new))
    if changed := [column for column in new if str(new[column]) != str(old[column])]:
        cells = {"from": {c: old[c] for c in changed}, "to": {c: new[c] for c in changed}}
        move.add(file, {"change": row} | cells, judged, rule, note, links)


# What each team used and got: exceptions (T3, T8), cap room (T6) and hard caps (M4)


@dataclass(frozen=True)
class _Side:
    """One team in the trade. ways are the legal ways to match that no site contradicts, and way is the likeliest."""

    id: str
    sent: list[str]
    got: list[str]
    ways: list[dict]
    way: dict | None
    printed: dict[
        str, list[Claim]
    ]  # what each source says is left of its trade exceptions, by the player it traded for them
    up_to_date: bool  # Capsheets' page for the team already has this trade in it
    pay_known: bool  # his old pay for someone it sent, and his new pay for someone it got
    pages: tuple[str, ...]  # the pages that rule out a way
    contradicted: bool  # its page rules out every way we know


def _side(move: _Move, league: League, team: dict, pays: dict[str, _Pay]) -> _Side:
    id_, match = team["team"]["id"], team["checks"][0]
    sent, got = ([one["player"] for one in team[part] if not one["two_way"]] for part in ("sends", "gets"))
    theirs = [s for s in move.seen.said if (s.team, s.what, s.claim.source) == (id_, SALARY, CAPSHEETS)]
    page = {one.player for one in theirs}
    up_to_date = bool(page) and set(got) <= page and not set(sent) & page
    printed = _printed(move, id_, sent, got, up_to_date)
    # A way that needs our own call, or an amount for an exception that sources disagree on, is for a person to look at
    ours = match["leans"] or any(fact["rule"] in ("T3", "T8", "L15") for fact in match["rests_on"])
    ways = [match, *match["other_ways"]] if match["result"] == "pass" and not ours else []
    pages, contradicted = (), False
    if up_to_date:  # a way that locks the team tighter than the page shows isn't the one it used
        shown = [STRICTER.index(LOCKED_UNDER[line]) for _, team_, line in move.seen.locks if team_ == id_]
        fit = [way for way in ways if all(STRICTER.index(way["locks_under"]) <= one for one in shown)]
        contradicted = bool(ways) and not fit
        if fit and len(fit) < len(ways):
            pages = tuple(dict.fromkeys(one.claim.link for one in theirs))
        ways = fit or ways
    way = max(ways, key=lambda way: _fits(way, league, printed), default=None)
    checking = any(move.league.contract(player).checking for player in (*sent, *got))
    pay_known = not checking and all(pays[player].now is None or pays[player].now.confirmed for player in got)
    return _Side(id_, sent, got, ways, way, printed, up_to_date, pay_known, pages, contradicted)


def _is_broken(check: dict) -> bool:
    """By our data it can't be done. Likely counts too if that rests on a figure of ours, which must then be wrong."""
    on_figures = check["result"] == "likely broken" and any(fact["figure"] for fact in check["rests_on"])
    return check["result"] == "broken" or on_figures


def _team(move: _Move, league: League, deal: Deal, side: _Side, team: dict) -> None:
    if not side.sent and not side.got:
        return
    _new_exceptions(move, deal, side)
    gone = _gone_with_him(move, league, side)
    _used_exceptions(move, league, side, gone)
    match = team["checks"][0]
    if side.way:
        _lock(move, side, team, match)
    elif side.got:
        name = move.team(side.id)
        broken = _is_broken(match)
        why = "By our rules it isn't legal for them" if broken else "Something it needs isn't known"
        move.to_check.append(f"How the salaries match for the {name}, with any exception or hard cap. {why}")


def _printed(
    move: _Move, team: str, sent: Sequence[str], got: Sequence[str], up_to_date: bool
) -> dict[str, list[Claim]]:
    """Leaves out a page from before the trade, which would show the old amounts."""
    found: dict[str, list[Claim]] = {}
    for one in move.seen.said:
        if (one.team, one.season, one.what) != (team, move.league.season, TRADE_EXCEPTION):
            continue
        if one.claim.source == CAPSHEETS and not up_to_date:
            continue
        # Capsheets types these by hand, and once named one after the player the team got.
        player = sent[0] if one.player in got and len(sent) == 1 else one.player
        found.setdefault(player, []).append(one.claim)
    return found


def _fits(way: dict, league: League, printed: dict[str, list[Claim]]) -> int:
    """How many of the amounts that a source prints this way gives."""
    left = {e["player"]: e["amount"] for e in way["new_exceptions"]}
    left |= {_made_by(league, league.exceptions[key]): amount for key, amount in _left(way).items()}
    return sum(any(c.amount == amount for c in printed.get(player, ())) for player, amount in left.items())


def _left(way: dict) -> dict[int, int]:
    """What is left of each exception it uses, by its place in the league's list."""
    return {piece["exception"]["key"]: piece["exception"]["left"] for piece in way["pieces"] if piece["exception"]}


def _not_sure(way: dict, key: int) -> bool:
    """Does the rule leave open how much of that exception is used (rule L12)?"""
    used = (piece["exception"] for piece in way["pieces"] if piece["exception"])
    return any(one["not_sure_because_of"] for one in used if one["key"] == key)


def _made_by(league: League, exception: CapException) -> str:
    """The player whose trade made it, from its text. Empty if that isn't one player we have."""
    if exception.kind != "trade" or not (text := re.match(r"Made by trading (.+?)( to [A-Z]{3})?$", exception.detail)):
        return ""
    fits = [id_ for ids in exact(text[1], {p.id: p.name for p in league.players.values()}) for id_ in ids]
    return fits[0] if len(fits) == 1 else ""


def _judge_exception(side: _Side, claims: Sequence[Claim], amount: int | None, sure: bool) -> Judged:
    """amount is what the rules give for the way we think they matched. sure is if that's the only amount it can be."""
    limits = Limits(amount, amount, amount) if sure and amount is not None else Limits(best=amount)
    found = judge(claims, limits)
    if claims or not side.up_to_date or not amount:  # nobody prints a zero
        return found
    return replace(found, notes=(*found.notes, f"{CAPSHEETS} doesn't list it"))


def _still(judged: Judged) -> str:
    if judged.confirmed:
        return ""
    return f"The amount comes from {judged.source}. {CHECKING}" if judged.source else f"Not published. {CHECKING}"


def _new_exceptions(move: _Move, deal: Deal, side: _Side) -> None:
    """A team with several players can often match in more than one way. A site that prints exactly what one of them
    gives settles which way it was."""
    went_to = {player: parcel.taker for parcel in deal.out_of(side.id) for player in parcel.players}
    new = {e["player"]: e["amount"] for e in side.way["new_exceptions"]} if side.way else {}
    open_ = {e["player"] for e in side.way["new_exceptions"] if e["not_sure_because_of"]} if side.way else set()
    if side.way:
        open_ |= {player for player in side.sent if leaves_none(side.way["injured"], player)}
    ends = dates.a_year_on(move.day).isoformat()
    for player in side.sent:
        claims = side.printed.get(player, [])
        if not claims and player not in new:
            continue
        judged = _judge_exception(
            side, claims, new.get(player, 0 if side.way else None), side.pay_known and player not in open_
        )
        if judged.amount == 0:
            continue
        said = f"The {move.team(side.id)} have a new trade exception for {move.name(player)}, until {ends}"
        move.part(said, judged.amount, judged)
        if not any((e.team, e.season) == (side.id, move.league.season) for e in move.league.exceptions):
            # One row would look like all the exceptions it has.
            move.to_check.append(f"{said}. It isn't in our data, because we don't know their other exceptions")
            continue
        what = f"Made by trading {move.name(player)} to {went_to[player]}"
        row = {"team": side.id, "season": move.league.season, "exception": "trade", "status": "available"}
        row |= {"amount": "" if judged.amount is None else judged.amount, "expires": ends, "locks_under": "none"}
        move.add(
            "exceptions.csv",
            {"add": row | {"detail": what, "unclear": _still(judged), INJURED_PLAYER: ""}},
            judged,
            "T3",
        )


def _gone_with_him(move: _Move, league: League, side: _Side) -> set[int]:
    """Rule L15: once the team sends the injured player, the exception for him is gone, whether it used it in the trade
    or not. Gives the ones that are settled here, by their place in the league's list."""
    settled = set()
    for key, e in current_exceptions(league, side.id):
        usable = e.kind == DISABLED and exception_can_be_used(league, e)
        if not usable or not side.sent or e.injured_player not in (None, *side.sent):
            continue
        if e.status == "used up" and not e.injured_player:
            continue
        row = {"team": side.id, "season": e.season, "exception": e.kind, "status": e.status, "detail": e.detail}
        row |= {"expires": e.expires.isoformat() if e.expires else ""}
        row |= {"amount": "" if e.amount is None else e.amount} if e.kind == DISABLED else {}  # a team can have two
        old = {"status": e.status, "amount": e.amount, "expires": row["expires"], "detail": e.detail}
        old |= {"unclear": e.unclear}
        if e.status == "used up":
            new = old | {"unclear": ""}  # used or not, it's gone with him
        elif e.injured_player:
            name = move.name(e.injured_player)
            new = {"status": "not available", "amount": "", "expires": "", "unclear": ""}
            new |= {"detail": f"Lost when {name} was traded"}
            move.part(f"The {move.team(side.id)} no longer have the exception for {name}'s injury", None, True)
        else:
            new = old | {"unclear": f"{NOT_THE_PLAYER}. {CHECKING}"}
        _change(move, "exceptions.csv", row, old, new, bool(e.injured_player), "L15")
        settled.add(key)
    return settled


def _used_exceptions(move: _Move, league: League, side: _Side, settled: Collection[int]) -> None:
    ours = {
        key: e
        for key, e in enumerate(league.exceptions)
        if (e.team, e.season, e.status) == (side.id, league.season, "available")
        and (e.expires is None or e.expires >= move.day)
        and key not in settled
    }
    amounts = figures(league.season)
    left = _left(side.way) if side.way else {}
    lost = {one["key"] for one in side.way["gives_up"]} if side.way else set()
    fits = {key for way in side.ways for key in _left(way)}
    could = [
        e
        for key, e in ours.items()
        if EXCEPTION_RULES.get(e.kind) in ("T3", "T8") or e.kind == DISABLED and (key in fits or not side.ways)
    ]
    name_of = move.team(side.id)
    for key, e in ours.items():
        claims = side.printed.get(_made_by(league, e), [])
        row = {"team": side.id, "season": e.season, "exception": e.kind, "status": e.status, "detail": e.detail}
        row |= {"expires": e.expires.isoformat() if e.expires else ""}
        row |= {"amount": "" if e.amount is None else e.amount} if e.kind == DISABLED else {}  # a team can have two
        old = {"status": e.status, "amount": e.amount, "expires": row["expires"], "detail": e.detail}
        old |= {"unclear": e.unclear}
        name = f"{e.kind} exception{f' ({e.detail})' if e.detail else ''}"
        if key in lost:
            sure = side.pay_known and all(key in {one["key"] for one in way["gives_up"]} for way in side.ways)
            unclear = "" if sure else f"Whether they gave it up to use cap room. {CHECKING}"
            new = {"status": "not available", "amount": "", "expires": "", "detail": "Given up to use cap room"}
            _change(move, "exceptions.csv", row, old, new | {"unclear": unclear}, sure, "M7")
            move.part(f"The {name_of} gave up their {name}", None, sure)
            continue
        # Another exception can only have shrunk. A site that has more than us disagreed before this trade.
        shrank = side.got and claims and not e.unclear and all(claim.amount < e.amount for claim in claims)
        if key in left:
            # A site that shows less than before settles which exception it was, and then the rule settles the amount.
            only = len(could) == 1 and all(_left(way).get(key) == left[key] for way in side.ways)
            if e.kind == DISABLED:  # no site prints that it's gone, only what the players they sent left
                best = _fits(side.way, league, side.printed)
                fit = [way for way in side.ways if _fits(way, league, side.printed) == best]
                only = only or best > 0 and all(key in _left(way) for way in fit)
            settled = (bool(claims) or only) and not _not_sure(side.way, key)
            judged = _judge_exception(side, claims, left[key], side.pay_known and settled)
        elif shrank:
            judged = judge(claims, Limits())
        elif side.way or not side.got or e not in could or e.unclear or claims:
            continue
        else:
            unclear = f"The trade on {move.day} may have used it. {CHECKING}"
            _change(move, "exceptions.csv", row, old, old | {"unclear": unclear}, False, "T3")
            continue
        if judged.amount == e.amount:  # a source still has all of it, so another one was used
            continue
        status = "available" if judged.amount != 0 else "used up"
        new = old | {"status": status, "amount": judged.amount, "unclear": _still(judged)}
        _change(move, "exceptions.csv", row, old, new, judged, EXCEPTION_KINDS[e.kind].rule)
        shrinks = EXCEPTION_KINDS[e.kind].shrinks and move.day >= date.fromisoformat(amounts["exceptions_shrink_from"])
        if (
            shrinks and judged.amount and e.amount and e.on_january_10 is None
        ):  # rule S12 goes by what was unused that day
            was = {"team": side.id, "season": e.season, "exception": e.kind, "amount": e.amount}
            move.add("january_10.csv", {"add": was}, judged, "S12")
        move.part(f"The {name_of} used some of their {name}. This is what is left", judged.amount, judged)


def _lock(move: _Move, side: _Side, team: dict, match: dict) -> None:
    """hard_caps.csv can't say that a lock isn't sure, so one that isn't only takes away that the team has none. Then
    nobody can call it free to spend."""
    way, season = side.way, move.league.season
    if off := team["lock_if_off"]:
        said = (
            f"could be locked under the {LINES[off['line']]} (rule {off['rule']}), if pay that isn't confirmed is off"
        )
        move.to_check.append(f"The {move.team(side.id)} {said}. It isn't in our data until someone checks")
        if not way["locks_under"] and any(
            (cap.team, cap.season, cap.line) == (side.id, season, None) for cap in move.league.hard_caps
        ):
            gone = {"team": side.id, "season": season, "hard_cap": "none"}
            move.add("hard_caps.csv", {"remove": gone}, False, off["rule"], links=side.pages)
    if not (line := way["locks_under"]):
        return
    sure = side.pay_known and not side.contradicted and all(one["locks_under"] == line for one in side.ways)
    sure = sure and not match["lock_may_be_avoided_by"] and not match["depends_on"]
    had = [cap.line for cap in move.league.hard_caps if (cap.team, cap.season) == (side.id, season)]
    later = season_after(season) if dates.after_season(move.day, figures(season)) else None
    next_caps = [cap for cap in move.league.hard_caps if (cap.team, cap.season) == (side.id, later) and cap.line]
    if not sure and any(STRICTER.index(one) >= STRICTER.index(line) for one in had):
        if later is None or any(STRICTER.index(cap.line) >= STRICTER.index(line) for cap in next_caps):
            return  # an earlier move locked it at least this tight, so nothing is open
    said, rule = f"locked under the {LINES[line]} (rule {way['lock_rule']})", way["lock_rule"]
    move.part(f"The {move.team(side.id)} are {said}", None, sure)
    if None in had:
        gone = {"team": side.id, "season": season, "hard_cap": "none"}
        move.add("hard_caps.csv", {"remove": gone}, sure, rule, links=side.pages)
    if not sure:
        move.to_check.append(f"The {move.team(side.id)} are probably {said}. It isn't in our data until someone checks")
        return
    names = _listed([one["name"] for one in team["gets"] if not one["two_way"]])
    row = {"team": side.id, "season": season, "hard_cap": LINES[line], "rule_id": rule}
    row |= {"cause": f"{CAUSES[rule]} {names}", "date": move.day.isoformat()}
    move.add("hard_caps.csv", {"add": row}, True, rule, links=side.pages)
    if later:
        move.add("hard_caps.csv", {"add": row | {"season": later}}, True, "L1", links=side.pages)


# Waiting dates (T13)


def _waits(move: _Move, deal: Deal, sides: dict[str, _Side]) -> None:
    until = dates.combine_from(move.day, figures(move.league.season)).isoformat()
    for parcel in deal.parcels:
        side = sides[parcel.taker]
        ways = side.ways
        for player in parcel.players:
            facts = move.league.trade_facts.get(player)
            if not facts or move.league.contract(player).status == "two-way":
                continue
            by_room = [any(p["rule"] == "T6" and _has(p, player) for p in way["pieces"]) for way in ways]
            sure = bool(ways) and len(set(by_room)) == 1 and not side.contradicted
            new = "none" if by_room and all(by_room) else until  # the longer wait is the safe one
            old = "" if "combine_from" in facts.unknown else str(facts.combine_from or "none")
            about = {"player_id": player}
            _change(
                move,
                "trade_facts.csv",
                about,
                {"combine_from": old},
                {"combine_from": new},
                sure,
                "T13",
                links=side.pages,
            )
            if not sure:
                why = f"or he can be combined with others now if the {move.team(side.id)} used cap room (rule T13)"
                move.to_check.append(f"{move.name(player)} waits until {until}, {why}")


def _has(piece: dict, player: str) -> bool:
    return any(one["player"] == player for one in piece["gets"])


# Picks. Nothing here decides who owns one


def _picks(move: _Move, giver: str, taker: str) -> None:
    """Mark the picks a story names. If none does, it could be any pick the team could send, so all of them are open."""
    named = [p for p in move.seen.picks if (p.giver, p.taker) == (giver, taker)]
    could = [p for p in move.league.picks if _could_send(p, giver)]
    keys = {(p.team, p.year, p.round): p for p in named}
    moved = [p for p in could if (p.team, p.year, p.round) in keys]
    teams = f"The {move.team(giver)} sent the {move.team(taker)}"
    lost = [one for one in keys if one not in {(p.team, p.year, p.round) for p in moved}]
    if lost:
        shown = ", ".join(f"{move.team(t) if t in move.league.teams else t}' {y} round {r}" for t, y, r in lost)
        move.to_check.append(f"A story says {teams[0].lower()}{teams[1:]} a pick our data doesn't give them: {shown}")
    if moved and not lost:
        shown = _listed([_pick_in_words(move, p) for p in moved])
        why = f"{teams} this pick in the trade on {move.day}. The terms aren't checked yet"
        said = f"{teams} {shown}. Check the terms, and if anything else moved"
    else:
        moved = could
        why = f"{teams} draft consideration on {move.day}, and it isn't known yet if this pick was in it"
        said = (
            f"{teams} draft consideration, and the log doesn't say what. {len(could)} picks are unclear until we know"
        )
    for pick in moved:
        _open(move, pick, taker, why, keys.get((pick.team, pick.year, pick.round)))
    # A swap can send one of the other team's picks back, and the log shows it the same way.
    move.to_check.append(
        f"{said}. If it was a swap, a pick of the {move.team(taker)}' can change too, and it isn't marked. "
        "Once the terms are known, once_owned in picks.csv needs the teams that owned the pick outright and put them "
        "on it (rule P5)"
    )
    move.part(said, None, False)


def _could_send(pick: Pick, team: str) -> bool:
    return not pick.taken_away and not pick.frozen and team in (pick.owner, *pick.could_go_to)


def _pick_in_words(move: _Move, pick: Pick) -> str:
    return f"the {move.team(pick.team)}' {pick.year} {'first' if pick.round == 1 else 'second'}-round pick"


def _open(move: _Move, pick: Pick, taker: str, why: str, named: PickSaid | None) -> None:
    """The pick has no sure owner until someone checks it. A trade before this one that day may have opened it too."""
    row = {"team": pick.team, "year": pick.year, "round": pick.round}
    could = tuple(dict.fromkeys((*([pick.owner] if pick.owner else []), *pick.could_go_to, taker)))
    if len(could) < 2:  # it was sent back to the only team that could have it, so nothing about it is open
        return
    old = {"owner": pick.owner, "could_go_to": " ".join(pick.could_go_to), "terms": pick.terms, "unclear": pick.unclear}
    unclear = f"{pick.unclear}. {why}" if pick.unclear else why
    new = {"owner": "", "could_go_to": " ".join(could), "terms": pick.terms or "Not known yet", "unclear": unclear}
    # Who put the terms on it isn't known either, until a person reads them (rule P5)
    old[ONCE_OWNED], new[ONCE_OWNED] = once_owned_cell(pick), ""
    judged = Judged(None, False, "", (named.link,)) if named else False
    linked = [one for one in move.league.linked_firsts if (pick.team, pick.year) in one.picks and pick.round == 1]
    for group in linked:
        gone = {"picks": " ".join(f"{team}-{year}" for team, year in group.picks)}
        fact = {"file": "linked_firsts.csv", "remove": gone}
        if not any(one.get("remove") == gone for one in move.facts):
            move.add(fact["file"], {"remove": gone}, False, "P1", why)
    _change(move, "picks.csv", row, old, new, judged, "P1")


def _look_at(move: _Move, deal: Deal, considered: Sequence[tuple[str, str]], result: dict, amounts: dict) -> None:
    """What a person has to look at, because the log doesn't show it or our rules don't fit it."""
    for id_ in deal.teams:
        if not any(id_ == giver for giver, _ in considered) and not any(p.players for p in deal.out_of(id_)):
            name = move.team(id_)
            move.to_check.append(f"What the {name} sent. The log shows nothing, and it never shows cash (rule M4)")

    move.to_check.append(
        "If any cash moved, and how much. The log never shows it, and each payment needs a row in cash.csv (rule L11), "
        "with the team that sent it locked under the second apron in hard_caps.csv (rule M4)"
    )

    move.to_check.append(
        "If the draft rights to anyone moved. The log never shows those either. His row in draft_rights.csv needs the "
        "new team, the day in since, and the team that sent them at the end of traded_away_by (rules P5 and L13). A "
        "first-round pick's hold in holds.csv moves too (rule M6)"
    )

    def broken(check: dict) -> bool:
        return _is_broken(check) and check["about"] in CHECKED_BY_US

    for check in filter(broken, result["checks"]):
        move.to_check.append(f"The league approved it, and by our dates it couldn't be done that day ({check['rule']})")
    for team in result["teams"]:
        rules = sorted({check.get("rule") or "matching" for check in team["checks"] if broken(check)})
        if rules:
            facts = dict.fromkeys(fact["what"] for one in filter(broken, team["checks"]) for fact in one["rests_on"])
            if {"matching", "M4"} & {*rules}:  # one could be further off than we allow for
                facts |= dict.fromkeys(f"whether {fact['what']} is right" for fact in team["also_unconfirmed"])
            move.to_check.append(
                f"The league approved it, and by our data the {team['team']['name']} couldn't do it "
                f"({', '.join(rules)}). Something in our data or rules is wrong"
                + f". Look first at {', and '.join(facts)}"
                * bool(facts)
            )
    if dates.after_season(move.day, amounts):
        move.to_check.append(
            "It came after the regular season. A lock added by hand also needs a row for next season (rule L1)"
        )
