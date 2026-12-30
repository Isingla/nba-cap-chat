"""What a team has besides contracts: exceptions, unsigned players it holds, draft picks, and its luxury tax history."""

import re
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date

from .facts import FIRST, SECOND
from .rows import Row, unique


@dataclass(frozen=True)
class ExceptionKind:
    """rule is the rule that says how it works. uses_room is rule M7: it counts against cap room until it's given up."""

    rule: str
    locks_under: str | None = None
    uses_room: bool = True
    shrinks: bool = True


# Rule M7 names the ones that use up room. The room mid-level isn't one of them. Rule S12 says which ones shrink.
EXCEPTION_KINDS = {
    "full mid-level": ExceptionKind("S4", FIRST),
    "taxpayer mid-level": ExceptionKind("S5", SECOND),
    "room mid-level": ExceptionKind("S6", uses_room=False),
    "bi-annual": ExceptionKind("S7", FIRST),
    "disabled player": ExceptionKind("L15", shrinks=False),
    "trade": ExceptionKind("T3", shrinks=False),
}
EXCEPTION_STATUSES = ("available", "asked for", "used up", "not available")
LOCKED_UNDER = {"none": None, "first apron": FIRST, "second apron": SECOND}
HOLD_KINDS = ("full bird", "rookie deal", "early bird", "non-bird", "minimum", "two-way", "first-round pick")
YES_NO = {"yes": True, "no": False}


@dataclass(frozen=True)
class CapException:
    """amount is what's left. For one the team has only asked for, it's what it would be."""

    team: str
    season: str
    kind: str
    status: str
    amount: int | None
    expires: date | None
    locks_under: str | None
    detail: str
    unclear: str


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


@dataclass(frozen=True)
class Pick:
    """team is whose pick it was at first. No owner means taken away, unclear, or it depends on where it lands."""

    team: str
    year: int
    round: int
    owner: str | None
    could_go_to: tuple[str, ...]
    taken_away: bool
    terms: str
    frozen: bool
    unclear: str


COLUMNS = {
    "exceptions.csv": [
        *["team", "season", "exception", "status", "amount", "expires", "locks_under", "detail", "unclear", "source"]
    ],
    "holds.csv": ["team", "season", "player_id", "hold", "pay", "years", "offer", "declined_rookie_option", "source"],
    "picks.csv": ["team", "year", "round", "owner", "could_go_to", "terms", "frozen", "unclear", "source"],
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
        *["combine_from", "can_veto", "cannot_go_to", "traded_away_by", "source"],
    ],
}


def _exception(row: Row, teams: Collection[str]) -> CapException:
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
    return CapException(
        team, season, name, status, amount, expires, locks_under, row.cells["detail"], row.cells["unclear"]
    )


def exceptions(rows: list[Row], teams: Collection[str]) -> tuple[CapException, ...]:
    found = [_exception(row, teams) for row in rows]
    first: dict[tuple[str, str, str], str] = {}
    for row, exception in zip(rows, found, strict=True):
        if exception.kind in ("trade", "disabled player"):  # a team can have several of these
            continue
        kind = "mid-level" if exception.kind.endswith("mid-level") else exception.kind
        place = first.setdefault((exception.team, exception.season, kind), row.place)
        if place != row.place:
            row.bad(f"{exception.team} already has a {kind} exception on line {place.split()[-1]}")
    return tuple(found)


def _hold(row: Row, teams: Collection[str], players: Collection[str]) -> Hold:
    team, season = row.known("team", teams, "teams.csv"), row.season()
    kind = row.one_of("hold", (*HOLD_KINDS, "none"))
    row.text("source")
    facts = ["pay", "years", "offer", "declined_rookie_option"]
    if kind == "none":
        row.empty(["player_id", *facts], "when the team has no holds")
        return Hold(team, season, "", None, None, None, None, None)
    if kind == "two-way":
        row.empty(["pay", "years", "declined_rookie_option"], "for a two-way hold")
    elif kind == "first-round pick":
        row.empty(["years", "offer", "declined_rookie_option"], "for a first-round pick")
    elif kind in ("rookie deal", "minimum"):
        row.empty(["declined_rookie_option"], f"for a {kind} hold")
    years = row.number("years", "Use a whole number, or leave it empty if it isn't known")
    if years == 0:
        row.bad("years is 0. A player who finished a season has at least 1")
    player = row.known("player_id", players, "players.csv")
    return Hold(
        *[team, season, player, kind, row.dollars("pay"), years, row.dollars("offer")],
        declined_rookie_option=row.dollars("declined_rookie_option"),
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
        row.empty(["unclear"], "when the owner is known")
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


def tax_history(rows: list[Row], teams: Collection[str]) -> dict[tuple[str, str], bool]:
    """Whether each team ended each season over the tax line. A season that isn't there is one we don't know."""
    unique(rows, "team", "season")
    history = {}
    for row in rows:
        row.text("source")
        team, season = row.known("team", teams, "teams.csv"), row.season()
        history[team, season] = YES_NO.get(row.one_of("over_tax", YES_NO), False)
    return history


CAN_BE_UNKNOWN = ("tradeable_from", "combine_from", "cannot_go_to", "traded_away_by")


@dataclass(frozen=True)
class TradeFacts:
    """What a trade needs to know about a player besides his pay. None is something we don't know, never a no.

    tradeable_from and combine_from are None when he has no wait, and are then not in unknown.
    """

    minimum_deal: bool | None = None
    likely_bonus: int | None = None
    trade_bonus: bool | None = None
    rookie_extension: bool | None = None
    tradeable_from: date | None = None
    wait_rule: str = ""
    combine_from: date | None = None
    can_veto: bool | None = None
    cannot_go_to: tuple[str, ...] = ()
    traded_away_by: tuple[str, ...] = ()
    unknown: frozenset[str] = frozenset(CAN_BE_UNKNOWN)


WAIT_RULES = ("T11", "T12", "T16", "T17")
PERCENT = re.compile(r"(\d{1,2}(\.\d+)?)?")


def _trade_facts(row: Row, teams: Collection[str]) -> TradeFacts:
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

    tradeable_from, cannot_go_to = wait("tradeable_from"), listed("cannot_go_to")
    if tradeable_from:
        row.one_of("wait_rule", WAIT_RULES)
    else:
        row.empty(["wait_rule"], "without a day in tradeable_from")
    if cannot_go_to and row.cells["can_veto"] != "yes":
        row.bad("a player whose team matched an offer can block a trade too, so can_veto has to be yes")
    bonus = row.shaped("trade_bonus", PERCENT)
    return TradeFacts(
        minimum_deal=yes_no("minimum_deal"),
        likely_bonus=row.dollars("likely_bonus"),
        trade_bonus=float(bonus) > 0 if bonus and PERCENT.fullmatch(bonus) else None,
        rookie_extension=yes_no("rookie_extension"),
        tradeable_from=tradeable_from,
        wait_rule=row.cells["wait_rule"],
        combine_from=wait("combine_from"),
        can_veto=yes_no("can_veto"),
        cannot_go_to=cannot_go_to,
        traded_away_by=listed("traded_away_by"),
        unknown=frozenset(c for c in CAN_BE_UNKNOWN if not row.cells[c]),
    )


def trade_facts(rows: list[Row], teams: Collection[str], players: Collection[str]) -> dict[str, TradeFacts]:
    """A player who isn't there is one we know nothing about, so a trade with him can't be called legal."""
    unique(rows, "player_id")
    return {row.known("player_id", players, "players.csv"): _trade_facts(row, teams) for row in rows}
