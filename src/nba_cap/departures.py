"""What a player's contract guaranteed when a team waived him or traded him away. Rule L14 asks that of each team that
wants to give him a two-way deal later in the season, so it's noted at every waiver and trade."""

from collections.abc import Iterator, Sequence
from dataclasses import replace
from math import inf

from .assets import WAIVED, Departure
from .bonuses import bonuses_in
from .data import League, Salary
from .dead_money import guaranteed_in_writing
from .facts import figures
from .unconfirmed import salary_ranges


def leaving(league: League, contract: Sequence[Salary], how: str) -> Departure:
    """The note of it. contract is his rows just before it, this season's first. What a two-way deal guarantees is
    never printed."""
    now = contract[0]
    about = Departure(now.team, now.player, league.day, how, two_way=now.status == "two-way")
    if about.two_way or not (amounts := figures(league.season)):
        return about
    league = replace(league, trusted=frozenset())  # a guess that is being tried can't make it sure
    guessed = {season for player, season in league.taken_as_guaranteed if player == now.player}
    (surely, _), (least, most), (_, could_be) = (
        guaranteed_in_writing(rows, league.day, league.as_of, amounts, guessed)
        for rows in _as_far_off_as_it_can_be(league, contract)
    )
    if surely == could_be:
        return replace(about, guaranteed=int(least))
    limits = {"at_least": int(surely), "at_most": None if could_be == inf else int(could_be)}
    if least != most:
        return replace(about, **limits)
    sources = dict.fromkeys(row.checking for row in contract if salary_ranges(league, row))
    return replace(about, guaranteed=int(least), going_by=" and ".join(sources), **limits)


def with_departure(league: League, contract: Sequence[Salary], how: str) -> League:
    """The league with that noted. Data without the file stays without it."""
    if league.departures is None:
        return league
    return replace(league, departures=(*league.departures, leaving(league, contract, how)))


def claimed(league: League, player: str, team: str) -> League:
    """The same once a team has claimed him. His last waiver is the one that counts."""
    if league.departures is None:
        return league
    his = [one for one in league.departures if one.player == player and one.how == WAIVED]
    if not his:
        return league
    last = max(his, key=lambda one: one.day)
    return replace(
        league,
        departures=tuple(replace(one, claimed_by=team) if one is last else one for one in league.departures),
    )


def as_cells(one: Departure) -> dict[str, str | int]:
    """Its row in departures.csv, without the source."""
    unsettled = one.going_by or one.at_least or one.at_most is not None
    cells = {"team": one.team, "player_id": one.player, "day": one.day.isoformat(), "how": one.how}
    cells |= {"claimed_by": one.claimed_by or "", "two_way": "yes" if one.two_way else "no"}
    cells |= {"guaranteed": "" if one.guaranteed is None else one.guaranteed}
    cells |= {"at_least": one.at_least if unsettled else "", "at_most": "" if one.at_most is None else one.at_most}
    return cells | {"going_by": one.going_by}


def to_ask(league: League, one: Departure) -> str | None:
    """What a person has to look up, if the answer about a two-way deal depends on it."""
    low, high = figures(league.season)["two_way_guarantee_limit"]
    sure = one.guarantee
    if one.two_way or sure.most <= low or sure.surely > high:
        return None
    asked = f"How much {league.players[one.player].name}'s contract guaranteed when the {league.teams[one.team].name} "
    asked += f"{'waived him' if one.how == WAIVED else 'traded him away'}. "
    if one.guaranteed is not None:
        return asked + f"departures.csv only has it from {one.going_by} (rule L14)"
    return asked + "Until departures.csv says so, we can't tell if they can give him a two-way deal (rule L14)"


def _as_far_off_as_it_can_be(league: League, contract: Sequence[Salary]) -> Iterator[list[Salary]]:
    """The contract with every unconfirmed season as low as it could be, as we have it, and as high. Bonuses he could
    earn aren't guaranteed, so they are left out."""

    def with_pay(row: Salary, sign: int) -> Salary:
        off = sum(r.up if sign > 0 else -r.down for r in salary_ranges(league, row)) if sign else 0
        unknown = row.cap_hit is None or off == inf
        return replace(row, cap_hit=None if unknown else max(row.cap_hit + off - bonuses_in(league, row), 0))

    for sign in (-1, 0, 1):
        yield [with_pay(row, sign) for row in contract]
