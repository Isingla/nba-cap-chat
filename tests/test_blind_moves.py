"""36 made-up moves that two readers worked out from the CBA on 2027-01-02, without opening our code or answers (#33).

They made up the moves too, near the limits. blind_moves.json has each one's sums and the line it rests on. Where our
answer has other words than theirs, "ours" has it and "settled" says why, with the line that settles it. One thing they
did see: the reader of the trades had this repo's status notes, which name some of our readings of the rules.
"""

import csv
import json
from pathlib import Path

import pytest

MOVES = json.loads((Path(__file__).parent / "blind_moves.json").read_text())
JELLICOE = "9020"  # the one player whose pay nobody knows


@pytest.mark.parametrize("move", MOVES, ids=[move["id"] for move in MOVES])
def test_we_say_what_someone_worked_out_without_us(ask, league, move):
    (ours,) = ask(*move["typed"], "--on", move["on"], "--data", league.folder)["moves"]
    assert ours["verdict"] == move.get("ours", move["worked_out"])
    assert ours["verdict"] == move["worked_out"] or move["settled"]


@pytest.mark.parametrize("pay", [2_449_421, 49_488_300], ids=["his minimum", "his maximum"])
@pytest.mark.parametrize(
    "move", [move for move in MOVES if move.get("ours") == "can't tell"], ids=lambda move: move["id"]
)
def test_the_ones_we_cant_tell_agree_once_his_pay_is_known(ask, league, move, pay):
    path = league.folder / "salaries.csv"
    rows = list(csv.reader(path.open()))
    (his,) = [row for row in rows if row[2] == JELLICOE]
    his[4] = str(pay)
    with path.open("w", newline="") as file:
        csv.writer(file, lineterminator="\n").writerows(rows)
    (ours,) = ask(*move["typed"], "--on", move["on"], "--data", league.folder)["moves"]
    assert ours["verdict"] == move["worked_out"]


def test_there_are_enough_of_them_and_each_has_its_source():
    assert len(MOVES) >= 20
    assert all(move["quote"] and move["why"] and move["url"].startswith("https://") for move in MOVES)
    flipped = [m for m in MOVES if ("not" in m["worked_out"]) != ("not" in m.get("ours", m["worked_out"]))]
    assert all(quote["text"] and quote["url"].startswith("https://") for m in flipped for quote in m["settled_by"])
