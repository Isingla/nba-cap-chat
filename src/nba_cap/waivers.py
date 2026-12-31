"""Waiving a player, and claiming one another team waived. Rules S16, S17, L9, L13, L18, L19 and T16.

A claim is not a signing: the new team takes over the whole contract, and the old one then owes nothing. So the deal
itself is never checked, only whether the team can pay for it and whether it is allowed to have him.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from math import inf

from . import after_season, bonuses, dates, leans, limits, next_season, two_way_seasons
from .after_trade import judged_again, likely_bonus_change
from .assets import Bonus, FreeAgent, LetGo, TradeFacts
from .certainty import Tried, weigh
from .data import HardCap, League, Salary, Waived
from .dead_money import DAYS_ON_WAIVERS, UNTIL, dead_money
from .facts import FIRST, SECOND, figures, season_after, seasons_before
from .judge import Limits
from .matching import Amount, Doubt, Range
from .sheet import DISPUTED_PAY, cap_sheet
from .signing import MOST_SEASONS, _hard_cap_line, _Tool, after_claim, claim_tools, let_go_from_a_big_deal
from .trade_back import after_waiver, sent_his_rights
from .unconfirmed import also_unconfirmed, exception_can_be_used, exception_is_open, facts_for, ranges_on, salary_ranges

FIRST_CHOICES = ("S8", "T3", "S1", "S6", "S7", "S4", "L15")  # when two ways limit the team as much as each other
UP_TO = {rule: MOST_SEASONS[rule] for rule in ("S4", "S6", "S7", "L15")}  # seasons left on his deal, this one included
COUNTS_BONUSES = ("S4", "S6", "S7")  # the others only look at his salary
EXTRA = "that the extra ${:,} allowed in a trade also counts for a claim"
BONUSES_LEFT_OUT = Doubt(
    "S16", "whether his unlikely bonuses have to fit too when this pays for him", question="S16-unlikely-bonuses"
)
BUYOUT_RULE = Doubt(
    "S13",
    "whether the buyout rule also stops a team from claiming him, and not only from signing him",
    question="S13-waiver-claim",
)
LAST_SEASON_COUNTS_UNTIL = 11, 30  # by-laws 5.05


def _blank(kind: str, league: League, team: str, player: str) -> dict:
    move = {"kind": kind, "day": league.day.isoformat(), "verdict": "can't tell", "teams": [], "unclear": []}
    move |= {"conditions": [], "checks": [], "first_day": None, "closes_at": None, "notes": []}
    move |= {"team": _team(league, team), "player": {"id": player, "name": league.players[player].name}}
    move |= dict.fromkeys(("after", "lock", "lock_if_off", "way_if_off", "way", "claim_until", "counted_as"))
    return move | {
        "other_ways": [],
        "tried": [],
        "rests_on": [],
        "also_unconfirmed": [],
        "leans": [],
        "not_counted_yet": [DISPUTED_PAY],
    }


def _team(league: League, team: str) -> dict:
    return {"id": team, "name": league.teams[team].full_name}


def _after(sheet: dict) -> dict:
    counted = {"players": len(sheet["players"]), "two_way": len(sheet["two_way"])}
    return counted | {"lines": sheet["lines"], "apron_salary": sheet["apron_salary"]}


def _contract(league: League, player: str) -> tuple[Salary, ...]:
    """His seasons from this one on, for the team he plays for."""
    rows = [s for s in league.salaries if s.player == player and s.season >= league.season and s.status != "waived"]
    return tuple(sorted(rows, key=lambda s: s.season))


def _clears(waived: date) -> date:
    return waived + timedelta(days=DAYS_ON_WAIVERS)


# Waiving


def _signed_days(league: League, facts: TradeFacts) -> tuple[date | None, ...]:
    """The first and last day his deal can have started, if that was during the season. The data has no such day, but
    a free agent waits three months to be traded (T11), and so does a two-way player who gets a regular deal (T17). So
    it follows from that."""
    waits = facts.tradeable_from if facts.wait_rule in ("T11", "T17") else None
    if not waits:
        return (None,)
    around = [dates.months_after(waits, -3) + timedelta(days=extra) for extra in range(4)]
    days = [day for day in around if dates.signing_wait(day) == waits]
    return (min(days), max(days)) if days else (None,)


def _dead_money(league: League, contract: Sequence[Salary]) -> dict[str, Limits]:
    player, later = contract[0].player, {}
    for bonus in league.bonuses:
        if bonus.player == player and bonus.counts:
            later[bonus.season] = later.get(bonus.season, 0) + bonus.amount
    facts = dates.trade_facts_of(league, player)
    years = None if facts.years_by else facts.years
    found = [
        dead_money(contract, facts, league.day, signed=day, years=years, later_bonuses=later)
        for day in _signed_days(league, facts)
    ]
    first, last = found[0], found[-1]
    if first == last:
        return first
    joined = {}
    for season, one in first.items():
        other = last[season]
        least = None if None in (one.least, other.least) else min(one.least, other.least)
        most = None if None in (one.most, other.most) else max(one.most, other.most)
        joined[season] = Limits(least, most, one.best if one.best == other.best else None)
    return joined


def waive(league: League, team: str, player: str) -> tuple[dict, League]:
    """What he leaves behind if nobody claims him, and the league after that. A team can always waive a player."""
    move, contract, amounts = _blank("waive", league, team, player), _contract(league, player), figures(league.season)
    now, two_way = contract[0], contract[0].status == "two-way"
    owed = {} if two_way else _dead_money(league, contract)
    clears = _clears(league.day)
    later = _waived(league, contract, owed)
    before, after = (cap_sheet(one, league.teams[team]) for one in (league, later))
    move |= {"verdict": limits.verdict([]), "after": _after(after), "claim_until": clears.isoformat()}
    move["two_way"] = two_way
    rows = {row.season: row for row in contract}
    move["dead_money"] = [
        {"season": season, "pay": rows[season].cap_hit, "least": one.least}
        | {"most": one.most, "best": one.best, "option": rows[season].option or None}
        for season, one in owed.items()
    ]
    this_season = owed.get(now.season)
    if this_season and now.cap_hit is not None and this_season.best is not None:
        move["frees"] = now.cap_hit - this_season.best
    else:
        move["frees"] = None
    if not amounts:
        return move, later
    if not two_way:
        first = date.fromisoformat(amounts["full_pay_counts_from"])  # from then on, whatever his deal says
        guesses = [row.season for row in contract if (player, row.season) in league.taken_as_guaranteed]
        guesses = [season for season in guesses if season != now.season or league.day < first]
        if guesses:
            move["notes"].append({"rule": "S17", "note": "taken as guaranteed", "seasons": guesses})
        move["not_counted_yet"] = [
            {"rule": "L9", "what": "spreading what he is owed over more years", "changes": []},
            DISPUTED_PAY,
        ]
        if move["frees"] and league.day < first:
            if until := UNTIL.search(now.guaranteed):  # his own deal can say an earlier day
                first = min(first, date.fromisoformat(until[1]))
            last = first - timedelta(days=1)
            move["notes"].append({"rule": "S17", "note": "pay gets guaranteed", "day": last.isoformat()})
    roster = limits.roster_check(league, before, after, amounts)
    if roster["note"]:
        move["notes"].append({"rule": "T15", "note": "has to refill", "what": roster["note"]})
    elif roster["unclear"] and len(after["players"]) < limits.FEWEST:
        move["notes"].append({"rule": "T15", "note": "has to refill", "what": roster["unclear"][0].what})
    return move, later


def _waived(league: League, contract: Sequence[Salary], owed: dict[str, Limits]) -> League:
    """The league with him on waivers. Where his dead money is a range with no best figure, the most is counted."""
    now, player = contract[0], contract[0].player
    left = []
    for row in contract:
        one = owed.get(row.season)
        if not one or one.most == 0:
            continue
        amount = one.best if one.best is not None else one.most
        top_up = row.min_top_up
        if top_up and amount is not None and row.cap_hit:
            top_up = round(top_up * amount / row.cap_hit)
        gone = {"status": "waived", "option": "", "guaranteed": "yes", "min_top_up": top_up}
        left.append(
            replace(row, cap_hit=amount, unlikely_bonus=0 if row.unlikely_bonus else row.unlikely_bonus, **gone)
        )
    facts, known = dates.trade_facts_of(league, player), league.free_agents.get(player, FreeAgent(player))
    if facts.years is not None:
        known = replace(known, years=facts.years, years_by=facts.years_by)
    pay = 0 if now.status == "two-way" else now.cap_hit
    free = replace(known, pay_last_season=facts.pay_last_season, waived=league.day, free_from=_clears(league.day))
    ends = dates.deal_ends(contract)
    trades = tuple(
        replace(one, waived=league.day, deal_ends=ends)
        if (one.player, one.to, one.waived) == (player, now.team, None)
        else one
        for one in league.last_trades
    )
    if "traded_away_by" not in facts.unknown:
        senders = {
            one.team for one in league.last_trades if (one.player, one.to, one.waived) == (player, now.team, None)
        }
        senders = senders or sent_his_rights(league, contract, facts)
        facts = replace(facts, traded_away_by=after_waiver(facts.traded_away_by, senders))
    ends = facts.two_way_ends, facts.two_way_ends_by
    held = Waived(tuple(contract), facts.minimum_deal, facts.likely_bonus, *ends, facts, tuple(left))
    return replace(
        league,
        salaries=(*(s for s in league.salaries if s not in contract), *left),
        free_agents=league.free_agents | {player: replace(free, old_salary=pay, unknown=frozenset())},
        on_waivers=league.on_waivers | {player: held},
        trade_facts={p: f for p, f in league.trade_facts.items() if p != player},
        last_trades=trades,
        let_go=(*league.let_go, LetGo(now.team, player, _clears(league.day), False, False, contract[-1].season)),
    )


# Claiming


@dataclass(frozen=True)
class _Claimed:
    """What he counts for on the new team. top_up is what the tax and the aprons add for a cheap minimum deal."""

    salary: Amount
    unlikely: int | None  # None if we don't know
    top_up: int
    seasons: int
    minimum_deal: bool | None
    changes: tuple[Bonus, ...] = ()  # the bonuses that now count the other way (rule M9)


@dataclass(frozen=True)
class _Way:
    """One way to pay for the claim. rests_on is what has to be true for it to work, if that isn't settled."""

    tool: _Tool
    result: str  # "works", "broken" or "unclear"
    why: tuple[dict, ...] = ()
    doubts: tuple[Doubt, ...] = ()
    rests_on: tuple[Doubt, ...] = ()
    lock: str | None = None
    lock_rule: str | None = None
    new_lock: bool = False
    uses: int = 0
    loses: int = 0  # dollars of exceptions the team gives up first

    @property
    def lock_size(self) -> int:
        return {None: 0, SECOND: 1, FIRST: 2}[self.lock if self.new_lock else None]

    @property
    def order(self) -> tuple:
        """One that is sure comes first, then the one that limits the team least."""
        left = self.tool.limit if self.tool.rule == "T3" else 0  # the smallest trade exception that does it
        return (
            bool(self.rests_on),
            self.lock_size,
            len(self.tool.renounces),
            self.loses,
            FIRST_CHOICES.index(self.tool.rule),
            left,
        )


def _trade_exceptions(league: League, team: str, sheet: dict, amounts: dict) -> list[_Tool]:
    """Rule T3. Once its own regular season is over, one is a first-apron tool, like the full mid-level."""
    if sheet["cap_room"]["status"] == "room":  # rule M7: it has lost them
        return []
    if not any(e.team == team and e.season == league.season for e in league.exceptions):
        return [_Tool("T3", inf, doubts=(Doubt("T3", "which exceptions it has left", missing=True),))]
    tools, taxpayer = [], limits.used_taxpayer(league, sheet)
    for key, e in limits.current_exceptions(league, team):
        if e.kind != "trade" or not exception_can_be_used(league, e):
            continue
        first, doubts = dates.lock_of(e, league.day, amounts) == FIRST, []
        if unsure := exception_is_open(league, e):
            doubts.append(Doubt("T3", f"how much is left of its trade exception ({e.detail})", missing=True))
        if first and isinstance(taxpayer, Doubt):
            doubts.append(taxpayer)
        limit = inf if unsure else e.amount
        barred = "S5" if first and taxpayer is True else None
        tools.append(_Tool("T3", limit, key, doubts=tuple(doubts), barred_by=barred))
    return tools


def _try(
    league: League,
    sheet: dict,
    tool: _Tool,
    his: _Claimed,
    before: Amount,
    amounts: dict,
    big_deal: bool,
    then: next_season.NextSeason | None,
) -> _Way:
    """Does he fit, and does the team stay under the line that goes with it? big_deal is a deal the buyout rule is
    about (S13). then is where he leaves the team next season, once this one is over (L1)."""
    rule, why, doubts, rests_on = tool.rule, [], [*tool.doubts], []
    ranges = his.salary.ranges
    if his.unlikely is not None:  # a bonus that turns out likely was in the total already
        ranges = tuple(r for r in ranges if r.doubt.rule != "M9")
    with_bonuses = replace(his.salary, usual=his.salary.usual + (his.unlikely or 0), ranges=ranges)
    counted = with_bonuses if rule in COUNTS_BONUSES else his.salary
    after = Amount("", before.usual + with_bonuses.usual + his.top_up, (*before.ranges, *ranges))
    limit = tool.limit
    if rule == "S8":
        if his.minimum_deal is None:
            what = "whether he is on a minimum deal of one or two seasons, which needs no room"
            doubts.append(Doubt("S8", what, missing=True))
        elif not his.minimum_deal:
            why.append({"why": "not the minimum", "by": None, "line": None})
    else:
        extra = {"T3": "matching_extra", "S1": "matching_extra", "L15": "injured_player_extra"}.get(rule)
        extra = amounts[extra] if extra else 0
        over = rule != "L15" and after.high > amounts[FIRST]  # then there is no extra (VII 6(j)(3))
        if over and after.low > amounts[FIRST]:
            extra = 0
        if counted.low > limit + extra:
            why.append({"why": "too much", "by": int(counted.low - limit), "line": None})
        elif counted.high > limit + extra:
            doubts += [r.doubt for r in counted.ranges]
        elif counted.high > limit:
            rests_on.append(Doubt("S16", EXTRA.format(extra)))
            doubts += [r.doubt for r in after.ranges] if over else []
        if not why and rule not in COUNTS_BONUSES and with_bonuses.high > limit + extra:
            our_call = leans.settled(league, BONUSES_LEFT_OUT.question)
            if our_call == leans.NOT_LEGAL and with_bonuses.low > limit + extra:
                why.append({"why": "too much", "by": int(with_bonuses.low - limit), "line": None})
            elif our_call != leans.LEGAL:
                doubts.append(BONUSES_LEFT_OUT)
        if his.seasons > UP_TO.get(rule, inf):
            why.append({"why": "too long", "by": his.seasons - UP_TO[rule], "line": None})
    lock, lock_rule, barred_by = tool.lock, rule, tool.barred_by
    if rule == "T3" and tool.key is not None:
        lock = dates.lock_of(league.exceptions[tool.key], league.day, amounts)
    if big_deal and lock != FIRST:
        taxpayer = limits.used_taxpayer(league, sheet)
        our_call = leans.settled(league, BUYOUT_RULE.question)
        if our_call == leans.NOT_LEGAL:
            lock, lock_rule = FIRST, "S13"
            barred_by = "S5" if taxpayer is True else barred_by
        elif not our_call and (taxpayer is not False or after.high > amounts[FIRST]):
            doubts.append(BUYOUT_RULE)
    if barred_by:
        why.append({"why": "barred", "by": None, "line": None})
    held = _hard_cap_line(sheet, tool)
    line = FIRST if FIRST in (lock, held) else lock or held
    line, by_promise = limits.under_promise(league, sheet, line, after, amounts)
    doubts += by_promise
    if line and after.low > amounts[line]:
        why.append({"why": "over the line", "by": int(after.low - amounts[line]), "line": line})
    elif line and after.high > amounts[line]:
        doubts += [r.doubt for r in after.ranges]
    held_next = after_season.next_lock(league, sheet["team"]["id"])
    line_next = after_season.tightest(lock, held_next) if then else None
    if then and (found := limits.next_season_check(league, sheet, then, line_next, amounts)):
        if found["result"] == "broken":
            why.append({"why": "over next season", "by": found["over_by"], "line": found["line"]})
        doubts += found["unclear"]
    if sheet["hard_cap"]["status"] == "unknown" and after.high > amounts[FIRST]:
        doubts.append(Doubt("M4", "whether it is already locked under an apron", missing=True))
    loses = sum(league.exceptions[i].amount or 0 for i in tool.gives_up)
    result = "broken" if why else "unclear" if doubts else "works"
    new = lock is not None and (held is None or (held == SECOND and lock == FIRST) or line_next != held_next)
    return _Way(
        replace(tool, barred_by=barred_by),
        result,
        tuple(why),
        tuple(dict.fromkeys(doubts)),
        tuple(rests_on),
        lock,
        lock_rule if lock else None,
        new,
        counted.usual,
        loses,
    )


def _said(league: League, way: _Way) -> dict:
    """One way in plain data, the same shape as a signing's."""
    tool, sized = way.tool, way.tool.rule != "S8" and way.tool.limit != inf
    detail = league.exceptions[tool.key].detail if tool.rule == "T3" and tool.key is not None else ""
    return {
        "rule": tool.rule,
        "result": way.result,
        "most": int(tool.limit) if sized else None,
        "left": max(0, int(tool.limit) - way.uses) if sized and way.result == "works" else None,
        "detail": detail,
        "shrunk": tool.shrunk,
        "most_seasons": UP_TO.get(tool.rule),
        "locks_under": way.lock,
        "lock_rule": way.lock_rule,
        "new_lock": way.new_lock,
        "gives_up": [
            {"exception": league.exceptions[i].kind, "amount": league.exceptions[i].amount} for i in tool.gives_up
        ],
        "renounces": [{"player": p, "name": league.players[p].name} for p in tool.renounces],
        "barred_by": tool.barred_by,
        "why_not": list(way.why),
        "unclear": limits.plain(way.doubts),
        "rests_on": limits.plain(way.rests_on),
    }


def _not_on_waivers(league: League, team: str, player: str) -> dict | Doubt | None:
    """Why he can't be claimed, whoever it is. None if he is on waivers, or plays for another team that could waive
    him."""
    name, check = league.players[player].name, {"about": "waivers", "rule": "S16", "result": "broken"}
    if contract := _contract(league, player):
        return check | {"why": "own player"} if contract[0].team == team else None
    free = league.free_agents.get(player)
    if not free or "waived" in free.unknown:
        return Doubt("S16", f"whether {name} is on waivers", missing=True)
    if not free.waived or free.free_from and league.day > free.free_from:
        return check | {"why": "not on waivers", "cleared": free.free_from.isoformat() if free.free_from else None}
    if player not in league.on_waivers:
        return Doubt(
            "S16", f"what is left of the contract {name} had, which the new team would take over", missing=True
        )
    return check | {"why": "own waiver"} if league.on_waivers[player].contract[0].team == team else None


def _who_first(league: League, team: str, old_team: str, waived: date) -> dict:
    """By-laws 5.05: the claiming team with the worst record when he was waived gets him. From the end of a season
    through November 30 it goes by that season. We don't have this season's standings."""
    amounts = figures(league.season)
    about = {"rule": "S16", "standings": "this season", "worse": [], "same": [], "unknown": []}
    until = date(int(league.season[:4]), *LAST_SEASON_COUNTS_UNTIL)
    if waived > until and not dates.after_season(waived, amounts):
        return about
    season = league.season if waived > until else seasons_before(league.season, 1)[0]
    about["standings"] = "last season"
    wins = {id_: league.team_results.get((id_, season)) for id_ in league.teams}
    mine = wins[team]
    for id_ in sorted(league.teams, key=lambda one: (wins[one].wins if wins[one] else 0, one)):
        if id_ in (team, old_team):
            continue
        if not mine or not wins[id_]:
            about["unknown"].append(_team(league, id_))
        elif wins[id_].wins <= mine.wins:
            about["worse" if wins[id_].wins < mine.wins else "same"].append(_team(league, id_))
    return about


def _nothing_owed(salaries: Sequence[Salary], held: Waived) -> tuple[Salary, ...]:
    """The salaries once his old team no longer owes him that contract. It can still owe him for an earlier one."""
    if held.dead_money is None:
        now, seasons = held.contract[0], {row.season for row in held.contract}
        gone = (now.player, now.team, "waived")
        return tuple(s for s in salaries if (s.player, s.team, s.status) != gone or s.season not in seasons)
    left = list(salaries)
    for row in held.dead_money:
        left.remove(row)
    return tuple(left)


def claim(league: League, team: str, player: str, all_ways: bool = False) -> tuple[dict, League]:
    """The answer, and the league once the claim is won. If it isn't legal, or nothing could pay for it, it stays as
    it was. counted_as is the same as for a signing."""
    move, amounts = _blank("claim", league, team, player), figures(league.season)
    move |= {"from_team": None, "if_waived": False, "contract": [], "counts": None, "more_ways": 0, "who_first": None}
    move |= {"next_season": None, "tradeable_from": None, "wait_rule": "T16", "combine_from": None, "two_way": False}
    if not amounts:
        lines = Doubt("M1", f"the cap, tax and apron lines for {league.season}", missing=True)
        return move | {"unclear": limits.plain([lines])}, league
    closed = _not_on_waivers(league, team, player)
    if isinstance(closed, Doubt):
        return move | limits.not_worked_out(league, team, player, [closed]), league
    if closed:
        bans = limits.not_worked_out(league, team, player, [])["checks"]
        return move | {"checks": [closed, *bans], "verdict": limits.verdict([limits.BROKEN])}, league

    if contract := _contract(league, player):  # as if his team waived him today
        move["if_waived"] = True
        waived = _waived(league, contract, {})
    else:
        waived = league
    held, free = waived.on_waivers[player], waived.free_agents[player]
    old_team, clears = held.contract[0].team, free.free_from or _clears(free.waived)
    others = _nothing_owed(waived.salaries, held)
    waived, his_rows = replace(waived, salaries=others), tuple(replace(row, team=team) for row in held.contract)
    move |= {
        "from_team": _team(league, old_team),
        "claim_until": clears.isoformat(),
        "who_first": _who_first(league, team, old_team, free.waived),
        "tradeable_from": dates.claim_wait(clears, amounts).isoformat(),
    }
    facts = facts_for(replace(waived, salaries=(*others, *his_rows)), [team], [player])
    weighed = weigh(waived, facts, lambda one: _work_out(one, team, held, clears, move, all_ways))
    # If there is a way that only depends on the unconfirmed amounts we name, show that one
    surest, rests_on = weighed.surest("way"), weighed.rests_on["way"]
    found = surest if surest.way == "pass" and surest.move["way"] else weighed.best
    result = limits.how_sure(found.way, rests_on=bool(rests_on), our_call=weighed.is_our_call("way"))
    move = found.move | {"leans": [leans.plain(question) for question in weighed.leans]}
    readings = move["rests_on"]
    if fact := two_way_seasons.only_if_it_ends(waived, team, player):
        readings = [*readings, fact.plain()]
    named = [fact.plain() for fact in rests_on] if result != limits.UNCLEAR else []
    other = [check["result"] for check in move["checks"]] + [limits.UNCLEAR] * bool(move["unclear"])
    verdict = limits.verdict([result, *other, *[limits.LIKELY] * bool(readings)])
    if move["way"]:
        move |= limits.if_pay_is_off(move, weighed.if_off("way").move)
    if verdict != limits.CANT_TELL:
        move["also_unconfirmed"] = also_unconfirmed(facts, rests_on)
    if "not legal" in verdict:
        named = [] if verdict == "not legal" else named
        named += [fact for check in move["checks"] for fact in check.get("rests_on", ())]
        move |= {"verdict": verdict, "rests_on": named, "after": None, "combine_from": None, "conditions": []}
        move["counted_as"] = None
        return move, league
    move |= {"verdict": verdict, "rests_on": [*readings, *named]}
    if not found.after:
        return move, league
    return move, replace(found.after, trusted=league.trusted, leaning=league.leaning)


@dataclass(frozen=True)
class _Worked:
    """The claim worked out one way. way is how paying for him came out, and after is the league once it is won."""

    move: dict
    way: str
    after: League | None


def _work_out(league: League, team: str, held: Waived, clears: date, move: dict, all_ways: bool) -> Tried[_Worked]:
    """move is the answer so far. The league has him on waivers, and his old team owes him nothing."""
    player, amounts = held.contract[0].player, figures(league.season)
    bans = [*dates.return_bans(league, team, player), two_way_seasons.ban(league, team, player)]
    his, rows = _what_he_counts(league, held, team, amounts)
    sheet, two_way = cap_sheet(league, league.teams[team]), rows[0].status == "two-way"
    before = limits.apron(sheet, (), ranges_on(league, team))
    then = next_season.total(replace(league, salaries=(*league.salaries, *rows)), team, amounts)
    move = move | {
        "two_way": two_way,
        "contract": [
            {"season": s.season, "salary": s.cap_hit, "option": s.option or None, "guaranteed": s.guaranteed or None}
            | {"guarantee_is_a_guess": (player, s.season) in league.taken_as_guaranteed}
            for s in rows
        ],
        "counts": None if two_way else {"salary": rows[0].cap_hit, "unlikely_bonuses": rows[0].unlikely_bonus},
    }
    ways, big_deal = [], not two_way and let_go_from_a_big_deal(league, player, amounts)
    if not two_way:
        tools = claim_tools(league, sheet, team, player, amounts)
        tools += _trade_exceptions(league, team, sheet, amounts)
        tried = (_try(league, sheet, tool, his, before, amounts, big_deal, then) for tool in tools)
        ways = sorted(tried, key=lambda way: way.order)
    works = [way for way in ways if way.result == "works"]
    best = works[0] if works else None
    perhaps = None if best else next((way for way in ways if way.result == "unclear"), None)
    new = _won(league, team, rows, held, best or perhaps, his, clears, amounts)
    after = cap_sheet(new, league.teams[team])
    roster = limits.roster_check(league, sheet, after, amounts)

    checks, rests_on = [ban for ban in bans if isinstance(ban, dict)], []
    unclear = [*roster["unclear"], *(ban for ban in bans if isinstance(ban, Doubt))]
    maybe = [doubt for way in ways if way.result == "unclear" for doubt in way.doubts]
    unclear += maybe if not works else []
    if best:
        rests_on += best.rests_on
    notes = [*move["notes"]]
    if big_deal and best and not leans.settled(league, BUYOUT_RULE.question):
        if FIRST not in (sheet["hard_cap"]["line"], best.lock):
            notes.append({"rule": "S13", "note": "may lock"})
    checks.append(roster | {"unclear": limits.plain(roster["unclear"])})
    way = "pass" if works or two_way else limits.UNCLEAR if maybe else limits.BROKEN
    move |= {
        "checks": checks,
        "unclear": limits.plain(unclear),
        "notes": notes,
        "not_counted_yet": [DISPUTED_PAY],
        "rests_on": limits.plain(rests_on),
        "way": _said(league, best) if best else None,
        "other_ways": [_said(league, way) for way in works[1:]] if all_ways else [],
        "more_ways": 0 if all_ways else len(works[1:]),
        "tried": [_said(league, way) for way in ways if way.result != "works"],
    }
    over = next((way for way in ways if any(why["why"] == "over next season" for why in way.why)), None)
    if then and (shown := best or perhaps or over):
        line = after_season.tightest(shown.lock, after_season.next_lock(league, team))
        ours = not line and after_season.next_lock_by_promise(league, team)
        move["next_season"] = next_season.with_line(then.plain(), SECOND if ours else line, amounts, ours)
        move["not_counted_yet"] = [DISPUTED_PAY, *[next_season.OFFERS] * bool(line)]
    if best and best.new_lock:
        move["lock"] = {"line": best.lock, "rule": best.lock_rule}
    if roster["result"] == "waive first":
        about = {"rule": "T15", "team": team, "name": league.teams[team].name, "what": "first waives a player"}
        move["conditions"] = [about | {"players": roster["too_many"], "two_way": roster["too_many_two_way"]}]
    won = bool(best) or two_way
    if won:
        facts = new.trade_facts[player]
        combine, wait = facts.combine_from, facts.tradeable_from
        move |= {"after": _after(after), "combine_from": combine.isoformat() if combine else None}
        move |= {"tradeable_from": wait.isoformat(), "wait_rule": facts.wait_rule}
    results = [way, *(check["result"] for check in checks), *[limits.UNCLEAR] * bool(unclear)]
    questions = tuple(doubt.question for doubt in unclear if doubt.question)
    cost = best.lock_size if best else 0
    outcome = way, bool(best and best.rests_on)  # more pay can mean that it only fits with the extra (S16)
    move["counted_as"] = _said(league, perhaps) if perhaps else None
    worked = _Worked(move, way, new if won or perhaps else None)
    return Tried(worked, limits.verdict(results), {"way": outcome}, questions, cost)


def _what_he_counts(league: League, held: Waived, team: str, amounts: dict) -> tuple[_Claimed, tuple[Salary, ...]]:
    """His contract on the new team. A claim isn't a trade, so it brings no trade bonus, but his other bonuses are
    judged by the new team's own last season (rule M9)."""
    now, name = held.contract[0], league.players[held.contract[0].player].name
    facts = TradeFacts(minimum_deal=held.minimum_deal, likely_bonus=held.likely_bonus, trade_bonus=0)
    with_him = tuple(s for s in league.salaries if s.player != now.player)
    on_him = replace(league, salaries=(*with_him, *held.contract), trade_facts=league.trade_facts | {now.player: facts})
    arrival = bonuses.arrives(on_him, now.player, team, amounts)
    row, ranges = arrival.rows[0], [*arrival.ranges, *salary_ranges(league, now)]
    if now.status == "two-way":
        return _Claimed(Amount(now.player, 0), 0, 0, 1, None), arrival.rows
    if row.cap_hit is None:
        ranges.append(Range(Doubt("M2", f"{name}'s salary", missing=True), up=inf))
    if row.min_top_up is None:
        ranges.append(
            Range(Doubt("M3", f"{name}'s minimum top-up", missing=True), up=amounts["full_minimum_by_years"][2])
        )
    salary = Amount(now.player, row.cap_hit or 0, tuple(ranges), row.cap_hit is not None)
    top_up, seasons = row.min_top_up or 0, len(arrival.rows)
    his = _Claimed(salary, row.unlikely_bonus, top_up, seasons, held.minimum_deal, tuple(arrival.changes))
    return his, arrival.rows


def _won(
    league: League,
    team: str,
    rows: Sequence[Salary],
    held: Waived,
    way: _Way | None,
    his: _Claimed,
    clears: date,
    amounts: dict,
) -> League:
    """The league with him on his new team."""
    player, exceptions, holds, caps = rows[0].player, league.exceptions, league.holds, league.hard_caps
    if way and way.tool.rule == "T3" and way.tool.limit == inf:
        pass  # we don't know which exception it is, or how much is left of it
    elif way and way.tool.rule == "T3":
        old = exceptions[way.tool.key]
        left = max(0, (old.amount or 0) - way.uses)
        used = replace(old, amount=left) if left else replace(old, amount=0, status="used up")
        exceptions = tuple(used if i == way.tool.key else e for i, e in enumerate(exceptions))
    elif way:
        exceptions, holds = after_claim(league, team, way.tool, way.uses, amounts)
    if way and way.lock:
        cause = f"Claimed {league.players[player].name} off waivers"
        caps = tuple(c for c in caps if c.team != team or c.season != league.season or c.line)
        seasons = [league.season, *[season_after(league.season)] * dates.after_season(league.day, amounts)]
        caps += tuple(HardCap(team, season, way.lock, "S16", cause, league.day) for season in seasons)
    room = way is not None and way.tool.rule == "S1"  # rule T13 leaves out a player who came with cap room
    facts = held.facts or TradeFacts(
        minimum_deal=held.minimum_deal,
        likely_bonus=held.likely_bonus,
        two_way_ends=held.two_way_ends,
        two_way_ends_by=held.two_way_ends_by,
        unknown=frozenset(["cannot_go_to", "traded_away_by"]),
    )
    facts = replace(facts, combine_from=None if room or not way else dates.combine_from(clears, amounts))
    facts = replace(facts, unknown=facts.unknown - {"combine_from"})
    wait = dates.claim_wait(clears, amounts)
    if not facts.tradeable_from or facts.tradeable_from < wait:  # one he already had goes on if it's longer
        facts = replace(facts, tradeable_from=wait, wait_rule="T16")
    if facts.years is None and (free := league.free_agents.get(player)):
        facts = replace(facts, years=free.years, years_by=free.years_by)
    if facts.likely_bonus is not None:
        facts = replace(facts, likely_bonus=facts.likely_bonus + likely_bonus_change(his.changes))
    return replace(
        league,
        salaries=(*(s for s in league.salaries if s.player != player or s.status == "waived"), *rows),
        exceptions=exceptions,
        holds=holds,
        hard_caps=caps,
        trade_facts=league.trade_facts | {player: facts},
        free_agents={p: f for p, f in league.free_agents.items() if p != player},
        on_waivers={p: w for p, w in league.on_waivers.items() if p != player},
        bonuses=judged_again(league.bonuses, his.changes),
    )


def rules_in(move: dict) -> set[str]:
    """Every rule the answer rests on."""
    if move["kind"] == "waive":
        rules = {"S16"} | ({"M2"} if move["two_way"] else {"S17", "L9"})
        return rules | {note["rule"] for note in move["notes"]}
    rules = (
        {"S16"}
        | ({move["wait_rule"]} if move["tradeable_from"] else set())
        | ({"T13"} if move["combine_from"] else set())
    )
    rules |= {part["rule"] for key in ("unclear", "rests_on", "leans", "conditions", "notes") for part in move[key]}
    rules |= {check["rule"] for check in move["checks"] if check["result"] != "pass" or check.get("note")}
    rules |= {"L1"} if (move["next_season"] or {}).get("line") else set()
    for way in filter(None, [move["way"], *move["other_ways"], *move["tried"]]):
        rules |= {way["rule"], way["lock_rule"], way["barred_by"], *(doubt["rule"] for doubt in way["unclear"])}
        rules |= {"L1"} if any(why["why"] == "over next season" for why in way["why_not"]) else set()
        rules |= {"M4"} if way["locks_under"] or any(why["line"] for why in way["why_not"]) else set()
        rules |= {"M7"} if way["gives_up"] else set()
        rules |= {"S12"} if way["shrunk"] else set()
        rules |= {"M5"} if way["renounces"] else set()
    return rules - {None}
