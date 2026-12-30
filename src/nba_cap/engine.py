"""The one front door. The command line, the chatbot and the website all call answer()."""

from collections.abc import Sequence

from .data import League
from .facts import cite
from .names import find
from .sheet import by_pay, cap_sheet, rules_used
from .trade import rules_in, trade
from .typed import read_trade

NOT_CHECKED = {
    "sign": "signings",
    "waive": "waiving a player",
    "claim": "waiver claims",
    "extend": "extensions",
    "sign-and-trade": "sign-and-trades",
}


def answer(
    league: League, *, teams: Sequence[str] = (), players: Sequence[str] = (), moves: Sequence[dict] = ()
) -> dict:
    """Answer in plain data: dollars are whole numbers, dates are text, and None is something we don't know.

    teams and players are names as a person typed them. A name that fits several, or none, comes back in "questions".
    moves is one made-up move for now. A trade is {"kind": "trade", "sends": [("Gulls", ["Larkspur"]), ("Goats", [])]}.
    Any other kind comes back as one we don't check yet. After a move, cap_sheets shows where it leaves its teams.
    """
    questions = []
    team_names = {team.id: [team.full_name, team.name] for team in league.teams.values()}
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

    if len(moves) > 1:
        raise ValueError("only one move at a time can be checked so far")
    checked = []
    for move in moves:
        if move["kind"] != "trade" or len(move["sends"]) != 2:
            checked.append(_not_checked(league, move))
        elif sends := read_trade(league, move["sends"], pick, questions, team_names, player_names):
            result, league = trade(league, sends)
            checked.append(result | {"rules": sorted(rules_in(result))})
            teams = [*teams, *(side.team for side in sorted(sends, key=lambda side: side.team))]
    sheets = [cap_sheet(league, league.teams[id_]) for typed in teams for id_ in pick(typed, "team", team_names)]
    found = [_contracts(league, id_) for typed in players for id_ in pick(typed, "player", player_names)]
    rules = set().union(*map(rules_used, sheets), *(move["rules"] for move in checked))
    return {
        "data": {"name": league.name, "made_up": league.made_up, "as_of": league.as_of.isoformat()},
        "moves": checked,
        "cap_sheets": sheets,
        "players": found,
        "questions": questions,
        "rules": {rule: cite(rule) for rule in sorted(rules)},
    }


def _not_checked(league: League, move: dict) -> dict:
    """A kind of move the engine doesn't know yet. It says so, and never guesses."""
    rules, what = [], f"we don't check {NOT_CHECKED.get(move['kind'], 'this kind of move')} yet"
    if move["kind"] == "trade":
        rules, what = ["T18", "T19"], "we don't check trades with three or more teams yet"
    unclear = [{"rule": rule, "what": what, "missing_fact": False, "link": None} for rule in rules or [None]]
    about = {"kind": move["kind"], "day": league.as_of.isoformat(), "verdict": "can't tell"}
    return about | {"teams": [], "unclear": unclear, "rules": rules}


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
