"""Rule L13 for a free agent: the teams that traded him away this season are known before he signs (#139).

By-law 4.05(b): a team can't trade for a player it traded away until the season's last Finals game is over. Crispin
Dovetail has no team. The Herons sign him in December and trade him on in May, when his deal runs past this season.
"""

import json

import pytest
from test_format_changes import drop
from test_trade_after_season import playoffs

from nba_cap.changes import FOLDER

DOVETAIL = "9101,8,9000000,none,,,,"
MAY = "2027-05-05"
SIGN = ("sign", "Herons", "Dovetail", "3,000,000", "2")
RULE = "L13"


def away(cell, row=DOVETAIL):
    return ("free_agents.csv", f"{row}none", f"{row}{cell}")


def l13(move):
    """What this rule breaks, leaves open or makes the trade rest on."""
    checks = [c for t in move["teams"] for c in t["checks"] if c.get("rule") == RULE and c["result"] == "broken"]
    doubts = [d for t in move["teams"] for part in ("rests_on", "unclear") for d in t[part] if d["rule"] == RULE]
    return checks, [d["what"] for d in doubts]


@pytest.fixture
def traded_on(plan, league, pay):
    """Sign him, then trade him for Vernon Fairweather in May, before the Finals start. Nobody is in the playoffs."""
    pay("9056", 4_000_000, 4_000_000)
    with (league.folder / "postseason.csv").open("a") as file:
        file.write(playoffs())

    def run(cell, gets="9056"):
        answer = plan(
            SIGN, ("trade", "Herons", "9101", "Goats", gets, "--on", MAY), edits=[] if cell is None else [away(cell)]
        )
        assert answer["moves"][0]["verdict"] == "legal"
        return answer["moves"][1]

    return run


def test_a_team_that_traded_him_away_before_he_signed_cannot_trade_for_him(traded_on):
    move = traded_on("RDG:2026-07-10")
    ((check,), doubts) = l13(move)
    assert move["verdict"] == "not legal" and doubts == []
    assert (check["by"], check["traded_on"], check["until"]) == ("Goats", "2026-07-10", "this season")


def test_a_team_that_never_had_him_has_no_doubt_about_it(traded_on):
    move = traded_on("LKF:2026-07-10")
    assert (move["verdict"], l13(move)) == ("legal", ([], []))


def test_nobody_has_a_doubt_if_nobody_traded_him(traded_on):
    move = traded_on("none")
    assert (move["verdict"], l13(move)) == ("legal", ([], []))


@pytest.mark.parametrize(
    ("how", "says"), [("waived", "a team he went to later waived him"), ("rights", "they only traded his draft rights")]
)
def test_a_later_waiver_or_a_trade_of_only_his_rights_is_likely_legal(traded_on, how, says):
    move = traded_on(f"RDG:2026-07-10:{how}")
    checks, (doubt,) = l13(move)
    assert move["verdict"] == "likely legal" and checks == [] and says in doubt


def test_empty_means_we_do_not_know(traded_on):
    move = traded_on("")
    checks, (doubt,) = l13(move)
    assert move["verdict"] == "can't tell" and checks == []
    assert doubt == "whether the Goats already traded Crispin Dovetail away this season"


def test_empty_changes_nothing_if_the_trade_is_not_legal_anyway(traded_on):
    move = traded_on("", gets="9054")  # his deal ends this season (rule T10)
    assert move["verdict"] == "not legal"


def test_the_team_that_sent_him_to_the_one_that_waived_him_is_free(traded_on, league):
    """That ends the ban (by-law 4.05(b)), so the cell leaves that team out. last_trades.csv still has the trade."""
    league("last_trades.csv", "9064,LKF", "9101,RDG,LKF,2026-06-20,2026-06-25,2025-26,made up\n9064,LKF")
    move = traded_on("none")
    assert (move["verdict"], l13(move)) == ("legal", ([], []))


@pytest.mark.parametrize(
    ("cell", "broken", "doubts"),
    [
        ("none", 0, []),
        ("RDG:2026-07-10", 1, []),
        ("RDG:2026-07-10:waived", 0, []),  # other things about him aren't known, so the answer doesn't get to this
        ("", 0, ["whether the Goats already traded Fergus Quimby away this season"]),
    ],
)
def test_a_player_claimed_off_waivers_takes_it_along_too(plan, cell, broken, doubts):
    """Fergus Quimby is on waivers when the line starts. The Herons can trade him 30 days later (rule T16)."""
    edit = ("free_agents.csv", 'December 26, 2026",none', f'December 26, 2026",{cell}')
    trade = ("trade", "Herons", "9104", "Goats", "9056", "--on", "2027-02-05")
    move = plan(("claim", "Herons", "9104"), trade, edits=[edit])["moves"][1]
    checks, found = l13(move)
    assert len(checks) == broken and len(found) == len(doubts)
    assert all(one.startswith(says) for one, says in zip(found, doubts, strict=True))


@pytest.mark.parametrize(
    ("cell", "broken", "doubts"),
    [
        ("none", 0, []),
        ("HCG:2026-07-10", 1, []),
        ("", 0, ["whether the Gulls already traded Corwin Applegate away this season"]),
    ],
)
def test_a_player_signed_to_a_two_way_deal_takes_it_along_too(plan, cell, broken, doubts):
    edit = ("free_agents.csv", "9102,1,1357763,none,,,,none", f"9102,1,1357763,none,,,,{cell}")
    trade = ("trade", "Herons", "9102", "Gulls", "2029 second", "--on", "2027-02-05")
    move = plan(("sign", "Herons", "9102", "two-way", "1"), trade, edits=[edit])["moves"][1]
    checks, found = l13(move)
    assert (len(checks), found) == (broken, doubts)


@pytest.mark.parametrize(
    "typed",
    [
        "sign Herons 9102 two-way 1 then trade Herons 9102 Gulls".split() + ["2029 second", "--on", "2027-02-05"],
        "claim Herons 9104 then trade Herons 9104 Goats 9056 --on 2027-02-05".split(),
    ],
)
def test_data_without_the_column_says_it_does_not_know(words, league, typed):
    change = json.loads((FOLDER / "free-agent-trades.json").read_text())
    drop(league.folder, change, "free-agent-trades")
    said = words("scenario", *typed, "--data", league.folder)
    assert "whether the " in said and "already traded" in said and "away this season" in said


def test_the_answer_names_the_day_in_words(words, league):
    league("free_agents.csv", "9102,1,1357763,none,,,,none", "9102,1,1357763,none,,,,HCG:2026-07-10")
    typed = "sign Herons 9102 two-way 1 then trade Herons 9102 Gulls".split()
    said = words("scenario", *typed, "2029 second", "--on", "2027-02-05", "--data", league.folder)
    assert "The Gulls traded Corwin Applegate away on July 10, 2026" in said
