"""Can a team sign a free agent to a two-way deal? Rule L14, with L19, S13, S14, P5 and the bans of L9, L13 and L18.

His pay never counts for the cap, the tax or the aprons, so no cap room and no exception is needed (CBA VII 4(j)). What
decides it is who he is, how long the deal is, what day it is, and what this team did with him before. Turning a
training camp deal into a two-way one isn't checked here.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from math import inf

from . import dates, draft_rights, limits, own, two_way_seasons
from .assets import NO_OFFER, TRADED, WAIVED, Departure, FreeAgent, RequiredOffer, TradeFacts, TwoWaySeason
from .certainty import named
from .data import HardCap, League, Salary
from .facts import FIRST, all_cited, cited, day_in_words, figures, last_day, season_after, season_start
from .matching import Doubt
from .sheet import cap_sheet
from .signing import _blank, _buyout, _holds_without, _notes, _status_doubts, who_traded_him_away
from .unconfirmed import Fact, cleared_fact, links_in, salary_facts, salary_key, salary_ranges, years_fact

LONGEST = 2  # seasons, II 11(d)
YEARS = 4  # he needs fewer than this many in the league for the whole deal, II 11(e)(ii)
WAIT = 30  # days before he can be traded, rule T11
TWO_WAY_TOO = "S13-two-way-deals"  # what the CBA says outright, in rules.json
OUR_READING = "our own reading of the CBA"
GUESS = "our own guess, because our data doesn't say if he signed such an offer"
DID = {WAIVED: "waived him", TRADED: "traded him away"}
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
    move["by_the_cba"] = all_cited(checks, cited(found.by_the_cba))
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
        about = next(iter(limits.plain([found.may_lock] if found.may_lock else [])), None)
        lock = {"line": FIRST, "rule": "S13", "may_be_avoided_by": [], "depends_on": about}
        move["lock"] = lock if new else None
        after = _locked(after, offer, name) if new else after
    return move, after


class _Found:
    """What the rules came to so far. facts are the unconfirmed ones a yes rests on, and by_the_cba the points only the
    CBA settles. lock is whether it brings one, and may_lock what isn't known about that."""

    def __init__(self) -> None:
        self.checks: list[dict] = []
        self.doubts: list[Doubt] = []
        self.facts: list[Fact] = []
        self.notes: list[dict] = []
        self.by_the_cba: list[str] = []
        self.lock = False
        self.may_lock: Doubt | None = None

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


def _guarantee(league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict, found: _Found) -> None:
    """II 11(c)(iii): a team that waived him or traded him away this season, with more guaranteed than the limit for
    this season and later ones together, can't give him a two-way deal until the next July 1.

    Only what the contract itself guaranteed counts, by our reading, and not what he is still owed.
    """
    low, high = amounts["two_way_guarantee_limit"]
    since, until = season_start(league.season), season_start(season_after(league.season))
    known = () if league.departures is None else league.departures  # _not_in_our_data says so if it matters
    his = [one for one in known if one.player == offer.player and one.day >= since]
    ours = sorted(
        (one for one in his if one.team == offer.team),
        key=lambda one: (one.guarantee.surely > high, one.guarantee.least),
        reverse=True,
    )
    for one in ours:
        if (sure := one.guarantee).least > high:
            facts = (_guarantee_fact(league, one),) if sure.surely <= high else ()
            about = {"did": one.how, "limit": low, "printed": high, "guaranteed": sure.least}
            found.broken("L14", "too much guaranteed", facts, **about, first_day=until.isoformat())
            return
    for one in ours:
        sure = one.guarantee
        if one.two_way and sure.usual == inf:
            found.facts.append(_two_way_guarantee(league, offer, low))
        elif sure.usual > low:
            found.doubts.append(_how_much_was_guaranteed(league, one, low, high, until))
            return
        elif sure.most > low:  # only an amount that isn't confirmed could take it over
            found.facts.append(_guarantee_fact(league, one))
    if doubt := _not_in_our_data(league, offer, free, his):
        found.doubts.append(doubt)
    elif ours and _still_owed(league, offer) > low:
        found.notes.append({"rule": "L14", "note": "written guarantee"})


def _not_in_our_data(league: League, offer: TwoWayOffer, free: FreeAgent, his: Sequence[Departure]) -> Doubt | None:
    """A player who was waived this season has to be in departures.csv, with the team that did it. Without that, this
    team could be the one."""
    unknown = "waived" in free.unknown
    if not unknown and (not free.waived or free.waived < season_start(league.season)):
        return None
    if not unknown and any(one.how == WAIVED and one.day == free.waived for one in his):
        return None
    name, team = league.players[offer.player].name, league.teams[offer.team].name
    what = f"if the {team} let {name} go this season with too much of his pay guaranteed for a two-way deal, because "
    what += "our data doesn't say "
    return Doubt("L14", what + ("if he was waived" if unknown else "what his deals guaranteed"), missing=True)


def _guarantee_fact(league: League, one: Departure) -> Fact:
    name, team = league.players[one.player].name, league.teams[one.team].name
    what = f"how much of {name}'s pay was guaranteed when the {team} {DID[one.how]} this season"
    links = links_in(one.source)
    return Fact(("guaranteed", one.team, one.player, str(one.day)), "L14", what, one.guaranteed, one.going_by, links)


def _still_owed(league: League, offer: TwoWayOffer) -> float:
    his = offer.player, offer.team, "waived"
    rows = [s for s in league.salaries if (s.player, s.team, s.status) == his and s.season >= league.season]
    return sum(inf if s.cap_hit is None else s.cap_hit for s in rows)


def _how_much_was_guaranteed(league: League, one: Departure, low: int, high: int, until: date) -> Doubt:
    name, team = league.players[one.player].name, league.teams[one.team].name
    deal, sure = "two-way deal" if one.two_way else "contract", one.guarantee
    what = f"how much of his pay {name}'s {deal} guaranteed when the {team} {DID[one.how]} this season. If it was more "
    what += f"than ${low:,}, they can't give him a two-way deal until {day_in_words(until)}"
    if low < sure.usual <= high:
        what += f". We work out ${low:,} from the CBA, and cap sites print ${high:,}. This is between the two"
    return Doubt("L14", what, missing=True)


def _two_way_guarantee(league: League, offer: TwoWayOffer, low: int) -> Fact:
    """A two-way deal can guarantee that much for a season before it starts, and then up to half of his pay (II
    11(c)(i)). We don't know what one did. In the league's log four teams waived a player from one after opening night
    and gave him another that season (Duane Washington Jr., Pete Nance, CJ Huntley, Riley Minix), so it's often less."""
    what = f"that the two-way deal the {league.teams[offer.team].name} let {league.players[offer.player].name} go from "
    what += f"guaranteed no more than ${low:,} in all"
    return Fact(("two-way guarantee", offer.team, offer.player), "L14", what, None, OTHERS_DID, ())


def _required_offer(league: League, offer: TwoWayOffer, free: FreeAgent, amounts: dict, found: _Found) -> None:
    """X 4(d): a second-round pick who signed the one-season offer his team had to make him, and was then waived by it,
    can only get a two-way deal from that team this season."""
    if not free.waived and "waived" not in free.unknown:
        return
    if free.waived and free.waived < season_start(league.season):
        return
    name, signed = league.players[offer.player].name, (league.required_offers or {}).get(offer.player)
    if signed and signed.team not in ("", NO_OFFER):
        if signed.team != offer.team:
            _other_teams(league, signed, free, found)
        return
    what = (
        f"that {name} isn't a second-round pick who signed the one-season offer a team had to make him, and was then "
    )
    what += "waived by it. If he is, only that team can give him a two-way deal this season"
    key = ("required offer", offer.player)
    if signed and signed.going_by:
        found.facts.append(Fact(key, "L14", what, None, signed.going_by, links_in(signed.source)))
    elif not (signed and signed.team) and free.years == 0:
        found.facts.append(Fact(key, "L14", what, None, GUESS, ()))


def _other_teams(league: League, signed: RequiredOffer, free: FreeAgent, found: _Found) -> None:
    """The same for a team that didn't make the offer he signed. The CBA doesn't say what a claim or a trade changes:
    the team that made the offer waived him before a claim, and didn't after a trade."""
    name, team, key = (
        league.players[signed.player].name,
        league.teams[signed.team].name,
        ("required offer", signed.player),
    )
    did = f"{name} signed the one-season offer the {team} had to make him as a second-round pick"
    so_far = [one for one in league.departures or () if one.player == signed.player and one.how == WAIVED]
    if his := [one for one in so_far if one.team == signed.team]:
        facts = []
        if signed.going_by:
            facts.append(Fact(key, "L14", f"that {did}", None, signed.going_by, links_in(signed.source)))
        if all(one.claimed_by for one in his):
            what = f"that the {team} are still the only team that can give {name} a two-way deal, because another team "
            what += "claimed him when they waived him"
            facts.append(Fact(("required offer after a claim", signed.player), "L14", what, None, OUR_READING, ()))
        until = season_start(season_after(league.season)).isoformat()
        found.broken("L14", "required offer", facts, holder=team, first_day=until)
    elif free.waived and so_far:
        what = f"that other teams can give {name} a two-way deal, because another team waived him and the {team} "
        what += f"didn't. {did}"
        found.facts.append(Fact(key, "L14", what, None, OUR_READING, ()))
    else:
        what = f"if the {team} waived {name} this season. {did}, so if they did, only they can give him a two-way deal "
        found.doubts.append(Doubt("L14", what + "this season", missing=True))


def _big_deal(league: League, offer: TwoWayOffer, free: FreeAgent, sheet: dict, amounts: dict, found: _Found) -> None:
    """Rule S13, which names every kind of contract (VII 2(e)(4), Article I): a team over the first apron can't sign
    someone let go this season from a deal bigger than the full mid-level, and one that does is locked under it."""
    big = _buyout(league, free, amounts)
    if big is False:
        return
    apron, taxpayer, line = limits.apron(sheet, ()), limits.used_taxpayer(league, sheet), amounts[FIRST]
    ours = [s for s in league.salaries if (s.team, s.season) == (offer.team, league.season)]
    facts = salary_facts(league, ours)

    def off(some: Sequence[Fact], way: str) -> float:
        keys = {fact.key for fact in some}
        return sum(getattr(r, way) for s in ours if salary_key(s) in keys for r in salary_ranges(league, s))

    if big is True and (apron.usual > line or taxpayer is True):
        under = [] if taxpayer is True else named(facts, lambda some: apron.usual - off(some, "down") <= line)
        found.broken("S13", "big deal", tuple(under))
        found.by_the_cba.append(TWO_WAY_TOO)
    elif apron.high > line or taxpayer is not False:
        found.doubts += [big] if isinstance(big, Doubt) else [r.doubt for r in apron.ranges]
        found.doubts += [taxpayer] if isinstance(taxpayer, Doubt) else []
    else:
        found.facts += named(facts, lambda some: apron.usual + off(some, "up") > line)
        found.lock, found.may_lock = True, big if isinstance(big, Doubt) else None
        if not found.may_lock and sheet["hard_cap"]["line"] != FIRST:
            found.by_the_cba.append(TWO_WAY_TOO)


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
