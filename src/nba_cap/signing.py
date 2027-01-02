"""Can a team sign a free agent, and with which tool? Rules S1 to S16 and S18.

Each tool is a way to sign him. A way works, doesn't, or is unclear because of a fact we don't have. The one that limits
the team least comes first. What a player's own team can do on top, and what it can do when he signs somewhere else, is
in own.py.
"""

import calendar
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from itertools import product
from math import inf

from . import dates, draft_rights, leans, limits, own, two_way
from .after_season import MOST_THE_CAP_RISES
from .any_years import DEPENDS, combine
from .assets import DISABLED, EXCEPTION_KINDS, CapException, FreeAgent, Hold, TradeFacts
from .awards import Higher, higher_maximum
from .certainty import Tried, weigh
from .data import HardCap, League, Salary
from .dead_money import part_of
from .facts import FIRST, MOST_UNLIKELY, SECOND, all_cited, figures, last_day, season_after
from .matching import Amount, Doubt, Range
from .own import Standing
from .room import empty_spots, hold_facts, hold_ranges, left_after_shrinking, maximum
from .sheet import DISPUTED_PAY, cap_sheet
from .unconfirmed import (
    Fact,
    also_unconfirmed,
    cleared_fact,
    exception_can_be_used,
    exception_is_open,
    facts_for,
    ranges_on,
    settled_by_the_cba,
    trusting,
    years_fact,
)

MINIMUM = "minimum"  # an offer of whatever his minimum is
MOST_SEASONS = {"S1": 4, "S4": 4, "S5": 2, "S6": 3, "S7": 2, "S8": 2, "L15": 1}
MID_LEVELS = {"full mid-level": "S4", "taxpayer mid-level": "S5", "room mid-level": "S6"}
SIZES = {"S4": "full_mid_level", "S5": "taxpayer_mid_level", "S6": "room_mid_level", "S7": "bi_annual"}
LOCKED_BY = {"S4": FIRST, "S5": SECOND, "S7": FIRST}
FIRST_CHOICES = ("S8", "S3", "S1", "S6", "S4", "S7", "S5", "L15")  # when two ways limit the team as much as each other
# What an offer sheet can't use, and what his old team can match it with (rules S12 and S14), as keys in League.trusted
SHRINKS_FOR_A_SHEET, NO_MINIMUM_SHEET, BI_ANNUAL_MATCH = ("offer sheet in full",), ("minimum sheet",), ("S7 match",)
TAXPAYER = Doubt("S5", "whether it used the taxpayer mid-level, which rules out its first-apron tools", missing=True)
FULL_AMOUNT = Doubt("S12", "whether an exception that has shrunk is still whole for a new offer sheet", missing=True)
WITH_A_BI_ANNUAL = Doubt("S14", "whether a team can match with a bi-annual exception", missing=True)
NO_EXCEPTIONS_KNOWN = Doubt("S4", "which exceptions it has left", missing=True)


@dataclass(frozen=True)
class Offer:
    """salary is what he is paid this season, or MINIMUM. unlikely is his unlikely bonuses this season."""

    team: str
    player: str
    salary: int | str
    seasons: int
    unlikely: int = 0
    raise_percent: float = 0
    option: bool = False  # whether the last of the seasons is an option
    guaranteed: tuple[tuple[str, str], ...] = ()  # (season, "yes", "no" or "partly, $1,000,000") for what was typed

    @property
    def sure_seasons(self) -> int:
        return self.seasons - self.option


@dataclass(frozen=True)
class _Deal:
    """What the offer comes to. counts is what the team is charged, which is less than pays on some minimum deals."""

    pays: int
    counts: int
    unlikely: int
    top_up: int
    at_minimum: bool
    seasons: int
    sure_seasons: int  # without an option year
    raise_percent: float
    maybe_top_up: int = 0  # what top_up is if he signed his two-way deal as a free agent, when we don't know if he did

    @property
    def uses(self) -> int:
        """Rule S11: what has to fit in the room or exception."""
        return self.counts + self.unlikely


@dataclass(frozen=True)
class _Tool:
    """One way the team might pay him. limit is the most it holds, and key is its place in the league's exceptions."""

    rule: str
    limit: float
    key: int | None = None
    gives_up: tuple[int, ...] = ()  # exceptions the team loses to use it
    renounces: tuple[str, ...] = ()  # unsigned players it has to give up its rights to
    doubts: tuple[Doubt, ...] = ()
    barred_by: str | None = None
    shrunk: bool = False  # rule S12 has taken something off it
    maybe_in_full: float = 0  # what it held before that, while we look at what the CBA says on a new offer sheet
    whole: float = inf  # the most it could ever hold, when we don't know how much is left
    rights: str | None = None  # rule S3: which Bird rights it uses
    steps_down: bool = False  # and whether the team first gives up early Bird rights for them
    longest: int = 0  # the most seasons, or 0 for the most that rule allows anyone
    shortest: int = 1  # not counting an option
    most_raise: float = inf  # rule S10, where it isn't the same for every tool

    @property
    def lock(self) -> str | None:
        return LOCKED_BY.get(self.rule)

    @property
    def most_seasons(self) -> int:
        return self.longest or MOST_SEASONS[self.rule]


def _share(amount: int, league: League, amounts: dict) -> int:
    """What's left of a season's minimum on this day, to the nearest dollar. The day he signs counts."""
    starts, ends = (date.fromisoformat(amounts[f"regular_season_{part}"]) for part in ("starts", "ends"))
    if not starts < league.day <= ends:
        return amount
    days = (ends - starts).days + 1
    return (2 * amount * ((ends - league.day).days + 1) + days) // (2 * days)


def _minimum(years: int, league: League, amounts: dict) -> int:
    scale = amounts["full_minimum_by_years"]
    return _share(scale[min(years, len(scale) - 1)], league, amounts)


def minimum_deal(years: int, seasons: int, league: League, amounts: dict) -> tuple[int, int, int]:
    """What a minimum deal signed on the league's day pays him, counts for, and adds to the tax and the aprons.

    Rule S8: on a one-year deal the league pays what is above the 2-year minimum. Rule M3: a free agent with under two
    years in the league counts as if he had two.
    """
    pays, two_years = _minimum(years, league, amounts), _minimum(2, league, amounts)
    counts = min(pays, two_years) if seasons == 1 else pays
    return pays, counts, max(0, two_years - counts) if years < 2 else 0


def _is_minimum_deal(offer: Offer, minimum: int) -> bool:
    raises = offer.raise_percent and offer.seasons > 1
    return offer.salary in (MINIMUM, minimum) and not offer.unlikely and not raises


def _read(league: League, offer: Offer, free: FreeAgent, amounts: dict) -> _Deal:
    minimum, counts, top_up = minimum_deal(free.years, offer.seasons, league, amounts)
    pays = minimum if offer.salary == MINIMUM else offer.salary
    at_minimum = _is_minimum_deal(offer, minimum)
    if not at_minimum:
        counts, top_up = pays, max(0, _minimum(2, league, amounts) - pays) if free.years < 2 else 0
    length = offer.seasons, offer.sure_seasons
    maybe = top_up if free.signed_as_free_agent is None else 0
    top_up = top_up if free.signed_as_free_agent else 0
    return _Deal(pays, counts, offer.unlikely, top_up, at_minimum, *length, offer.raise_percent, maybe)


def seasons_in(league: League, offer: Offer) -> list[str]:
    seasons = [league.season]
    while len(seasons) < offer.seasons:
        seasons.append(season_after(seasons[-1]))
    return seasons


def _paid_in(pays: int, raise_percent: float, i: int) -> int:
    """Rule S10: his pay i seasons after this one, if it isn't a minimum deal."""
    return round(pays * (1 + raise_percent / 100 * i))


def pay_each_season(league: League, offer: Offer) -> list[tuple[int, bool]]:
    """What the deal pays him in each season, bonuses left out, and whether that is exact or only the most it can be.

    Later minimums aren't out yet, so for those it's the most they can rise to. The same goes for his own minimum if we
    don't know his years in the league.
    """
    if not (amounts := figures(league.season)):
        return []
    scale, hold = amounts["full_minimum_by_years"], own.hold_on(league, offer.player)
    free = two_way.ready(league, offer.team, offer.player).free_agents.get(offer.player)
    years = free.years if free else None
    years = hold.years if years is None and hold else years
    known, years = years is not None, len(scale) - 1 if years is None else years
    minimum = _minimum(years, league, amounts)
    if not _is_minimum_deal(offer, minimum):
        pays, exact = (minimum, known) if offer.salary == MINIMUM else (offer.salary, True)
        return [(_paid_in(pays, offer.raise_percent, i), exact) for i in range(offer.seasons)]
    later = [scale[min(years + i, len(scale) - 1)] * MOST_THE_CAP_RISES**i // 100**i for i in range(1, offer.seasons)]
    return [(minimum, known), *((most, False) for most in later)]


def _how_much_left(e: CapException) -> Doubt:
    rule = MID_LEVELS.get(e.kind, "S7")
    return Doubt(rule, f"how much is left of its {e.kind} exception", missing=True)


def _mid_level(league: League, sheet: dict, key: int, e: CapException, amounts: dict) -> list[_Tool]:
    """A full mid-level that hasn't been used can be used as the taxpayer one instead, and the other way round."""
    rule, left = MID_LEVELS[e.kind], left_after_shrinking(e, league.day, amounts)
    if exception_is_open(league, e):
        ways = ("S6",) if rule == "S6" else ("S4", "S5")
        return [_Tool(way, inf, key, doubts=(_how_much_left(e),), whole=amounts[SIZES[way]]) for way in ways]
    if rule == "S6":
        return [_Tool("S6", left, key)]
    sizes = {kind: amounts[SIZES[kind]] for kind in ("S4", "S5")}
    if rule == "S5":
        untouched = e.amount == sizes["S5"] and limits.used_taxpayer(league, sheet) is not True
        other = replace(e, amount=sizes["S4"], on_january_10=None)
        full = [_Tool("S4", left_after_shrinking(other, league.day, amounts), key)] if untouched else []
        return [*full, _Tool("S5", left, key)]
    # Rule S5: what it has used of the full one so far comes off the taxpayer one.
    gap, was = sizes["S4"] - sizes["S5"], e.amount if e.on_january_10 is None else e.on_january_10
    tools = [_Tool("S4", left, key)]
    if e.amount > gap:
        other = replace(e, amount=e.amount - gap, on_january_10=was - gap)
        switch = "whether it can count the deals it already signed with its full mid-level as taxpayer ones"
        used = e.amount < sizes["S4"] and not any(c["rule"] == "S5" for c in sheet["hard_cap"]["causes"])
        doubts = (Doubt("S5", switch, missing=True),) if used else ()
        tools.append(_Tool("S5", left_after_shrinking(other, league.day, amounts), key, doubts=doubts))
    return tools


def _rooms(league: League, sheet: dict, offer: Offer, amounts: dict) -> list[_Tool]:
    """Rules S1 and M7: the room it has, or could open by giving up its exceptions, and then its unsigned players.

    Rule S6: a team that is under the cap that way, and hasn't used another mid-level or its bi-annual, gets the room
    mid-level too.
    """
    ours, room, held = limits.current_exceptions(league, offer.team), sheet["cap_room"], sheet["holds"]["list"]
    fills = _fill_room(league, offer.team)
    own = sum(h["amount"] or 0 for h in held if h["player"] == offer.player)  # his own hold goes when he signs
    gap = amounts["cap"] - sheet["team_salary"]["at_least"] + own + (sheet["empty_spots"]["amount"] or 0)
    unconfirmed = ranges_on(league, offer.team) + hold_ranges(league, sheet, but=[offer.player])
    up, down = (sum(getattr(r, way) for r in unconfirmed) for way in ("up", "room"))

    def empty(renounced: Sequence[str]) -> int:
        """Rule M6: the empty spots once he fills one and those rights are gone, before the season."""
        gone = {offer.player, *renounced}
        filled = len(sheet["players"]) + 1 + sum(h["player"] not in gone for h in held)
        return empty_spots(league.day, filled, amounts)["amount"]

    doubts = []
    if sheet["team_salary"]["missing"]:
        doubts.append(Doubt("M2", "all the salaries and holds it has", missing=True))
    elif sheet["holds"]["status"] == "unknown":
        doubts.append(Doubt("M5", "whether it holds unsigned players, who use up cap room", missing=True))
    if sheet["exceptions"]["status"] == "unknown":
        doubts.append(Doubt("M7", NO_EXCEPTIONS_KNOWN.what, missing=True))
    if hold := draft_rights.unknown_hold(league, offer.team):
        doubts.append(hold)
    maybe = tuple(dict.fromkeys(r.doubt for r in unconfirmed))
    gives_up = () if room["status"] == "room" else tuple(i for i, _ in fills)
    others = [h for h in held if h["player"] != offer.player and h["rule"] == "M5"]
    ways = [(gap - empty(()), ())]
    if others:
        renounced = tuple(h["player"] for h in others)
        ways.append((gap + sum(h["amount"] or 0 for h in others) - empty(renounced), renounced))
    kinds = {e.kind: e for _, e in ours}
    others_used = [kinds[kind] for kind in ("full mid-level", "taxpayer mid-level", "bi-annual") if kind in kinds]
    in_dispute = [e for e in others_used if exception_can_be_used(league, e) and exception_is_open(league, e)]
    not_known = [_how_much_left(e) for e in in_dispute]
    sizes = {e.kind: amounts[SIZES[MID_LEVELS.get(e.kind, "S7")]] for e in others_used}
    spent = any(_used_some(e, sizes[e.kind]) for e in others_used if e not in in_dispute)
    tools = []
    # The room that is there however far those are off, and then the most there could be.
    tries = [(-up, ()), (down, maybe)] if maybe else [(0, ())]
    for (room_left, renounced), (off, why) in product(ways, tries):
        amount = room_left + off
        if amount <= 0:
            continue
        about = {"gives_up": gives_up, "renounces": renounced, "doubts": (*doubts, *why)}
        tools.append(_Tool("S1", amount, **about))
        if not spent and "room mid-level" not in kinds and sheet["exceptions"]["status"] == "known":
            size = CapException(offer.team, league.season, "room mid-level", "available", amounts["room_mid_level"])
            left = left_after_shrinking(size, league.day, amounts)
            about["doubts"] += tuple(not_known)  # it only gets this one if it hasn't used any of those
            tools.append(_Tool("S6", left, shrunk=left != size.amount, **about))
    return tools


def _fill_room(league: League, team: str) -> list[tuple[int, CapException]]:
    """Rule M7: the exceptions that take up cap room until the team gives them up or has lost them."""
    ours = limits.current_exceptions(league, team)
    return [(i, e) for i, e in ours if e.status == "available" and EXCEPTION_KINDS[e.kind].uses_room]


def _used_some(e: CapException, size: int) -> bool:
    return e.status == "used up" or (e.status == "available" and e.amount != size)


def _tools(league: League, sheet: dict, offer: Offer, amounts: dict) -> list[_Tool]:
    """Every tool the team has, or may have. The minimum exception is always there."""
    tools = [_Tool("S8", inf), *_rooms(league, sheet, offer, amounts)]
    if sheet["exceptions"]["status"] == "unknown":
        return [*tools, *(_Tool(rule, amounts[SIZES[rule]], doubts=(NO_EXCEPTIONS_KNOWN,)) for rule in SIZES)]
    lost = sheet["cap_room"]["status"] == "room"  # rule M7
    taxpayer = limits.used_taxpayer(league, sheet)
    for key, e in limits.current_exceptions(league, offer.team):
        if not exception_can_be_used(league, e) or e.kind == "trade":
            continue
        if lost and EXCEPTION_KINDS[e.kind].uses_room:
            continue
        first = len(tools)
        if e.kind in MID_LEVELS:
            tools += _mid_level(league, sheet, key, e, amounts)
        elif e.kind == "bi-annual":
            left = left_after_shrinking(e, league.day, amounts)
            not_sure = {"doubts": (_how_much_left(e),), "whole": amounts["bi_annual"]}
            is_open = exception_is_open(league, e)
            tools.append(_Tool("S7", inf, key, **not_sure) if is_open else _Tool("S7", left, key))
        else:
            doubt = Doubt("L15", "it may be able to use an injured player exception")
            tools.append(_Tool("L15", inf if e.amount is None else e.amount, key, doubts=(doubt,)))
        shrunk = left_after_shrinking(e, league.day, amounts) != e.amount
        tools[first:] = [replace(tool, shrunk=shrunk) for tool in tools[first:]]
    if taxpayer is True:
        return [replace(t, barred_by="S5") if t.lock == FIRST else t for t in tools]
    return [replace(t, doubts=(*t.doubts, TAXPAYER)) if taxpayer and t.lock == FIRST else t for t in tools]


def _in_full(tools: list[_Tool], league: League, sheet: dict, offer: Offer, amounts: dict) -> list[_Tool]:
    """Rule S12: the tools for an offer sheet, as if nothing said whether it can use what one held before it shrank.
    The CBA says it can't, and this shows when that is what decides it."""
    if SHRINKS_FOR_A_SHEET in league.trusted or not any(tool.shrunk for tool in tools):
        return tools
    deadline = replace(league, day=date.fromisoformat(amounts["trade_deadline"]))
    held = {(t.rule, t.key, t.renounces): t.limit for t in _tools(deadline, sheet, offer, amounts)}
    found = []
    for tool in tools:
        if tool.shrunk and tool.limit != inf:
            full = held.get((tool.rule, tool.key, tool.renounces), tool.limit)
            tool = replace(tool, maybe_in_full=full)
        found.append(tool)
    return found


def _with_rights(
    tools: list[_Tool],
    league: League,
    sheet: dict,
    offer: Offer,
    standing: Standing,
    years: int,
    most: int,
    amounts: dict,
    matching: bool = False,
) -> list[_Tool]:
    """The tools once we know what the team is to him. most is his maximum.

    Rule S14: an offer sheet needs what the CBA calls "Room". By its text the minimum exception isn't that, but a real
    one was reported as paid with it, so it likely can't. Rule S3: his own team keeps its longer deals and bigger
    raises when it pays him from cap room, and its rights are one more tool.
    """
    if standing.restricted_by:
        tools = _in_full(tools, league, sheet, offer, amounts)
        if NO_MINIMUM_SHEET in league.trusted:
            return [replace(tool, barred_by="S14") if tool.rule == "S8" else tool for tool in tools]
        doubt = Doubt("S14", "whether an offer sheet can be paid with the minimum exception", missing=True)
        return [replace(tool, doubts=(*tool.doubts, doubt)) if tool.rule == "S8" else tool for tool in tools]
    if not standing.hold and not standing.maybe:
        return tools
    if standing.drafted:
        doubt = own.rookie_scale(league, offer.team, offer.player)
        tools = [replace(tool, doubts=(*tool.doubts, doubt)) for tool in tools]
    ways = own.bird_ways(
        league, standing, offer.team, offer.player, years, offer.unlikely, most, amounts, matching=matching
    )
    long = offer.seasons > own.LONG or abs(offer.raise_percent) > own.RAISE
    found = []
    for tool in tools:
        kept = tool.rule in ("S1", "S8")  # the mid-levels and the bi-annual have limits of their own (VII 5(a)(2))
        tool = replace(tool, most_raise=standing.most_raise if kept else own.RAISE)
        if tool.rule == "S1":
            unsure = tuple(d for w in ways for d in w.doubts if d.rule == "S2") if long and standing.unknown else ()
            tool = replace(tool, longest=standing.most_seasons, doubts=(*tool.doubts, *unsure))
        found.append(tool)
    for way in ways:
        about = {"rights": way.rights, "steps_down": way.steps_down, "shrunk": way.shrunk, "doubts": way.doubts}
        about |= {"longest": way.longest, "shortest": way.shortest, "most_raise": way.most_raise}
        found.append(_Tool("S3", way.most, **about))
    return found


def _hard_cap_line(sheet: dict, tool: _Tool) -> str | None:
    """The line it is already locked under. The full and taxpayer mid-levels swap the lock the other one brought."""
    swapped = {"S4": "S5", "S5": "S4"}.get(tool.rule)
    causes = [cause for cause in sheet["hard_cap"]["causes"] if cause["rule"] != swapped]
    lines = {cause["line"] for cause in causes}
    return FIRST if FIRST in lines else SECOND if SECOND in lines else None


@dataclass(frozen=True)
class _Way:
    """A tool tried on the deal. most is the most this tool could pay him this season, bonuses included."""

    tool: _Tool
    result: str  # "works", "broken" or "unclear"
    most: float
    doubts: tuple[Doubt, ...] = ()
    why: tuple[dict, ...] = ()
    lock: str | None = None
    lock_rule: str | None = None
    new_lock: bool = False

    @property
    def lock_size(self) -> int:
        return {None: 0, SECOND: 1, FIRST: 2}[self.lock if self.new_lock else None]


def _try(
    league: League,
    sheet: dict,
    tool: _Tool,
    deal: _Deal,
    buyout: bool | Doubt,
    before: Amount,
    amounts: dict,
    taxpayer: bool | Doubt,
) -> _Way:
    """buyout is whether rule S13 applies. Then the team has to be under the first apron, and is locked there.

    taxpayer is whether it used the taxpayer mid-level, which rules out such a player anywhere (S5).
    """
    why, doubts = [], [*tool.doubts]
    locks = [(tool.lock, tool.rule)] if tool.lock else []
    if buyout is True:
        locks.append((FIRST, "S13"))
    lock, lock_rule = min(locks, key=lambda one: one[0] != FIRST, default=(None, None))
    held = _hard_cap_line(sheet, tool)
    line = FIRST if FIRST in (lock, held) else lock or held
    after = replace(before, usual=before.usual + deal.uses + deal.top_up)
    line, by_promise = limits.under_promise(league, sheet, line, after, amounts)
    doubts += by_promise
    most = min(tool.limit, tool.whole)
    if deal.uses > most:
        if deal.uses <= tool.maybe_in_full:
            doubts.append(FULL_AMOUNT)
        else:
            why.append({"why": "too much", "by": int(deal.uses - most), "line": None})
    if deal.seasons > tool.most_seasons:
        why.append({"why": "too long", "by": deal.seasons - tool.most_seasons, "line": None})
    if deal.sure_seasons < tool.shortest:
        why.append({"why": "too short", "by": tool.shortest - deal.sure_seasons, "line": None})
    if deal.seasons > 1 and abs(deal.raise_percent) > tool.most_raise:
        why.append({"why": "raises too big", "by": None, "line": None})
    if tool.rule == "S8" and not deal.at_minimum:
        why.append({"why": "not the minimum", "by": None, "line": None})
    if tool.barred_by or (buyout is True and (taxpayer is True or tool.rule == "S5")):
        why.append({"why": "barred", "by": None, "line": None})
    if line:
        most = min(most, amounts[line] - before.low - deal.top_up)
        if after.low > amounts[line]:
            why.append({"why": "over the line", "by": int(after.low - amounts[line]), "line": line})
        elif after.high > amounts[line]:
            doubts += [r.doubt for r in after.ranges]
    if tool.rule == "S5":
        if after.high <= amounts[FIRST]:
            why.append({"why": "not over the line", "by": int(amounts[FIRST] - after.high), "line": FIRST})
        elif after.low <= amounts[FIRST]:
            doubts += [r.doubt for r in after.ranges]
        if before.low + most + deal.top_up <= amounts[FIRST]:
            most = 0  # no amount puts it over the first apron, which this needs
    if isinstance(buyout, Doubt) and (taxpayer is True or after.high > amounts[FIRST]):
        doubts.append(buyout)
    if buyout is True and isinstance(taxpayer, Doubt):
        doubts.append(TAXPAYER)
    if sheet["hard_cap"]["status"] == "unknown" and after.high > amounts[FIRST]:
        doubts.append(Doubt("M4", "whether it is already locked under an apron", missing=True))
    result = "broken" if why else "unclear" if doubts else "works"
    new = lock is not None and (held is None or (held == SECOND and lock == FIRST))
    return _Way(tool, result, most, tuple(dict.fromkeys(doubts)), tuple(why), lock, lock_rule, new)


def _split_at(line: int, before: Amount, adds: int) -> tuple[Amount, Amount] | None:
    """The team's apron salary when this signing leaves it at the line or under, and when it leaves it over. None if it
    can only be one of them."""
    low, high = before.low + adds, before.high + adds
    if not low <= line < high:
        return None
    doubt, last = before.ranges[0].doubt, line - adds - before.usual
    under = Range(doubt, down=before.usual - before.low, up=last)
    return replace(before, ranges=(under,)), replace(
        before, ranges=(Range(doubt, down=-last - 1, up=before.high - before.usual),)
    )


def _limits_least(league: League, way: _Way) -> tuple:
    """No new lock first, then the higher apron, then the fewest dollars of exceptions used or given up."""
    lost = sum(league.exceptions[i].amount or 0 for i in way.tool.gives_up)
    return (
        way.lock_size,
        len(way.tool.renounces),
        lost,
        FIRST_CHOICES.index(way.tool.rule),
    )


def _said(league: League, way: _Way, deal: _Deal, years_known: bool = True) -> dict:
    """One way in plain data. What its rights to him allow goes by his years, so without those it gives no amount."""
    tool, rule = way.tool, way.tool.rule
    has_limit = tool.limit != inf and rule != "S8"
    too_big = tool.limit == inf and any(one["why"] == "too much" for one in way.why)  # for the most it can ever hold
    named = [{"player": p, "name": league.players[p].name} for p in tool.renounces]
    why_not = list(way.why)
    if rule == "S3" and not years_known:
        has_limit = too_big = False
        too_much = {"why": DEPENDS, "by": None, "line": None}
        why_not = [too_much if one["why"] == "too much" else one for one in why_not]
    return {
        "rule": rule,
        "result": way.result,
        "most": int(tool.limit) if has_limit else int(tool.whole) if too_big else None,
        "most_is_whole": too_big,
        "left": int(tool.limit - deal.uses) if has_limit and way.result == "works" and rule != "S3" else None,
        "shrunk": tool.shrunk,
        "rights": tool.rights,
        "steps_down": tool.steps_down,
        "most_seasons": tool.most_seasons,
        "fewest_seasons": tool.shortest,
        "most_raise": None if tool.most_raise == inf else tool.most_raise,
        "locks_under": way.lock,
        "lock_rule": way.lock_rule,
        "new_lock": way.new_lock,
        "gives_up": [
            {"exception": league.exceptions[i].kind, "amount": league.exceptions[i].amount} for i in tool.gives_up
        ],
        "renounces": named,
        "barred_by": tool.barred_by or ("S13" if any(one["why"] == "barred" for one in way.why) else None),
        "why_not": why_not,
        "unclear": limits.plain(way.doubts),
    }


def _buyout(league: League, free: FreeAgent, amounts: dict) -> bool | Doubt:
    """Rule S13: he was let go during this regular season, from a deal that paid more than the full mid-level."""
    name = league.players[free.player].name
    if not dates.in_season(league.day, amounts) or free.waived is None and "waived" not in free.unknown:
        return False
    if "waived" in free.unknown:
        return Doubt("S13", f"whether {name} was waived this season", missing=True)
    if free.waived < date.fromisoformat(amounts["regular_season_starts"]):
        return False
    if free.old_salary is None:
        return Doubt("S13", f"what {name} was paid before he was waived", missing=True)
    return free.old_salary > amounts["full_mid_level"]


def _date_checks(
    league: League, offer: Offer, free: FreeAgent, deal: _Deal, amounts: dict, offer_sheet: bool = False
) -> list[dict]:
    """Rule S15, rule S16 for a player still on waivers, L9 and L13 for one the team let go or traded away, L18
    for one the league barred it from getting, and S14 for an offer sheet.

    An offer sheet can be signed from July 1, during the freeze (II 15).
    """
    found, day = [], league.day
    if dates.after_season(day, amounts):
        found.append({"rule": "S15", "why": "season over", "first_day": None})
    elif offer_sheet and day > date.fromisoformat(amounts["offer_sheets_until"]):
        last = amounts["offer_sheets_until"]
        found.append({"rule": "S14", "why": "too late for an offer sheet", "first_day": None, "last_day": last})
    opens = date.fromisoformat(amounts["moratorium_ends"])
    if day < opens and not offer_sheet and not (deal.at_minimum and offer.seasons <= MOST_SEASONS["S8"]):
        found.append({"rule": "S15", "why": "moratorium", "first_day": opens.isoformat()})
    if free.free_from and day < free.free_from:
        found.append({"rule": "S16", "why": "on waivers", "first_day": free.free_from.isoformat()})
    found += [ban for ban in _bans(league, offer.team, offer.player) if isinstance(ban, dict)]
    return [{"about": "date", "result": "broken"} | check for check in found]


def _notes(league: League, free: FreeAgent, amounts: dict) -> list[dict]:
    """True things that don't change the verdict."""
    said, day = [], league.day
    if day.isoformat() == amounts["regular_season_ends"]:
        said.append({"rule": "S15", "note": "last day"})
    if day.isoformat() == amounts["moratorium_ends"]:
        said.append({"rule": "S15", "note": "from noon"})
    if free.free_from == day:
        said.append({"rule": "S16", "note": "clears waivers"})
    if free.waived and free.waived > date.fromisoformat(amounts["playoffs_waived_by"]):
        said.append({"rule": "S13", "note": "no playoffs", "day": amounts["playoffs_waived_by"]})
    return said


def _by_awards(awards: Higher, usual: int, years: int, amounts: dict) -> dict:
    """That his pay is only allowed because of his awards, and which."""
    about = {"given": awards.plain(), "most": awards.most, "usual": usual, "years": years}
    return {"rule": "S9", "note": "awards"} | about


def _deal_checks(
    league: League,
    offer: Offer,
    free: FreeAgent,
    deal: _Deal,
    minimum: int,
    standing: Standing,
    amounts: dict,
    years_known: bool,
    most: int,
    awards: Higher | None,
) -> tuple[list, list]:
    """The rules about the deal itself: S3, S8, S9, S10, S11 and S14. The doubts are facts we'd need. most is the most
    he can surely be paid, and awards is what his could do about that."""
    checks, doubts = [], []

    def broken(rule: str, why: str, limit: float, by: float | None = None) -> None:
        checks.append({"about": "deal", "result": "broken", "rule": rule, "why": why, "limit": limit, "by": by})

    if deal.pays < minimum:
        broken("S8", "under his minimum", minimum, minimum - deal.pays)
    if deal.pays + deal.unlikely > most:
        higher = awards if awards and deal.pays + deal.unlikely <= awards.most else None
        if higher and not higher.because:
            doubts += higher.doubts
        elif free.pay_last_season is None and (free.years or not years_known):  # a newcomer had no last season
            doubts.append(Doubt("S9", "what he was paid last season, which can raise his maximum", missing=True))
        else:
            broken("S9", "over his maximum", most, deal.pays + deal.unlikely - most)
            if higher:
                about = {"most": higher.most, "given": higher.plain(), "because": higher.because}
                checks[-1]["awards"] = about
    if offer.seasons > standing.most_seasons:
        broken("S10", "too many seasons", standing.most_seasons)
    if abs(offer.raise_percent) > standing.most_raise:
        broken("S10", "raises too big", standing.most_raise)
    if standing.most_pay is not None and deal.pays + deal.unlikely > standing.most_pay:
        broken("S3", "over his old option", standing.most_pay, deal.pays + deal.unlikely - standing.most_pay)
    if hold := standing.restricted_by:
        years = free.years if years_known else None
        found = own.sheet_checks(league, hold, years, deal.pays + deal.unlikely, offer.sure_seasons, amounts)
        checks += found[0]
        doubts += found[1]
    elif own.could_be_restricted(league, offer.team, offer.player, years := free.years if years_known else None):
        doubts += own.if_restricted(league, offer.player, years, deal.pays + deal.unlikely, offer.sure_seasons, amounts)
    if deal.unlikely * 100 > deal.pays * MOST_UNLIKELY:
        broken("S11", "bonuses too big", deal.pays * MOST_UNLIKELY // 100)
    return checks, doubts


def _fix(ways: Sequence[_Way], deal: _Deal, minimum: int, most_he_can_get: int) -> dict | None:
    """The gap for the best tool that can pay him for this long, or else a shorter deal. None if nothing would do."""
    fits = [w for w in ways if w.tool.rule != "S8" and not w.doubts and w.most >= minimum + deal.unlikely]
    fits = [w for w in fits if "barred" not in {reason["why"] for reason in w.why}]
    fits = [w for w in fits if not {"raises too big", "too short"} & {reason["why"] for reason in w.why}]
    long_enough = [w for w in fits if deal.seasons <= w.tool.most_seasons]
    best = max(long_enough or fits, key=lambda w: (w.most, -FIRST_CHOICES.index(w.tool.rule)), default=None)
    if best is None:
        return None
    most, seasons = int(min(best.most, most_he_can_get)), min(deal.seasons, best.tool.most_seasons)
    if most >= deal.uses and seasons == deal.seasons:
        return None
    found = {"rule": best.tool.rule, "rights": best.tool.rights, "steps_down": best.tool.steps_down}
    return found | {"most": most, "less": max(0, deal.uses - most), "seasons": seasons}


def _more_by_our_call(ways: Sequence[_Way], most: int) -> bool:
    """Whether a way we'd only call legal ourselves could pay him more than that, so that isn't the most he can get."""
    shape = {"too long", "too short", "raises too big", "barred"}
    return any(
        way.most > most
        and not shape & {reason["why"] for reason in way.why}
        and any(lean and lean["leans"] == leans.LEGAL for lean in (leans.lean(doubt.question) for doubt in way.doubts))
        for way in ways
    )


def _without_offer(before: Amount, sheet: dict, player: str) -> Amount:
    """An open offer to a restricted free agent counts against the aprons (M3), until he signs with that team."""
    his = sum(h["offer"] or 0 for h in sheet["holds"]["list"] if h["player"] == player)
    return replace(before, usual=before.usual - his)


def _before(league: League, sheet: dict, player: str, deal: _Deal) -> Amount:
    """The team's apron salary without him, with everything that could still change it."""
    before = _without_offer(_apron(league, sheet), sheet, player)
    if not deal.maybe_top_up:
        return before
    what = f"whether {league.players[player].name} signed his two-way deal as a free agent. If he did, he counts for "
    doubt = Doubt("M3", what + f"${deal.maybe_top_up:,} more", missing=True)
    return replace(before, ranges=(*before.ranges, Range(doubt, up=deal.maybe_top_up)))


def _apron(league: League, sheet: dict) -> Amount:
    return limits.apron(sheet, (), ranges_on(league, sheet["team"]["id"]))


def _minimum_fix(league: League, sheet: dict, offer: Offer, free: FreeAgent, deal: _Deal, amounts: dict) -> dict | None:
    """A minimum deal instead, when the team can't pay him any more than that."""
    offer = replace(offer, salary=MINIMUM, unlikely=0, seasons=min(offer.seasons, MOST_SEASONS["S8"]))
    least, buyout = _read(league, offer, free, amounts), _buyout(league, free, amounts)
    taxpayer = limits.used_taxpayer(league, sheet)
    before = _before(league, sheet, offer.player, least)
    way = _try(league, sheet, _Tool("S8", inf), least, buyout, before, amounts, taxpayer)
    if way.result != "works":
        return None
    return {
        "rule": "S8",
        "rights": None,
        "steps_down": False,
        "most": least.pays,
        "less": deal.uses - least.pays,
        "seasons": offer.seasons,
    }


def _as_typed(league: League, offer: Offer, amounts: dict) -> dict | None:
    """What was typed about how much is guaranteed, or None. not_said has the seasons we count as fully guaranteed.

    all_counts_from is the first day a waiver leaves all of this season's pay anyway (rule S17), if less was typed.
    """
    if not offer.guaranteed:
        return None
    typed = dict(offer.guaranteed)
    said, not_said = [], []
    for season in seasons_in(league, offer):
        if season not in typed:
            not_said.append(season)
            continue
        amount = part_of(typed[season])
        how = typed[season] if amount is None else "partly"
        said.append({"season": season, "guaranteed": how, "amount": amount})
    day = amounts["full_pay_counts_from"] if typed.get(league.season, "yes") != "yes" else None
    return {"typed": said, "not_said": not_said, "all_counts_from": day}


def _three_months(day: date) -> date:
    year, month = day.year + (day.month + 2) // 12, (day.month + 2) % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _signed(league: League, offer: Offer, deal: _Deal, way: _Way, amounts: dict) -> League:
    """The league once he has signed that way, so the cap sheet and the next move start from it."""
    start, rows, typed = int(league.season[:4]), [], dict(offer.guaranteed)
    seasons = seasons_in(league, offer)
    for i, season in enumerate(seasons):
        later = None if deal.at_minimum else _paid_in(deal.pays, offer.raise_percent, i)
        sure = typed.get(season, "yes")
        extra = (deal.unlikely, None if deal.maybe_top_up else deal.top_up) if not i else (0, 0)
        rows.append(
            Salary(offer.team, season, offer.player, "active", deal.counts if not i else later, *extra, "", sure)
        )
    if offer.option:  # his or the team's, and nobody said which
        sure = "no, even if picked up" if rows[-1].guaranteed == "no" else rows[-1].guaranteed
        rows[-1] = replace(rows[-1], option="option", guaranteed=sure)
    not_said = {(offer.player, season) for season in seasons if season not in typed}
    team = offer.team
    caps = list(league.hard_caps)
    if way.tool.rule == "S4":  # going back to the full mid-level
        caps = [c for c in caps if (c.team, c.season, c.rule) != (team, league.season, "S5")]
    if way.lock:
        cause = f"Signed {league.players[offer.player].name}"
        caps = [c for c in caps if c.team != team or c.season != league.season or c.line]
        caps.append(HardCap(team, league.season, way.lock, way.lock_rule, cause, league.day))
    gone = {offer.player, *way.tool.renounces}
    december = date(start, 12, 15)
    his_hold = own.hold_on(league, offer.player)
    again = his_hold is not None and his_hold.team == team  # rule T14: he may be able to block a trade then
    free, was = league.free_agents.get(offer.player), league.trade_facts.get(offer.player)
    off_two_way = bool(free) and free.off_two_way
    veto = None if again or (off_two_way and free.years != 0 and offer.sure_seasons == 1) else False
    facts = TradeFacts(
        minimum_deal=deal.at_minimum,
        likely_bonus=0,
        rookie_extension=False,
        tradeable_from=max(december, _three_months(league.day)),  # rule T11
        wait_rule="T17" if off_two_way else "T11",
        can_veto=veto,
        unknown=frozenset(["traded_away_by", *["cannot_go_to"] * again]),  # rule T13 is only for trades and claims
    )
    if off_two_way and was and "traded_away_by" not in was.unknown:  # he never left the team
        facts = replace(facts, traded_away_by=was.traded_away_by, unknown=facts.unknown - {"traded_away_by"})
    facts = who_traded_him_away(league, offer.player, facts)
    if free:
        facts = replace(facts, years=free.years, years_by=free.years_by)
    if facts.years is None and his_hold:
        facts = replace(facts, years=his_hold.years)
    return replace(
        league,
        salaries=(*league.salaries, *rows),
        exceptions=_exceptions_after(league, team, way, deal, amounts),
        hard_caps=tuple(caps),
        holds=_holds_without(league, gone),
        trade_facts=league.trade_facts | {offer.player: facts},
        free_agents={p: f for p, f in league.free_agents.items() if p != offer.player},
        bonuses=tuple(b for b in league.bonuses if b.player != offer.player),  # those were in his old contract
        on_waivers={p: w for p, w in league.on_waivers.items() if p != offer.player},
        draft_rights=draft_rights.without(league, {offer.player}),
        taken_as_guaranteed=frozenset(one for one in league.taken_as_guaranteed if one[0] != offer.player) | not_said,
    )


def _waits_a_year(league: League, player: str) -> League:
    """Rule T12: a deal above his usual maximum after eight or nine years is a Designated Veteran Player Contract, and
    he can't be traded for a year (CBA VII 8(f)(ii))."""
    waits = replace(league.trade_facts[player], tradeable_from=dates.a_year_on(league.day), wait_rule="T12")
    waits = replace(waits, signed_on=league.day)
    return replace(league, trade_facts=league.trade_facts | {player: waits})


def who_traded_him_away(league: League, player: str, facts: TradeFacts) -> TradeFacts:
    """The facts of a new deal with the teams that traded him away since the last Finals, where we know them (L13)."""
    # While a team holds his draft rights, that list says it, and his row among the free agents doesn't.
    his = league.draft_rights.get(player) or league.free_agents.get(player)
    if not his or his.traded_away_by is None:
        return facts
    away = his.traded_away_by
    return replace(facts, traded_away_by=away, unknown=facts.unknown - {"traded_away_by"})


def _exceptions_after(league: League, team: str, way: _Way, deal: _Deal, amounts: dict) -> tuple[CapException, ...]:
    """Every exception in the league once this one is used, without what the team gave up or lost for it."""
    if not any(e.team == team and e.season == league.season for e in league.exceptions):
        return league.exceptions  # one row would look like all the exceptions it has
    changed = dict(enumerate(league.exceptions))
    had_room = cap_sheet(league, league.teams[team])["cap_room"]["status"] == "room"
    lost = [i for i, e in _fill_room(league, team) if had_room]  # rule M7: they don't come back when the room is used
    for i in {*way.tool.gives_up, *lost}:
        gone = {"status": "not available", "amount": None, "expires": None, "detail": "Lost to cap room"}
        changed[i] = replace(changed[i], **gone, unclear="", on_january_10=None)
    if way.tool.key is not None:
        old = changed[way.tool.key]
        changed[way.tool.key] = _after_use(old, way, deal, league, amounts)
    new = []
    if way.tool.rule == "S6" and way.tool.key is None:
        ends = date.fromisoformat(amounts["regular_season_ends"])
        size = amounts["room_mid_level"]
        whole = CapException(team, league.season, "room mid-level", "available", size, ends)
        new.append(_after_use(whole, way, deal, league, amounts))
    return (*changed.values(), *new)


def _holds_without(league: League, gone: set[str]) -> tuple:
    """The holds once those players aren't held any more. A team that had only those is known to have none."""
    holds = tuple(h for h in league.holds if not (h.player in gone and h.season == league.season))
    had, have = ({h.team for h in rows if h.season == league.season} for rows in (league.holds, holds))
    for none_left in sorted(had - have):
        holds += (replace(league.holds[0], team=none_left, season=league.season, player="", kind=None),)
    return holds


def _after_use(e: CapException, way: _Way, deal: _Deal, league: League, amounts: dict) -> CapException:
    """What the exception holds now. Rule S12 goes on taking days off what it held on January 10."""
    kind = next((name for name, rule in MID_LEVELS.items() if rule == way.tool.rule), e.kind)
    size = e.amount
    if way.tool.limit == inf:  # we don't know how much is left of it
        return e
    if kind != e.kind:  # a full mid-level used as the taxpayer one, or the other way round
        gap = amounts["full_mid_level"] - amounts["taxpayer_mid_level"]
        size += gap if way.tool.rule == "S4" else -gap
    left = 0 if e.kind == DISABLED else int(way.tool.limit - deal.uses)  # that one takes one player (rule L15)
    if left <= 0:  # below zero if it's open whether it still has its full amount
        unclear = "" if e.kind == DISABLED else e.unclear  # the grant was open, and not if some is left
        return replace(e, kind=kind, status="used up", amount=0, on_january_10=None, unclear=unclear)
    january_10 = date.fromisoformat(amounts["exceptions_shrink_from"])
    was = (size if e.on_january_10 is None or kind != e.kind else e.on_january_10) if league.day >= january_10 else None
    return replace(e, kind=kind, amount=size - deal.uses, on_january_10=was)


def _status_doubts(league: League, team: str, player: str) -> list[Doubt]:
    """What isn't settled about his old teams: S14 if we don't know he is free to go, L9 and L13."""
    name, hold = league.players[player].name, own.hold_on(league, player)
    doubts = []
    if hold and hold.team != team and hold.offer is None:
        what = f"whether {name} is a restricted free agent, whose old team gets a day or two to match an offer"
        doubts.append(Doubt("S14", what, missing=True))
    return doubts + [ban for ban in _bans(league, team, player) if isinstance(ban, Doubt)]


def _bans(league: League, team: str, player: str) -> list[dict | Doubt | None]:
    """What the rules on getting back a player the team bought out, stretched (L9) or traded away (L13) say, and L18."""
    free = league.free_agents.get(player)
    if free and free.off_two_way:  # he is on the team already
        return []
    return dates.return_bans(league, team, player)


def _assumed_years(league: League, offer: Offer, free: FreeAgent, amounts: dict) -> int | None:
    """His years in the league. If we don't know them, any number that can't change the answer, or None."""
    if free.years is not None or offer.salary == MINIMUM:
        return free.years
    least = min(int(level) for level in amounts["maximum_by_years"])
    small = offer.salary <= _minimum(len(amounts["full_minimum_by_years"]) - 1, league, amounts)
    if own.standing(league, offer.team, offer.player).hold:  # rule S3: 120% of his minimum
        small = offer.salary * 100 <= amounts["highest_minimum"] * own.NON_BIRD_PERCENT
    return None if small or offer.salary + offer.unlikely > maximum(0, least, amounts) else 2


def unlisted(league: League, team: str, typed: str) -> dict:
    """The answer about a player nobody in our data is called."""
    what = f"who {typed} is. Nobody on our list of players who can be signed has a name like that"
    return _blank(league, team, None, typed) | {"unclear": limits.plain([Doubt("S8", what, missing=True)])}


def _lock(ways: Sequence[_Way], best: _Way, sheet: dict, buyout: bool | Doubt) -> dict | None:
    """The new lock it brings, or may bring if a fact we don't have turns out that way."""
    if isinstance(buyout, Doubt) and FIRST not in (best.lock, sheet["hard_cap"]["line"]):
        [about] = limits.plain([buyout])
        return {"line": FIRST, "rule": "S13", "may_be_avoided_by": [], "depends_on": about}
    if not best.new_lock:
        return None
    easier = {w.tool.rule for w in ways if w.result == "unclear" and w.lock_size < best.lock_size}
    return {"line": best.lock, "rule": best.lock_rule, "may_be_avoided_by": sorted(easier), "depends_on": None}


def _blank(league: League, team_id: str, player: str | None, name: str) -> dict:
    team = league.teams[team_id]
    move = {"kind": "sign", "day": league.day.isoformat(), "verdict": "can't tell", "teams": [], "unclear": []}
    move |= {"conditions": [], "checks": [], "first_day": None, "closes_at": None}
    move |= {"team": {"id": team.id, "name": team.full_name}, "player": {"id": player, "name": name}}
    empty = (
        "from_two_way",
        "deal",
        "way",
        "fix",
        "after",
        "lock",
        "lock_if_off",
        "way_if_off",
        "match",
        "most_offer",
        "counted_as",
    )
    move |= dict.fromkeys(empty)
    move |= {"rests_on": [], "by_the_cba": [], "also_unconfirmed": [], "leans": []}
    return move | {"other_ways": [], "more_ways": 0, "tried": [], "notes": [], "not_counted_yet": []}


def sign(league: League, offer: Offer, all_ways: bool = False) -> tuple[dict, League]:
    """The answer, and the league after he signs, the way _sign has them. For a two-way player his own team moves to a
    regular deal, from_two_way says which way that is (two_way.route). No other team can sign him."""
    if theirs := two_way.elsewhere(league, offer.team, offer.player):
        return _on_another_team(league, offer, theirs), league
    ready = two_way.ready(league, offer.team, offer.player)
    move, after = _for_his_years(ready, offer, all_ways)
    move = _if_nobody_claimed_him(league, move)
    if ready is league:
        return move, after
    if move["deal"]:
        move |= {"from_two_way": two_way.route(league, offer.player, move)}
    return move, after if after.contract(offer.player) else league


def _if_nobody_claimed_him(league: League, move: dict) -> dict:
    """The answer with the fact that he cleared waivers, if that isn't confirmed (rule S16). A yes is then only likely.
    A no stays as it is, because he can't sign that deal either way, but the offer that would work rests on it."""
    free = league.free_agents.get(move["player"]["id"])
    if not free or not (fact := cleared_fact(league, free)):
        return move
    if "not legal" in move["verdict"]:
        return move | {"fix": move["fix"] and move["fix"] | {"rests_on": [fact.plain()]}}
    verdict = "likely legal" if move["verdict"] == limits.LEGAL else move["verdict"]
    return move | {"verdict": verdict, "rests_on": [*move["rests_on"], fact.plain()]}


def _on_another_team(league: League, offer: Offer, theirs: str) -> dict:
    """Rule S18: only the team he is on a two-way deal with can give him a regular one."""
    team = {"id": theirs, "name": league.teams[theirs].full_name}
    check = {"about": "two-way", "result": "broken", "rule": "S18", "why": "another team's", "team": team}
    move = _blank(league, offer.team, offer.player, league.players[offer.player].name)
    return move | {"verdict": "not legal", "checks": [check | {"first_day": None}]}


def _for_his_years(league: League, offer: Offer, all_ways: bool) -> tuple[dict, League]:
    """The answer, and the league after he signs, the way _sign has them. If only one source has his years in the
    league, it's also worked out for every other number, and an answer that could change says it rests on that."""
    move, after = _sign(league, offer, all_ways)
    free, amounts = league.free_agents.get(offer.player), figures(league.season)
    if not free or not free.years_by or not amounts:
        return move, after

    def with_years(years: int) -> str:
        one = league.free_agents | {offer.player: replace(free, years=years, years_by="")}
        return _side(_sign(replace(league, free_agents=one), offer)[0]["verdict"])

    every = _years_he_may_have(league, offer.player, amounts)
    if all(with_years(years) == _side(move["verdict"]) for years in every if years != free.years):
        fact = years_fact(league, free, "S8").plain()  # it can still change his minimum
        return move | {"also_unconfirmed": [*move["also_unconfirmed"], fact]}, after
    # Above the most anyone's minimum can be, only his maximum goes by his years
    small = offer.salary == MINIMUM or offer.salary <= amounts["highest_minimum"]
    fact = years_fact(league, free, "S8" if small else "S9").plain()
    sure = {limits.LEGAL: "likely legal", "not legal": "likely not legal"}
    return move | {"verdict": sure.get(move["verdict"], move["verdict"]), "rests_on": [*move["rests_on"], fact]}, after


def _side(verdict: str) -> str:
    return next((side for side in ("not legal", limits.LEGAL) if side in verdict), verdict)


def _sign(league: League, offer: Offer, all_ways: bool = False) -> tuple[dict, League]:
    """The answer, and the league after he signs. If that isn't legal, or nothing could pay for it, it stays as it was.

    If we can't tell whether any way works, counted_as is the one the league after it goes by: of those that may work,
    the one that limits the team least.
    """
    name, free = league.players[offer.player].name, league.free_agents.get(offer.player)
    move, amounts = _blank(league, offer.team, offer.player, name), figures(league.season)
    if not amounts:
        lines = Doubt("M1", f"the cap, tax and apron lines for {league.season}", missing=True)
        return move | {"unclear": limits.plain([lines])}, league
    his = league.draft_rights.get(offer.player)
    if not free or his and his.team != offer.team:
        what = f"how long {name} has been in the league. He isn't on our list of players who can be signed"
        if his:
            what = f"what {name} can sign for. The {league.teams[his.team].name} hold his draft rights, and we don't "
            what += "check a draft pick's first deal yet"
        return move | limits.not_worked_out(league, offer.team, offer.player, [Doubt("S8", what, missing=True)]), league
    his_hold = own.hold_on(league, offer.player)
    if free.years is None and his_hold:
        free = replace(free, years=his_hold.years)
    if (years := _assumed_years(league, offer, free, amounts)) is None:
        what = f"how long {name} has been in the league, which sets the least and the most he can be paid"
        doubts = [Doubt(rule, what, missing=True) for rule in ("S8", "S9")]
        doubts = doubts[: 1 if offer.salary == MINIMUM else 2]
        found = move | limits.not_worked_out(league, offer.team, offer.player, doubts)
        if found["verdict"] == limits.CANT_TELL and (never := _never_legal(league, offer, amounts)):
            found = never | {"first_day": _first_day(league, offer, never)}
        return found, league
    years_known = free.years is not None
    free = replace(free, years=years, pay_last_season=own.last_pay(his_hold, free.pay_last_season))
    facts = facts_for(league, [offer.team]) + hold_facts(league, [offer.team], amounts)
    facts += _offer_sheet_facts(league, offer)
    weighed = weigh(league, facts, lambda one: _work_out(one, offer, free, years_known, move, all_ways))
    rests_on = weighed.rests_on["way"]
    # If there is a way that only depends on the unconfirmed amounts we name, show that one
    surest = weighed.surest("way")
    found = surest if surest.way == "pass" and surest.move["way"] else weighed.best
    result = limits.how_sure(found.way, rests_on=bool(rests_on), our_call=weighed.is_our_call("way"))
    move = found.move | {"leans": [leans.plain(question) for question in weighed.leans]}
    named = [fact.plain() for fact in rests_on] if result != limits.UNCLEAR else []
    move["by_the_cba"] = all_cited(move["checks"], weighed.by_the_cba["way"] if result != limits.UNCLEAR else ())
    move |= {"rests_on": named + [fact for check in move["checks"] for fact in check.get("rests_on", ())]}
    if move["way"]:
        move |= limits.if_pay_is_off(move, weighed.if_off("way").move)
    other = [check["result"] for check in move["checks"]] + [limits.UNCLEAR] * bool(move["unclear"])
    move["verdict"] = limits.verdict([result, *other])
    if move["verdict"] != limits.CANT_TELL:
        move["also_unconfirmed"] = also_unconfirmed(facts, rests_on)
    if "not legal" in move["verdict"]:
        move |= {"first_day": _first_day(league, offer, move)}
        return move | {"after": None, "conditions": [], "match": None, "counted_as": None}, league
    return move, replace(found.after, trusted=league.trusted, leaning=league.leaning)


def _offer_sheet_facts(league: League, offer: Offer) -> list[Fact]:
    """What decides if another team's restricted free agent can sign an offer sheet, besides the amounts."""
    if not own.standing(league, offer.team, offer.player).restricted_by:
        return []
    what = "that a team can't pay for an offer sheet with only the minimum exception"
    return [
        settled_by_the_cba(SHRINKS_FOR_A_SHEET, "S12-new-offer-sheet"),
        Fact(NO_MINIMUM_SHEET, "S14", what, None, "", (), question="S14-minimum-for-an-offer-sheet"),
    ]


def _first_day(league: League, offer: Offer, move: dict) -> dict | None:
    """The first day an offer that isn't legal gets past every rule about dates, and what it would be then."""
    days = [check["first_day"] for check in move["checks"] if "first_day" in check]
    if not days or None in days or max(days) > last_day(league.season).isoformat():
        return None
    then, _ = sign(replace(league, day=date.fromisoformat(max(days))), offer)
    return {"day": max(days), "verdict": then["verdict"], "conditions": then["conditions"]}


def _years_he_may_have(league: League, player: str, amounts: dict) -> range:
    """Every number of years that could be his when we don't know it. From the last one on nothing changes. A player a
    team holds has finished a season, so he has at least one, unless he is a draft pick who hasn't signed yet."""
    hold = own.hold_on(league, player)
    return range(1 if hold and hold.kind != "first-round pick" else 0, len(amounts["full_minimum_by_years"]))


def _never_legal(league: League, offer: Offer, amounts: dict) -> dict | None:
    """The answer for a player whose years in the league we don't know, if it isn't legal for any number of them."""
    free, moves = league.free_agents[offer.player], []
    for years in _years_he_may_have(league, offer.player, amounts):
        one = replace(league, free_agents=league.free_agents | {offer.player: replace(free, years=years)})
        moves.append(sign(one, offer)[0])
        if "not legal" not in moves[-1]["verdict"]:
            return None
    if not (found := combine(moves)):
        return None
    small = offer.salary == MINIMUM or offer.salary <= amounts["highest_minimum"]
    return found | {"notes": [*found["notes"], {"rule": "S8" if small else "S9", "note": "any years"}]}


@dataclass(frozen=True)
class _Worked:
    """The signing worked out one way. way is how paying him came out, and after is the league once he has signed."""

    move: dict
    way: str
    after: League


def _work_out(
    league: League, offer: Offer, free: FreeAgent, years_known: bool, move: dict, all_ways: bool
) -> Tried[_Worked]:
    """move is the answer so far, with nothing in it yet. If his years aren't known, the ones in free can't matter."""
    years, amounts, standing = free.years, figures(league.season), own.standing(league, offer.team, offer.player)
    deal, minimum = _read(league, offer, free, amounts), _minimum(years, league, amounts)
    sheet, buyout = cap_sheet(league, league.teams[offer.team]), _buyout(league, free, amounts)
    before = _before(league, sheet, offer.player, deal)
    usual = maximum(free.pay_last_season or 0, years, amounts)
    awards = higher_maximum(league, standing, offer.player, years, offer.seasons, offer.sure_seasons, amounts)
    higher = awards.most if awards and not awards.because else 0
    most = max(usual, higher) if higher and not awards.doubts else usual
    sure_most, his_most = most, higher if most < deal.pays + deal.unlikely <= higher else most
    taxpayer, tools = limits.used_taxpayer(league, sheet), _tools(league, sheet, offer, amounts)

    def tried(his_most: int, start: Amount = before) -> list[_Way]:
        ours = _with_rights(tools, league, sheet, offer, standing, years, his_most, amounts)
        ways = [_try(league, sheet, tool, deal, buyout, start, amounts, taxpayer) for tool in ours]
        return sorted(ways, key=lambda way: _limits_least(league, way))

    ways, instead = tried(his_most), None
    works = [way for way in ways if way.result == "works"]
    if not works and (halves := _split_at(amounts[FIRST], before, deal.uses + deal.top_up)):
        # The taxpayer mid-level is for a team over the first apron and the full one for a team under it, so with pay
        # that isn't confirmed neither may surely work, but one of them does.
        under, over = ([way for way in tried(his_most, half) if way.result == "works"] for half in halves)
        if under and over:
            works, instead = under, over[0]
    best = works[0] if works else None
    perhaps = None if best else next((way for way in ways if way.result == "unclear"), None)
    counted = best or perhaps
    signed = _signed(league, offer, deal, counted or _Way(_Tool("S8", inf), "works", inf), amounts)
    raised = usual < deal.pays + deal.unlikely <= higher
    if raised and years > 4:
        signed = _waits_a_year(signed, offer.player)
    after = cap_sheet(signed, league.teams[offer.team])
    roster = limits.roster_check(league, sheet, after, amounts)
    deal_checks, unclear = _deal_checks(
        league, offer, free, deal, minimum, standing, amounts, years_known, most, awards
    )
    unclear += [*_status_doubts(league, offer.team, offer.player), *roster["unclear"]]
    restricted_by = standing.restricted_by
    checks = [*_date_checks(league, offer, free, deal, amounts, offer_sheet=restricted_by is not None), *deal_checks]
    checks += [roster | {"unclear": limits.plain(roster["unclear"])}]
    broken = any(check["result"] == limits.BROKEN for check in checks)  # one that only likely is can't hide the money
    way = "pass" if works or broken else limits.UNCLEAR
    if not broken and not works:
        maybe = [doubt for way in ways if way.result == "unclear" for doubt in way.doubts]
        unclear += maybe
        if not maybe:
            way = limits.BROKEN
    move = move | {
        "deal": {
            "two_way": False,
            "pays": deal.pays,
            "counts": deal.counts,
            "unlikely_bonuses": deal.unlikely,
            "top_up": deal.top_up,
            "maybe_top_up": deal.maybe_top_up,
            "at_minimum": deal.at_minimum,
            "seasons": offer.seasons,
            "raise_percent": float(offer.raise_percent),
            "option": offer.option,
            "guaranteed": _as_typed(league, offer, amounts),
        },
        "unclear": limits.plain(unclear),
        "checks": checks,
        "notes": _notes(league, free, amounts)
        + ([_by_awards(awards, usual, years, amounts)] if raised and not awards.doubts else []),
        "tried": [_said(league, way, deal, years_known) for way in ways if way.result != "works"],
        "way": _said(league, best, deal, years_known) if best else None,
        "way_if_off": _said(league, instead, deal, years_known) if instead else None,
        "other_ways": [_said(league, way, deal, years_known) for way in works[1:]] if all_ways else [],
        "more_ways": 0 if all_ways else len(works[1:]),
        "not_counted_yet": [DISPUTED_PAY],
    }
    if best:
        move["lock"] = _lock(ways, best, sheet, buyout)
    if not works or any(
        check["rule"] in ("S3", "S9") or check["why"] == "offer sheet too big" for check in deal_checks
    ):
        most = min(most, inf if standing.most_pay is None else standing.most_pay)
        if restricted_by:
            most = min(most, own.most_on_a_sheet(years, amounts))
        known, unsure = years_known, any(w.result == "unclear" for w in ways)
        least = minimum if known else _minimum(len(amounts["full_minimum_by_years"]) - 1, league, amounts)
        # What surely works, so without a maximum that depends on awards we don't know. A cheaper offer sheet can still
        # be too short.
        too_short = restricted_by and offer.sure_seasons < own.FEWEST_ON_A_SHEET
        move["fix"] = None if too_short else _fix(tried(sure_most), deal, least, most)
        if not move["fix"] and deal.uses > minimum and known and not unsure and not restricted_by:
            move["fix"] = _minimum_fix(league, sheet, offer, free, deal, amounts)
        by_years = move["fix"] and move["fix"]["rights"] and not known  # then we can't say how much that is
        if by_years or move["fix"] and _more_by_our_call(ways, move["fix"]["most"]):
            move["fix"] = None
    if roster["result"] == "waive first":
        about = {"rule": "T15", "team": offer.team, "name": league.teams[offer.team].name}
        about |= {"what": "first waives a player", "players": roster["too_many"], "two_way": roster["too_many_two_way"]}
        move["conditions"] = [about]
    if restricted_by:
        old = league.teams[restricted_by.team]
        about = {"rule": "S14", "team": old.id, "name": old.full_name, "what": "doesn't match it"}
        move["conditions"] = [*move["conditions"], about]
        move["match"] = _match(league, offer, deal, restricted_by, years if years_known else None, his_most, amounts)
    if best:
        move["after"] = {
            "players": len(after["players"]),
            "two_way": len(after["two_way"]),
            "lines": after["lines"],
            "apron_salary": after["apron_salary"],
        }
    results = [way, *(check["result"] for check in checks), *[limits.UNCLEAR] * bool(unclear)]
    questions = tuple(doubt.question for doubt in unclear if doubt.question)
    cost = best.lock_size if best else 0
    move["counted_as"] = _said(league, perhaps, deal, years_known) if perhaps else None
    worked = _Worked(move, way, signed if counted else league)
    return Tried(worked, limits.verdict(results), {"way": way}, questions, cost)


def turning_points(league: League, team: str, player: str, seasons: int) -> set[int]:
    """Every salary where the answer for a deal this long could change, going by our figures: what each tool holds, the
    room under each line, and the most he can be paid. Between two of them the answer is the same. If we don't know his
    years in the league, they're the ones for any number of years."""
    league = two_way.ready(league, team, player)
    amounts, free, hold = figures(league.season), league.free_agents[player], own.hold_on(league, player)
    years = hold.years if free.years is None and hold else free.years
    any_years = _years_he_may_have(league, player, amounts) if years is None else [years]
    league = trusting(league, facts_for(league, [team]) + hold_facts(league, [team], amounts))
    points = set().union(*(_turning_points(league, team, replace(free, years=n), seasons, amounts) for n in any_years))
    return points | (set(amounts["maximum_by_years"].values()) if years is None else set())


def _turning_points(league: League, team: str, free: FreeAgent, seasons: int, amounts: dict) -> set[int]:
    player, years = free.player, free.years
    standing, sheet = own.standing(league, team, player), cap_sheet(league, league.teams[team])
    usual = maximum(own.last_pay(own.hold_on(league, player), free.pay_last_season) or 0, years, amounts)
    awards = higher_maximum(league, standing, player, years, seasons, seasons, amounts)
    higher = awards.most if awards and not awards.because else 0
    points = {_minimum(years, league, amounts), usual, higher, standing.most_pay or 0, amounts["full_mid_level"]}
    offer = Offer(team, player, usual, seasons)
    before = _before(league, sheet, player, _read(league, offer, free, amounts))
    points |= {amounts[line] - total for line in (FIRST, SECOND) for total in (before.low, before.high)}
    buyout = _buyout(league, free, amounts)
    deal, taxpayer = _read(league, offer, free, amounts), limits.used_taxpayer(league, sheet)
    tools = _tools(league, sheet, offer, amounts)
    for most in {usual, higher or usual}:
        for tool in _with_rights(tools, league, sheet, offer, standing, years, most, amounts):
            points |= {_try(league, sheet, tool, deal, buyout, before, amounts, taxpayer).most, tool.maybe_in_full}
    return {int(point) for point in points if 0 < point <= max(usual, higher)}


def _match(league: League, offer: Offer, deal: _Deal, hold: Hold, years: int | None, most: int, amounts: dict) -> dict:
    """Whether his old team could match, going by our figures, and the unconfirmed ones that could change it.

    Matching keeps him on a new contract with that team (XI 5(g)), so we read a league ban (L18) as stopping it too.
    """
    until = own.match_by(league.day, amounts)
    ban = _ban_on_matching(league, hold.team, offer.player, until)
    if ban and ban["blocks_match"]:
        return _blank_match(league, hold.team, until) | {"ban": ban}

    def look(one: League) -> Tried[dict]:
        found = _can_match(one, offer, deal, hold, years, most, amounts, until)
        return Tried(found, limits.LEGAL, {"can": found["can"]})  # it's a note, so it has no verdict of its own

    facts = facts_for(league, [hold.team]) + hold_facts(league, [hold.team], amounts)
    facts.append(settled_by_the_cba(BI_ANNUAL_MATCH, "S14-bi-annual-match"))
    weighed = weigh(league, facts, look)
    found = weighed.surest("can") if weighed.best["can"] == "yes" else weighed.best
    rests_on = weighed.rests_on["can"] if found["can"] != "not sure" else []
    also = also_unconfirmed(facts, rests_on) if found["can"] != "not sure" else []
    if found["way"]:
        ours, other = (one | {"lock": _lock_of(one["way"])} for one in (found, weighed.if_off("can")))
        found = found | (limits.if_pay_is_off(ours, other) if other["way"] else {})
    by_the_cba = weighed.by_the_cba["can"] if found["can"] != "not sure" else []
    found |= {"ban": ban, "rests_on": [fact.plain() for fact in rests_on], "by_the_cba": by_the_cba}
    return found | {"also_unconfirmed": also}


def _ban_on_matching(league: League, team: str, player: str, until: dict[str, str]) -> dict | None:
    """The league's ban on his old team getting him, if there is one today. too_late_for has the deadlines in until
    that come before the first day the team could get him, and blocks_match is whether that is all of them."""
    if not (ban := dates.league_ban(league, team, player)):
        return None
    first = ban["first_day"]
    too_late_for = [when for when, last in until.items() if first is None or last < first]
    return ban | {"too_late_for": too_late_for, "blocks_match": len(too_late_for) == len(until)}


def _blank_match(league: League, team: str, until: dict[str, str]) -> dict:
    """The answer about matching with nothing worked out yet. It says no, as for a team that is barred."""
    about = {"rule": "S14", "team": {"id": team, "name": league.teams[team].full_name}, "until": until, "can": "no"}
    about |= {"ban": None, "way": None, "lock_if_off": None, "way_if_off": None}
    about |= {"waives_first": False, "not_shrunk": False}
    return about | {"unclear": [], "rests_on": [], "by_the_cba": [], "also_unconfirmed": []}


def _lock_of(way: dict | None) -> dict | None:
    return {"line": way["locks_under"], "rule": way["lock_rule"]} if way and way["new_lock"] else None


def _can_match(
    league: League,
    offer: Offer,
    deal: _Deal,
    hold: Hold,
    years: int | None,
    most: int,
    amounts: dict,
    until: dict[str, str],
) -> dict:
    """Rule S14: whether his old team could match the offer sheet, as things stand. until is how long it has.

    It can use its rights, the minimum exception or what the CBA calls "Room" (XI 5(c)): cap room, a mid-level or a
    bi-annual (Article I). None of it has shrunk (VII 6(n)(4)), so its tools are read as they were on the trade
    deadline. The holds of its first-round picks have, so they are read as they are today. years is None if we don't
    know them.
    """
    team, theirs = league.teams[hold.team], replace(offer, team=hold.team)
    whole = replace(league, day=min(league.day, date.fromisoformat(amounts["trade_deadline"])), holds_on=league.day)
    sheet, standing = cap_sheet(whole, team), Standing(hold=hold)
    tools = [tool for tool in _tools(whole, sheet, theirs, amounts) if tool.rule != "L15"]
    tools = _with_rights(
        tools, whole, sheet, theirs, standing, 2 if years is None else years, most, amounts, matching=True
    )
    if BI_ANNUAL_MATCH not in league.trusted:
        tools = [replace(t, doubts=(*t.doubts, WITH_A_BI_ANNUAL)) if t.rule == "S7" else t for t in tools]
    before = _without_offer(_apron(whole, sheet), sheet, offer.player)
    ways = [
        _try(whole, sheet, tool, deal, False, before, amounts, limits.used_taxpayer(whole, sheet)) for tool in tools
    ]
    ways.sort(key=lambda way: _limits_least(whole, way))
    best = next((way for way in ways if way.result == "works"), None)
    can = own.can_match([way.result for way in ways])
    doubts = [doubt for way in ways if way.result == "unclear" for doubt in way.doubts]
    if can == "no" and years is None:
        name = league.players[offer.player].name
        can, doubts = "not sure", [Doubt("S3", f"how long {name} has been in the league", missing=True)]
    after = cap_sheet(_signed(whole, theirs, deal, best or _Way(_Tool("S8", inf), "works", inf), amounts), team)
    roster = limits.roster_check(league, sheet, after, amounts)
    if roster["result"] == "broken" or (
        standing.most_pay is not None and deal.pays + deal.unlikely > standing.most_pay
    ):
        can = "no"
    if can == "yes" and roster["result"] == "unclear":
        can, doubts = "not sure", roster["unclear"]
    return _blank_match(league, team.id, until) | {
        "can": can,
        "way": _said(whole, best, deal, years is not None) if can == "yes" else None,
        "waives_first": roster["result"] == "waive first" and can != "no",
        "not_shrunk": whole.day != league.day and can != "no",
        "unclear": limits.plain(doubts if can == "not sure" else []),
    }


def routes(league: League, offer: Offer) -> list[tuple[str, str, League]]:
    """How a deal that is already official can have been paid for: each tool's rule, its result and the league after it.

    A tool that can't have is left out, and so are the team's own rights to him (S3). If we don't know his years, only
    the top-up in the league after it needs them.
    """
    salaries = [fact for fact in facts_for(league, [offer.team]) if fact.key[0] == "salary"]
    league = trusting(league, salaries)  # the deal is done, so an amount that isn't confirmed can't rule it out
    amounts, free = figures(league.season), league.free_agents.get(offer.player) or FreeAgent(offer.player)
    free = replace(free, years=2 if free.years is None else free.years)
    deal, sheet = _read(league, offer, free, amounts), cap_sheet(league, league.teams[offer.team])
    before = _without_offer(_apron(league, sheet), sheet, offer.player)
    taxpayer, buyout = limits.used_taxpayer(league, sheet), _buyout(league, free, amounts)
    tools = _tools(league, sheet, offer, amounts)
    ways = [_try(league, sheet, tool, deal, buyout, before, amounts, taxpayer) for tool in tools]
    ways = sorted((way for way in ways if way.result != "broken"), key=lambda way: _limits_least(league, way))
    return [(way.tool.rule, way.result, _signed(league, offer, deal, way, amounts)) for way in ways]


def claim_tools(league: League, sheet: dict, team: str, player: str, amounts: dict) -> list[_Tool]:
    """The ways a team has to claim him, without its trade exceptions. The taxpayer mid-level can only sign players."""
    return [tool for tool in _tools(league, sheet, Offer(team, player, 0, 1), amounts) if tool.rule != "S5"]


def after_claim(league: League, team: str, tool: _Tool, uses: int, amounts: dict) -> tuple[tuple, tuple]:
    """The league's exceptions and holds once the team has claimed someone who counts for that much with this tool."""
    way, deal = (
        _Way(tool, "works", inf),
        _Deal(uses, uses, 0, 0, tool.rule == "S8", seasons=1, sure_seasons=1, raise_percent=0),
    )
    return _exceptions_after(league, team, way, deal, amounts), _holds_without(league, set(tool.renounces))


def let_go_from_a_big_deal(league: League, player: str, amounts: dict) -> bool:
    """Rule S13, for a player who can be claimed. It's False if it can't be shown."""
    free = league.free_agents.get(player)
    if free and free.old_salary is None and player in league.on_waivers:  # the contract he had says it too
        free = replace(free, old_salary=league.on_waivers[player].contract[0].cap_hit)
    return bool(free) and _buyout(league, free, amounts) is True


def rules_in(move: dict) -> set[str]:
    """Every rule the answer rests on."""
    about = "unclear", "rests_on", "by_the_cba", "leans", "conditions", "notes"
    rules = {part["rule"] for key in about for part in move[key]}
    rules |= {check["rule"] for check in move["checks"] if check["result"] != "pass" or check.get("note")}
    for way in filter(None, [move["way"], *move["other_ways"], *move["tried"]]):
        rules |= {"S2"} if way["rule"] == "S3" else set()
        rules |= {"S9"} if way["rights"] == "full bird" else set()
        rules |= {way["rule"], way["lock_rule"], way["barred_by"], *(doubt["rule"] for doubt in way["unclear"])}
        rules |= {"M4"} if way["locks_under"] or any(why["line"] for why in way["why_not"]) else set()
        rules |= {"M7"} if way["gives_up"] else set()
        rules |= {"S12"} if way["shrunk"] else set()
        rules |= {"M5"} if way["renounces"] else set()
    if deal := move["deal"]:
        rules |= {"L14"} if deal["two_way"] else {"S10"}
        if deal["two_way"] and move["after"]:
            rules |= {"T11"} | ({"T10"} if deal["after_deadline"] else set())
        rules |= {"S11"} if deal["unlikely_bonuses"] else set()
        rules |= {"S8"} if deal["at_minimum"] else set()
        rules |= {"S17"} if deal["guaranteed"] else set()
        rules |= {"M3"} if deal["top_up"] or deal["maybe_top_up"] else set()
    rules |= {rule for check in move["checks"] for rule in check.get("rules", ())}
    if fix := move["fix"]:
        rules |= {fact["rule"] for fact in fix.get("rests_on", ())}
    if move["lock"]:
        rules.add(move["lock"]["rule"])
    if his := move["from_two_way"]:
        rules |= {his["rule"]}
    if match := move["match"]:
        rules |= {match["rule"], *(about["rule"] for about in (*match["unclear"], *match["rests_on"]))}
        rules |= {match["ban"]["rule"]} if match["ban"] else set()
        if way := match["way"]:
            rules |= {way["rule"], way["lock_rule"]} | ({"S2"} if way["rule"] == "S3" else set())
        rules |= ({"S12"} if match["not_shrunk"] else set()) | ({"T15"} if match["waives_first"] else set())
    if first := move["first_day"]:
        rules |= {part["rule"] for part in first["conditions"]}
    if most := move["most_offer"]:
        above = most["above"] or most["up_to"]
        rules |= {part["rule"] for key in ("unclear", "rests_on", "leans") for part in (above[key] if above else ())}
        rules |= {most["stopped_by"]["rule"]} if most["stopped_by"] else set()
        for other in filter(None, (most["without_lock"], most["later"])):
            rules |= rules_in(other)
    return rules - {None}
