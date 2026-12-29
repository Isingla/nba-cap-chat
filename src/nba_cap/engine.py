"""The one front door. The command line, the chatbot and the website all call answer()."""

from collections.abc import Sequence

from .data import League
from .facts import cite
from .names import find
from .sheet import by_pay, cap_sheet, rules_used


def answer(league: League, *, teams: Sequence[str] = (), players: Sequence[str] = ()) -> dict:
    """Answer in plain data: dollars are whole numbers, dates are text, and None is something we don't know.

    teams and players are names as a person typed them. A name that fits several, or none, comes back in "questions".
    """
    questions = []
    team_names = {team.id: [team.full_name, team.name, team.city] for team in league.teams.values()}
    player_names = {player.id: [player.name] for player in league.players.values()}

    def pick(typed: str, about: str, names: dict[str, list[str]]) -> list[str]:
        fits, close = find(typed, names)
        if len(fits) == 1:
            return fits
        options = [{"id": id_, "name": names[id_][0]} for id_ in fits or close]
        if about == "player":
            options = [option | {"team": _team_of(league, option["id"])} for option in options]
        problem = "fits several" if fits else "not found"
        questions.append({"asked": typed, "about": about, "problem": problem, "options": options})
        return []

    sheets = [cap_sheet(league, league.teams[id_]) for typed in teams for id_ in pick(typed, "team", team_names)]
    found = [_contracts(league, id_) for typed in players for id_ in pick(typed, "player", player_names)]
    rules = set().union(*map(rules_used, sheets))
    return {
        "data": {"name": league.name, "made_up": league.made_up, "as_of": league.as_of.isoformat()},
        "cap_sheets": sheets,
        "players": found,
        "questions": questions,
        "rules": {rule: cite(rule) for rule in sorted(rules)},
    }


def _team_of(league: League, player: str) -> str | None:
    """The team he plays for now. A team that waived him doesn't count."""
    for salary in league.salaries:
        if salary.player == player and salary.season == league.season and salary.status != "waived":
            return league.teams[salary.team].full_name
    return None


def _contracts(league: League, player: str) -> dict:
    rows = by_pay([s for s in league.salaries if s.player == player and s.season >= league.season], league)
    return {
        "player": {"id": player, "name": league.players[player].name},
        "contracts": [
            {
                "season": s.season,
                "team": {"id": s.team, "name": league.teams[s.team].full_name},
                "status": s.status,
                "cap_hit": s.cap_hit,
                "option": s.option or None,
                "guaranteed": s.guaranteed or None,
            }
            for s in sorted(rows, key=lambda s: s.season)
        ],
    }
