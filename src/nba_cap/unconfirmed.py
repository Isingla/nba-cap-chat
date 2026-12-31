"""Facts we have a number for that isn't confirmed. A move is worked out with those numbers taken as right, and again
with them open, and certainty.py compares the two. Which ones count as right is in the league itself, in `trusted`.

A pick whose owner is unclear isn't one of these. We have no best answer for it, so it stays "can't tell".
"""

from collections.abc import Collection
from dataclasses import dataclass, replace
from math import inf

from .assets import CapException, LetGo
from .data import League, Salary
from .facts import both_sides
from .judge import MINIMUM, site
from .matching import Doubt, Range


@dataclass(frozen=True)
class Fact:
    """key names it in League.trusted. amount is our number, or None for a fact without one. source says whose it is."""

    key: tuple[str, ...]
    rule: str
    what: str
    amount: int | None
    source: str
    links: tuple[str, ...]
    question: str | None = None  # an unclear rule, with both sides in rules.json

    def plain(self) -> dict:
        figure = {"amount": self.amount, "source": self.source, "links": list(self.links)}
        about = {"rule": self.rule, "what": self.what, "missing_fact": True, "link": None, "question": self.question}
        return about | {"figure": figure} | ({"both_sides": both_sides(self.question)} if self.question else {})


def links_in(source: str) -> tuple[str, ...]:
    return tuple(part for part in source.split() if site(part))


def _sites(source: str) -> str:
    return " and ".join(dict.fromkeys(map(site, links_in(source)))) or "our data"


def _salary_key(s: Salary) -> tuple[str, ...]:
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


def _exception_key(e: CapException) -> tuple[str, ...]:
    return "exception", e.team, e.kind, e.detail, str(e.expires), str(e.amount)


def _bonus_key(player: str) -> tuple[str, ...]:
    return "bonus", player


def salary_is_open(league: League, s: Salary) -> bool:
    return bool(s.checking) and s.cap_hit is not None and _salary_key(s) not in league.trusted


def exception_is_open(league: League, e: CapException) -> bool:
    """Is its amount in dispute, or not known at all?"""
    return e.amount is None or bool(e.unclear) and _exception_key(e) not in league.trusted


def exception_can_be_used(league: League, e: CapException) -> bool:
    """Not if it's used up, unless a source says some of it is left."""
    in_dispute = e.status == "used up" and bool(e.unclear) and exception_is_open(league, e)
    return e.status in ("available", "asked for") or in_dispute


def bonus_is_open(league: League, player: str) -> bool:
    return _bonus_key(player) not in league.trusted


def _salary_is_right(league: League, s: Salary) -> str:
    kind = "dead money" if s.status == "waived" else "salary"
    when = f"{s.season} " if s.season != league.season else ""
    return f"whether {league.players[s.player].name}'s {when}{kind} is right"


def salary_doubt(league: League, s: Salary) -> Doubt:
    return Doubt("M2", _salary_is_right(league, s), missing=True)


def salary_ranges(league: League, s: Salary) -> tuple[Range, ...]:
    """How far his real pay could be from our number. Nobody knows, so it's any amount, but never less than a minimum
    that is only there because nobody has reported his pay."""
    if not salary_is_open(league, s):
        return ()
    return (Range(salary_doubt(league, s), down=0 if s.checking == MINIMUM else s.cap_hit, up=inf),)


def ranges_on(league: League, team: str, but: Collection[str] = ()) -> tuple[Range, ...]:
    """The same for everyone the team pays this season. but is players to leave out."""
    ours = (s for s in league.salaries if (s.team, s.season) == (team, league.season) and s.player not in but)
    return tuple(r for s in ours for r in salary_ranges(league, s))


def facts_for(league: League, teams: Collection[str], players: Collection[str] = ()) -> list[Fact]:
    """Every such fact a move could rest on. players are the ones who change teams, whose later pay can matter too."""
    found: dict[tuple[str, ...], Fact] = {}

    def add(key: tuple[str, ...], rule: str, what: str, amount: int, source: str, links: str) -> None:
        amount += found[key].amount if key in found else 0  # several short deals with one team
        found[key] = Fact(key, rule, what, amount, source, links_in(links))

    for s in league.salaries:
        ours = s.team in teams and s.season == league.season
        moves = s.player in players and s.season > league.season and s.status != "waived"
        if (ours or moves) and salary_is_open(league, s):
            add(_salary_key(s), "M2", _salary_is_right(league, s), s.cap_hit, s.checking, s.source)
    for e in league.exceptions:
        if e.team in teams and e.season == league.season and e.unclear and exception_is_open(league, e):
            amount = 0 if e.status == "used up" else e.amount
            if amount is None:
                continue  # there is no figure to go by
            about = f" ({e.detail})" if e.detail else ""
            what = f"how much is left of the {league.teams[e.team].name}' {e.kind} exception{about}"
            rule = {"trade": "T3", "disabled player": "L15"}.get(e.kind, "T8")
            add(_exception_key(e), rule, what, amount, _sites(e.source), e.source)
    for b in league.bonuses:
        if b.player in players and b.season == league.season and not b.all_known and bonus_is_open(league, b.player):
            what = f"what the rest of {league.players[b.player].name}'s bonuses are for. By the ones that are "
            add(_bonus_key(b.player), "M9", what + "reported, they don't count", b.amount, _sites(b.source), b.source)
    return list(found.values())


def trusting(league: League, facts: Collection[Fact]) -> League:
    return replace(league, trusted=frozenset(fact.key for fact in facts))
