"""Trading for a player the team itself traded away. Rule L13, by-law 4.05(b).

It can't get him back until the season is over, and the by-laws' season ends at the end of the day of the last Finals
game. A trade made after that day counts toward the next season. The days are in the figures for the season.
"""

from collections.abc import Collection, Sequence
from dataclasses import replace
from datetime import date, timedelta

from .assets import RIGHTS, WAIVED, TradedAway, TradeFacts
from .data import League, Salary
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
    his = league.draft_rights.get(player) or league.trade_facts.get(player, TradeFacts())
    away = his.traded_away_by
    found = next((one for one in away if one.team == team), None)
    until = found and _until(league, found, amounts)
    return (found, until) if found and until else None


def free_again(league: League, team: str, player: str, amounts: dict) -> Fact | None:
    """What has to be true for the team to be free to trade for him, when the by-law doesn't clearly say so."""
    found = _traded_away(league, team, player, amounts)
    if not found or not found[0].but:
        return None
    old, name = league.teams[team].name, league.players[player].name
    if player in league.draft_rights:
        what = f"that the {old} can trade for the draft rights to {name} again, which they traded away on "
        what += day_in_words(found[0].day)
        source = "Hoops Rumors. The by-law's own words can be read the other way, and we found no real case"
        links = (HOOPS_RUMORS,)
    elif found[0].but == RIGHTS:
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


def sent_his_rights(league: League, contract: Sequence[Salary], facts: TradeFacts) -> set[str]:
    """The team that sent his draft rights to the team he is on now. Nobody if he may have come some other way.

    The data doesn't say who got his rights in each trade. But the last trade is last, so whoever got them then is the
    team he first signed with. We take that to be the team he is on unless something here says he has moved since, or
    that he may have signed as a free agent because nobody had his rights any more. The daily job does too.
    """
    away, now = facts.traded_away_by, contract[0]
    if not away or any(one.but != RIGHTS for one in away):  # traded or waived since he signed
        return set()
    left_a_team = any(one.player == now.player for one in league.let_go)  # such as when a 10-day deal ran out
    # Rule M8: a draft pick his own team signs adds nothing for the tax. None is something we don't know.
    free_agents_top_up = now.status != "two-way" and now.min_top_up != 0
    # Rule T11: a free agent can't be traded before December 15. A draft pick waits 30 days, so an earlier day is his.
    december = date(int(league.season[:4]), 12, 15)
    free_agents_wait = "tradeable_from" in facts.unknown or (
        facts.wait_rule == "T11" and facts.tradeable_from >= december
    )
    claimed = facts.wait_rule == "T16"
    came_back = away[-1].team == now.team  # it can't have sent them to itself
    other_way = left_a_team or free_agents_top_up or free_agents_wait or claimed or came_back
    return set() if other_way else {away[-1].team}
