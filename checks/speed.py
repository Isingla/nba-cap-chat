"""How long hard trades take, and whether two versions of the code give the same answers. Not one of the checks in
checks.json: a time depends on the computer. tests/test_speed.py has the part that doesn't.

    uv run python checks/speed.py                       # the hard trades, in seconds
    uv run python checks/speed.py --search 500          # the slowest of 500 random trades for each size
    uv run python checks/speed.py --save before.json    # every answer. Then change the code, and:
    uv run python checks/speed.py --compare before.json # how many are different

The league is the made-up one copied until it has 30 teams, with a third of the new teams' pay resting on one source.
--data FOLDER uses another league, for its random trades only. It prints counts and times, never names or amounts.
"""

import argparse
import csv
import hashlib
import json
import multiprocessing
import random
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MADE_UP_LEAGUE = ROOT / "made-up-league"
COPIES = ("", "Red", "Blue", "Gold", "Iron", "Snow")  # goes in front of the names. The first is the league as it is

# The slowest of about 675 random trades on 2026-12-31
HARD = {
    "2 teams": ["Irongulls", "13012, 13009, 13008", "Snowgulls", "14004, 14009, 14011"],
    "3 teams": [
        *["Goldherons", "12070 to Irongulls, 12066 to Irongulls, 12065 to Irongulls"],
        *["Irongulls", "13011 to Snowfoxes, 13005 to Snowfoxes, 13004 to Snowfoxes"],
        *["Snowfoxes", "14041 to Goldherons, 14037 to Goldherons, 14034 to Goldherons"],
    ],
    "6 teams": [
        *["Redgulls", "10002 to Snowfoxes, 10013 to Snowfoxes, 10010 to Snowfoxes"],
        *["Snowfoxes", "14038 to Redgoats, 14042 to Redgoats, 14035 to Redgoats"],
        *["Redgoats", "10054 to Bluegulls, 10052 to Bluegulls, 10056 to Bluegulls"],
        *["Bluegulls", "11013 to Snowgulls, 11014 to Snowgulls, 11005 to Snowgulls"],
        *["Snowgulls", "14008 to Irongulls, 14006 to Irongulls, 14011 to Irongulls"],
        *["Irongulls", "13007 to Redgulls, 13005 to Redgulls, 13015 to Redgulls"],
    ],
}


def _rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="") as file:
        reader = csv.DictReader(file)
        return list(reader.fieldnames), list(reader)


def make_league(folder: Path) -> Path:
    """Write the 30-team league. Each copy has its own team ids and names, and its players' ids start at 10000."""
    teams, players = _rows(MADE_UP_LEAGUE / "teams.csv")[1], _rows(MADE_UP_LEAGUE / "players.csv")[1]
    ids, names = [team["team"] for team in teams], "|".join(team["name"] for team in teams)
    numbers = "|".join(player["player_id"] for player in players)

    def copied(cell: str, copy: int, file: str, column: str) -> str:
        if not copy:
            return cell
        word = COPIES[copy]
        cell = re.sub(rf"\b({'|'.join(ids)})\b", lambda m: f"{'ABCDE'[ids.index(m[0])]}X{'UVWXYZ'[copy]}", cell)
        if column in ("player_id", "sends"):
            cell = re.sub(rf"\b({numbers})\b", lambda m: str(int(m[0]) + 1000 * copy), cell)
        cell = re.sub(rf"\b({names})\b", lambda m: word + m[0].lower(), cell)
        if (file, column) == ("teams.csv", "city"):
            return f"{word} {cell}"
        if (file, column) == ("players.csv", "name"):
            first, last = cell.rsplit(" ", 1)
            return f"{first} {word}{last.lower()}"
        return f"{cell}-{copy}" if (file, column) == ("reported.csv", "trade") else cell

    folder.mkdir(parents=True, exist_ok=True)
    for path in sorted(MADE_UP_LEAGUE.glob("*.csv")):
        columns, rows = _rows(path)
        copies = [
            {column: copied(cell, copy, path.name, column) for column, cell in row.items()}
            for copy in range(1 if path.name == "awards.csv" else len(COPIES))  # a season has only so many winners
            for row in rows
        ]
        copies = [
            row for i, row in enumerate(copies) if i < len(rows) or row != rows[i % len(rows)]
        ]  # not about a team
        for row in copies if path.name == "salaries.csv" else ():
            if int(row["player_id"]) >= 10000 and int(row["player_id"]) % 3 == 0 and row["cap_hit"].isdigit():
                row["checking"] = "news story"
        with (folder / path.name).open("w", newline="") as file:
            writer = csv.DictWriter(file, columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(copies)
    for mark in MADE_UP_LEAGUE.glob("format-*.txt"):  # the named format changes the columns come from
        shutil.copy(mark, folder)
    about = json.loads((MADE_UP_LEAGUE / "league.json").read_text())
    (folder / "league.json").write_text(json.dumps(about | {"name": "Made-up league, 30 teams"}))
    return folder


def hard_moves() -> dict[str, dict]:
    """The hard trades as answer() takes them."""
    return {
        name: {"kind": "trade", "sends": [(typed[i], typed[i + 1].split(", ")) for i in range(0, len(typed), 2)]}
        for name, typed in HARD.items()
    }


def random_trade(league, dice: random.Random, teams: int, most: int, extras: bool) -> dict:
    """Each team sends `most` players to the next one. With extras, it can be fewer players and another day, some teams
    also send a pick or cash, some options are picked up or turned down, and most trades are about even in pay."""
    from nba_cap.facts import season_after

    chosen = dice.sample(sorted(league.teams), teams)
    names = [league.teams[id_].full_name for id_ in chosen]
    later = season_after(league.season)
    next_year = later[:4]
    optional = {s.player for s in league.salaries if s.season == later and s.option and "picked up" not in s.option}
    pay = {s.player: s.cap_hit or 0 for s in league.salaries if s.season == league.season and s.status != "waived"}
    day = dice.choice((None, None, None, f"{next_year}-01-15", f"{next_year}-05-05")) if extras else None
    sends, target = [], None
    for i, id_ in enumerate(chosen):
        roster = [s.player for s in league.salaries if (s.team, s.season) == (id_, league.season) and s.player in pay]
        roster = sorted({player for player in roster if league.contract(player).team == id_})
        draws = [dice.sample(roster, min(len(roster), dice.randint(1, most) if extras else most)) for _ in range(60)]
        things = draws[0]
        if extras and target is not None and dice.random() < 0.9:
            things = min(draws, key=lambda players: abs(sum(pay[p] for p in players) - target))
        target = sum(pay[p] for p in things) if target is None else target
        if extras:
            how = (" with his option picked up",) * 2 + (" with his option turned down", "")
            things = [p + (dice.choice(how) if p in optional and day != f"{next_year}-01-15" else "") for p in things]
            more = (f"{next_year} second", f"{next_year} first top-4 protected", "$1,000,000", "$150,000")
            things += dice.sample(more, 1) if dice.random() < 0.25 else []
        to = f" to {names[(i + 1) % teams]}" if teams > 2 else ""
        sends.append((names[i], [thing + to for thing in things]))
    return {"kind": "trade", "sends": sends} | ({"day": day} if day else {})


def questions(league, made_up: bool, count: int, seed: int) -> list[dict]:
    """What to ask to compare two versions: the hard trades, and random ones with two to six teams."""
    dice = random.Random(seed)
    asked = [{"moves": [move]} for move in hard_moves().values()] if made_up else []
    for i in range(count):
        move = random_trade(league, dice, 2 + i % 5, dice.choice((1, 2, 3)), extras=i % 4 != 0)
        asked.append({"moves": [move], "all_ways": i % 7 == 0})
    return asked


def side_by_side(work: Callable, things: Sequence) -> list:
    """Do it for each thing, on every core. Forked, so that nothing has to be loaded or passed on again."""
    global _work
    _work = work
    with multiprocessing.get_context("fork").Pool() as pool:
        return pool.map(_one, things, chunksize=4)


def _one(thing: object) -> object:
    return _work(thing)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--search", type=int, metavar="N", help="time N random trades of each size")
    parser.add_argument("--save", type=Path, metavar="FILE", help="save the answers to random trades")
    parser.add_argument("--compare", type=Path, metavar="FILE", help="compare them with saved ones")
    parser.add_argument("--count", type=int, default=300, help="how many random trades to save or compare")
    parser.add_argument("--seed", type=int, default=170, help="another number gives other random trades")
    parser.add_argument("--data", type=Path, metavar="FOLDER", help="another league")
    parser.add_argument("--code", type=Path, default=ROOT / "src", metavar="FOLDER", help="another version's src")
    typed = parser.parse_args()
    sys.path.insert(0, str(typed.code.resolve()))
    from nba_cap import ways
    from nba_cap.data import load
    from nba_cap.engine import answer

    if typed.data:
        league = load(typed.data)
    else:
        with tempfile.TemporaryDirectory() as folder:
            league = load(make_league(Path(folder)))

    def seconds(move: dict) -> float:
        for remembered in (ways.search, ways.can, ways.take_less, ways.send_more, ways.take_most):
            remembered.cache_clear()  # they last from one question to the next, and a visitor's is a new one
        start = time.process_time()
        answer(league, moves=[move])
        return time.process_time() - start

    if typed.save or typed.compare:

        def said(question: dict) -> str:
            return hashlib.sha256(json.dumps(answer(league, **question)).encode()).hexdigest()

        found = side_by_side(said, questions(league, not typed.data, typed.count, typed.seed))
        if typed.save:
            typed.save.write_text(json.dumps(found))
            print(f"saved {len(found)} answers")
            return 0
        before = json.loads(typed.compare.read_text())
        different = [i for i, (old, new) in enumerate(zip(before, found, strict=True)) if old != new]
        print(f"{len(found) - len(different)} the same, {len(different)} different {different[:10]}")
        return bool(different)
    if typed.search:
        dice = random.Random(typed.seed)
        for teams, most in ((2, 3), (2, 5), (3, 3), (4, 3), (5, 3), (6, 3), (6, 5)):
            tried = [random_trade(league, dice, teams, most, extras=i % 3 == 0) for i in range(typed.search)]
            times = sorted(zip(side_by_side(seconds, tried), range(len(tried)), strict=True), reverse=True)
            middle, longest = times[len(times) // 2][0], times[0][0]
            print(f"{teams} teams, {most} players each: middle {middle:.2f} s, most {longest:.2f} s")
            if not typed.data:
                print(f"  {json.dumps(tried[times[0][1]])}")
        return 0
    if typed.data:
        parser.error("the hard trades are only for the made-up league. Add --search, --save or --compare")
    for name, move in hard_moves().items():
        print(f"{name}: {min(seconds(move) for _ in range(3)):.2f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
