"""Trading for a player the team itself traded away. Rule L13, by-law 4.05(b).

It can't get him back until the season is over, and the by-laws' season ends at the end of the day of the last Finals
game. A trade made after that day counts toward the next season. The days are in the figures for the season.
"""

from collections.abc import Collection, Sequence
from dataclasses import replace
from datetime import date, timedelta

from .assets import RIGHTS, WAIVED, TradedAway, TradeFacts
from .data import League
from .facts import day_in_words
from .matching import Doubt
from .unconfirmed import Fact

THIS, NEXT = "this season", "next season"  # whose last Finals game the team has to wait for
HOOPS_RUMORS = "https://www.hoopsrumors.com/2020/01/players-who-cant-be-traded-to-specific-teams-this-season.html"
CBAGUIDE = "https://cbaguide.com/transactions/trades/traderules/"


def _day(amounts: dict, name: str) -> date | None:
    return date.fromisoformat(amounts[name]) if amounts.get(name) else None


def _until(league: League, away: TradedAway, amounts: dict) -> str | None:
    """Whose last Finals game that trade makes the team wait for on this day. None if the wait is over."""
    before, over = date.fromisoformat(amounts["last_finals_ended"]), _day(amounts, "finals_ended")
    if away.day and away.day <= before:
        return None
    if not over or league.day <= over:
        return THIS
    return NEXT if away.day and away.day > over else None


def _traded_away(league: League, team: str, player: str, amounts: dict) -> tuple[TradedAway, str] | None:
    away = league.trade_facts.get(player, TradeFacts()).traded_away_by
    found = next((one for one in away if one.team == team), None)
    until = found and _until(league, found, amounts)
    return (found, until) if found and until else None


def free_again(league: League, team: str, player: str, amounts: dict) -> Fact | None:
    """What has to be true for the team to be free to trade for him, when the by-law doesn't clearly say so."""
    found = _traded_away(league, team, player, amounts)
    if not found or not found[0].but:
        return None
    old, name = league.teams[team].name, league.players[player].name
    if found[0].but == RIGHTS:
        what = f"that the {old} can trade for {name}, because they only traded his draft rights, before he signed"
        source, links = "Hoops Rumors. The by-law doesn't say it", (HOOPS_RUMORS,)
    else:
        what = f"that the {old} can trade for {name} again, because a team he went to later waived him"
        source, links = "Hoops Rumors and cbaguide. The by-law doesn't clearly say it", (HOOPS_RUMORS, CBAGUIDE)
    return Fact(("trade back", team, player), "L13", what, None, source, links)


def ban(league: League, team: str, player: str, amounts: dict) -> dict | Doubt | None:
    """The broken check, a doubt, or None if this rule doesn't stop the team from trading for him."""
    found = _traded_away(league, team, player, amounts)
    if not found:
        return None
    away, until = found
    if fact := free_again(league, team, player, amounts):
        return None if fact.key in league.trusted else Doubt("L13", fact.what, missing=True)
    old, name, over = league.teams[team].name, league.players[player].name, _day(amounts, "finals_ended")
    if not over and league.day >= date.fromisoformat(amounts["finals_not_over_before"]):
        when = f"on {day_in_words(away.day)}" if away.day else "earlier this season"
        what = f"whether the season's last Finals game has been played. The {old} traded {name} away {when}, and can't "
        return Doubt("L13", what + "get him back until the day after it", missing=True)
    first = (over + timedelta(days=1)).isoformat() if over and until == THIS else None
    check = {"rule": "L13", "about": "trade date", "result": "broken", "why": "traded him away", "until": until}
    check |= {"player": player, "name": name, "by": old, "first_day": first}
    return check | {"traded_on": away.day.isoformat() if away.day else None}


def traded_away(away: Sequence[TradedAway], team: str, day: date) -> tuple[TradedAway, ...]:
    """Rule L13: the teams that traded him away, the last one last, once this team has traded him too."""
    return (*(one for one in away if one.team != team), TradedAway(team, day))


def after_waiver(away: Sequence[TradedAway], senders: Collection[str]) -> tuple[TradedAway, ...]:
    """The same once he has been waived. senders are the teams that sent him to the one that waived him. They are free
    to trade for him (by-law 4.05(b)). For the others the by-law isn't clear, so they are marked."""
    return tuple(replace(one, but=WAIVED) for one in away if one.but == WAIVED or one.team not in senders)
