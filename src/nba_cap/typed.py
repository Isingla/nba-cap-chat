"""Read a trade the way a person typed it: which players each team sends, and the picks or cash we don't check yet."""

import re
from collections.abc import Callable, Sequence

from .data import League
from .matching import Doubt
from .names import find
from .trade import Sends

CASH = re.compile(r"\$|\bcash\b", re.IGNORECASE)
PICK = re.compile(r"\b(picks?|firsts?|seconds?|1st|2nd|round|swaps?|draft|rights)\b", re.IGNORECASE)

# Only words for a pick or cash, such as "2028 first round pick". A player's name never wins over these.
ONLY_ASSET = re.compile(
    r"((a|the|an|\d{4}|picks?|firsts?|seconds?|1st|2nd|round|swaps?|draft|rights|cash)\b\s*)+", re.I
)


def _asset(typed: str) -> list[Doubt] | None:
    """A pick, a swap, draft rights or cash. None if it's none of those."""
    if CASH.search(typed):
        what = f"{typed}: we don't check cash in trades yet. Sending it locks a team under the second apron"
        return [Doubt("M4", what), Doubt("L11", f"{typed}: we don't check the yearly cash limit yet")]
    if PICK.search(typed):
        return [Doubt("P5", f"{typed}: we don't check draft picks in trades yet")]
    return None


def read_trade(
    league: League,
    typed: Sequence[tuple[str, Sequence[str]]],
    pick: Callable[[str, str, dict], list[str]],
    questions: list[dict],
    team_names: dict[str, list[str]],
    player_names: dict[str, list[str]],
) -> list[Sends] | None:
    """Both sides of the trade, or None if a name has to be cleared up first. Then questions says which."""
    ids = [pick(team, "team", team_names) for team, _ in typed]
    if not all(ids):
        return None
    teams = [id_ for (id_,) in ids]
    if teams[0] == teams[1]:
        questions.append({"asked": typed[1][0], "about": "team", "problem": "same team twice", "options": []})
        return None
    asked = len(questions)
    plays_for = {id_: salary.team for id_ in player_names if (salary := league.contract(id_))}
    sides = []
    for team, (_, names) in zip(teams, typed, strict=True):
        players, assets = [], []
        ours = {id_: names_ for id_, names_ in player_names.items() if plays_for.get(id_) == team}
        for name in names:
            words_only = ONLY_ASSET.fullmatch(name) and not name.isdigit()
            fits = () if words_only else find(name, ours)[0]
            if not fits and (words_only or not find(name, player_names)[0]) and (asset := _asset(name)):
                assets += asset
            elif found := pick(name, "player", ours if fits else player_names):
                if fits:
                    players += found
                else:
                    options = [{"id": found[0], "name": player_names[found[0]][0]}]
                    options[0]["team"] = league.teams[plays_for[found[0]]].full_name if found[0] in plays_for else None
                    problem = f"not on the {league.teams[team].name}"
                    questions.append({"asked": name, "about": "player", "problem": problem, "options": options})
        sides.append(Sends(team, tuple(dict.fromkeys(players)), tuple(assets)))
    return None if len(questions) > asked else sides
