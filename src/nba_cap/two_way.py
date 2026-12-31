"""A team moving its own two-way player to a regular deal (rule S18).

It's checked like signing a free agent, so here he is put on the list of players who can be signed. What differs is
that only his own team can do it, and that for one kind of deal it doesn't need his yes.
"""

from dataclasses import replace

from .assets import FreeAgent
from .data import League, Salary
from .dates import trade_facts_of


def deal(league: League, player: str) -> Salary | None:
    """His two-way deal, if he is on one."""
    now = league.contract(player)
    return now if now and now.status == "two-way" else None


def elsewhere(league: League, team: str, player: str) -> str | None:
    """The team he is on a two-way deal with, if it's another one."""
    his = deal(league, player)
    return his.team if his and his.team != team else None


def ready(league: League, team: str, player: str) -> League:
    """The league with this team's own two-way player off that deal and free to sign. Anyone else: the league as it is.

    Signing him ends the two-way deal by itself, without waivers (CBA II 11(g)(ii)).
    """
    his, facts = deal(league, player), trade_facts_of(league, player)
    if not his or his.team != team:
        return league
    free = FreeAgent(
        player=player,
        years=facts.years,
        years_by=facts.years_by,
        pay_last_season=facts.pay_last_season,
        unknown=frozenset(),
        off_two_way=True,
        signed_as_free_agent=facts.two_way_free_agent,
    )
    kept = tuple(s for s in league.salaries if s.player != player or s.status != "two-way")
    return replace(league, salaries=kept, free_agents=league.free_agents | {player: free})


def route(league: League, player: str, move: dict) -> dict:
    """Which of the two ways this deal is: "option" if the team can do it alone, "new deal" if he has to agree, or "not
    known" if we don't know when his two-way deal ends. The option is a minimum deal for exactly what is left of it.

    one_source is whose word that end is, while only one source has it and the answer rests on it.
    """
    facts, new = trade_facts_of(league, player), move["deal"]
    about = {"rule": "S18", "ends": facts.two_way_ends, "one_source": None}
    if not new["at_minimum"] or new["option"] or new["seasons"] > 2:  # a two-way deal never covers more than two
        return about | {"how": "new deal"}
    about |= {"one_source": facts.two_way_ends_by or None}
    if not facts.two_way_ends:
        return about | {"how": "not known"}
    left = 1 if facts.two_way_ends == league.season else 2
    return about | {"how": "option" if new["seasons"] == left else "new deal"}
