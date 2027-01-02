"""What a team has besides contracts: exceptions, unsigned players it holds, draft picks, and its luxury tax history."""

import re
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from fractions import Fraction
from functools import reduce
from math import inf
from operator import or_

from .facts import DAYS_ON_WAIVERS, FIRST, SECOND, figures, season_after, season_of
from .judge import BALLDONTLIE, CAPSHEETS, ESPN, STORY
from .landings import Box, places, read_places, stretches
from .rows import Row, unique


@dataclass(frozen=True)
class ExceptionKind:
    """rule is the rule that says how it works. uses_room is rule M7: it counts against cap room until it's given up."""

    rule: str
    locks_under: str | None = None
    uses_room: bool = True
    shrinks: bool = True


DISABLED = "disabled player"  # what the CBA calls an injured player exception (rule L15)
# Rule M7 names the ones that use up room. The room mid-level isn't one of them. Rule S12 says which ones shrink.
EXCEPTION_KINDS = {
    "full mid-level": ExceptionKind("S4", FIRST),
    "taxpayer mid-level": ExceptionKind("S5", SECOND),
    "room mid-level": ExceptionKind("S6", uses_room=False),
    "bi-annual": ExceptionKind("S7", FIRST),
    DISABLED: ExceptionKind("L15", shrinks=False),
    "trade": ExceptionKind("T3", shrinks=False),
}
EXCEPTION_STATUSES = ("available", "asked for", "used up", "not available")
LOCKED_UNDER = {"none": None, "first apron": FIRST, "second apron": SECOND}
HOLD_KINDS = ("full bird", "rookie deal", "early bird", "non-bird", "minimum", "two-way", "first-round pick")
BIRD_RIGHTS = ("full bird", "early bird", "non-bird")
YES_NO = {"yes": True, "no": False}


@dataclass(frozen=True)
class CapException:
    """amount is what's left. For one the team has only asked for, it's what it would be."""

    team: str
    season: str
    kind: str
    status: str
    amount: int | None
    expires: date | None = None
    locks_under: str | None = None
    detail: str = ""
    unclear: str = ""
    on_january_10: int | None = None  # what was unused that day, if some was used since. Rule S12 needs it
    source: str = ""
    injured_player: str | None = None  # who an injured player exception is for. None if we don't know


@dataclass(frozen=True)
class Hold:
    """An unsigned player the team still has rights to. kind is None if the team is known to have none."""

    team: str
    season: str
    player: str
    kind: str | None
    pay: int | None
    years: int | None
    offer: int | None
    declined_rookie_option: int | None
    rights: str | None = None  # rule S2: "full bird", "early bird" or "non-bird". None if we don't know, or for a pick


@dataclass(frozen=True)
class OnceOwned:
    """A team that owned another team's pick outright and put terms on it itself (rule P5). In the data it can still get
    the pick. After a trade that's worked out it may have sent all it had left.

    still_at is where the pick has to land for that, at most: the first and last place. None if we can't tell whether
    what the team did counts, such as giving only the right to swap it.
    """

    team: str
    still_at: tuple[int, int] | None


@dataclass(frozen=True)
class Pick:
    """team is whose pick it was at first. No owner means taken away, unclear, or it depends on where it lands.

    once_owned is only for a pick with no owner yet. None if we don't know which teams belong in it.
    """

    team: str
    year: int
    round: int
    owner: str | None
    could_go_to: tuple[str, ...]
    taken_away: bool
    terms: str
    frozen: bool
    unclear: str
    once_owned: tuple[OnceOwned, ...] | None = None


PLACES = {1: (1, 30), 2: (31, 60)}  # the places in each round


@dataclass(frozen=True)
class LinkedFirsts:
    """First-round picks whose owners are settled together, and every way that can turn out.

    After a trade that's worked out, a pick that has an owner for sure now stays in if it can decide who gets another.

    A way has one owner for each pick, in the order of picks, and whether it is only there because a source is unclear.
    One that is sure in some places and unclear in others is there twice.

    lands has the boxes of each way, in the same order: where the picks land for it. Empty if we don't know.
    """

    picks: tuple[tuple[str, int], ...]  # the team whose pick it was at first, and the draft
    ways: tuple[tuple[tuple[str, ...], bool], ...]
    lands: tuple[tuple[Box, ...], ...] = ()


LANDINGS = "landings"  # the column in linked_firsts.csv that the change pick-landings adds
ONCE_OWNED = "once_owned"  # the column in picks.csv that the change pick-once-owned adds
INJURED_PLAYER = "injured_player"  # the column in exceptions.csv that the change injured-player adds
COLUMNS = {
    "exceptions.csv": [
        *["team", "season", "exception", "status", "amount", "expires", "locks_under", "detail", "unclear", "source"]
    ],
    "january_10.csv": ["team", "season", "exception", "amount", "source"],
    "free_agents.csv": [*["player_id", "years", "pay_last_season", "waived", "free_from", "old_salary", "source"]],
    "on_waivers.csv": [
        *["team", "season", "player_id", "status", "cap_hit", "unlikely_bonus", "min_top_up", "option", "guaranteed"],
        *["checking", "just_changed", "minimum_deal", "likely_bonus", "two_way_ends", "source"],
    ],
    "last_trades.csv": ["player_id", "team", "traded_to", "day", "waived", "deal_ends", "source"],
    "let_go.csv": ["team", "player_id", "ended", "stretched", "bought_out", "deal_ends", "going_by", "source"],
    "two_way_seasons.csv": ["player_id", "team", "season", "going_by", "source"],
    "cash.csv": ["date", "from_team", "to_team", "amount", "checking", "source"],
    "holds.csv": [
        *["team", "season", "player_id", "hold", "pay", "years", "offer", "declined_rookie_option", "rights", "source"]
    ],
    "draft_rights.csv": [
        *["player_id", "team", "year", "pick", "since", "hold_off", "going_by", "traded_away_by", "source"],
    ],
    "picks.csv": ["team", "year", "round", "owner", "could_go_to", "terms", "frozen", "unclear", "source"],
    "linked_firsts.csv": ["picks", "ways", "unclear_ways"],
    "tax_history.csv": ["team", "season", "over_tax", "source"],
    "trade_facts.csv": [
        *[
            "player_id",
            "minimum_deal",
            "likely_bonus",
            "trade_bonus",
            "rookie_extension",
            "tradeable_from",
            "wait_rule",
        ],
        *["combine_from", "can_veto", "cannot_go_to", "traded_away_by", "max_percent", "pay_last_season"],
        *["two_way_ends", "years", "two_way_free_agent", "source"],
    ],
    "bonuses.csv": [
        *["player_id", "season", "amount", "counts", "own_part", "team_part", "all_known", "condition", "source"]
    ],
    "team_results.csv": ["team", "season", "wins", "reached", "source"],
    "postseason.csv": ["team", "season", "status", "out_on", "checked_on", "roster", "source"],
}


def _exception(row: Row, teams: Collection[str], players: Collection[str]) -> CapException:
    team, season = row.known("team", teams, "teams.csv"), row.season()
    name = row.one_of("exception", EXCEPTION_KINDS)
    status = row.one_of("status", EXCEPTION_STATUSES)
    row.text("source")
    amount = row.dollars("amount")
    kind = EXCEPTION_KINDS.get(name)
    locks_under = kind.locks_under if kind else None
    if name == "trade":
        locks_under = LOCKED_UNDER.get(row.one_of("locks_under", LOCKED_UNDER))
        row.text("detail")
    else:
        row.empty(["locks_under"], "unless it's a trade exception. The rules settle it for the others")
    expires = None
    if status == "not available":
        row.empty(["amount", "expires"], "when it isn't available")
        row.text("detail")
    else:
        expires = row.day("expires")
    if status == "used up" and amount != 0:
        row.bad("amount has to be 0 when it's used up")
    elif status == "available" and amount == 0:
        row.bad("nothing is left, so status has to be used up")
    injured = row.cells[INJURED_PLAYER]
    if name != DISABLED:
        row.empty([INJURED_PLAYER], "unless it's a disabled player exception")
    elif injured:
        row.known(INJURED_PLAYER, players, "players.csv")
    return CapException(
        team,
        season,
        name,
        status,
        amount,
        expires,
        locks_under,
        row.cells["detail"],
        row.cells["unclear"],
        source=row.cells["source"],
        injured_player=injured or None,
    )


def exceptions(rows: list[Row], teams: Collection[str], players: Collection[str]) -> tuple[CapException, ...]:
    found = [_exception(row, teams, players) for row in rows]
    first: dict[tuple[str, str, str], str] = {}
    for row, exception in zip(rows, found, strict=True):
        if exception.kind in ("trade", DISABLED):  # a team can have several of these
            continue
        kind = "mid-level" if exception.kind.endswith("mid-level") else exception.kind
        place = first.setdefault((exception.team, exception.season, kind), row.place)
        if place != row.place:
            row.bad(f"{exception.team} already has a {kind} exception on line {place.split()[-1]}")
    return tuple(found)


def on_january_10(rows: list[Row], found: tuple[CapException, ...]) -> tuple[CapException, ...]:
    """The exceptions, with what was unused on January 10 for each one that has been used since then."""
    unique(rows, "team", "season", "exception")
    was = {tuple(row.cells[c] for c in ("team", "season", "exception")): row for row in rows}
    changed = []
    for e in found:
        row = was.pop((e.team, e.season, e.kind), None)
        if not row:
            changed.append(e)
            continue
        row.text("source")
        row.text("amount")
        amount = row.dollars("amount")
        if e.kind in EXCEPTION_KINDS and not EXCEPTION_KINDS[e.kind].shrinks:
            row.bad(f"a {e.kind} exception doesn't shrink (S12), so it has no place here")
        elif amount is not None and e.amount is not None and amount <= e.amount:
            row.bad("amount has to be more than what is left. If none was used since, leave the row out")
        changed.append(replace(e, on_january_10=amount))
    for row in was.values():
        row.bad("isn't an exception in exceptions.csv")
    return tuple(changed)


def _hold(row: Row, teams: Collection[str], players: Collection[str]) -> Hold:
    team, season = row.known("team", teams, "teams.csv"), row.season()
    kind = row.one_of("hold", (*HOLD_KINDS, "none"))
    row.text("source")
    facts = ["pay", "years", "offer", "declined_rookie_option", "rights"]
    if kind == "none":
        row.empty(["player_id", *facts], "when the team has no holds")
        return Hold(team, season, "", None, None, None, None, None)
    if kind == "two-way":
        row.empty(["pay", "years", "declined_rookie_option"], "for a two-way hold")
    elif kind == "first-round pick":
        row.empty(["years", "offer", "declined_rookie_option"], "for a first-round pick")
    elif kind in ("rookie deal", "minimum"):
        row.empty(["declined_rookie_option"], f"for a {kind} hold")
    if kind in ("minimum", "two-way"):  # the only holds that don't say which rights come with them
        rights = row.one_of("rights", BIRD_RIGHTS) if row.cells["rights"] else None
    else:
        row.empty(["rights"], f"for a {kind} hold")
        rights = "full bird" if kind == "rookie deal" else kind if kind in BIRD_RIGHTS else None
    years = row.number("years", "Use a whole number, or leave it empty if it isn't known")
    if years == 0:
        row.bad("years is 0. A player who finished a season has at least 1")
    player = row.known("player_id", players, "players.csv")
    return Hold(
        *[team, season, player, kind, row.dollars("pay"), years, row.dollars("offer")],
        declined_rookie_option=row.dollars("declined_rookie_option"),
        rights=rights,
    )


def holds(
    rows: list[Row], teams: Collection[str], players: Collection[str], signed: Collection[tuple[str, str]]
) -> tuple[Hold, ...]:
    """signed is each player and season with a contract. A team can't still be holding one of them."""
    found = [_hold(row, teams, players) for row in rows]
    unique([row for row, hold in zip(rows, found, strict=True) if hold.kind], "player_id", "season")
    holding = {(hold.team, hold.season) for hold in found if hold.kind}
    for row, hold in zip(rows, found, strict=True):
        if hold.kind and (hold.player, hold.season) in signed:
            row.bad(f"player {hold.player} has a contract, so nobody holds a place for him")
        if not hold.kind and (hold.team, hold.season) in holding:
            row.bad(f"says {hold.team} has no holds, but another line gives it one")
    return tuple(found)


ONLY = ", only "  # after a fact only one source has, and before that source
CLEARED = "yes"  # in cleared, once it's confirmed that nobody claimed him
NOT_SAID = "the day they ended, because our data doesn't say if a team claimed him"
MAYBE = ", maybe "  # in tradeable_from, before a later first day that some sources give


def _years(row: Row) -> tuple[int | None, str]:
    """His years in the league, and whose word that is while only one source has it."""
    row.cells["years"], only, by = row.cells["years"].partition(ONLY)
    years = row.number("years", "Use a whole number, or leave it empty if it isn't known")
    if only and (years is None or not by):
        row.bad('years needs a number before ", only" and a source after it')
    return years, by


@dataclass(frozen=True)
class FreeAgent:
    """A player who can be signed, or will be once he clears waivers. None is something we don't know.

    waived is None when he wasn't waived this season, and is then not in unknown. free_from is the first day he can be
    signed after that, and old_salary what the deal he was let go from paid him this season. A two-way deal counts as 0,
    because it never pays enough for rule S13 to matter.
    """

    player: str
    years: int | None = None
    pay_last_season: int | None = None
    waived: date | None = None
    free_from: date | None = None
    old_salary: int | None = None
    unknown: frozenset[str] = frozenset(("waived",))
    years_by: str = ""  # whose word his years are, while only one source has them
    off_two_way: bool = False  # his own team is moving him from a two-way deal to a regular one (rule S18)
    signed_as_free_agent: bool | None = True  # rule M3: for a two-way deal, if he signed that one so
    not_cleared: str = ""  # what we go by while it isn't confirmed that nobody claimed him (rule S16)
    traded_away_by: "tuple[TradedAway, ...] | None" = None  # since the last Finals game (rule L13). He takes it along


def free_agents(
    rows: list[Row], teams: Collection[str], players: Collection[str], signed: Collection[str]
) -> dict[str, FreeAgent]:
    """signed is every player with a contract this season. He can't be a free agent too."""
    unique(rows, "player_id")
    found = {}
    for row in rows:
        row.text("source")
        player, typed = row.known("player_id", players, "players.csv"), row.cells["waived"]
        if player in signed:
            row.bad(f"player {player} has a contract, so nobody can sign him")
        waived = free_from = None
        not_cleared = ""
        if typed in ("", "none"):
            row.empty(["free_from", "old_salary"], "unless he was waived this season")
            row.empty(["cleared"], "unless he was waived this season")
        else:
            not_cleared = "" if row.cells["cleared"] == CLEARED else row.cells["cleared"] or NOT_SAID
            waived, free_from = row.day("waived"), row.day("free_from")
            if waived and free_from and free_from < waived:
                row.bad("free_from is before the day he was waived")
        years, years_by = _years(row)
        found[player] = FreeAgent(
            player=player,
            years=years,
            pay_last_season=row.dollars("pay_last_season"),
            waived=waived,
            free_from=free_from,
            old_salary=0 if row.cells["old_salary"] == "two-way" else row.dollars("old_salary"),
            unknown=frozenset() if row.cells["waived"] else frozenset(["waived"]),
            years_by=years_by,
            not_cleared=not_cleared,
            traded_away_by=_traded_away(row, teams) if row.cells["traded_away_by"] else None,
        )
    return found


@dataclass(frozen=True)
class LastTrade:
    """The trade that brought a player to a team, for the ban on getting him back (rule L13, by-law 4.05(c)).

    waived is the day that team waived him, or None if it hasn't. deal_ends is the last season of the deal he was on
    then, or None if we don't know.
    """

    player: str
    team: str  # the one that traded him away
    to: str
    day: date
    waived: date | None = None
    deal_ends: str | None = None


def last_trades(rows: list[Row], teams: Collection[str], players: Collection[str]) -> tuple[LastTrade, ...]:
    unique(rows, "player_id", "team", "traded_to")
    found = []
    for row in rows:
        row.text("source")
        day, waived, ends = row.day("day"), None, None
        if row.cells["waived"]:
            waived = row.day("waived")
            if day and waived and waived < day:
                row.bad("waived is before the day of the trade")
            ends = row.season("deal_ends") if row.cells["deal_ends"] else None
        else:
            row.empty(["deal_ends"], "until he is waived. Before that, salaries.csv has his deal")
        team, to = (row.known(column, teams, "teams.csv") for column in ("team", "traded_to"))
        if team == to:
            row.bad("team and traded_to are the same team")
        found.append(LastTrade(row.known("player_id", players, "players.csv"), team, to, day, waived, ends))
    return tuple(found)


UNUSED_OPTION = ", an unused option"  # after the season in deal_ends


@dataclass(frozen=True)
class LetGo:
    """How a team let a player go, for the ban on getting him back (rule L9). None is something we don't know.

    ended is the day his deal ended, which is when he cleared waivers. deal_ends is its last season, and unused_option
    is if that is an option year nobody had picked up. going_by is whose word it is while it isn't confirmed.
    """

    team: str
    player: str
    ended: date
    stretched: bool | None
    bought_out: bool | None
    deal_ends: str | None = None
    unused_option: bool = False
    going_by: str = ""
    source: str = ""


def let_go(rows: list[Row], teams: Collection[str], players: Collection[str]) -> tuple[LetGo, ...]:
    unique(rows, "team", "player_id", "ended")
    found = []
    for row in rows:
        ways = [YES_NO.get(row.one_of(column, (*YES_NO, ""))) for column in ("stretched", "bought_out")]
        if row.cells["going_by"] and True not in ways:
            row.bad("going_by says whose word it is that he was stretched or bought out, and neither says yes")
        team, player = row.known("team", teams, "teams.csv"), row.known("player_id", players, "players.csv")
        unused = row.cells["deal_ends"].endswith(UNUSED_OPTION)
        row.cells["deal_ends"] = row.cells["deal_ends"].removesuffix(UNUSED_OPTION)
        ended, ends = row.day("ended"), row.season("deal_ends") if row.cells["deal_ends"] else None
        if ended and ends and ends < season_of(ended - timedelta(days=DAYS_ON_WAIVERS)):
            row.bad("deal_ends is a season that was over before he was waived")
        found.append(LetGo(team, player, ended, *ways, ends, unused, row.cells["going_by"], row.text("source")))
    return tuple(found)


WAIVED, TRADED = "waived", "traded"  # how a team let a player go, in departures.csv


@dataclass(frozen=True)
class Guarantee:
    """What a contract guaranteed, as far as we know. least and usual go by our figures, and surely and most by how far
    off those could be. They are all the same once it's confirmed."""

    surely: float
    least: float
    usual: float
    most: float


@dataclass(frozen=True)
class Departure:
    """One time this season that a team waived a player or traded him away, for rule L14.

    guaranteed is what his contract itself guaranteed then, this season and later ones together. While that isn't
    settled, at_least and at_most are how far off it can be, and None for at_most is no limit. going_by is whose word it
    is while it isn't confirmed. claimed_by is the team that claimed him, if one did.
    """

    team: str
    player: str
    day: date
    how: str
    two_way: bool = False
    guaranteed: int | None = None
    at_least: int = 0
    at_most: int | None = None
    going_by: str = ""
    claimed_by: str | None = None
    source: str = ""

    @property
    def guarantee(self) -> Guarantee:
        most = inf if self.at_most is None else self.at_most
        if self.guaranteed is not None:
            figure = self.guaranteed
            return Guarantee(self.at_least, figure, figure, most) if self.going_by else Guarantee(*[figure] * 4)
        if self.going_by:  # the limits are only that source's
            return Guarantee(0, self.at_least, most, inf)
        return Guarantee(self.at_least, self.at_least, most, most)


def departures(
    rows: list[Row] | None, teams: Collection[str], players: Collection[str]
) -> tuple[Departure, ...] | None:
    """None if the data doesn't have the file yet. Then nobody's guarantee is known."""
    if rows is None:
        return None
    unique(rows, "team", "player_id", "day", "how")
    found = []
    for row in rows:
        team, player = row.known("team", teams, "teams.csv"), row.known("player_id", players, "players.csv")
        how, two_way = row.one_of("how", (WAIVED, TRADED)), YES_NO.get(row.one_of("two_way", YES_NO), False)
        figure, least, most = (row.dollars(column) for column in ("guaranteed", "at_least", "at_most"))
        by = row.cells["going_by"]
        if figure is not None and not by:
            row.empty(["at_least", "at_most"], "when guaranteed is confirmed. If it isn't, going_by says whose it is")
        if by and figure is None and most is None and not least:
            row.bad("going_by says whose word the guarantee is, and there is no amount")
        inside = [amount for amount in (least, figure, most) if amount is not None]
        if inside != sorted(inside):
            row.bad("guaranteed has to be from at_least to at_most")
        claimed_by = row.known("claimed_by", teams, "teams.csv") if row.cells["claimed_by"] else None
        if claimed_by and how == TRADED:
            row.bad("claimed_by is for a player who was waived")
        if claimed_by == team:
            row.bad("claimed_by is the team that waived him")
        about = {"two_way": two_way, "guaranteed": figure, "at_least": least or 0, "at_most": most, "going_by": by}
        found.append(
            Departure(team, player, row.day("day"), how, claimed_by=claimed_by, source=row.text("source"), **about)
        )
    return tuple(found)


MVP = "MVP"
# Each award, and how many players get it. A season with fewer isn't all in the list yet
AWARDS = {
    "All-NBA first team": 5,
    "All-NBA second team": 5,
    "All-NBA third team": 5,
    "Defensive Player of the Year": 1,
    MVP: 1,
}


@dataclass(frozen=True)
class Award:
    """One player who won it (rule S9)."""

    season: str
    award: str
    player: str
    source: str = ""


def awards(rows: list[Row] | None) -> tuple[Award, ...] | None:
    """None if the data doesn't have the list yet. The player doesn't have to be in players.csv: he may have left."""
    if rows is None:
        return None
    unique(rows, "season", "award", "player_id")
    found, team, winners = [], {}, Counter()
    for row in rows:
        one = Award(row.season(), row.one_of("award", AWARDS), row.text("player_id"), row.text("source"))
        if one.award.startswith("All-NBA"):
            other = team.setdefault((one.season, one.player), one.award)
            if other != one.award:
                row.bad(f"player {one.player} is also on the {other} of {one.season}")
        winners[one.season, one.award] += 1
        if winners[one.season, one.award] > AWARDS.get(one.award, 0) > 0:
            row.bad(f"{one.season} has more than {AWARDS[one.award]} for {one.award}")
        found.append(one)
    return tuple(found)


def team_changes(rows: list[Row] | None, players: Collection[str]) -> dict[str, bool | None] | None:
    """Who never changed teams, or only by trade in his first four seasons. None for a player if it isn't known."""
    if rows is None:
        return None
    unique(rows, "player_id")
    found = {}
    for row in rows:
        row.text("source")
        value = row.one_of("early_trades_only", (*YES_NO, ""))
        found[row.known("player_id", players, "players.csv")] = YES_NO.get(value)
    return found


NO_OFFER = "none"


@dataclass(frozen=True)
class RequiredOffer:
    """Whether a player signed the one-season offer a team had to make him as a second-round pick, for rule L14. team
    is the team that made it, NO_OFFER if he didn't sign one, or "" if nobody knows. going_by is
    whose word it is while that isn't confirmed."""

    player: str
    team: str
    going_by: str = ""
    source: str = ""


def required_offers(
    rows: list[Row] | None, teams: Collection[str], players: Collection[str]
) -> dict[str, RequiredOffer] | None:
    """None if the data doesn't have the file yet. Nobody knows it about a player who isn't in it."""
    if rows is None:
        return None
    unique(rows, "player_id")
    found = {}
    for row in rows:
        player, team, by = row.known("player_id", players, "players.csv"), row.cells["team"], row.cells["going_by"]
        found[player] = RequiredOffer(player, team, by, row.text("source"))
        if team not in ("", NO_OFFER):
            row.known("team", teams, "teams.csv")
        if by and not team:
            row.bad("going_by says whose word it is, and team is empty")
    return found


def two_way_ends(row: Row, now: str, deal: str | None) -> tuple[str | None, str]:
    """The last season of his two-way deal, and whose word that is while only one source has it. deal is the status of
    his contract this season, if he has one."""
    row.cells["two_way_ends"], _, by = row.cells["two_way_ends"].partition(ONLY)
    ends = row.season("two_way_ends") if row.cells["two_way_ends"] else None
    if ends and now and (ends > season_after(now) or (deal and ends < now)):
        row.bad("two_way_ends has to be this season or the next. A two-way deal covers two at most (CBA II 11(d))")
    if ends and deal not in (None, "two-way"):
        row.bad("two_way_ends has to be empty for a player who isn't on a two-way deal")
    return ends, by


@dataclass(frozen=True)
class TwoWaySeason:
    """A season in which a player was on a two-way deal with a team, for any part of it (rule L19). going_by is whose
    word it is while it isn't confirmed."""

    player: str
    team: str
    season: str
    going_by: str = ""
    source: str = ""


def two_way_seasons(rows: list[Row], teams: Collection[str], now: str) -> tuple[TwoWaySeason, ...]:
    """now is this season. The player doesn't have to be in players.csv, because someone who left can come back."""
    unique(rows, "player_id", "team", "season")
    found = []
    for row in rows:
        player, team, season = row.text("player_id"), row.known("team", teams, "teams.csv"), row.season()
        if now and season > now:
            row.bad("season is later than this one. When a deal ends goes in two_way_ends")
        found.append(TwoWaySeason(player, team, season, row.cells["going_by"], row.text("source")))
    return tuple(found)


def once_owned_cell(pick: Pick) -> str:
    """once_owned the way picks.csv has it. Empty if we don't know, or if the pick has an owner."""
    if not pick.once_owned:
        return "" if pick.once_owned is None else "none"
    at = [(one.team, "{}-{}".format(*one.still_at) if one.still_at else "?") for one in pick.once_owned]
    return " ".join(f"{team}:{places}" for team, places in at)


def _once_owned(row: Row, team: str, round_: str, could_go_to: Collection[str]) -> tuple[OnceOwned, ...] | None:
    """once_owned in picks.csv, such as "BKN:1-16 UTA:?". Data without that column has it empty."""
    cell = row.cells[ONCE_OWNED]
    if cell in ("", "none"):
        return () if cell else None
    first, last = PLACES.get(int(round_) if round_.isdecimal() else 0, (1, 60))
    found = []
    for part in cell.split():
        match = re.fullmatch(r"([^\s:]+):(?:(\d+)-(\d+)|\?)", part)
        if not match:
            row.bad(
                f"{ONCE_OWNED} is {part!r}. Write a team and where it can still get the pick, like PHX:1-16 or PHX:?"
            )
            continue
        still_at = (int(match[2]), int(match[3])) if match[2] else None
        if match[1] == team:
            row.bad(f"{ONCE_OWNED} is for other teams than {team}, whose pick it was at first")
        elif match[1] not in could_go_to:
            row.bad(f"{ONCE_OWNED} names {match[1]}, which can't get the pick by could_go_to")
        if still_at and not first <= still_at[0] <= still_at[1] <= last:
            row.bad(f"{ONCE_OWNED} says {part}, and this round is picks {first} to {last}")
        found.append(OnceOwned(match[1], still_at))
    if len({one.team for one in found}) < len(found):
        row.bad(f"{ONCE_OWNED} names a team twice")
    return tuple(found)


def _pick(row: Row, teams: Collection[str]) -> Pick:
    team = row.known("team", teams, "teams.csv")
    if not re.fullmatch(r"20\d\d", row.cells["year"]):
        row.bad(f"year is {row.cells['year']!r}. Write the year of the draft, like 2027")
    round_ = row.one_of("round", ("1", "2"))
    owner, could_go_to = row.cells["owner"], tuple(row.cells["could_go_to"].split())
    row.text("source")
    frozen = YES_NO.get(row.one_of("frozen", YES_NO), False)
    if owner:
        row.empty(["could_go_to"], "when the owner is known")
        row.empty(["unclear", ONCE_OWNED], "when the owner is known")
        if owner != "none":
            row.known("owner", teams, "teams.csv")
    else:
        row.text("terms")
        if len(set(could_go_to)) < 2 or not set(could_go_to) <= set(teams):
            row.bad("with no owner, could_go_to has to list two or more teams from teams.csv, with spaces between them")
    return Pick(
        team=team,
        year=int(row.cells["year"]) if row.cells["year"].isdecimal() else 0,
        round=int(round_) if round_.isdecimal() else 0,
        owner=None if owner in ("", "none") else owner,
        could_go_to=could_go_to,
        taken_away=owner == "none",
        terms=row.cells["terms"],
        frozen=frozen,
        unclear=row.cells["unclear"],
        once_owned=None if owner else _once_owned(row, team, round_, could_go_to),
    )


def picks(rows: list[Row], teams: Collection[str], next_draft: int, problems: list[str]) -> tuple[Pick, ...]:
    """Every team's own pick has to be there for each draft, so a pick can't go missing from both teams."""
    found = [_pick(row, teams) for row in rows]
    unique(rows, "team", "year", "round")
    listed = {(pick.team, pick.year, pick.round) for pick in found}
    years = {pick.year for pick in found}
    for year in range(min({next_draft or max(years), *years}), max(years) + 1) if years else ():
        gone = [f"{t} round {r}" for t in teams for r in (1, 2) if (t, year, r) not in listed]
        if gone:
            problems.append(f"picks.csv: {year} has no row for {', '.join(gone)}")
    return tuple(found)


def _box(row: Row, picks_: tuple[tuple[str, int], ...], text: str) -> Box | None:
    """One box of the column landings, such as "1-5 1-3+6-30": the places for each pick."""
    parts = text.split()
    if len(parts) != len(picks_):
        row.bad(f"{LANDINGS} has {text!r}. It needs the places for each pick, like {' '.join(['1-30'] * len(picks_))}")
        return None
    found = []
    for (team, year), part in zip(picks_, parts, strict=True):
        here = read_places(part, *PLACES[1])
        if not here:
            row.bad(f"{LANDINGS} has {part!r}. Write places in the first round, like 1-5 or 1-3+6-30")
            return None
        found.append(((team, year, 1), here))
    return Box(tuple(found))


def _with_places(
    row: Row, picks_: tuple[tuple[str, int], ...], ways: list[tuple[tuple[str, ...], bool]]
) -> LinkedFirsts:
    """Every way with where its picks land. A box that starts with ? is a place where the way is only possible because
    it's unclear."""
    cell = row.cells[LANDINGS]
    if not cell:
        return LinkedFirsts(picks_, tuple(dict.fromkeys(ways)))
    entries = cell.split("|")
    if len(entries) != len(ways):
        row.bad(f"{LANDINGS} has {len(entries)} entr{'y' if len(entries) == 1 else 'ies'} for {len(ways)} ways")
        return LinkedFirsts(picks_, tuple(dict.fromkeys(ways)))
    lands: dict[tuple[tuple[str, ...], bool], list[Box]] = {}
    for (owners, unclear), entry in zip(ways, entries, strict=True):
        for text in entry.split("/"):
            if box := _box(row, picks_, text.strip().removeprefix("?")):
                lands.setdefault((owners, unclear or text.strip().startswith("?")), []).append(box)
    for team, year in picks_:  # it always lands somewhere, so every place has to be in one of the ways
        found = reduce(or_, (box.of((team, year, 1)) for boxes in lands.values() for box in boxes), 0)
        if missing := places(*PLACES[1]) & ~found:
            row.bad(f"{LANDINGS} never has {team}-{year} at {', '.join(stretches(missing))}. Add those places to a way")
    return LinkedFirsts(picks_, tuple(lands), tuple(map(tuple, lands.values())))


def linked_firsts(rows: list[Row], found: tuple[Pick, ...]) -> tuple[LinkedFirsts, ...]:
    """The ways have to give each pick exactly the owners that picks.csv says it could go to."""
    open_firsts = {(p.team, p.year): p for p in found if p.round == 1 and not p.owner and not p.taken_away}
    groups, seen = [], {}
    for row in rows:
        names = row.text("picks").split()
        if not all(re.fullmatch(r"\S+-20\d\d", name) for name in names):
            row.bad("picks has to list picks like PHX-2028, with spaces between them")
            continue
        picks_ = tuple((name[:-5], int(name[-4:])) for name in names)
        for pick, name in zip(picks_, names, strict=True):
            if pick not in open_firsts:
                row.bad(f"{name} isn't a first-round pick with an open owner in picks.csv")
            if pick in seen:
                row.bad(f"{name} is already on {seen[pick]}")
            seen[pick] = row.place.split(" ", 1)[1]
        ways = [
            (tuple(way.split()), column == "unclear_ways")
            for column in ("ways", "unclear_ways")
            for way in row.cells[column].split("|")
            if way.strip()
        ]
        if any(len(owners) != len(picks_) for owners, _ in ways):
            row.bad("each way needs one owner for each pick")
            continue
        for i, (pick, name) in enumerate(zip(picks_, names, strict=True)):
            could = set(open_firsts[pick].could_go_to) if pick in open_firsts else None
            if could is not None and could != (has := {owners[i] for owners, _ in ways}):
                row.bad(f"{name} goes to {' '.join(sorted(has))} here, but to {' '.join(sorted(could))} in picks.csv")
        groups.append(_with_places(row, picks_, ways))
    return tuple(groups)


def tax_history(rows: list[Row], teams: Collection[str]) -> dict[tuple[str, str], bool]:
    """Whether each team ended each season over the tax line. A season that isn't there is one we don't know."""
    unique(rows, "team", "season")
    history = {}
    for row in rows:
        row.text("source")
        team, season = row.known("team", teams, "teams.csv"), row.season()
        history[team, season] = YES_NO.get(row.one_of("over_tax", YES_NO), False)
    return history


RIGHTS, WAIVED = "rights", "waived"


@dataclass(frozen=True)
class TradedAway:
    """A team that traded a player away since the last Finals game, for the ban on trading for him again (rule L13).

    day is None in data from before the days were kept. but is what may have ended the ban: RIGHTS if only his draft
    rights were traded, before he signed, or WAIVED if a team he went to later has waived him. If the team it sent him
    to waived him, the ban is over and there is no TradedAway.
    """

    team: str
    day: date | None = None
    but: str = ""

    def __str__(self) -> str:
        """The way trade_facts.csv has it."""
        return ":".join(filter(None, [self.team, self.day and self.day.isoformat(), self.but]))


def in_a_cell(away: Sequence[TradedAway] | None) -> str:
    """None is something we don't know, so it stays blank."""
    return "" if away is None else " ".join(map(str, away)) or "none"


def from_a_cell(cell: str) -> tuple[TradedAway, ...]:
    """What in_a_cell wrote. A ValueError if it isn't in that form."""
    found = []
    for part in "" if cell == "none" else cell.split():
        team, *more = part.split(":")
        but = more.pop() if more and more[-1] in (RIGHTS, WAIVED) else ""
        found.append(TradedAway(team, date.fromisoformat(more[0]) if more else None, but))
        if part != str(found[-1]):
            raise ValueError(part)
    return tuple(found)


def _traded_away(row: Row, teams: Collection[str]) -> tuple[TradedAway, ...]:
    try:
        found = from_a_cell(row.cells["traded_away_by"])
    except ValueError:
        found = None
    if found is None or not {one.team for one in found} <= set(teams):
        row.bad("traded_away_by has to list teams from teams.csv with the day, such as LAL:2026-07-10, or say none")
    elif len({one.team for one in found}) < len(found):
        row.bad("traded_away_by has the same team twice. Keep only its last trade")
    return found or ()


CAN_BE_UNKNOWN = ("tradeable_from", "combine_from", "cannot_go_to", "traded_away_by")


@dataclass(frozen=True)
class TradeFacts:
    """What a move needs to know about a player besides his pay. None is something we don't know, never a no.

    tradeable_from and combine_from are None when he has no wait, and are then not in unknown.
    """

    minimum_deal: bool | None = None
    likely_bonus: int | None = None
    trade_bonus: Fraction | None = None  # a percent
    bonus_limit: Fraction | int | None = None  # the most the whole trade bonus can be in dollars, if his deal says so
    max_percent: int | None = None  # the share of the cap that sets his maximum
    pay_last_season: int | None = None
    rookie_extension: bool | None = None
    tradeable_from: date | None = None
    maybe_from: date | None = None  # a later first day that isn't confirmed (rule T11). It's never a wait by itself
    wait_rule: str = ""
    combine_from: date | None = None
    can_veto: bool | None = None
    cannot_go_to: tuple[str, ...] = ()
    traded_away_by: tuple[TradedAway, ...] = ()
    two_way_ends: str | None = None  # the last season of a two-way deal
    two_way_ends_by: str = ""  # whose word that is, while only one source has it
    years: int | None = None  # in the league. No trade needs them, only a team that signs him once he is waived
    years_by: str = ""
    two_way_free_agent: bool | None = None  # whether he signed his two-way deal as one (rule M3)
    signed_on: date | None = None  # never in the data. Only for a made-up deal whose wait doesn't show it (T12)
    unknown: frozenset[str] = frozenset(CAN_BE_UNKNOWN)


WAIT_RULES = ("T11", "T12", "T16", "T17")
MOST_TRADE_BONUS = 15  # percent, rule T9
MAX_PERCENTS = ("", *map(str, range(25, 36)))
BONUS_SIZE = r"(?P<percent>\d{1,2}(\.\d+)?)(, up to (?P<limit>\d+))?"
DEAL_BONUS = re.compile(rf"({BONUS_SIZE})?")


def bonus_size(percent: Fraction, limit: Fraction | int | None) -> str:
    """A trade bonus the way a file has it, such as 7.5, with its limit in dollars if it has one."""
    return f"{float(percent):g}" + (f", up to {limit}" if limit is not None else "")


def split_wait(cell: str) -> tuple[str, str]:
    """What tradeable_from says for sure, and the later day that isn't confirmed. That one is empty if there is none."""
    sure, _, maybe = cell.partition(MAYBE)
    return sure, maybe


def join_wait(sure: str, maybe: str) -> str:
    """The cell again. A day that isn't later than the sure one adds nothing, so it's left out."""
    return f"{sure}{MAYBE}{maybe}" if maybe and (sure == "none" or "" < sure < maybe) else sure


def _maybe_from(row: Row) -> date | None:
    """Take the day that isn't confirmed out of tradeable_from, and leave the rest."""
    cell = row.cells["tradeable_from"]
    row.cells["tradeable_from"], maybe = split_wait(cell)
    if MAYBE not in cell:
        return None
    if not row.cells["tradeable_from"]:
        row.bad('tradeable_from needs a day or none before ", maybe"')
    try:
        if (day := date.fromisoformat(maybe)).isoformat() == maybe:  # the daily job compares them as text
            return day
    except ValueError:
        pass
    row.bad(f'tradeable_from has {maybe!r} after "maybe". Write days like 2026-12-26')
    return None


def _trade_facts(row: Row, teams: Collection[str], now: str, deals: dict[str, str]) -> TradeFacts:
    def yes_no(column: str) -> bool | None:
        return YES_NO.get(row.one_of(column, (*YES_NO, "")))

    def wait(column: str) -> date | None:
        return row.day(column) if row.cells[column] not in ("", "none") else None

    row.text("source")

    def listed(column: str) -> tuple[str, ...]:
        found = () if row.cells[column] == "none" else tuple(row.cells[column].split())
        if not set(found) <= set(teams):
            row.bad(f"{column} has to list teams from teams.csv, with spaces between them, or say none")
        return found

    maybe_from = _maybe_from(row)
    tradeable_from, cannot_go_to = wait("tradeable_from"), listed("cannot_go_to")
    if maybe_from and tradeable_from and maybe_from <= tradeable_from:
        row.bad(f'the day after "maybe" in tradeable_from has to be later than {tradeable_from}')
    if tradeable_from:
        row.one_of("wait_rule", WAIT_RULES)
    else:
        row.empty(["wait_rule"], "without a day in tradeable_from")
    if cannot_go_to and row.cells["can_veto"] != "yes":
        row.bad("a player whose team matched an offer can block a trade too, so can_veto has to be yes")
    deal = deals.get(row.cells["player_id"])  # None on July 1, when salaries.csv has nothing for the new season yet
    ends, ends_by = two_way_ends(row, now, deal)
    if row.cells["two_way_free_agent"] and deal not in (None, "two-way"):
        row.bad("two_way_free_agent has to be empty for a player who isn't on a two-way deal")
    years, years_by = _years(row)
    bonus = DEAL_BONUS.fullmatch(row.shaped("trade_bonus", DEAL_BONUS))
    percent = Fraction(bonus["percent"]) if bonus and bonus["percent"] else None
    limit = int(bonus["limit"]) if bonus and bonus["limit"] else None
    if percent is not None and percent > MOST_TRADE_BONUS:
        row.bad(f"trade_bonus is over {MOST_TRADE_BONUS}, the most the rules allow (T9)")
    if limit is not None and not (percent and limit):
        row.bad("trade_bonus has a limit, so it needs a percent and a limit above 0")
    return TradeFacts(
        minimum_deal=yes_no("minimum_deal"),
        likely_bonus=row.dollars("likely_bonus"),
        trade_bonus=percent,
        bonus_limit=limit,
        max_percent=int(most) if (most := row.one_of("max_percent", MAX_PERCENTS)).isdecimal() else None,
        pay_last_season=row.dollars("pay_last_season"),
        rookie_extension=yes_no("rookie_extension"),
        tradeable_from=tradeable_from,
        maybe_from=maybe_from,
        wait_rule=row.cells["wait_rule"],
        combine_from=wait("combine_from"),
        can_veto=yes_no("can_veto"),
        cannot_go_to=cannot_go_to,
        traded_away_by=_traded_away(row, teams),
        two_way_ends=ends,
        two_way_ends_by=ends_by,
        years=years,
        years_by=years_by,
        two_way_free_agent=yes_no("two_way_free_agent"),
        unknown=frozenset(c for c in CAN_BE_UNKNOWN if not row.cells[c]),
    )


def trade_facts(
    rows: list[Row], teams: Collection[str], players: Collection[str], now: str, deals: dict[str, str]
) -> dict[str, TradeFacts]:
    """A player who isn't there is one we know nothing about, so a trade with him can't be called legal.

    now is this season, and deals has the status of each player's contract in it.
    """
    unique(rows, "player_id")
    return {row.known("player_id", players, "players.csv"): _trade_facts(row, teams, now, deals) for row in rows}


REACHED = ("missed", "round 1", "round 2", "round 3", "finals", "champion")  # how far a team went, each past the last
WINS = re.compile(r"\d{1,2} wins")


@dataclass(frozen=True)
class Bonus:
    """One bonus for one season. None is something we don't know.

    own_part is whether the player did his own part last season. team_part is what his team has to do, and is empty if
    the bonus doesn't depend on it. all_known is False if part of what it's for isn't published.
    """

    player: str
    season: str
    amount: int
    counts: bool
    own_part: bool | None
    team_part: tuple[str, ...] | None
    all_known: bool
    condition: str
    source: str = ""


@dataclass(frozen=True)
class TeamResult:
    wins: int
    reached: str


def _bonus(row: Row, players: Collection[str]) -> Bonus:
    amount = row.dollars("amount")
    if not amount:
        row.bad("amount has to be above 0")
    typed = row.cells["team_part"]
    parts = tuple(part.strip() for part in typed.split(",")) if typed not in ("", "none") else ()
    for part in parts:
        if part not in REACHED[1:] and not WINS.fullmatch(part):
            row.bad(f"team_part has {part!r}. Use {', '.join(REACHED[1:])}, a number of wins like 49 wins, or none")
    if typed not in ("", "none") and (row.cells["counts"], row.cells["own_part"]) == ("yes", "no"):
        row.bad("counts is yes, but own_part is no, so he didn't earn it last season (M9)")
    row.text("source")
    return Bonus(
        player=row.known("player_id", players, "players.csv"),
        season=row.season(),
        amount=amount or 0,
        counts=YES_NO.get(row.one_of("counts", YES_NO), False),
        own_part=YES_NO.get(row.one_of("own_part", (*YES_NO, ""))),
        team_part=parts if typed else None,
        all_known=YES_NO.get(row.one_of("all_known", YES_NO), False),
        condition=row.cells["condition"],
        source=row.cells["source"],
    )


def bonuses(rows: list[Row], players: Collection[str], now: str, counted: dict[tuple[str, bool], int | None]):
    """counted is each player's likely and unlikely bonuses this season, from the other files. They have to agree."""
    found = tuple(_bonus(row, players) for row in rows)
    for player in dict.fromkeys(b.player for b in found if b.season == now):
        for kind, name in ((True, "likely_bonus"), (False, "unlikely_bonus")):
            total = sum(b.amount for b in found if (b.player, b.season, b.counts) == (player, now, kind))
            known = counted.get((player, kind))
            if known is not None and known != total:
                rows[0].problems.append(f"bonuses.csv: player {player}'s add up to {total}, but his {name} is {known}")
    return found


def team_results(rows: list[Row], teams: Collection[str]) -> dict[tuple[str, str], TeamResult]:
    unique(rows, "team", "season")
    results = {}
    for row in rows:
        row.text("source")
        team, season = row.known("team", teams, "teams.csv"), row.season()
        wins = row.number("wins", "Use a whole number")
        if wins is None or wins > 82:
            row.bad("wins has to be from 0 to 82")
        results[team, season] = TeamResult(wins or 0, row.one_of("reached", REACHED))
    return results


POSTSEASON_STATUSES = ("missed", "still in", "out")
MOST_ON_ROSTER = 15  # by-laws, 1(20) and 6.05


@dataclass(frozen=True)
class Postseason:
    """How far a team's season has come, once the regular season is over. out_on is the day of its last game.

    roster is the players on its postseason roster. Empty means we don't have it.
    """

    status: str
    out_on: date | None
    roster: frozenset[str]
    checked_on: date | None  # for a team still in: only sure on that day


def _day_after_season(row: Row, column: str, season: str, as_of: date | None) -> date | None:
    day, amounts = row.day(column), figures(season)
    if day and as_of and day > as_of:
        row.bad(f"{column} is after the data's own date in league.json")
    elif day and (season_of(day) != season or (amounts and day <= date.fromisoformat(amounts["regular_season_ends"]))):
        row.bad(f"{column} has to be after the regular season and before the next one")
    return day


def postseason(
    rows: list[Row], teams: Collection[str], as_of: date | None, two_way: dict[tuple[str, str, str], bool]
) -> dict[tuple[str, str], Postseason]:
    """two_way has the team, player and season of every contract, waived ones too, and whether it is a two-way deal."""
    unique(rows, "team", "season")
    found = {}
    for row in rows:
        row.text("source")
        team, season = row.known("team", teams, "teams.csv"), row.season()
        status, roster, out_on = row.one_of("status", POSTSEASON_STATUSES), row.cells["roster"].split(), None
        checked_on = None
        if status == "out":
            out_on = _day_after_season(row, "out_on", season, as_of)
        else:
            row.empty(["out_on"], "unless the team is out")
        if status == "still in":
            checked_on = _day_after_season(row, "checked_on", season, as_of)
        else:
            row.empty(["checked_on"], "unless the team is still in")
        if status == "missed":
            row.empty(["roster"], "for a team that missed it")
        if len(set(roster)) > MOST_ON_ROSTER:
            row.bad(f"roster has {len(set(roster))} players. It can have at most {MOST_ON_ROSTER}")
        for player in roster if status == "still in" else ():  # once it's out, a player can have moved on
            if (team, player, season) not in two_way:
                row.bad(f"player {player} on the roster has no contract with {team}")
            elif two_way[team, player, season]:
                row.bad(f"player {player} is on a two-way deal, so he can't be on the roster")
        found[team, season] = Postseason(status, out_on, frozenset(roster), checked_on)
    return found


CASH_SOURCES = (STORY, CAPSHEETS, BALLDONTLIE, ESPN)


@dataclass(frozen=True)
class CashPaid:
    """Cash one team sent another in a trade. checking says whose number the amount is while only one source has it."""

    day: date
    giver: str
    taker: str
    amount: int | None  # None if it moved and nobody said how much
    checking: str = ""
    source: str = ""


def cash(rows: list[Row], teams: Collection[str], as_of: date | None, problems: list[str]) -> tuple[CashPaid, ...]:
    """Every payment. One row is both what one team sent and what the other got, so the two totals can't differ."""
    unique(rows, "date", "from_team", "to_team")
    found, totals = [], Counter()
    for row in rows:
        giver, taker = (row.known(column, teams, "teams.csv") for column in ("from_team", "to_team"))
        day, amount = row.day("date"), row.dollars("amount")
        checking = row.one_of("checking", ("", *CASH_SOURCES))
        if giver == taker:
            row.bad("a team can't send cash to itself")
        if amount == 0:
            row.bad("amount is 0. Leave the row out if no cash moved, or the amount empty if nobody said how much")
        if checking and not row.cells["amount"]:
            row.bad("checking says where amount comes from, and amount is empty")
        if day and as_of and day > as_of:
            row.bad("date is after the data's own date in league.json")
        found.append(CashPaid(day, giver, taker, amount, checking, row.text("source")))
        if day:
            totals[giver, "sent", season_of(day)] += amount or 0
            totals[taker, "got", season_of(day)] += amount or 0
    for (team, did, season), total in totals.items():
        limit = (figures(season) or {}).get("cash_limit")
        if limit and total > limit:
            problems.append(f"cash.csv: {team} {did} ${total:,} in {season}, over the limit of ${limit:,} (rule L11)")
    return tuple(found)


FIRSTS = 30  # picks in the first round
MOST_PICKS = 60


@dataclass(frozen=True)
class DraftRights:
    """Who holds the rights to a player who was picked and has never signed.

    since is the day the team got them. hold_off is whether the hold of a first-round pick doesn't count right now, such
    as while he plays abroad (rule M6), and None if we don't know. going_by is whose word it is that the team holds
    them, while that isn't confirmed. traded_away_by has the teams that sent them since the last Finals game (rule L13).
    """

    player: str
    team: str
    year: int
    pick: int  # 1 to 60, counted over both rounds
    since: date
    hold_off: bool | None = None
    going_by: str = ""
    traded_away_by: tuple[TradedAway, ...] = ()
    source: str = ""

    @property
    def is_first(self) -> bool:
        return self.pick <= FIRSTS


def draft_rights(
    rows: list[Row],
    teams: Collection[str],
    players: Collection[str],
    signed: Collection[str],
    held: Sequence[Hold],
    as_of: date | None,
) -> dict[str, DraftRights]:
    """One row for each player, so his rights can't be with two teams. signed is everyone with a contract this season,
    and held is that season's holds."""
    unique(rows, "player_id")
    holds_ = {hold.player: hold for hold in held if hold.kind == "first-round pick"}
    found = {}
    for row in rows:
        player, team = row.known("player_id", players, "players.csv"), row.known("team", teams, "teams.csv")
        year, pick = (row.number(column, "Use a whole number") or 0 for column in ("year", "pick"))
        since, source = row.day("since"), row.text("source")
        hold_off = YES_NO.get(row.one_of("hold_off", (*YES_NO, "")))
        away = _traded_away(row, teams)
        if player in signed:
            row.bad(f"player {player} has a contract, so nobody holds his draft rights")
        if not 1 <= pick <= MOST_PICKS:
            row.bad(f"pick has to be from 1 to {MOST_PICKS}, counted over both rounds")
        if since and since.year < year:
            row.bad("since is before the draft")
        if since and as_of and since > as_of:
            row.bad("since is after the data's own date in league.json")
        if any(one.but != RIGHTS or not one.day for one in away):
            row.bad(f"traded_away_by has to say when and :{RIGHTS} for each team, such as LAL:2026-07-10:{RIGHTS}")
        if away and since and away[-1].day and away[-1].day != since:
            row.bad("since has to be the day of the last trade in traded_away_by")
        if away and away[-1].team == team:
            row.bad("the last team in traded_away_by is the one that holds the rights now")
        if pick > FIRSTS:
            row.empty(["hold_off"], "for a second-round pick, who has no hold")
        elif hold_off is False and player not in holds_:
            row.bad("hold_off is no, so holds.csv needs a first-round pick hold for him")
        elif hold_off and player in holds_:
            row.bad("hold_off is yes, but holds.csv has a hold for him")
        if player in holds_ and holds_[player].team != team:
            row.bad(f"holds.csv has him with {holds_[player].team}")
        found[player] = DraftRights(player, team, year, pick, since, hold_off, row.cells["going_by"], away, source)
    return found


@dataclass(frozen=True)
class RookieExtension:
    """An extension of a rookie deal (rule L12). None is an amount we don't know.

    first_pay and total are dollars, or parts of the cap if is_share. Every option season counts. trade_bonus is the
    percent of the bonus in the extension, and bonus_limit the most it can be in dollars, if the deal has such a limit.
    most_this_season is 120% of his rookie scale amount. going_by is whose word the pay is while it isn't confirmed, and
    no_bonus_by whose word it is that there is no trade bonus, while only one source says so.
    """

    player: str
    starts: str
    first_pay: Fraction | None
    total: Fraction | None
    is_share: bool
    seasons: int
    trade_bonus: Fraction | None
    bonus_limit: int | None
    most_this_season: int | None
    going_by: str = ""
    source: str = ""
    no_bonus_by: str = ""

    @property
    def may_have_bonus(self) -> bool:
        return self.trade_bonus != 0 or bool(self.no_bonus_by)


SHARE_OR_DOLLARS = re.compile(r"(\d+|\d{1,3}(\.\d+)?%)?")
EXTENSION_BONUS = re.compile(rf"({BONUS_SIZE}|0, only (?P<by>\S.*))?")
MOST_NEW_SEASONS = 5  # Article IX 1(c)


def bonus_cell(his: RookieExtension) -> str:
    """The trade bonus as the file has it."""
    if his.trade_bonus is None:
        return ""
    if his.no_bonus_by:
        return f"0{ONLY}{his.no_bonus_by}"
    return bonus_size(his.trade_bonus, his.bonus_limit)


def _extension_pay(row: Row, column: str) -> Fraction | None:
    cell = row.shaped(column, SHARE_OR_DOLLARS)
    if not SHARE_OR_DOLLARS.fullmatch(cell) or not cell:
        return None
    amount = Fraction(cell.removesuffix("%")) / (100 if cell.endswith("%") else 1)
    if not amount:
        row.bad(f"{column} is 0. Leave it empty if it isn't known")
        return None
    return amount


def _rookie_extension(row: Row, players: Collection[str]) -> RookieExtension:
    player, starts = row.known("player_id", players, "players.csv"), row.season("starts")
    first, total = _extension_pay(row, "first_pay"), _extension_pay(row, "total")
    shares = {row.cells[column].endswith("%") for column in ("first_pay", "total") if row.cells[column]}
    if len(shares) > 1:
        row.bad("first_pay and total have to be both dollars or both a share of the cap")
    if True in shares and row.cells["first_pay"] not in ("", "25%"):
        row.bad("first_pay is a share of the cap, and rule L12 always counts a maximum deal as 25%")
    if row.cells["seasons"] not in map(str, range(1, MOST_NEW_SEASONS + 1)):
        row.bad(f"seasons is {row.cells['seasons']!r}. It has to be 1 to {MOST_NEW_SEASONS}, with any option season")
    seasons = int(row.cells["seasons"]) if row.cells["seasons"].isdecimal() else 1
    if first and total and not first <= total <= first * seasons * 2:
        row.bad("total has to be the pay of all the new seasons together")
    bonus = EXTENSION_BONUS.fullmatch(row.shaped("trade_bonus", EXTENSION_BONUS))
    no_bonus_by = bonus["by"] or "" if bonus else ""
    percent = Fraction(0) if no_bonus_by else Fraction(bonus["percent"]) if bonus and bonus["percent"] else None
    if percent is not None and percent > MOST_TRADE_BONUS:
        row.bad(f"trade_bonus is over {MOST_TRADE_BONUS}%, the most the CBA allows (rule T9)")
    limit = int(bonus["limit"]) if bonus and bonus["limit"] else None
    row.text("source")
    return RookieExtension(
        *(player, starts, first, total, True in shares, seasons, percent, limit, row.dollars("most_this_season")),
        going_by=row.cells["going_by"],
        source=row.cells["source"],
        no_bonus_by=no_bonus_by,
    )


def rookie_extensions(
    rows: list[Row] | None, players: Collection[str], trade_facts: Mapping[str, TradeFacts], now: str
) -> dict[str, RookieExtension] | None:
    """None if the data doesn't have the file yet. One that has started by now stays, and does nothing."""
    if rows is None:
        return None
    unique(rows, "player_id")
    found = {}
    for row in rows:
        his = found[row.cells["player_id"]] = _rookie_extension(row, players)
        facts = trade_facts.get(his.player)
        if not facts or his.starts <= now:
            continue
        if not facts.rookie_extension:
            row.bad("has an extension that hasn't started, so rookie_extension in trade_facts.csv has to be yes")
        if facts.trade_bonus and his.trade_bonus:
            row.bad("trade_bonus is in trade_facts.csv too. The one in his extension only goes here")
    return found
