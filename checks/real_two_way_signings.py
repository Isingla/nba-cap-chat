"""Sign real players to two-way deals.

Every such signing since opening night, on the league as it was just before it, has to come out legal, or likely
legal if it rests on a fact that isn't confirmed.
Camp deals turned into two-way ones aren't in it: a person looks at those.

--show prints each answer.
"""

import json
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from files import ROOT
from private import folder_or_stop
from real_most import LEGAL, read
from real_moves import run_move

from nba_cap.records import build


def signings(data: Path) -> list[dict]:
    """Each one in the league's log since the day the regular season started."""
    figures = json.loads((ROOT / "rules" / "figures.json").read_text())
    today = json.loads((data / "league.json").read_text())["as_of"]
    starts = max(day for one in figures.values() if (day := one["regular_season_starts"]) <= today)
    return [
        line
        for line in read(data / "history" / "log.csv")
        if line["date"] >= starts and line["type"] == "Signing" and "Two-Way Contract" in line["description"]
    ]


def before(data: Path, past, line: dict) -> dict[str, str]:
    """The league just before it. A move in moves/ came after the starting point, so there it's the records up to it."""
    earlier = {}
    for path in sorted((data / "moves").glob("*.json")):
        moves = json.loads(path.read_text())["moves"]
        at = next((n for n, move in enumerate(moves) if line["id"] in move.get("log", []) and move["facts"]), None)
        earlier[path.stem] = json.dumps({"moves": moves[:at]})
        if at is not None:
            return build(past.start, earlier)
    return past.before(line["id"])


def check(data: Path, line: dict, league: Path) -> dict:
    team, player = line["team"], line["nba_id"]
    now = [row for row in read(data / "salaries.csv") if (row["player_id"], row["team"]) == (player, team)]
    ends = {row["player_id"]: row["two_way_ends"] for row in read(data / "trade_facts.csv")}.get(player, "")
    longer = any(row["status"] == "two-way" and row["season"] < ends[:7] for row in now)
    return run_move((team, player, "two-way", "2" if longer else "1", "--on", line["date"]), league, "sign")


def said(line: dict, move: dict) -> str:
    broken = [(c["rule"], c.get("why")) for c in move["checks"] if "broken" in c["result"]]
    why = [one["what"] for part in ("unclear", "rests_on") for one in move[part]]
    return f"{line['id']}, {line['date']}, {line['team']}, {line['nba_id']}: {move['verdict']} {broken} {why}"


if __name__ == "__main__":
    data = folder_or_stop("every real two-way signing since opening night", "departures", "required-offers")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(data / "history"))
    import timeline

    past, lines = timeline.Past(), signings(data)
    with tempfile.TemporaryDirectory() as made, ThreadPoolExecutor(4) as at_once:
        leagues = []
        for number, line in enumerate(lines):
            (folder := Path(made) / str(number)).mkdir()
            for name, text in before(data, past, line).items():
                (folder / name).write_text(text, encoding="utf-8", newline="")
            leagues.append(folder)
        moves = list(at_once.map(lambda pair: check(data, *pair), zip(lines, leagues, strict=True)))
    if "--show" in sys.argv:
        print("\n".join(said(line, move) for line, move in zip(lines, moves, strict=True)))
    found = [said(line, move) for line, move in zip(lines, moves, strict=True) if move["verdict"] not in LEGAL]
    if not moves:
        found = ["no real signing to try. The log is read wrong"]
    count = ", ".join(f"{n} {verdict}" for verdict, n in Counter(move["verdict"] for move in moves).items())
    print("\n".join(found) or f"Every real two-way signing since opening night comes out right: {count}")
    sys.exit(1 if found else 0)
