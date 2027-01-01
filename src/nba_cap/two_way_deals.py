"""Can a team sign a free agent to a two-way deal? Rule L14, with L19, S13, S14, P5 and the bans of L9, L13 and L18.

His pay never counts for the cap, the tax or the aprons, so no cap room and no exception is needed (CBA VII 4(j)). What
decides it is who he is, how long the deal is, what day it is, and what this team did with him before. Turning a
training camp deal into a two-way one isn't checked here.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from math import inf

from . import dates, draft_rights, limits, own, two_way_seasons
from .assets import RIGHTS, FreeAgent, TradeFacts, TwoWaySeason
from .certainty import named
from .data import HardCap, League, Salary, Waived
from .dead_money import guaranteed_in_writing
from .facts import FIRST, day_in_words, figures, last_day, season_after, season_start
from .matching import Doubt
from .sheet import cap_sheet
from .signing import _blank, _buyout, _holds_without, _notes, _status_doubts, who_traded_him_away
from .unconfirmed import Fact, cleared_fact, salary_facts, salary_key, salary_ranges, years_fact

LONGEST = 2  # seasons, II 11(d)
YEARS = 4  # he needs fewer than this many in the league for the whole deal, II 11(e)(ii)
WAIT = 30  # days before he can be traded, rule T11
OUR_READING = "our own reading of the CBA"
GUESS = "our own guess, because our data doesn't say who signed such an offer"
NO_DEBT = "no debt to him showing in our data"
SMALL_DEBT = "what our data says he is still owed"
NOT_SHOWN = "our own guess, because few players are claimed or traded twice in a season"
OTHERS_DID = "our own guess, because four teams have given a player a second two-way deal like this since 2023"
BANS = ("L9", "L13", "L18")


@dataclass(frozen=True)
class TwoWayOffer:
    team: str
    player: str
    seasons: int
    option: bool = False


def seasons_in(league: League, offer: TwoWayOffer) -> list[str]:
    seasons = [league.season]
    while len(seasons) < offer.seasons:
        seasons.append(season_after(seasons[-1]))
    return seasons


def pay(league: League, amounts: dict) -> int:
    """This season's pay: half the minimum for someone with no years in the league, for the days left (II 11(a)(i))."""
    starts, ends = (date.fromisoformat(amounts[f"regular_season_{part}"]) for part in ("starts", "ends"))
    days = (ends - starts).days + 1
    left = min(days, max(0, (ends - league.day).days + 1))
    return (amounts["full_minimum_by_years"][0] * left + days) // (2 * days)


def sign_two_way(league: League, offer: TwoWayOffer, all_ways: bool = False) -> tuple[dict, League]:
    """The answer in the shape of any other signing's, and the league after it. deal["two_way"] is True. all_ways
    changes nothing, because nothing has to pay for it."""
    name, amounts = league.players[offer.player].name, figures(league.season)
    move = _blank(league, offer.team, offer.player, name)
    if not amounts:
        lines = Doubt("M1", f"the dates and figures for {league.season}", missing=True)
        return move | {"unclear": limits.plain([lines])}, league
    if not (free := _who(league, offer)):
        what = f"how long {name} has been in the league. He isn't on our list of players who can be signed"
        return move | limits.not_worked_out(
            league, offer.team, offer.player, [Doubt("L14", what, missing=True)]
        ), league
    after = _signed(league, offer, free)
    before_sheet, sheet = (cap_sheet(one, league.teams[offer.team]) for one in (league, after))
    roster = limits.roster_check(league, before_sheet, sheet, amounts) | {"note": None}  # that's about regular players
    found = _Found()
    for look in (_deal, _years, _seasons_with_team, _rights, _old_teams, _guarantee, _required_offer):
        look(league, offer, free, amounts, found)
    _big_deal(league, offer, free, before_sheet, amounts, found)
    found.doubts += roster["unclear"]
    checks = [*found.checks, roster | {"unclear": limits.plain(roster["unclear"])}]
    results = [check["result"] for check in checks] + [limits.LIKELY] * bool(found.facts)
    verdict = limits.verdict([*results, *[limits.UNCLEAR] * bool(found.doubts)])
    if verdict == "not legal":  # for sure, so what else isn't known or confirmed can't change it
        if free.years is None:
            found.notes.append({"rule": "L14", "note": "any years"})
        found.doubts, found.facts = [], []
    rests_on = [fact.plain() for fact in found.facts]
    rests_on += [f for check in checks for f in check.get("rests_on", ())] if verdict != "not legal" else []
    move |= {"verdict": verdict, "checks": checks, "unclear": limits.plain(found.doubts), "rests_on": rests_on}
    move |= {"notes": [*(n for n in _notes(league, free, amounts) if n["note"] == "clears waivers"), *found.notes]}
    tradeable = after.trade_facts[offer.player].tradeable_from
    move["deal"] = {"two_way": True, "pays": pay(league, amounts), "counts": 0, "unlikely_bonuses": 0, "top_up": 0}
    move["deal"] |= {"maybe_top_up": 0, "at_minimum": False, "seasons": offer.seasons, "raise_percent": 0.0}
    move["deal"] |= {"whole_season": league.day.isoformat() <= amounts["regular_season_starts"]}
    move["deal"] |= {"option": offer.option, "guaranteed": None, "tradeable_from": tradeable.isoformat()}
    too_late = tradeable.isoformat() > amounts["trade_deadline"]
    move["deal"] |= {"after_deadline": amounts["trade_deadline"] if too_late else None}
    if "not legal" in verdict:
        return move | {"first_day": _first_day(league, offer, checks)}, league
    if roster["result"] == "waive first":
        about = {"rule": "T15", "team": offer.team, "name": league.teams[offer.team].name}
        about |= {"what": "first waives a player", "players": roster["too_many"], "two_way": roster["too_many_two_way"]}
        move["conditions"] = [about]
    move["after"] = {"players": len(sheet["players"]), "two_way": len(sheet["two_way"])}
    move["after"] |= {"lines": sheet["lines"], "apron_salary": sheet["apron_salary"]}
    if found.lock:
        new = before_sheet["hard_cap"]["line"] != FIRST
        about = limits.plain([found.lock])[0]
        lock = {"line": FIRST, "rule": "S13", "may_be_avoided_by": [], "depends_on": about}
        move["lock"] = lock if new else None
        after = _locked(after, offer, name) if new else after
    return move, after


class _Found:
    """What the rules came to so far. facts are the unconfirmed ones a yes rests on, and lock why it may bring one."""

    def __init__(self) -> None:
        self.checks: list[dict] = []
        self.doubts: list[Doubt] = []
        self.facts: list[Fact] = []
        self.notes: list[dict] = []
        self.lock: Doubt | None = None

    def broken(self, rule: str, why: str, facts: tuple[Fact, ...] = (), **more: object) -> None:
        check = {"about": "two-way deal", "rule": rule, "why": why, "result": "likely broken" if facts else "broken"}
        self.checks.append(check | {"rests_on": [fact.plain() for fact in facts]} | more)


def _who(league: League, offer: TwoWayOffer) -> FreeAgent | None:
    """The free agent, or a drafted player who hasn't signed yet. None if he is on neither list."""
    free, hold = league.free_agents.get(offer.player), own.hold_on(league, offer.player)
    if offer.player in league.draft_rights:
        return FreeAgent(offer.player, years=0, unknown=frozenset())
    if free and free.years is None and hold:
        free = replace(free, years=hold.years)
    return free


def _deal(league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict, found: _Found) -> None:
    """How long, no option, and the last day (II 11(d) and 11(e)(i))."""
    if offer.seasons > LONGEST:
        found.broken("L14", "too long", most=LONGEST)
    if offer.option:
        found.broken("L14", "option")
    if league.day > date.fromisoformat(amounts["two_way_until"]):
        found.broken("L14", "too late", last_day=amounts["two_way_until"], first_day=None)
    if free.free_from and league.day < free.free_from:
        found.broken("S16", "on waivers", first_day=free.free_from.isoformat())
    if fact := cleared_fact(league, free):
        found.facts.append(fact)


def _years(league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict, found: _Found) -> None:
    """Fewer than four years in the league at every point of the deal. Someone with exactly four can still get one
    season if he spent one of them on a roster without ever playing, which our data doesn't say."""
    name = league.players[offer.player].name
    if free.years is None:
        found.doubts.append(Doubt("L14", f"how long {name} has been in the league", missing=True))
        return
    facts = (years_fact(league, free, "L14"),) if free.years_by else ()
    if free.years + min(offer.seasons, LONGEST) <= YEARS:
        found.facts += facts
    elif free.years == YEARS and offer.seasons == 1:
        what = f"whether {name}, who has exactly four years in the league, spent one of them on a team's roster for "
        what += "the whole regular season without playing in a game. Only then can he still get a two-way deal, for "
        found.doubts.append(Doubt("L14", what + "one season", missing=True))
    else:
        found.broken("L14", "too many years", facts, years=free.years)


def _seasons_with_team(league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict, found: _Found) -> None:
    seasons = seasons_in(league, replace(offer, seasons=min(offer.seasons, LONGEST)))
    if check := two_way_seasons.new_deal(league, offer.team, offer.player, seasons):
        found.checks.append(check)


def _rights(league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict, found: _Found) -> None:
    """Only the team that holds a drafted player's rights can sign him (X 4 and 5). An offer sheet to a restricted free
    agent has to be for a regular deal (XI 5(b))."""
    name, his, hold = league.players[offer.player].name, league.draft_rights.get(offer.player), None
    if his:
        holder = league.teams[his.team].name
        fact = draft_rights.holder_fact(league, his)
        if his.team != offer.team:
            found.broken("P5", "draft rights", (fact,) if fact else (), holder=holder)
        else:
            found.facts += [fact] if fact else []
    elif (hold := own.hold_on(league, offer.player)) and hold.team != offer.team and hold.offer:
        found.broken("S14", "offer sheet", holder=league.teams[hold.team].name)
    unsigned_first = his.is_first if his else hold is not None and hold.kind == "first-round pick"
    if unsigned_first and (his or hold).team == offer.team:
        what = f"whether {name}, a first-round pick who hasn't signed yet, can take a two-way deal from his own team"
        found.doubts.append(Doubt("L14", what))


def _old_teams(league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict, found: _Found) -> None:
    """Rules L9, L13 and L18. That they reach two-way deals too is how we read the CBA's word "Contract"."""
    bans = [ban for ban in dates.return_bans(league, offer.team, offer.player) if isinstance(ban, dict)]
    found.checks += bans
    found.doubts += (doubts := _status_doubts(league, offer.team, offer.player))
    if bans or any(doubt.rule in BANS for doubt in doubts):
        rule = bans[0]["rule"] if bans else next(doubt.rule for doubt in doubts if doubt.rule in BANS)
        found.notes.append({"rule": rule, "note": "ban on two-way"})


@dataclass(frozen=True)
class _Guaranteed:
    """What one contract guaranteed when the team let him go from it. least and usual go by our numbers, and surely and
    most by how far off those could be. usual and least differ when we only know what he is owed."""

    did: str  # "waived" or "traded"
    usual: float
    most: float
    surely: float = 0
    least: float = 0
    rows: tuple[Salary, ...] = ()  # the pay it goes by
    owed: float = 0
    two_way: bool = False


def _guarantee(league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict, found: _Found) -> None:
    """II 11(c)(iii): a team that waived him or traded him away this season, with more guaranteed than the limit for
    this season and later ones together, can't give him a two-way deal until the next July 1.

    Only what the contract itself guaranteed counts, by our reading. What he is still owed is never less than that, so
    owing up to the limit is enough to say yes.
    """
    low, high = amounts["two_way_guarantee_limit"]
    until = season_start(season_after(league.season))
    let_go = [*_waived_from(league, offer, free, amounts), *_traded_from(league, offer, free, amounts)]
    if hidden := not let_go and _may_hide_an_earlier_team(league, offer, free, amounts):
        found.facts.append(_no_earlier_team(league, offer, low))
    for one in sorted(let_go, key=lambda one: -one.least):
        if one.least > high:
            facts = tuple(salary_facts(league, one.rows)) if one.surely <= high else ()
            about = {"did": one.did, "limit": low, "printed": high, "guaranteed": one.least}
            found.broken("L14", "too much guaranteed", facts, **about, first_day=until.isoformat())
            return
    notes = []
    for one in let_go:
        if one.usual > low:
            found.doubts.append(_how_much_was_guaranteed(league, offer, one, low, high, until))
            return
        if one.most > low:  # only an unconfirmed amount could take it over
            found.facts += salary_facts(league, one.rows)
            if one.two_way:
                found.facts.append(_two_way_guarantee(league, offer, low))
        elif one.owed > low:
            notes.append({"rule": "L14", "note": "written guarantee"})
    found.notes += notes
    if not hidden and not any(one.two_way for one in let_go) and _his_pay_is_missing(league, offer, free):
        found.facts.append(_only_from_debts(league, offer, low))


def _may_hide_an_earlier_team(league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict) -> bool:
    """Could this team have let him go earlier this season with too much guaranteed, without our data showing it?

    The data has no trace of a team whose waived player was claimed, or of what he was guaranteed when a team traded
    him before his last trade (free_agents.csv only says which teams did). But what his
    contract guaranteed goes along to the next team, and the one that waives him in the end still owes it. So if no
    team owes him more than the limit, no earlier one can have guaranteed more. A buyout can hide it, and a two-way
    deal leaves no debt, but two_way_seasons.csv has the teams he was on one with. A regular deal that was claimed and
    then turned into a two-way one had an Exhibit 10, which can't guarantee more than the limit either (II 11(h)).
    """
    since = season_start(league.season)
    if free.waived and free.waived < since or not free.waived and "waived" not in free.unknown:
        return False
    his = [one for one in league.let_go if one.player == offer.player]
    left = [one for one in his if one.ended >= since]
    last_season = {one.team for one in his} - {one.team for one in left}
    teams = {s.team for s in league.salaries if s.player == offer.player and s.status == "waived"} - last_season
    held, low = league.on_waivers.get(offer.player), amounts["two_way_guarantee_limit"][0]
    could_be = [_owed(league, _owed_rows(league, offer, team))[1] for team in teams]
    last = held.contract[0] if held else None
    if last and last.status != "two-way" and not teams - {last.team}:  # we still have his contract
        if set(_owed_rows(league, offer, last.team)) == set(_left_behind(league, offer, held)):  # and owe no other
            could_be = [_in_writing(league, offer, free, amounts, held.contract, "waived").most]
    return any(one.bought_out is not False for one in left) or any(most > low for most in could_be)


def _his_pay_is_missing(league: League, offer: TwoWayOffer, free: FreeAgent) -> bool:
    """Was he waived this season from a deal whose pay we don't have? Then only the debts to him say how much was
    guaranteed. One can be missing by mistake, and one that shows can be from another deal, such as a 10-day one. A
    two-way deal says nothing about the deals he had before it, so it counts as not having his pay."""
    if free.waived and free.waived < season_start(league.season) or not free.waived and "waived" not in free.unknown:
        return False
    held = league.on_waivers.get(offer.player)
    return not free.old_salary and (held is None or held.contract[0].status == "two-way")


def _only_from_debts(league: League, offer: TwoWayOffer, low: int) -> Fact:
    name, team = league.players[offer.player].name, league.teams[offer.team].name
    what = f"that the {team} didn't let {name} go this season with more than ${low:,} guaranteed. The rule isn't in "
    what += "doubt, but our data doesn't have what each of his deals this season paid"
    owed = any((s.player, s.status) == (offer.player, "waived") for s in league.salaries)
    return Fact(("earlier team", offer.team, offer.player), "L14", what, None, SMALL_DEBT if owed else NO_DEBT, ())


def _no_earlier_team(league: League, offer: TwoWayOffer, low: int) -> Fact:
    name, team = league.players[offer.player].name, league.teams[offer.team].name
    what = f"that the {team} didn't let {name} go earlier this season with more than ${low:,} guaranteed. Our data "
    what += "doesn't show a team whose player was then claimed or traded on"
    return Fact(("earlier team", offer.team, offer.player), "L14", what, None, NOT_SHOWN, ())


def _how_much_was_guaranteed(
    league: League, offer: TwoWayOffer, one: _Guaranteed, low: int, high: int, until: date
) -> Doubt:
    name, team = league.players[offer.player].name, league.teams[offer.team].name
    did = "waived him" if one.did == "waived" else "traded him away"
    deal = "two-way deal" if one.two_way else "contract"
    what = f"how much of his pay {name}'s {deal} guaranteed when the {team} {did} this season. If it was more than "
    what += f"${low:,}, they can't give him a two-way deal until {day_in_words(until)}"
    if one.least > low or low < one.usual <= high:
        what += f". We work out ${low:,} from the CBA, and cap sites print ${high:,}. This is between the two"
    return Doubt("L14", what, missing=True)


def _two_way_guarantee(league: League, offer: TwoWayOffer, low: int) -> Fact:
    """A two-way deal can guarantee that much for a season before it starts, and then up to half of his pay (II
    11(c)(i)). We don't know what one did. In the league's log four teams waived a player from one after opening night
    and gave him another that season (Duane Washington Jr., Pete Nance, CJ Huntley, Riley Minix), so it's often less."""
    what = f"that the two-way deal the {league.teams[offer.team].name} let {league.players[offer.player].name} go from "
    what += f"guaranteed no more than ${low:,} in all"
    return Fact(("two-way guarantee", offer.team, offer.player), "L14", what, None, OTHERS_DID, ())


def _waived_from(league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict) -> list[_Guaranteed]:
    """The contracts this team waived him from since July 1, as far as our data shows (_may_hide_an_earlier_team)."""
    since, held = season_start(league.season), league.on_waivers.get(offer.player)
    if not free.waived and "waived" not in free.unknown:  # the end of a 10-day deal isn't a waiver
        return []
    last = held if held and held.contract[0].team == offer.team else None
    ours = offer.player, offer.team
    ended = [one.ended for one in league.let_go if (one.player, one.team) == ours]
    times = sum(day >= since for day in ended)
    found, seen = [], 0
    last_was_two_way = last.contract[0].status == "two-way" if last else free.old_salary == 0
    left = _left_behind(league, offer, last) if last else ()
    earlier = tuple(s for s in _owed_rows(league, offer, offer.team) if s not in left)
    if last and not last_was_two_way:
        seen += 1
        found.append(_in_writing(league, offer, free, amounts, last.contract, "waived"))
    if earlier and (times or not ended):  # not from last season
        seen += sum(s.season == league.season for s in earlier) or 1
        found.append(_still_owed(league, earlier, "waived"))
    on_two_way = any((one.player, one.team, one.season) == (*ours, league.season) for one in league.two_way_seasons)
    if on_two_way and (last_was_two_way or not found):
        seen += 1
        found.append(_Guaranteed("waived", 0, inf, two_way=True))
    if times > seen:  # the team that claimed him pays him, and we don't have that contract
        found.append(_Guaranteed("waived", inf, inf))
    return found


def _traded_from(league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict) -> list[_Guaranteed]:
    """The contract this team traded away with him since July 1. We only have each player's last trade, and the earlier
    ones of a made-up line of moves."""
    since, held = season_start(league.season), league.on_waivers.get(offer.player)
    ours = offer.player, offer.team
    last = next((one for one in league.last_trades if (one.player, one.team) == ours and one.day >= since), None)
    if last and held and held.contract[0].team == last.to and held.contract[0].status != "two-way":
        return [_in_writing(league, offer, free, amounts, held.contract, "traded")]
    if last:
        owed = _owed_rows(league, offer, last.to)
        return [_still_owed(league, owed, "traded") if owed else _Guaranteed("traded", inf, inf)]
    away = held.facts.traded_away_by if held and held.facts else ()
    earlier = any(one.team == offer.team and one.day and one.day >= since and one.but != RIGHTS for one in away)
    return [_Guaranteed("traded", inf, inf)] if earlier else []


def _owed_rows(league: League, offer: TwoWayOffer, team: str) -> tuple[Salary, ...]:
    his = offer.player, team, "waived"
    return tuple(s for s in league.salaries if (s.player, s.team, s.status) == his and s.season >= league.season)


def _left_behind(league: League, offer: TwoWayOffer, held: Waived) -> tuple[Salary, ...]:
    """What he is still owed from the deal he was last waived from. Only a made-up waiver tells it apart, so nothing if
    that team owes him for more than one deal or let him go before, earlier this season."""
    if held.dead_money is not None:
        return held.dead_money
    team, free = held.contract[0].team, league.free_agents.get(offer.player)
    rows, since = _owed_rows(league, offer, team), season_start(league.season)
    before = free and free.waived or league.day
    his = [one.ended for one in league.let_go if (one.player, one.team) == (offer.player, team)]
    twice = any(since <= ended < before for ended in his) or len({s.season for s in rows}) < len(rows)
    return () if twice else rows


def _still_owed(league: League, rows: tuple[Salary, ...], did: str) -> _Guaranteed:
    usual, most = _owed(league, rows)
    return _Guaranteed(did, usual, most, rows=rows, owed=usual)


def _in_writing(
    league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict, contract: tuple[Salary, ...], did: str
) -> _Guaranteed:
    """From the contract itself, which we still have while he is on waivers."""
    held = league.on_waivers[offer.player]
    guessed = {season for player, season in league.taken_as_guaranteed if player == offer.player}
    (surely, _), (least, written), (_, could_be) = (
        guaranteed_in_writing(rows, free.waived or league.day, league.as_of, amounts, guessed)
        for rows in _as_far_off_as_it_can_be(league, contract)
    )
    left = _left_behind(league, offer, held)
    usual, most = _owed(league, left) if left or held.dead_money is not None else (inf, inf)
    return _Guaranteed(did, min(usual, written), min(most, could_be), surely, least, contract, usual if left else 0)


def _as_far_off_as_it_can_be(league: League, contract: tuple[Salary, ...]) -> Iterator[list[Salary]]:
    """The contract with every unconfirmed season as low as it could be, as we have it, and as high."""

    def with_pay(row: Salary, sign: int) -> Salary:
        off = sum(r.up if sign > 0 else -r.down for r in salary_ranges(league, row))
        return replace(row, cap_hit=None if off == inf else row.cap_hit + off) if off else row

    for sign in (-1, 0, 1):
        yield [with_pay(row, sign) if sign else row for row in contract]


def _owed(league: League, rows: Sequence[Salary]) -> tuple[float, float]:
    """What he is still owed in all, and the most it could be."""
    if any(s.cap_hit is None for s in rows):
        return inf, inf
    usual = sum(s.cap_hit for s in rows)
    return usual, usual + sum(r.up for s in rows for r in salary_ranges(league, s))


def _required_offer(league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict, found: _Found) -> None:
    """X 4(d): a second-round pick who signed the one-season offer his team had to make him, and was then waived, can
    only get a two-way deal from that team this season. Our data doesn't say who signed one, or who had a newcomer
    before his last team, so that goes for every newcomer waived this season."""
    if free.years != 0 or not free.waived and "waived" not in free.unknown:
        return
    if free.waived and free.waived < season_start(league.season):
        return
    name = league.players[offer.player].name
    what = (
        f"that {name} isn't a second-round pick who signed the one-season offer a team had to make him, and was then "
    )
    what += "waived by it. If he is, only that team can give him a two-way deal this season"
    found.facts.append(Fact(("required offer", offer.player), "L14", what, None, GUESS, ()))


def _big_deal(league: League, offer: TwoWayOffer, free: FreeAgent, sheet: dict, amounts: dict, found: _Found) -> None:
    """Rule S13, for a two-way deal by our reading: a team over the first apron can't sign someone let go this season
    from a deal bigger than the full mid-level, and one that does is locked under it."""
    big = _buyout(league, free, amounts)
    if big is False:
        return
    apron, taxpayer, line = limits.apron(sheet, ()), limits.used_taxpayer(league, sheet), amounts[FIRST]
    ours = [s for s in league.salaries if (s.team, s.season) == (offer.team, league.season)]
    facts = salary_facts(league, ours)

    def off(some: Sequence[Fact], way: str) -> float:
        keys = {fact.key for fact in some}
        return sum(getattr(r, way) for s in ours if salary_key(s) in keys for r in salary_ranges(league, s))

    reading = "that the rule on players let go from a big deal covers two-way deals too"
    if big is True and (apron.usual > line or taxpayer is True):
        under = [] if taxpayer is True else named(facts, lambda some: apron.usual - off(some, "down") <= line)
        reads = Fact(("reading", "S13"), "S13", reading, None, OUR_READING, ())
        found.broken("S13", "big deal", (reads, *under))
    elif apron.high > line or taxpayer is not False:
        found.doubts += [big] if isinstance(big, Doubt) else [r.doubt for r in apron.ranges]
        found.doubts += [taxpayer] if isinstance(taxpayer, Doubt) else []
    else:
        found.facts += named(facts, lambda some: apron.usual + off(some, "up") > line)
        what = "whether the rule on players let go from a big deal covers two-way deals too. By our reading it does"
        found.lock = big if isinstance(big, Doubt) else Doubt("S13", what, missing=True)


def _first_day(league: League, offer: TwoWayOffer, checks: list[dict]) -> dict | None:
    """The first day this season that gets past every rule about dates, and what the answer would be then."""
    broken = [check for check in checks if "broken" in check["result"]]
    days = [check.get("first_day") for check in broken]
    if None in days or max(days) > last_day(league.season).isoformat():
        return None
    then, _ = sign_two_way(replace(league, day=date.fromisoformat(max(days))), offer)
    return {"day": max(days), "verdict": then["verdict"], "conditions": then["conditions"]}


def _signed(league: League, offer: TwoWayOffer, free: FreeAgent) -> League:
    """The league once he has signed. Nothing he is paid is in it, because it doesn't count."""
    player, team = offer.player, offer.team
    seasons, his = seasons_in(league, offer), league.draft_rights.get(offer.player)
    facts = TradeFacts(
        minimum_deal=False,
        likely_bonus=0,
        trade_bonus=None,
        pay_last_season=free.pay_last_season,
        rookie_extension=False,
        tradeable_from=league.day + timedelta(days=WAIT),
        wait_rule="T11",
        can_veto=False,  # VII 8(b) leaves out two-way players
        two_way_ends=seasons[-1],
        years=free.years,
        years_by=free.years_by,
        two_way_free_agent=not (his and his.team == team),
        unknown=frozenset(["traded_away_by"]),
    )
    had = {(one.player, one.team, one.season) for one in league.two_way_seasons}
    new = () if (player, team, league.season) in had else (TwoWaySeason(player, team, league.season),)
    return replace(
        league,
        salaries=(*league.salaries, Salary(team, league.season, player, "two-way", None, None, None, "", "")),
        holds=_holds_without(league, {player}),
        trade_facts=league.trade_facts | {player: who_traded_him_away(league, player, facts)},
        free_agents={p: f for p, f in league.free_agents.items() if p != player},
        bonuses=tuple(b for b in league.bonuses if b.player != player),
        on_waivers={p: w for p, w in league.on_waivers.items() if p != player},
        draft_rights=draft_rights.without(league, {player}),
        two_way_seasons=(*league.two_way_seasons, *new),
        taken_as_guaranteed=frozenset(one for one in league.taken_as_guaranteed if one[0] != player),
    )


def _locked(league: League, offer: TwoWayOffer, name: str) -> League:
    """Counted as locked, so the next moves are careful with it."""
    kept = tuple(c for c in league.hard_caps if c.team != offer.team or c.season != league.season or c.line)
    cause = HardCap(offer.team, league.season, FIRST, "S13", f"Signed {name}", league.day)
    return replace(league, hard_caps=(*kept, cause))
