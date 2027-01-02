"""A player's option that is picked up or turned down as part of a trade (Article VII 7(d)(4)). Rules T10 and T20.

`apply` gives the league as it is with the options decided that way, so every other rule sees an ordinary contract.
"""

from collections.abc import Sequence
from dataclasses import replace

from .data import League, Salary
from .dates import IN_TRADE, LAST_DAY, after_season, deadline, kind, open_option, option_day, ran_out, trade_facts_of
from .facts import day_in_words, season_after
from .parcels import PICKED_UP, TURNED_DOWN, Deal
from .unconfirmed import Fact, links_in, settled_by_the_cba

QUESTION = "T10-option-in-trade"
RESTRICTED_BY = 6, 25  # Article XII 4: before this day if turning it down would make him a restricted free agent


def problem_with(league: League, player: str, how: str) -> str | None:
    """Why a trade can't pick up or turn down this player's option, or None. Doing again what's done is no problem."""
    if open_option(league, player):
        return None
    later = [s for s in league.salaries if s.player == player and s.season > league.season and s.status != "waived"]
    if any(s.season == season_after(league.season) and s.option for s in later):
        return "already had his option picked up, so it can't be turned down" if how == TURNED_DOWN else None
    if any(s.option for s in later):
        return f"has no option on {season_after(league.season)}. We only check a trade that uses next season's option"
    return "has no option in our data"


def _guess_key(player: str) -> tuple[str, ...]:
    return "option pay", player


def _reported(row: Salary) -> bool:
    """Do we know how much of the option year is guaranteed once the option is picked up?

    A plain "no" on a team's option can only mean that nothing is owed until then, so it doesn't settle it.
    """
    if row.guaranteed.startswith("not reported") or not row.guaranteed:
        return False
    return kind(row) == "player option" or row.guaranteed != "no"


def _can_guess(league: League, row: Salary, amounts: dict) -> bool:
    """Article XII 1(v) and 2(a)(v): as much of an option year is guaranteed as of the season before it.

    A deal from the second-round pick exception doesn't have to follow that. Those pay the minimum by then (VII 6(k)).
    A salary that was only guaranteed from some day doesn't count, because that condition could carry over too.
    """
    before = [s for s in league.salaries if s.player == row.player and s.season < row.season and s.status != "waived"]
    last = max(before, key=lambda s: s.season)
    if last.cap_hit is None or last.cap_hit <= amounts["highest_minimum"]:
        return False
    return last.guaranteed.startswith("yes")


def _may_be_third_rookie_season(league: League, row: Salary) -> bool:
    """Could this option be for the third season of a first-round pick's first deal? We can rule that out for a player's
    own option, and for someone with two full seasons behind him or more. Years that only one source has don't do."""
    facts = trade_facts_of(league, row.player)
    return kind(row) == "team option" and (facts.years is None or bool(facts.years_by) or facts.years < 2)


def apply(league: League, deal: Deal, amounts: dict) -> League:
    decided = {}
    for player, how in deal.options:
        row = open_option(league, player)
        if row and not ran_out(league, player):
            decided[player] = row, how
    if not decided:
        return league
    rows = []
    for salary in league.salaries:
        row, how = decided.get(salary.player, (None, None))
        if row is None or salary.status == "waived" or salary.season < row.season:
            rows.append(salary)
        elif how == TURNED_DOWN:
            continue
        elif salary == row:
            sure = salary.guaranteed
            if not _reported(row):
                known = _can_guess(league, row, amounts) and _guess_key(row.player) in league.trusted
                sure = "yes" if known else "not reported"
            rows.append(replace(salary, option=kind(row) + IN_TRADE, guaranteed=sure))
        else:
            rows.append(salary)
    return replace(league, salaries=tuple(rows))


def settle(before: League, after: League) -> League:
    """The league once the trade is done. A guess about what is guaranteed doesn't stay in it."""
    rows = []
    for salary in after.salaries:
        if salary.option.endswith(IN_TRADE):
            was = open_option(before, salary.player)
            sure = was.guaranteed if _reported(was) else "not reported"
            salary = replace(salary, option=f"{kind(salary)}, picked up", guaranteed=sure)
        rows.append(salary)
    return replace(after, salaries=tuple(rows))


def _in_trade(league: League, player: str) -> Salary | None:
    return next((s for s in league.salaries if s.player == player and s.option.endswith(IN_TRADE)), None)


def facts(league: League, deal: Deal, amounts: dict) -> list[Fact]:
    """What a trade with an option picked up in it rests on. The CBA says outright how much of an option year is
    guaranteed (rule T20), but not for the third season of a rookie scale deal: there it only asks for 80% of the scale
    (Article VIII 1)."""
    found = []
    for player, how in deal.options:
        row, name = open_option(league, player), league.players[player].name
        if how != PICKED_UP or not row or ran_out(league, player):
            continue
        if after_season(league.day, amounts):
            what = f"that {name}'s option can be picked up as part of the trade at this time of year"
            found.append(Fact(("option in trade", player), "T10", what, None, "", (), question=QUESTION))
        if not _reported(row) and _can_guess(league, row, amounts):
            if not _may_be_third_rookie_season(league, row):
                found.append(settled_by_the_cba(_guess_key(player), "T20-option-year"))
                continue
            what = (
                f"that all of {name}'s {row.season} pay is guaranteed once the option is picked up, as this season's is"
            )
            source = (
                "our reading of the CBA's rule for option years (Article XII). In the third season of a first-round "
            )
            source += "pick's first deal it only asks for 80% of the rookie scale (Article VIII 1)"
            links = links_in("https://atlhawksfanatic.github.io/NBA-CBA/option-clauses.html")
            found.append(Fact(_guess_key(player), "T20", what, None, source, links))
    return found


def checks(league: League, sent: Sequence[Salary], amounts: dict) -> list[dict]:
    """Rule T10 for each option this trade picks up. league is what `apply` gave."""
    found = []
    for salary in sent:
        row = _in_trade(league, salary.player)
        if row and after_season(league.day, amounts):
            allowed = ("option in trade", salary.player) in league.trusted
            check = {"rule": "T10", "about": "option", "result": "pass" if allowed else "broken"}
            found.append(check | {"player": salary.player, "name": league.players[salary.player].name})
    return found


def conditions(league: League, deal: Deal, sent: Sequence[Salary], amounts: dict) -> list[dict]:
    """He has to agree, even to a team option. league is the one from before the trade.

    Turning it down after the deadline isn't one, because then he can't be traded at all.
    """
    late = league.day > deadline(amounts)
    decided = {p: how for p, how in deal.options if how == PICKED_UP or not late}
    return [
        {"rule": "T10", "player": s.player, "name": league.players[s.player].name, "option": kind(row)}
        | {"season": row.season, "what": decided[s.player], "within_hours": 48}
        for s in sent
        if s.player in decided and (row := open_option(league, s.player)) and not ran_out(league, s.player)
    ]


def notes(league: League, deal: Deal) -> list[dict]:
    """A player who could become a restricted free agent has less time. We don't know who that is."""
    return [
        {
            "rule": "T10",
            "what": f"if {league.players[player].name} would be a restricted free agent without the option, it had to "
            f"be picked up before {day_in_words(option_day(league, RESTRICTED_BY))}",
        }
        for player, how in deal.options
        if how == PICKED_UP
        and (row := open_option(league, player))
        and kind(row) == "player option"
        and option_day(league, RESTRICTED_BY) <= league.day <= option_day(league, LAST_DAY)
    ]
