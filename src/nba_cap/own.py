"""What a team's rights to an unsigned player add when he signs. Rules S2, S3, S9 and S14.

His own team can go over the cap for him, for longer and with bigger raises. If he is restricted, another team can only
give him an offer sheet, which his own team can match.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from math import inf

from . import leans
from .assets import Hold
from .data import League
from .matching import Doubt
from .room import percent_of, shrunk

LONGER, BIGGER_RAISE = 5, 8  # rule S3: seasons, and percent of the first year's pay
LONG, RAISE = 4, 5  # rule S10: what everyone else can get
EARLY_PERCENT, NON_BIRD_PERCENT = 175, 120
FEWEST_EARLY = FEWEST_ON_A_SHEET = 2  # seasons, not counting an option
STEP_DOWN = "S3-step-down-while-restricted"  # our own call on an unclear rule, in rules/rules.json
MOST_YEARS_RESTRICTED = 4  # rule S14: nobody with more can be restricted
FEW_YEARS = 2  # rule S14: with this many years in the league or fewer, an offer sheet has a limit of its own


@dataclass(frozen=True)
class Standing:
    """What a team is to a free agent. hold is its own rights to him, and restricted_by another team's right to match.

    maybe is when nobody has said which players the team holds, and no other team is known to hold him.
    """

    hold: Hold | None = None
    restricted_by: Hold | None = None
    maybe: bool = False

    @property
    def rights(self) -> str | None:
        return self.hold.rights if self.hold else None

    @property
    def unknown(self) -> bool:
        return self.maybe or (self.hold is not None and self.hold.rights is None and not self.drafted)

    @property
    def drafted(self) -> bool:
        """An unsigned first-round pick, whose first deal the rookie scale sets (M6)."""
        return self.hold is not None and self.hold.kind == "first-round pick"

    @property
    def most_seasons(self) -> int:
        return LONGER if self.unknown or self.rights == "full bird" else LONG

    @property
    def most_raise(self) -> int:
        """Rules S3 and S10. After a turned-down rookie option it is 8% whatever his rights are (VII 6(n)(3))."""
        bigger = self.unknown or self.rights in ("full bird", "early bird") or self.most_pay is not None
        return BIGGER_RAISE if bigger else RAISE

    @property
    def most_pay(self) -> int | None:
        """Rule S3: a team that turned down his rookie option can't pay him more than that option, in any way."""
        return self.hold.declined_rookie_option if self.hold else None


@dataclass(frozen=True)
class BirdWay:
    """One way to use the rights. most is the most they allow in his first season."""

    rights: str | None
    most: float
    longest: int = LONG
    shortest: int = 1
    most_raise: int = RAISE
    steps_down: bool = False
    shrunk: bool = False
    doubts: tuple[Doubt, ...] = ()


def hold_on(league: League, player: str) -> Hold | None:
    return next((h for h in league.holds if h.player == player and h.season == league.season and h.kind), None)


def standing(league: League, team: str, player: str) -> Standing:
    hold = hold_on(league, player)
    if hold and hold.team == team:
        return Standing(hold=hold)
    if hold:
        return Standing(restricted_by=hold if hold.offer else None)
    if (free := league.free_agents.get(player)) and free.off_two_way:
        return Standing()  # rule S18: none to use while his two-way deal runs
    return Standing(maybe=not any(h.team == team and h.season == league.season for h in league.holds))


def last_pay(hold: Hold | None, pay_last_season: int | None) -> int | None:
    """What he was paid last season, for 105% of it. Someone held at the minimum was never near his maximum."""
    if pay_last_season is None and hold:
        return 0 if hold.kind in ("minimum", "two-way") else hold.pay
    return pay_last_season


def bird_ways(
    league: League,
    own: Standing,
    team: str,
    player: str,
    years: int,
    unlikely: int,
    most: int,
    amounts: dict,
    matching: bool = False,
) -> list[BirdWay]:
    """Rule S3: how the team could use its rights. most is his maximum. Rights don't shrink for matching (S12)."""
    name, club, hold = league.players[player].name, league.teams[team].name, own.hold
    if own.maybe:
        doubt = Doubt("S2", f"whether the {club} still have {name}'s rights", missing=True)
        return [BirdWay(None, inf, LONGER, 1, BIGGER_RAISE, doubts=(doubt,))]
    if not hold:
        return []
    if own.drafted:
        return [BirdWay(None, inf, doubts=(rookie_scale(league, team, player),))]
    found = []

    def add(rights: str | None, amount: float, **about) -> None:
        amount = min(amount, most, inf if own.most_pay is None else own.most_pay)
        left = amount if matching else shrunk(int(amount), int(amount), league.day, amounts)
        about.setdefault("most_raise", own.most_raise if own.most_pay is not None else RAISE)
        found.append(BirdWay(rights, left, shrunk=left != amount, **about))

    def from_pay(rights: str, percent: int, for_all: int, **about) -> None:
        """A percent of his last pay, or an amount that anyone with those rights can get if that's more."""
        if hold.kind in ("minimum", "two-way"):
            return add(rights, for_all, **about)
        if hold.pay is None:
            add(rights, for_all, **about)
            doubt = Doubt("S3", f"what {name} was paid last season", missing=True)
            return add(rights, inf, **about | {"doubts": (*about.get("doubts", ()), doubt)})
        if unlikely and percent_of(hold.pay, percent) > for_all:
            # His old bonuses can only be raised by the same percent, each on its own.
            doubt = Doubt("S3", f"which bonuses {name} had last season, which limit his new ones", missing=True)
            add(rights, for_all, **about)
            about |= {"doubts": (*about.get("doubts", ()), doubt)}
        return add(rights, max(percent_of(hold.pay, percent), for_all), **about)

    if hold.rights == "full bird":
        add("full bird", most, longest=LONGER, most_raise=BIGGER_RAISE)
        return found
    early = hold.rights == "early bird"
    if early:
        about = {"shortest": FEWEST_EARLY, "most_raise": BIGGER_RAISE}
        from_pay("early bird", EARLY_PERCENT, amounts["early_bird"], **about)
    scale = amounts["full_minimum_by_years"]
    for_all = max(percent_of(scale[min(years, len(scale) - 1)], NON_BIRD_PERCENT), hold.offer or 0)
    what = f"whether {name} is a restricted free agent, whose one-year offer the {club} could always pay"
    maybe_restricted, unsure = Doubt("S3", what, missing=True), ()
    if early and hold.offer != 0:
        our_call = leans.settled(league, STEP_DOWN)
        if our_call == leans.NOT_LEGAL and hold.offer:
            return found
        if our_call == leans.NOT_LEGAL:
            unsure = (maybe_restricted,)
        elif not our_call:
            what = f"whether a team can step down from early Bird rights to {name} while he is a restricted free agent"
            unsure = (Doubt("S3", what, missing=True, question=STEP_DOWN),)
    from_pay("non-bird", NON_BIRD_PERCENT, for_all, steps_down=early, doubts=unsure)
    if hold.offer is None:
        add("non-bird", inf, steps_down=early, doubts=tuple(dict.fromkeys((*unsure, maybe_restricted))))
    if hold.rights is None:
        doubt = Doubt("S2", f"which Bird rights the {club} have to {name}", missing=True)
        add(None, most, longest=LONGER, most_raise=BIGGER_RAISE, doubts=(doubt,))
    return found


def rookie_scale(league: League, team: str, player: str) -> Doubt:
    who, club = league.players[player].name, league.teams[team].name
    return Doubt(
        "M6", f"the {club} still have {who}'s draft rights, so the rookie scale sets his deal. We don't check it yet"
    )


def most_on_a_sheet(years: int, amounts: dict) -> float:
    return amounts["full_mid_level"] if years <= FEW_YEARS else inf


def sheet_checks(
    league: League, hold: Hold, years: int | None, pays: int, sure_seasons: int, amounts: dict
) -> tuple[list[dict], list[Doubt]]:
    """Rule S14: what an offer sheet has to be, whoever makes it. years is None when we don't know."""
    checks, doubts, name = [], [], league.players[hold.player].name

    def broken(why: str, limit: int, by: int | None = None) -> None:
        checks.append({"about": "deal", "result": "broken", "rule": "S14", "why": why, "limit": limit, "by": by})

    if sure_seasons < FEWEST_ON_A_SHEET:
        broken("offer sheet too short", FEWEST_ON_A_SHEET, FEWEST_ON_A_SHEET - sure_seasons)
    elif sure_seasons == FEWEST_ON_A_SHEET and hold.kind == "rookie deal":
        what = f"whether his old team also offered {name} the maximum. Then an offer sheet needs three seasons"
        doubts.append(Doubt("S14", what, missing=True))
    if pays > (most := amounts["full_mid_level"]):
        if years is None:
            doubts.append(Doubt("S14", f"how long {name} has been in the league, which can limit an offer sheet", True))
        elif pays > most_on_a_sheet(years, amounts):
            broken("offer sheet too big", most, pays - most)
    return checks, doubts


def could_be_restricted(league: League, team: str, player: str, years: int | None) -> bool:
    """Whether a team we have no list of unsigned players for might have the right to match an offer to him.

    Rule S14: only a player with three years or fewer, or who just finished a rookie deal, which is four, can be
    restricted. Nobody can match for a player who was let go this season.
    """
    free = league.free_agents.get(player)
    if hold_on(league, player) or (free and (free.waived or free.off_two_way)) or (years or 0) > MOST_YEARS_RESTRICTED:
        return False
    return bool(set(league.teams) - {team} - {h.team for h in league.holds if h.season == league.season})


def if_restricted(
    league: League, player: str, years: int | None, pays: int, sure_seasons: int, amounts: dict
) -> list[Doubt]:
    """A doubt if this couldn't be an offer sheet, or might not. One that could is fine, restricted or not."""
    is_he = f"whether {league.players[player].name} is a restricted free agent"
    if sure_seasons < FEWEST_ON_A_SHEET or pays > most_on_a_sheet(years or 0, amounts):
        return [Doubt("S14", f"{is_he}. Then this couldn't be an offer sheet", missing=True)]
    if sure_seasons == FEWEST_ON_A_SHEET and years in (None, MOST_YEARS_RESTRICTED):  # he may have had a rookie deal
        what = f"{is_he}, and if his old team also offered him the maximum. Then an offer sheet needs three seasons"
        return [Doubt("S14", what, missing=True)]
    return []


def match_by(day: date, amounts: dict) -> dict[str, str]:
    """Rule S14: the last day to match, always until 11:59 p.m. ET, by when his old team gets the offer sheet."""
    freeze_ends = date.fromisoformat(amounts["moratorium_ends"])
    if day < freeze_ends:
        return {"in the freeze": (freeze_ends + timedelta(days=1)).isoformat()}
    return {when: (day + timedelta(days=n)).isoformat() for when, n in (("before noon", 1), ("from noon", 2))}


def can_match(results: Sequence[str]) -> str:
    return "yes" if "works" in results else "not sure" if "unclear" in results else "no"
