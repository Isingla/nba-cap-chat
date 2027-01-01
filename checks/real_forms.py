"""Hand filled-in forms about the real teams to the real command line, and compare each with its typed command.

Every team trades with the next one, also as part of a trade between three, and makes an offer to a real free agent.
Every nickname has to find exactly who it's listed for, and every real player's name has to count as a name.
"""

import contextlib
import io
import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from private import folder_or_stop

from nba_cap.cli import main
from nba_cap.data import load
from nba_cap.names import find
from nba_cap.typed import known_names, nicknames, only_a_name

NOTHING_AFTER = {"what": "", "year": 0, "dollars": 0}


def run(*typed: str, folder: Path) -> dict:
    with contextlib.redirect_stdout(io.StringIO()) as said:
        main([*typed, "--json", "--data", str(folder)])
    return json.loads(said.getvalue())


def filled_in(move: dict, folder: Path) -> dict:
    question = {"kind": "moves", "lined_up": "new", "asks": "legal", "moves": [move]}
    with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
        json.dump({"questions": [question], "left_out": False}, file)
        file.flush()
        return run("form", file.name, folder=folder)["answers"][0]


def sends(name: str, to: str = "") -> dict:
    return {"what": "player", "player": name, "option": "", "to": to}


def pick(of: str, to: str = "") -> dict:
    about = {"what": "pick", "year": 2028, "round": "second", "of": of, "protected": "", "then": NOTHING_AFTER}
    return about | {"to": to}


def trade(*sides: tuple) -> dict:
    return {"move": "trade", "sides": [{"team": team, "sends": list(sent)} for team, *sent in sides], "when": ""}


def offer(team: str, player: str) -> dict:
    move = {"move": "sign", "team": team, "player": player, "pay": "minimum", "dollars": 0, "seasons": 1, "raise": 0}
    return move | {"dollars_for": "one_season", "option": "none", "not_guaranteed": [], "when": ""}


def one_team(folder: Path, a: str, b: str, c: str, on: dict[str, str], free: str) -> list[str]:
    """a trades with b, then with b and c, and makes an offer to a free agent. on has each team's best paid player."""
    tries = [
        (trade((a, sends(on[a])), ("", sends(on[b]))), ["trade", a, on[a], b, on[b]]),
        (
            trade((a, sends(on[a], b), pick(c, b)), (b, sends(on[b], c)), (c, sends(on[c], a))),
            ["trade", a, f"{on[a]} to {b}, 2028 second from {c} to {b}", b, f"{on[b]} to {c}", c, f"{on[c]} to {a}"],
        ),
        (offer(a, free), ["sign", a, free, "minimum", "1"]),
    ]
    wrong = []
    for move, typed in tries:
        got, want = filled_in(move, folder), run(*typed, folder=folder)
        if got["answer"] != want or not want["moves"]:
            wrong.append(f"the form for {' '.join(typed)} gives {got['result']}: {got['questions']}")
    return wrong


def every_team(folder: Path) -> tuple[list[str], int]:
    league = load(folder)
    on = {}
    for team in league.teams:
        his = [s for s in league.salaries if (s.team, s.season, s.status) == (team, league.season, "active")]
        on[team] = league.players[max(his, key=lambda s: s.cap_hit or 0).player].name
    free = next(league.players[id_].name for id_, one in league.free_agents.items() if one.years and not one.waived)
    teams = list(league.teams)
    with ProcessPoolExecutor() as pool:
        each = [pool.submit(one_team, folder, a, teams[i - 1], teams[i - 2], on, free) for i, a in enumerate(teams)]
    return [line for one in each for line in one.result()], 3 * len(teams)


def every_name(folder: Path) -> tuple[list[str], list[str], int]:
    league = load(folder)
    wrong = [f"{p.name} doesn't count as a name" for p in league.players.values() if not only_a_name(p.name)]
    left, count = [], 0
    for listed, names in zip(("teams", "players"), known_names(league), strict=True):
        whose: dict[str, set[str]] = {}
        for id_, his in nicknames()["real"][listed].items():
            if id_ not in names:
                left.append(id_)
                continue
            for nickname in his:
                whose.setdefault(nickname, set()).add(id_)
        for nickname, ids in whose.items():
            count += 1
            if (found := set(find(nickname, names)[0])) != ids:
                wrong.append(f"{nickname} is listed for {sorted(ids)}, and finds {sorted(found)}")
    return wrong, left, count


def run_all() -> int:
    folder = folder_or_stop("forms about real teams")
    wrong, left, tried = every_name(folder)
    more, forms = every_team(folder)
    wrong += more
    print("\n".join(wrong))
    if left:  # he left the league, so nobody can ask about him any more
        print(f"nicknames for ids that aren't in the data: {', '.join(left)}")
    print(f"{forms} forms and {tried} nicknames tried on the real teams, {len(wrong)} wrong")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(run_all())
