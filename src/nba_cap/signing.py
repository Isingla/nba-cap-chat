"""Can a team sign a free agent, and with which tool? Rules S1, S4 to S13 and S15.

Each tool is a way to sign him. A way works, doesn't, or is unclear because of a fact we don't have. The one that limits
the team least comes first. A player's own team may be able to pay him more (S3), which isn't checked yet.
"""

import calendar
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from math import inf

from . import dates, leans, limits
from .assets import EXCEPTION_KINDS, CapException, FreeAgent, TradeFacts
from .certainty import Tried, weigh
from .data import HardCap, League, Salary
from .facts import FIRST, SECOND, figures
from .matching import Amount, Doubt
from .room import empty_spots, left_after_shrinking, maximum
from .sheet import DISPUTED_PAY, cap_sheet
from .unconfirmed import exception_can_be_used, exception_is_open, facts_for, ranges_on, trusting

MINIMUM = "minimum"  # an offer of whatever his minimum is
MOST_SEASONS = {"S1": 4, "S4": 4, "S5": 2, "S6": 3, "S7": 2, "S8": 2, "L15": 1}
MID_LEVELS = {"full mid-level": "S4", "taxpayer mid-level": "S5", "room mid-level": "S6"}
SIZES = {"S4": "full_mid_level", "S5": "taxpayer_mid_level", "S6": "room_mid_level", "S7": "bi_annual"}
LOCKED_BY = {"S4": FIRST, "S5": SECOND, "S7": FIRST}
FIRST_CHOICES = ("S8", "S1", "S6", "S4", "S7", "S5", "L15")  # when two ways limit the team as much as each other
MOST_YEARS, MOST_RAISE, MOST_UNLIKELY = 4, 5, 15  # rules S10 and S11: seasons, percent and percent
TAXPAYER = Doubt("S5", "whether it used the taxpayer mid-level, which rules out its first-apron tools", missing=True)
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


@dataclass(frozen=True)
class _Deal:
    """What the offer comes to. counts is what the team is charged, which is less than pays on some minimum deals."""

    pays: int
    counts: int
    unlikely: int
    top_up: int
    at_minimum: bool
    seasons: int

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
    whole: float = inf  # the most it could ever hold, when we don't know how much is left

    @property
    def lock(self) -> str | None:
        return LOCKED_BY.get(self.rule)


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


def _read(league: League, offer: Offer, free: FreeAgent, amounts: dict) -> _Deal:
    minimum, counts, top_up = minimum_deal(free.years, offer.seasons, league, amounts)
    pays = minimum if offer.salary == MINIMUM else offer.salary
    raises = offer.raise_percent and offer.seasons > 1
    at_minimum = pays == minimum and not offer.unlikely and not raises
    if not at_minimum:
        counts, top_up = pays, max(0, _minimum(2, league, amounts) - pays) if free.years < 2 else 0
    return _Deal(pays, counts, offer.unlikely, top_up, at_minimum, offer.seasons)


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
    unconfirmed = ranges_on(league, offer.team)
    gap += sum(int(r.down) for r in unconfirmed)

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
    doubts += dict.fromkeys(r.doubt for r in unconfirmed)
    if sheet["exceptions"]["status"] == "unknown":
        doubts.append(Doubt("M7", NO_EXCEPTIONS_KNOWN.what, missing=True))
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
    for amount, renounced in ways:
        if amount <= 0:
            continue
        about = {"gives_up": gives_up, "renounces": renounced, "doubts": tuple(doubts)}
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
    sheet: dict, tool: _Tool, deal: _Deal, buyout: bool | Doubt, before: Amount, amounts: dict, taxpayer: bool | Doubt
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
    most = min(tool.limit, tool.whole)
    if deal.uses > most:
        why.append({"why": "too much", "by": int(deal.uses - most), "line": None})
    if deal.seasons > MOST_SEASONS[tool.rule]:
        why.append({"why": "too long", "by": deal.seasons - MOST_SEASONS[tool.rule], "line": None})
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


def _limits_least(league: League, way: _Way) -> tuple:
    """No new lock first, then the higher apron, then the fewest dollars of exceptions used or given up."""
    lost = sum(league.exceptions[i].amount or 0 for i in way.tool.gives_up)
    return (
        way.lock_size,
        len(way.tool.renounces),
        lost,
        FIRST_CHOICES.index(way.tool.rule),
    )


def _said(league: League, way: _Way, deal: _Deal) -> dict:
    """One way in plain data."""
    tool, rule = way.tool, way.tool.rule
    has_limit = tool.limit != inf and rule != "S8"
    too_big = tool.limit == inf and any(one["why"] == "too much" for one in way.why)  # for the most it can ever hold
    named = [{"player": p, "name": league.players[p].name} for p in tool.renounces]
    return {
        "rule": rule,
        "result": way.result,
        "most": int(tool.limit) if has_limit else int(tool.whole) if too_big else None,
        "most_is_whole": too_big,
        "left": int(tool.limit - deal.uses) if has_limit and way.result == "works" else None,
        "shrunk": tool.shrunk,
        "most_seasons": MOST_SEASONS[rule],
        "locks_under": way.lock,
        "lock_rule": way.lock_rule,
        "new_lock": way.new_lock,
        "gives_up": [
            {"exception": league.exceptions[i].kind, "amount": league.exceptions[i].amount} for i in tool.gives_up
        ],
        "renounces": named,
        "barred_by": tool.barred_by or ("S13" if any(one["why"] == "barred" for one in way.why) else None),
        "why_not": list(way.why),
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


def _date_checks(league: League, offer: Offer, free: FreeAgent, deal: _Deal, amounts: dict) -> list[dict]:
    """Rule S15, and rule S16 for a player who is still on waivers."""
    found, day = [], league.day
    if dates.after_season(day, amounts):
        found.append({"rule": "S15", "why": "season over", "first_day": None})
    opens = date.fromisoformat(amounts["moratorium_ends"])
    if day < opens and not (deal.at_minimum and offer.seasons <= MOST_SEASONS["S8"]):
        found.append({"rule": "S15", "why": "moratorium", "first_day": opens.isoformat()})
    if free.free_from and day < free.free_from:
        found.append({"rule": "S16", "why": "on waivers", "first_day": free.free_from.isoformat()})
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


def _deal_checks(offer: Offer, free: FreeAgent, deal: _Deal, minimum: int, amounts: dict) -> tuple[list, list]:
    """The rules about the deal itself: S8, S9, S10 and S11. The doubts are facts we'd need."""
    checks, doubts = [], []

    def broken(rule: str, why: str, limit: float, by: float | None = None) -> None:
        checks.append({"about": "deal", "result": "broken", "rule": rule, "why": why, "limit": limit, "by": by})

    if deal.pays < minimum:
        broken("S8", "under his minimum", minimum, minimum - deal.pays)
    most = maximum(free.pay_last_season or 0, free.years, amounts)
    if deal.pays + deal.unlikely > most:
        if free.pay_last_season is None:
            doubts.append(Doubt("S9", "what he was paid last season, which can raise his maximum", missing=True))
        else:
            broken("S9", "over his maximum", most, deal.pays + deal.unlikely - most)
    if offer.seasons > MOST_YEARS:
        broken("S10", "too many seasons", MOST_YEARS)
    if abs(offer.raise_percent) > MOST_RAISE:
        broken("S10", "raises too big", MOST_RAISE)
    if deal.unlikely * 100 > deal.pays * MOST_UNLIKELY:
        broken("S11", "bonuses too big", deal.pays * MOST_UNLIKELY // 100)
    return checks, doubts


def _fix(ways: Sequence[_Way], deal: _Deal, minimum: int, most_he_can_get: int) -> dict | None:
    """The gap for the best tool that can pay him for this long, or else a shorter deal. None if nothing would do."""
    fits = [w for w in ways if w.tool.rule != "S8" and not w.doubts and w.most >= minimum + deal.unlikely]
    fits = [w for w in fits if "barred" not in {reason["why"] for reason in w.why}]
    long_enough = [w for w in fits if deal.seasons <= MOST_SEASONS[w.tool.rule]]
    best = max(long_enough or fits, key=lambda w: (w.most, -FIRST_CHOICES.index(w.tool.rule)), default=None)
    if best is None:
        return None
    most, seasons = int(min(best.most, most_he_can_get)), min(deal.seasons, MOST_SEASONS[best.tool.rule])
    if most >= deal.uses and seasons == deal.seasons:
        return None
    return {"rule": best.tool.rule, "most": most, "less": max(0, deal.uses - most), "seasons": seasons}


def _without_offer(before: Amount, sheet: dict, player: str) -> Amount:
    """An open offer to a restricted free agent counts against the aprons (M3), until he signs with that team."""
    his = sum(h["offer"] or 0 for h in sheet["holds"]["list"] if h["player"] == player)
    return replace(before, usual=before.usual - his)


def _apron(league: League, sheet: dict) -> Amount:
    return limits.apron(sheet, (), ranges_on(league, sheet["team"]["id"]))


def _minimum_fix(league: League, sheet: dict, offer: Offer, free: FreeAgent, deal: _Deal, amounts: dict) -> dict | None:
    """A minimum deal instead, when the team can't pay him any more than that."""
    offer = replace(offer, salary=MINIMUM, unlikely=0, seasons=min(offer.seasons, MOST_SEASONS["S8"]))
    least, buyout = _read(league, offer, free, amounts), _buyout(league, free, amounts)
    taxpayer = limits.used_taxpayer(league, sheet)
    before = _without_offer(_apron(league, sheet), sheet, offer.player)
    way = _try(sheet, _Tool("S8", inf), least, buyout, before, amounts, taxpayer)
    if way.result != "works":
        return None
    return {"rule": "S8", "most": least.pays, "less": deal.uses - least.pays, "seasons": offer.seasons}


def _three_months(day: date) -> date:
    year, month = day.year + (day.month + 2) // 12, (day.month + 2) % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _signed(league: League, offer: Offer, deal: _Deal, way: _Way, amounts: dict) -> League:
    """The league once he has signed that way, so the cap sheet and the next move start from it."""
    start, rows = int(league.season[:4]), []
    for i in range(offer.seasons):
        later = None if deal.at_minimum else round(deal.pays * (1 + offer.raise_percent / 100 * i))
        season = f"{start + i}-{(start + i + 1) % 100:02d}"
        extra = (deal.unlikely, deal.top_up) if not i else (0, 0)
        rows.append(
            Salary(offer.team, season, offer.player, "active", deal.counts if not i else later, *extra, "", "yes")
        )
    changed, team = dict(enumerate(league.exceptions)), offer.team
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
    caps = list(league.hard_caps)
    if way.tool.rule == "S4":  # going back to the full mid-level
        caps = [c for c in caps if (c.team, c.season, c.rule) != (team, league.season, "S5")]
    if way.lock:
        cause = f"Signed {league.players[offer.player].name}"
        caps = [c for c in caps if c.team != team or c.season != league.season or c.line]
        caps.append(HardCap(team, league.season, way.lock, way.lock_rule, cause, league.day))
    gone = {offer.player, *way.tool.renounces}
    holds = tuple(h for h in league.holds if not (h.player in gone and h.season == league.season))
    had, have = ({h.team for h in rows if h.season == league.season} for rows in (league.holds, holds))
    for none_left in sorted(had - have):
        holds += (replace(league.holds[0], team=none_left, season=league.season, player="", kind=None),)
    december = date(start, 12, 15)
    facts = TradeFacts(
        minimum_deal=deal.at_minimum,
        likely_bonus=0,
        rookie_extension=False,
        tradeable_from=max(december, _three_months(league.day)),  # rule T11
        wait_rule="T11",
        unknown=frozenset(["combine_from", "cannot_go_to", "traded_away_by"]),
    )
    return replace(
        league,
        salaries=(*league.salaries, *rows),
        exceptions=(*changed.values(), *new),
        hard_caps=tuple(caps),
        holds=holds,
        trade_facts=league.trade_facts | {offer.player: facts},
        free_agents={p: f for p, f in league.free_agents.items() if p != offer.player},
    )


def _after_use(e: CapException, way: _Way, deal: _Deal, league: League, amounts: dict) -> CapException:
    """What the exception holds now. Rule S12 goes on taking days off what it held on January 10."""
    kind = next((name for name, rule in MID_LEVELS.items() if rule == way.tool.rule), e.kind)
    size = e.amount
    if way.tool.limit == inf:  # we don't know how much is left of it
        return e
    if kind != e.kind:  # a full mid-level used as the taxpayer one, or the other way round
        gap = amounts["full_mid_level"] - amounts["taxpayer_mid_level"]
        size += gap if way.tool.rule == "S4" else -gap
    left = int(way.tool.limit - deal.uses)
    if not left:
        return replace(e, kind=kind, status="used up", amount=0, on_january_10=None)
    january_10 = date.fromisoformat(amounts["exceptions_shrink_from"])
    was = (size if e.on_january_10 is None or kind != e.kind else e.on_january_10) if league.day >= january_10 else None
    return replace(e, kind=kind, amount=size - deal.uses, on_january_10=was)


def _his_hold(league: League, player: str):
    return next((h for h in league.holds if h.player == player and h.season == league.season and h.kind), None)


def _status_doubts(league: League, offer: Offer, free: FreeAgent) -> list[Doubt]:
    """Rules about his old teams that aren't checked yet: S14 and L13."""
    name, team, hold = league.players[offer.player].name, league.teams[offer.team].name, _his_hold(league, offer.player)
    doubts, others = [], hold and hold.team != offer.team
    if others and hold.offer is None:
        doubts.append(Doubt("S14", f"whether {name} is a restricted free agent", missing=True))
    elif others and hold.offer:
        doubts.append(
            Doubt("S14", f"{name} is a restricted free agent, so his old team can match another team's offer")
        )
    if "traded_away_by" in free.unknown:
        doubts.append(Doubt("L13", f"whether the {team} already traded {name} away this season", missing=True))
    elif offer.team in free.traded_away_by:
        what = (
            f"the {team} traded {name} away this season and may not be able to sign him after another team waived him"
        )
        doubts.append(Doubt("L13", what))
    return doubts


def _assumed_years(league: League, offer: Offer, free: FreeAgent, amounts: dict) -> int | None:
    """His years in the league. If we don't know them, any number that can't change the answer, or None."""
    if free.years is not None or offer.salary == MINIMUM:
        return free.years
    least = min(int(level) for level in amounts["maximum_by_years"])
    small = offer.salary <= _minimum(len(amounts["full_minimum_by_years"]) - 1, league, amounts)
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
    move |= dict.fromkeys(("deal", "way", "fix", "after", "lock"))
    move |= {"rests_on": [], "leans": []}
    return move | {"other_ways": [], "more_ways": 0, "tried": [], "notes": [], "not_counted_yet": []}


def sign(league: League, offer: Offer, all_ways: bool = False) -> tuple[dict, League]:
    """The answer, and the league after he signs. If that isn't legal, or we can't tell how, it stays as it was."""
    name, free = league.players[offer.player].name, league.free_agents.get(offer.player)
    move, amounts = _blank(league, offer.team, offer.player, name), figures(league.season)
    if not amounts:
        lines = Doubt("M1", f"the cap, tax and apron lines for {league.season}", missing=True)
        return move | {"unclear": limits.plain([lines])}, league
    if not free:
        what = f"how long {name} has been in the league. He isn't on our list of players who can be signed"
        return move | {"unclear": limits.plain([Doubt("S8", what, missing=True)])}, league
    if (years := _assumed_years(league, offer, free, amounts)) is None:
        what = f"how long {name} has been in the league, which sets the least and the most he can be paid"
        doubts = [Doubt(rule, what, missing=True) for rule in ("S8", "S9")]
        return move | {"unclear": limits.plain(doubts[: 1 if offer.salary == MINIMUM else 2])}, league
    free = replace(free, years=years)
    facts = facts_for(league, [offer.team])
    weighed = weigh(league, facts, lambda one: _work_out(one, offer, free, move, all_ways))
    rests_on = weighed.rests_on["way"]
    # If there is a way that only depends on the unconfirmed amounts we name, show that one
    surest = weighed.surest("way")
    found = surest if surest.way == "pass" and surest.move["way"] else weighed.best
    result = limits.how_sure(found.way, rests_on=bool(rests_on), our_call=weighed.is_our_call("way"))
    move = found.move | {"leans": [leans.plain(question) for question in weighed.leans]}
    move |= {"rests_on": [fact.plain() for fact in rests_on] if result != limits.UNCLEAR else []}
    other = [check["result"] for check in move["checks"]] + [limits.UNCLEAR] * bool(move["unclear"])
    move["verdict"] = limits.verdict([result, *other])
    if move["verdict"] == "not legal":
        days = [check["first_day"] for check in move["checks"] if "first_day" in check]
        if days and None not in days:
            then, _ = sign(replace(league, day=date.fromisoformat(max(days))), offer)
            move["first_day"] = {"day": max(days), "verdict": then["verdict"], "conditions": then["conditions"]}
    if "not legal" in move["verdict"]:
        return move | {"after": None, "conditions": []}, league
    return move, replace(found.after, trusted=league.trusted, leaning=league.leaning)


@dataclass(frozen=True)
class _Worked:
    """The signing worked out one way. way is how paying him came out, and after is the league once he has signed."""

    move: dict
    way: str
    after: League


def _work_out(league: League, offer: Offer, free: FreeAgent, move: dict, all_ways: bool) -> Tried[_Worked]:
    """move is the answer so far, with nothing in it yet."""
    name, years, amounts = league.players[offer.player].name, free.years, figures(league.season)
    deal, minimum = _read(league, offer, free, amounts), _minimum(years, league, amounts)
    sheet, buyout = cap_sheet(league, league.teams[offer.team]), _buyout(league, free, amounts)
    before = _without_offer(_apron(league, sheet), sheet, offer.player)
    taxpayer, tools = limits.used_taxpayer(league, sheet), _tools(league, sheet, offer, amounts)
    ways = [_try(sheet, tool, deal, buyout, before, amounts, taxpayer) for tool in tools]
    ways.sort(key=lambda way: _limits_least(league, way))
    works = [way for way in ways if way.result == "works"]
    best = works[0] if works else None
    signed = _signed(league, offer, deal, best or _Way(_Tool("S8", inf), "works", inf), amounts)
    after = cap_sheet(signed, league.teams[offer.team])
    roster = limits.roster_check(league, sheet, after, amounts)
    deal_checks, unclear = _deal_checks(offer, free, deal, minimum, amounts)
    unclear += [*_status_doubts(league, offer, free), *roster["unclear"]]
    hold = _his_hold(league, offer.player)
    rights = Doubt(
        "S3", f"the {league.teams[offer.team].name} still have {name}'s rights, so they may be able to pay more"
    )
    ours = hold is not None and hold.team == offer.team
    if ours and deal_checks and all(check["rule"] == "S10" for check in deal_checks):
        deal_checks, works, best = [], [], None  # his own team can go longer, with bigger raises
        unclear.append(rights)
    checks = [*_date_checks(league, offer, free, deal, amounts), *deal_checks]
    checks += [roster | {"unclear": limits.plain(roster["unclear"])}]
    broken = any(check["result"] == "broken" for check in checks)
    way = "pass" if works or broken else limits.UNCLEAR
    if not broken and not works:
        maybe = [doubt for way in ways if way.result == "unclear" for doubt in way.doubts]
        unclear += maybe + [rights] * (ours and rights not in unclear)
        if not unclear or (not maybe and not ours):
            way = limits.BROKEN
    move = move | {
        "deal": {
            "pays": deal.pays,
            "counts": deal.counts,
            "unlikely_bonuses": deal.unlikely,
            "top_up": deal.top_up,
            "at_minimum": deal.at_minimum,
            "seasons": offer.seasons,
            "raise_percent": float(offer.raise_percent),
        },
        "unclear": limits.plain(unclear),
        "checks": checks,
        "notes": _notes(league, free, amounts),
        "tried": [_said(league, way, deal) for way in ways if way.result != "works"],
        "way": _said(league, best, deal) if best else None,
        "other_ways": [_said(league, way, deal) for way in works[1:]] if all_ways else [],
        "more_ways": 0 if all_ways else len(works[1:]),
        "not_counted_yet": [DISPUTED_PAY],
    }
    if best:
        move["lock"] = _lock(ways, best, sheet, buyout)
    if not works or any(check["rule"] == "S9" for check in deal_checks):
        most = maximum(free.pay_last_season or 0, years, amounts)
        known, unsure = league.free_agents[offer.player].years is not None, any(w.result == "unclear" for w in ways)
        least = minimum if known else _minimum(len(amounts["full_minimum_by_years"]) - 1, league, amounts)
        move["fix"] = _fix(ways, deal, least, most)
        if not move["fix"] and deal.uses > minimum and known and not unsure and rights not in unclear:
            move["fix"] = _minimum_fix(league, sheet, offer, free, deal, amounts)
    if roster["result"] == "waive first":
        about = {"rule": "T15", "team": offer.team, "name": league.teams[offer.team].name}
        about |= {"what": "first waives a player", "players": roster["too_many"], "two_way": roster["too_many_two_way"]}
        move["conditions"] = [about]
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
    worked = _Worked(move, way, signed if best else league)
    return Tried(worked, limits.verdict(results), {"way": way}, questions, cost)


def routes(league: League, offer: Offer) -> list[tuple[str, str, League]]:
    """How a deal that is already official can have been paid for: each tool's rule, its result and the league after it.

    A tool that can't have is left out. If we don't know his years, only the top-up in the league after it needs them.
    """
    salaries = [fact for fact in facts_for(league, [offer.team]) if fact.key[0] == "salary"]
    league = trusting(league, salaries)  # the deal is done, so an amount that isn't confirmed can't rule it out
    amounts, free = figures(league.season), league.free_agents.get(offer.player) or FreeAgent(offer.player)
    free = replace(free, years=2 if free.years is None else free.years)
    deal, sheet = _read(league, offer, free, amounts), cap_sheet(league, league.teams[offer.team])
    before = _without_offer(_apron(league, sheet), sheet, offer.player)
    taxpayer, buyout = limits.used_taxpayer(league, sheet), _buyout(league, free, amounts)
    tools = _tools(league, sheet, offer, amounts)
    ways = [_try(sheet, tool, deal, buyout, before, amounts, taxpayer) for tool in tools]
    ways = sorted((way for way in ways if way.result != "broken"), key=lambda way: _limits_least(league, way))
    return [(way.tool.rule, way.result, _signed(league, offer, deal, way, amounts)) for way in ways]


def claim_doubts(league: League, player: str) -> list[Doubt]:
    """Rule S13 says "signs". Whether a waiver claim counts isn't clear, so we can't call a claim it could stop."""
    amounts, free = figures(league.season), league.free_agents.get(player)
    buyout = _buyout(league, free, amounts) if amounts and free else False
    if buyout is not True:
        return [buyout] if buyout else []
    what = (
        f"whether claiming {league.players[player].name} counts as signing him. He was let go this season from a deal"
    )
    return [
        Doubt("S13", f"{what} above the full mid-level, and a team over the first apron can't sign him", missing=True)
    ]


def rules_in(move: dict) -> set[str]:
    """Every rule the answer rests on."""
    rules = {part["rule"] for key in ("unclear", "rests_on", "leans", "conditions", "notes") for part in move[key]}
    rules |= {check["rule"] for check in move["checks"] if check["result"] != "pass" or check.get("note")}
    for way in filter(None, [move["way"], *move["other_ways"], *move["tried"]]):
        rules |= {way["rule"], way["lock_rule"], way["barred_by"], *(doubt["rule"] for doubt in way["unclear"])}
        rules |= {"M4"} if way["locks_under"] or any(why["line"] for why in way["why_not"]) else set()
        rules |= {"M7"} if way["gives_up"] else set()
        rules |= {"S12"} if way["shrunk"] else set()
        rules |= {"M5"} if way["renounces"] else set()
    if deal := move["deal"]:
        rules |= {"S10"} | ({"S11"} if deal["unlikely_bonuses"] else set())
        rules |= {"S8"} if deal["at_minimum"] else set()
        rules |= {"M3"} if deal["top_up"] else set()
    if move["lock"]:
        rules.add(move["lock"]["rule"])
    if first := move["first_day"]:
        rules |= {part["rule"] for part in first["conditions"]}
    return rules - {None}
