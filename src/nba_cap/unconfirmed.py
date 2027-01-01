"""Facts we have a number for that isn't confirmed. A move is worked out with those numbers taken as right, and again
with them open, and certainty.py compares the two. Which ones count as right is in the league itself, in `trusted`.

A pick whose owner is unclear isn't one of these. We have no best answer for it, so it stays "can't tell".
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass, replace
from math import inf

from .assets import DISABLED, CapException, FreeAgent, LetGo
from .data import UNLESS_CLAIMED, League, Salary
from .facts import both_sides, day_in_words, figures, season_after, season_of
from .judge import MINIMUM, SITES, site
from .matching import Doubt, Range

SECOND_DAY = "T11-sign-and-trade"  # the question in rules.json

# How far off a salary can be when one source prints it: this share of it, or this many dollars if that's more. In our
# own test of that season's pay, on 2026-12-31, none of 35 such amounts in our data were further off, and none of 410 on
# BALLDONTLIE. A miss is a bonus or a wrong deal, never a few dollars, so the exact size is a judgment. Ishaan agreed
# to it that day (#108).
OFF_BY_PERCENT, OFF_BY_AT_LEAST = 10, 500_000
# Not for ESPN's own numbers, where 4 of 399 were far off, and not until the first report of a new deal, or pay after a
# trade bonus, is confirmed. Those weren't tested, and just_changed says which they are.


@dataclass(frozen=True)
class Fact:
    """key names it in League.trusted. amount is our number, or None for a fact without one. source says whose it is.
    off_by is how far off we take the amount to be at most, or None if it could be any amount."""

    key: tuple[str, ...]
    rule: str
    what: str
    amount: int | None
    source: str
    links: tuple[str, ...]
    off_by: int | None = None
    whose: str = ""  # what the number is, such as "Ann's salary"
    question: str | None = None  # an unclear rule, with both sides in rules.json
    why: str = ""  # why it isn't confirmed, in place of whose number it is

    def plain(self) -> dict:
        figure = {"amount": self.amount, "source": self.source, "links": list(self.links), "off_by": self.off_by}
        about = {"rule": self.rule, "what": self.what, "missing_fact": True, "link": None, "question": self.question}
        about |= {"why": self.why} if self.why else {}
        return about | {"figure": figure} | ({"both_sides": both_sides(self.question)} if self.question else {})


def links_in(source: str) -> tuple[str, ...]:
    return tuple(part for part in source.split() if site(part))


def _sites(source: str) -> str:
    return " and ".join(dict.fromkeys(map(site, links_in(source)))) or "our data"


def salary_key(s: Salary) -> tuple[str, ...]:
    return "salary", s.player, s.season, s.team if s.status == "waived" else ""


def let_go_fact(league: League, one: LetGo, did: str) -> Fact:
    """That a team bought a player out or stretched him, when that isn't confirmed. did is which, in words."""
    what = f"that the {league.teams[one.team].name} {did}"
    return Fact(("let go", one.team, one.player), "L9", what, None, one.going_by, links_in(one.source))


def unused_option_fact(league: League, one: LetGo) -> Fact:
    """That the CBA's "any Option Year" also means one nobody picked up. No second source says so (rule L9)."""
    what = "that an option year nobody used counts as the last season of the deal "
    what += f"{league.players[one.player].name} had with the {league.teams[one.team].name}"
    return Fact(("unused option", one.team, one.player), "L9", what, None, "our own reading of the CBA", ())


def _two_way_end_key(player: str) -> tuple[str, ...]:
    return "two-way end", player


def two_way_end(league: League, player: str) -> tuple[str | None, str]:
    """The last season of his two-way deal, also of the one he had when he was waived, and whose word that is while only
    one source has it."""
    his = league.on_waivers.get(player) or league.trade_facts.get(player)
    return (his.two_way_ends, his.two_way_ends_by) if his else (None, "")


def two_way_end_is_open(league: League, player: str) -> bool:
    """Is there only one source for when his two-way deal ends?"""
    return bool(two_way_end(league, player)[1]) and _two_way_end_key(player) not in league.trusted


def two_way_end_fact(league: League, player: str, rule: str) -> Fact:
    """That it ends when that source says. The rule is T10 or L19, whichever needs it."""
    ends, by = two_way_end(league, player)
    what = f"that {league.players[player].name}'s two-way deal ends with the {ends} season"
    return Fact(_two_way_end_key(player), rule, what, None, by, ())


def _second_day_key(player: str) -> tuple[str, ...]:
    return "second day", player


def second_day_is_open(league: League, player: str) -> bool:
    """Can he be traded today, unless the later of two days that sources give is the right one (rule T11)?"""
    own = league.trade_facts.get(player)
    if not own or not own.maybe_from or own.tradeable_from and league.day < own.tradeable_from:
        return False
    return league.day < own.maybe_from and _second_day_key(player) not in league.trusted


def second_day_fact(league: League, player: str) -> Fact:
    until = day_in_words(league.trade_facts[player].maybe_from)
    what = f"that {league.players[player].name}, who came in a sign-and-trade with a big raise, can be traded before "
    return Fact(_second_day_key(player), "T11", what + until, None, "", (), question=SECOND_DAY)


def years_fact(league: League, free: FreeAgent, rule: str) -> Fact:
    """That he has been in the league as long as the one source that says so has it. The rule is S8 if they set
    his minimum here, and S9 if his maximum."""
    count = f"{free.years} year{'s' * (free.years != 1)}"
    what = f"that {league.players[free.player].name} has been in the league for {count}"
    return Fact(("years", free.player), rule, what, None, free.years_by, ())


def cleared_fact(league: League, free: FreeAgent) -> Fact | None:
    """That a waived player cleared waivers, once they're over and that isn't confirmed. If a team claimed him,
    he isn't a free agent. None if it's confirmed, he wasn't waived, or he is still on waivers."""
    if not free.not_cleared or not free.free_from or league.day < free.free_from:
        return None
    what = f"that no team claimed {league.players[free.player].name} before his waivers ended on "
    what += day_in_words(free.free_from)
    return Fact(("cleared", free.player), "S16", what, None, free.not_cleared, ())


def _exception_key(e: CapException) -> tuple[str, ...]:
    return "exception", e.team, e.kind, e.detail, str(e.expires), str(e.amount), e.injured_player or ""


def _bonus_key(player: str) -> tuple[str, ...]:
    return "bonus", player


def salary_is_open(league: League, s: Salary) -> bool:
    return bool(s.checking) and s.cap_hit is not None and salary_key(s) not in league.trusted


def exception_is_open(league: League, e: CapException) -> bool:
    """Is its amount in dispute, or not known at all?"""
    return e.amount is None or bool(e.unclear) and _exception_key(e) not in league.trusted


def exception_can_be_used(league: League, e: CapException) -> bool:
    """Not if it's used up, unless a source says some of it is left."""
    in_dispute = e.status == "used up" and bool(e.unclear) and exception_is_open(league, e)
    return e.status in ("available", "asked for") or in_dispute


def bonus_is_open(league: League, player: str) -> bool:
    return _bonus_key(player) not in league.trusted


def _next_bonus_key(player: str) -> tuple[str, ...]:
    return "next bonuses", player


def next_bonus_guess(row: Salary, now: Salary | None) -> int | None:
    """Next season's unlikely bonuses while nobody has reported them: this season's, from before a new team judged them
    again. Then a bonus that turned likely is still in next season's total."""
    return row.bonus_guess if row.bonus_guess is not None or not now else now.unlikely_bonus


def next_bonus_is_open(league: League, player: str) -> bool:
    """Are next season's unlikely bonuses only our guess, that they stay what they are this season? (rule L1)"""
    return _next_bonus_key(player) not in league.trusted


def _next_season(league: League, teams: Collection[str], players: Collection[str]) -> list[Salary]:
    """The later pay that counts in a trade once the season is over: rule L1 looks at everyone's for next season."""
    amounts = figures(league.season)
    if not amounts or league.day.isoformat() <= amounts["regular_season_ends"]:
        return []
    later = season_after(league.season)
    return [s for s in league.salaries if s.season == later and (s.team in teams or s.player in players)]


def _next_bonus_fact(league: League, row: Salary) -> Fact | None:
    now = league.contract(row.player)
    guess = next_bonus_guess(row, now)
    if row.status != "active" or row.unlikely_bonus is not None or guess is None:
        return None
    whose = f"{league.players[row.player].name}'s {row.season} unlikely bonuses"
    what, source = f"whether {whose} are what they are this season", "this season's pay"
    return Fact(_next_bonus_key(row.player), "M3", what, guess, source, links_in(now.source), None, whose)


def _whose(league: League, s: Salary) -> str:
    kind = "dead money" if s.status == "waived" else "salary"
    when = f"{s.season} " if s.season != league.season else ""
    return f"{league.players[s.player].name}'s {when}{kind}"


def _salary_is_right(league: League, s: Salary) -> str:
    claimed = ", and not $0 because another team claimed him" if s.can_be_claimed else ""
    return f"whether {_whose(league, s)} is right{claimed}"


def salary_doubt(league: League, s: Salary) -> Doubt:
    return Doubt("M2", _salary_is_right(league, s), missing=True)


def off_by(league: League, s: Salary) -> int | None:
    """The most an unconfirmed salary can be off, or None for one that could be any amount.

    Only this season's printed pay was tested well enough for a limit. The season is the one the data is from, because
    asking about a later day doesn't make later pay any surer. Until he clears waivers, what he is owed can be $0.
    """
    return None if s.can_be_claimed else printed_off_by(league, s)


def printed_off_by(league: League, s: Salary) -> int | None:
    """The same for what a source printed, if nobody claims him."""
    if s.checking not in SITES or s.just_changed or s.season != season_of(league.as_of):
        return None
    return max(OFF_BY_AT_LEAST, s.cap_hit * OFF_BY_PERCENT // 100)


def salary_ranges(league: League, s: Salary) -> tuple[Range, ...]:
    """How far his real pay could be from our number, up and down. Never less than a minimum that is only there because
    nobody has reported his pay."""
    if not salary_is_open(league, s):
        return ()
    if s.can_be_claimed:  # his top-up goes with him
        most = printed_off_by(league, s)
        up = 0 if s.guaranteed == UNLESS_CLAIMED else inf if most is None else most
        extra = s.min_top_up or 0
        return (Range(salary_doubt(league, s), down=s.cap_hit + extra, up=up, top_up=extra),)
    most = off_by(league, s)
    if most is None:
        return (Range(salary_doubt(league, s), down=0 if s.checking == MINIMUM else s.cap_hit, up=inf),)
    return (Range(salary_doubt(league, s), down=min(most, s.cap_hit), up=most),)


def ranges_on(league: League, team: str, but: Collection[str] = ()) -> tuple[Range, ...]:
    """The same for everyone the team pays this season. but is players whose contract to leave out. Money the team still
    owes one of them for an older deal stays in."""
    ours = (
        s
        for s in league.salaries
        if (s.team, s.season) == (team, league.season) and (s.player not in but or s.status == "waived")
    )
    return tuple(r for s in ours for r in salary_ranges(league, s))


def salary_facts(league: League, rows: Iterable[Salary]) -> list[Fact]:
    """The ones of these salaries that aren't confirmed. Several short deals with one team are one fact."""
    found: dict[tuple[str, ...], Fact] = {}
    for s in rows:
        if not salary_is_open(league, s):
            continue
        key, amount, most = salary_key(s), s.cap_hit, off_by(league, s)
        if key in found:
            amount += found[key].amount
            most = None if None in (most, found[key].off_by) else most + found[key].off_by
        what, links = _salary_is_right(league, s), links_in(s.source)
        found[key] = Fact(key, "M2", what, amount, s.checking, links, most, _whose(league, s))
    return list(found.values())


def _needs_the_end(league: League) -> str:
    """The rule that asks when a two-way deal ends: before the trade deadline only L19 does."""
    amounts = figures(league.season)
    return "L19" if amounts and league.day.isoformat() <= amounts["trade_deadline"] else "T10"


def facts_for(league: League, teams: Collection[str], players: Collection[str] = ()) -> list[Fact]:
    """Every such fact a move could rest on. players are the ones who change teams, whose later pay can matter too."""
    then = _next_season(league, teams, players)

    def matters(s: Salary) -> bool:
        ours = s.team in teams and s.season == league.season or s in then
        return ours or s.player in players and s.season > league.season and s.status != "waived"

    found = {fact.key: fact for fact in salary_facts(league, filter(matters, league.salaries))}

    def add(key: tuple[str, ...], rule: str, what: str, amount: int, source: str, links: str) -> None:
        if key in found:  # several bonuses
            amount += found[key].amount
        found[key] = Fact(key, rule, what, amount, source, links_in(links))

    for e in league.exceptions:
        if e.team in teams and e.season == league.season and e.unclear and exception_is_open(league, e):
            amount = 0 if e.status == "used up" else e.amount
            if amount is None:
                continue  # there is no figure to go by
            if e.kind == DISABLED:  # its size follows from the CBA. Only the grant is open, or if it's used
                can = "have nothing left of" if e.status == "used up" else "can use"
                what = f"that the {league.teams[e.team].name} {can} their injured player exception"
                key, links, why = _exception_key(e), links_in(e.source), e.unclear.rstrip(".")
                found[key] = Fact(key, "L15", what, None, _sites(e.source), links, why=why)
                continue
            about = f" ({e.detail})" if e.detail else ""
            what = f"how much is left of the {league.teams[e.team].name}' {e.kind} exception{about}"
            rule = "T3" if e.kind == "trade" else "T8"
            add(_exception_key(e), rule, what, amount, _sites(e.source), e.source)
    for b in league.bonuses:
        if b.player in players and b.season == league.season and not b.all_known and bonus_is_open(league, b.player):
            what = f"what the rest of {league.players[b.player].name}'s bonuses are for. By the ones that are "
            add(_bonus_key(b.player), "M9", what + "reported, they don't count", b.amount, _sites(b.source), b.source)
    ends = [
        two_way_end_fact(league, player, _needs_the_end(league))
        for player in sorted(players)
        if two_way_end_is_open(league, player)
    ]
    bonuses = [fact for row in then if (fact := _next_bonus_fact(league, row))]
    waits = [second_day_fact(league, player) for player in sorted(players) if second_day_is_open(league, player)]
    return [*found.values(), *ends, *waits, *bonuses]


def also_unconfirmed(facts: Collection[Fact], rests_on: Collection[Fact]) -> list[dict]:
    """The salaries an answer was tried with that can't change it, because they can only be so far off."""
    kept = [fact for fact in facts if fact.off_by is not None and fact not in rests_on]
    return [{"rule": fact.rule, "what": fact.whose, "figure": fact.plain()["figure"]} for fact in kept]


def taken_as_right(league: League, s: Salary) -> League:
    """The league with this salary taken as right too."""
    return replace(league, trusted=league.trusted | {salary_key(s)})


def trusting(league: League, facts: Collection[Fact]) -> League:
    return replace(league, trusted=frozenset(fact.key for fact in facts))
