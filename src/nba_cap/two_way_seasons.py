"""At most three seasons on two-way deals with one team. Rule L19, CBA II 11(e)(iii).

A trade or a claim can't bring a team a player whose two-way deal would make a fourth season with it. Any part of a
season counts as one. new_deal is the same for a two-way deal he would sign (two_way_deals.py).
"""

from collections.abc import Collection

from .assets import TwoWaySeason
from .data import League
from .facts import season_after
from .matching import Doubt
from .unconfirmed import Fact, links_in, two_way_end, two_way_end_fact, two_way_end_is_open

MOST = 3


def _on_a_two_way(league: League, player: str) -> bool:
    now = league.contract(player)
    if not now and player in league.on_waivers:
        now = league.on_waivers[player].contract[0]
    return bool(now) and now.status == "two-way"


def _seasons(league: League, team: str, player: str) -> tuple[set[str], dict[str, Fact]]:
    """The seasons that would count for sure, and what each of the others rests on. An end we don't know adds none."""
    had = [one for one in league.two_way_seasons if (one.player, one.team) == (player, team)]
    sure = {league.season, *(one.season for one in had if not one.going_by)}
    likely = {one.season: _season_fact(league, one) for one in had if one.season not in sure}
    ends, by = two_way_end(league, player)
    if ends and ends > league.season:
        if by:
            likely[ends] = two_way_end_fact(league, player, "L19")
        else:
            sure.add(ends)
    return sure, likely


def _season_fact(league: League, one: TwoWaySeason) -> Fact:
    what = f"that {league.players[one.player].name} was on a two-way deal with the {league.teams[one.team].name} in "
    key = "two-way season", one.player, one.team, one.season
    return Fact(key, "L19", what + one.season, None, one.going_by, links_in(one.source))


def only_if_it_ends(league: League, team: str, player: str) -> Fact | None:
    """The one source that says his deal ends this season, if one more season would be too many."""
    ends, by = two_way_end(league, player)
    if not by or ends != league.season or not _on_a_two_way(league, player):
        return None
    sure, likely = _seasons(league, team, player)
    return two_way_end_fact(league, player, "L19") if len(sure) + len(likely) == MOST else None


def new_deal(league: League, team: str, player: str, seasons: Collection[str]) -> dict | None:
    """The broken check if a new two-way deal for these seasons would make a fourth with this team."""
    had = [one for one in league.two_way_seasons if (one.player, one.team) == (player, team)]
    sure = {*seasons, *(one.season for one in had if not one.going_by)}
    likely = {one.season: _season_fact(league, one) for one in had if one.season not in sure}
    return _too_many(league, team, player, sure, likely) if len(sure) + len(likely) > MOST else None


def _too_many(league: League, team: str, player: str, sure: set[str], likely: dict[str, Fact]) -> dict:
    rests_on = [] if len(sure) > MOST else [likely[season] for season in sorted(likely)]
    check = {"rule": "L19", "about": "date", "why": "too many two-way seasons", "first_day": None}
    check |= {"result": "likely broken" if rests_on else "broken", "rests_on": [fact.plain() for fact in rests_on]}
    check |= {"seasons": sorted(sure | set(likely)), "player": player}
    return check | {"name": league.players[player].name, "by": league.teams[team].name}


def ban(league: League, team: str, player: str) -> dict | Doubt | None:
    """The broken check, a doubt, or None if this rule doesn't stop the team from getting him."""
    if not _on_a_two_way(league, player):
        return None
    sure, likely = _seasons(league, team, player)
    if len(sure) > MOST or len(sure) + len(likely) > MOST:
        return _too_many(league, team, player, sure, likely)
    if fact := only_if_it_ends(league, team, player):
        return Doubt("L19", fact.what, missing=True) if two_way_end_is_open(league, player) else None
    if not two_way_end(league, player)[0] and len(sure) + len(likely) == MOST:
        seasons = sorted(sure | set(likely))
        what = f"whether {league.players[player].name}'s two-way deal also covers {season_after(league.season)}. "
        what += f"{', '.join(seasons[:-1])} and {seasons[-1]} already make {MOST} seasons on two-way deals with the "
        return Doubt("L19", what + f"{league.teams[team].name}, and that is the most", missing=True)
    return None
