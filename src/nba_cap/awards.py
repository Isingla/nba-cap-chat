"""When a player's awards lift his maximum salary. Rule S9, CBA II 7(a).

After four years in the league his own team can go to 30% of the cap instead of 25%, on a deal of at least four seasons
without an option. After eight or nine it's 35% instead of 30%, on exactly five seasons, if he never changed teams or
only by trade in his first four seasons. Either way it takes one MVP in the last three seasons, or an All-NBA team or
Defensive Player of the Year last season or in two of the last three. The season being played never counts.
"""

from collections import Counter
from dataclasses import dataclass

from .assets import AWARDS, MVP, Award
from .data import League
from .facts import seasons_before
from .matching import Doubt
from .own import LONGER, Standing, hold_on

LOOKS_BACK = 3  # seasons
NEXT_LEVEL = {4: "7", 8: "10", 9: "10"}  # his years in the league, and the years whose maximum he could get
FEWEST_AFTER_FOUR = 4  # seasons, not counting an option (II 7(g))


@dataclass(frozen=True)
class Higher:
    """A maximum that awards could give him. given is the awards it rests on, as far as we know them. doubts is what
    we'd need to know, and because is why he can't get it although his awards are good enough."""

    most: int
    given: tuple[Award, ...] = ()
    doubts: tuple[Doubt, ...] = ()
    because: str | None = None

    def plain(self) -> list[dict]:
        return [{"season": one.season, "award": one.award} for one in self.given]


def higher_maximum(
    league: League, own: Standing, player: str, years: int, seasons: int, sure_seasons: int, amounts: dict
) -> Higher | None:
    """What his awards could do for a deal like this. None if they aren't good enough, or nothing could come of it."""
    if years not in NEXT_LEVEL:
        return None
    most, name = amounts["maximum_by_years"][NEXT_LEVEL[years]], league.players[player].name
    given, doubts = _good_enough(league, player, years, name)
    if given is None:
        return None
    unheld = hold_on(league, player) is None  # his last team may have given up its rights, or waived him
    because = _ruled_out(league, own, years, seasons, sure_seasons, player, unheld)
    if because:
        return None if doubts else Higher(most, given, because=because)
    if years == 4 and unheld and not own.maybe:
        # Only his last team can pay it. The CBA's definition (I 1(ww)) seems to keep that so for a team that gave up
        # its rights to him, which then needs cap room, but not for one that waived him. Nobody else says it.
        what = f"whether this is the team {name} had his last deal with, and whether it can still pay him the higher "
        doubts = (*doubts, Doubt("S9", what + "maximum without rights to him", missing=True))
    if years > 4 and not (league.team_changes or {}).get(player):
        what = f"whether {name} only ever changed teams by trade, in his first four seasons. His awards only raise his "
        doubts = (*doubts, Doubt("S9", what + "maximum if he did, or if he never changed teams", missing=True))
    return Higher(most, given, doubts)


def _ruled_out(
    league: League, own: Standing, years: int, seasons: int, sure_seasons: int, player: str, unheld: bool
) -> str | None:
    if not own.hold and not own.maybe and not (years == 4 and unheld):
        return "not his own team"
    if years == 4:
        return "needs four seasons" if sure_seasons < FEWEST_AFTER_FOUR else None
    if (league.team_changes or {}).get(player) is False:
        return "changed teams"
    return "needs five seasons" if seasons != LONGER or own.most_seasons != LONGER else None


def _good_enough(
    league: League, player: str, years: int, name: str
) -> tuple[tuple[Award, ...] | None, tuple[Doubt, ...]]:
    """The awards that are enough, or None if he surely doesn't have them, and what we don't know about that.

    A player with four years is judged on the July 1 after his fourth season and everyone else on the day he signs.
    Nobody can sign between the end of a season and July 1, so both look at the same three seasons.
    """
    seasons = seasons_before(league.season, LOOKS_BACK)
    if league.awards is None:
        what = f"whether {name} was All-NBA, MVP or Defensive Player of the Year recently enough for a higher maximum"
        return (), (Doubt("S9", what, missing=True),)
    his = [one for season in seasons for one in league.awards if (one.player, one.season) == (player, season)]
    if enough := _enough(his, seasons):
        return enough, ()
    count = Counter((one.season, one.award) for one in league.awards)
    missing = [
        Award(season, award, player)
        for season in seasons
        for award, winners in AWARDS.items()
        if count[season, award] < winners
    ]
    if _enough([*his, *missing], seasons):
        open_ = sorted({one.season for one in missing})
        what = f"who won every award for {' and '.join(open_)}, which could raise {name}'s maximum"
        return tuple(his), (Doubt("S9", what, missing=True),)
    free = league.free_agents.get(player)
    if years == 4 and his and free and not free.pay_last_season:  # empty can mean he had no regular deal
        what = f"whether {name} sat out last season. His awards are then judged as of the July 1 after his fourth one"
        return tuple(his), (Doubt("S9", what, missing=True),)
    return None, ()


def _enough(his: list[Award], seasons: list[str]) -> tuple[Award, ...]:
    """The awards that do it, the fewest we can name, or none. seasons has last season first."""
    if mvp := next((one for one in his if one.award == MVP), None):
        return (mvp,)
    by_season = {season: next((one for one in his if one.season == season), None) for season in seasons}
    won = [one for one in by_season.values() if one]
    if by_season[seasons[0]]:
        return (won[0],)
    return tuple(won[:2]) if len(won) >= 2 else ()
