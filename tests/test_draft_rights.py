"""Draft rights in a trade (#76): who holds them (rule P5), whether they are enough to send alone (X12 and T19), and the
hold of an unsigned first-round pick, which moves with them (M6).

In the made-up league the Gulls hold Lindqvist (picked in 2025) and Marchmain (2016), the Herons Thornquist (2024), the
Goats Ashcombe (2023, only from RealGM) and the Foxes Wexcombe, the 20th pick of 2025, who plays abroad.
"""

import pytest
from test_trade import check, open_rules, team

SECOND = "2028 second"


def p5(move, id_):
    return [c for c in team(move, id_)["checks"] if c["about"] == "draft rights"]


def test_a_team_can_send_rights_it_holds(trade):
    move = trade("Gulls", "draft rights to Percival Lindqvist", "Goats", SECOND)
    assert (move["verdict"], [c["result"] for c in p5(move, "HCG")]) == ("legal", ["pass"])
    assert team(move, "RDG")["gets_assets"][0]["name"] == "the draft rights to Percival Lindqvist"


def test_rights_another_team_holds_are_not_legal_and_the_answer_says_who_does(trade, words):
    sides = ("Gulls", "draft rights to Caspian Thornquist", "Goats", SECOND)
    move = trade(*sides)
    assert (move["verdict"], p5(move, "HCG")[0]["result"]) == ("not legal", "broken")
    said = words("trade", *sides)
    assert "NOT LEGAL: the Gulls don't hold Caspian Thornquist's draft rights. The Herons do (rule P5)." in said


def test_rights_from_one_source_are_likely_and_name_it(trade, words):
    sides = ("Goats", "rights to Ashcombe", "Gulls", SECOND)
    assert trade(*sides)["verdict"] == "likely legal"
    said = words("trade", *sides)
    assert "that the Goats hold Bertrand Ashcombe's draft rights (rule P5). That is only from RealGM" in said
    other = trade("Gulls", "rights to Ashcombe", "Goats", SECOND)
    assert (other["verdict"], p5(other, "HCG")[0]["result"]) == ("likely not legal", "likely broken")


def test_rights_nobody_on_the_list_has_are_cant_tell_and_say_why(trade, words):
    sides = ("Gulls", "draft rights to Ivo Santangelo", "Goats", SECOND)
    move = trade(*sides)
    assert (move["verdict"], open_rules(move, "HCG")) == ("can't tell", {"P5"})
    assert "only one old list has him, and we leave those out" in words("trade", *sides)


@pytest.mark.parametrize(
    "typed",
    [
        *("Percival Lindqvist's draft rights", "rights to Lindqvist", "the draft rights of Percival Lindqvist"),
        *("Percival Lindqvist", "9305", "draft rights to 9305", "Lindqvist’s rights"),
    ],
)
def test_ways_to_type_them(trade, typed):
    move = trade("Gulls", typed, "Goats", SECOND)
    assert team(move, "HCG")["sends_assets"][0] == {
        "name": "the draft rights to Percival Lindqvist",
        "kind": "draft rights",
        "player": "9305",
        "drafted": {"year": 2025, "pick": 50},
        "to_team": {"id": "RDG", "name": "Ridgemont Goats"},
    }


@pytest.mark.parametrize(
    ("typed", "problem"),
    [
        ("draft rights to Edmund Nightingale", "has signed with the Gulls, so nobody holds his draft rights any more"),
        ("draft rights", "doesn't say whose"),
        ("draft rights to Lindkvist", "not found"),
        ("rights to Lindqvist, Lindqvist's draft rights", "same draft rights in it twice"),
    ],
)
def test_rights_that_are_not_clear_are_asked_about(ask, typed, problem):
    (question,) = ask("trade", "Gulls", typed, "Goats", SECOND, code=1)["questions"]
    assert problem in question["problem"]


def test_two_players_with_one_name_are_asked_about(ask, words, league):
    folder = league("players.csv", "9301,Caspian Thornquist", "9301,Percival Lindqvist")
    sides = ("trade", "Gulls", "draft rights to Percival Lindqvist", "Goats", SECOND, "--data", folder)
    (question,) = ask(*sides, code=1)["questions"]
    assert (question["problem"], {o["id"] for o in question["options"]}) == ("fits several", {"9301", "9305"})
    said = words(*sides, code=1)
    assert "Percival Lindqvist, picked 50th in 2025, Harbor City Gulls (9305)" in said
    assert "Percival Lindqvist, picked 40th in 2024, Pinewood Herons (9301)" in said
    chosen = ask("trade", "Gulls", "draft rights to 9305", *sides[3:])
    assert chosen["moves"][0]["verdict"] == "legal"


# Whether rights are enough


@pytest.mark.parametrize(("year", "verdict"), [(2022, "legal"), (2021, "likely legal")])
def test_rights_alone_are_enough_if_he_was_picked_in_the_last_five_drafts(trade, words, league, year, verdict):
    edits = [("draft_rights.csv", "HCG,2025,50,2025-06-26", f"HCG,{year},50,{year}-08-01")]
    sides = ("Gulls", "draft rights to Lindqvist", "Goats", SECOND)
    assert trade(*sides, edits=edits)["verdict"] == verdict
    said = words("trade", *sides, "--data", league.folder)
    assert ("We don't check where he plays" in said) == (verdict != "legal")
    if verdict != "legal":
        assert "a reasonable chance of signing in the NBA, or plays regularly in a reputable league" in said


def test_old_rights_with_something_else_do_not_rest_on_that(trade):
    assert trade("Gulls", "draft rights to Marchmain, 2028 second", "Goats", "2027 second")["verdict"] == "legal"


CIRCLE = ("Gulls", "9006 to Goats, {}", "Goats", "9053 to Gulls, 2028 second to Herons", "Herons")


@pytest.mark.parametrize(
    ("rights", "touch", "verdict"), [("Lindqvist", "pass", "legal"), ("Marchmain", "pass", "likely legal")]
)
def test_the_same_test_says_if_rights_link_two_teams(trade, rights, touch, verdict):
    sides = [side.format(f"draft rights to {rights} to Herons") for side in CIRCLE]
    move = trade(*sides, "2027 second to Goats")
    assert (check(move, "HCG", "touch")["result"], move["verdict"]) == (touch, verdict)
    assert {c["name"] for c in check(move, "HCG", "touch")["deals_with"]} == {"Ridgemont Goats", "Pinewood Herons"}


def test_rights_can_be_all_a_team_sends_in_a_bigger_trade(trade):
    sides = ("Gulls", "9006 to Goats, 9012 to Herons", "Goats", "9053 to Gulls, 9055 to Herons", "Herons")
    move = trade(*sides, "draft rights to Thornquist to Gulls")
    assert (check(move, "PNH", "send and get")["result"], move["verdict"]) == ("pass", "legal")


def test_rights_count_as_nothing_in_salary_matching(trade):
    alone = trade("Gulls", "9006", "Goats", "9053")
    move = trade("Gulls", "9006, draft rights to Lindqvist", "Goats", "9053")
    for id_ in ("HCG", "RDG"):
        assert check(move, id_) == check(alone, id_)
        assert team(move, id_)["after"] == team(alone, id_)["after"]


# After the trade


def test_after_a_trade_one_team_holds_them(plan):
    first = ("trade", "Gulls", "rights to Lindqvist", "Goats", SECOND)
    answer = plan(first, ("trade", "Goats", "rights to Lindqvist", "Herons", "2027 second"))
    assert [move["verdict"] for move in answer["moves"]] == ["legal", "legal"]
    held = {s["team"]["id"]: [r["name"] for r in s["draft_rights"]] for s in answer["cap_sheets"]}
    assert held == {"HCG": ["Ludovic Marchmain"], "RDG": ["Bertrand Ashcombe"], "PNH": [
        "Percival Lindqvist", "Caspian Thornquist"]}  # fmt: skip
    again = plan(first, ("trade", "Gulls", "rights to Lindqvist", "Herons", "2027 second"))
    assert again["moves"][1]["verdict"] == "not legal"


def test_getting_rights_back_the_same_season_is_likely_legal(plan, trade):
    """The by-law names a player's "services", and Hoops Rumors says rights don't count (rule L13)."""
    back = ("trade", "Goats", "rights to Lindqvist", "Gulls", "2027 second")
    move = plan(("trade", "Gulls", "rights to Lindqvist", "Goats", SECOND), back)["moves"][1]
    assert (move["verdict"], [f["rule"] for f in team(move, "HCG")["rests_on"]]) == ("likely legal", ["L13"])
    assert trade("Herons", "rights to Thornquist", "Goats", SECOND)["verdict"] == "likely legal"  # sent in June
    assert trade("Herons", "rights to Thornquist", "Gulls", SECOND)["verdict"] == "legal"


HELD = [
    ("draft_rights.csv", "LKF,2025,20,2025-06-25,yes", "LKF,2025,20,2025-06-25,no"),
    ("holds.csv", "LKF,2026-27,9107", "LKF,2026-27,9304,first-round pick,3000000,,,,,made up\nLKF,2026-27,9107"),
]


def salary(answer, id_):
    return next(s["team_salary"]["amount"] for s in answer["cap_sheets"] if s["team"]["id"] == id_)


def test_the_hold_moves_with_the_rights(plan, ask):
    """120% of $3,000,000 is $3,600,000 (CBA VII 4(e)). It counts for the cap and not for the aprons."""
    (before,) = ask("sheet", "Foxes")["cap_sheets"]
    answer = plan(("trade", "Foxes", "rights to Wexcombe", "Herons", SECOND), edits=HELD)
    old = {s["team"]["id"]: s for s in answer["started_from"]}
    new = {s["team"]["id"]: s for s in answer["cap_sheets"]}
    assert old["LKF"]["team_salary"]["amount"] - before["team_salary"]["amount"] == 3_600_000
    assert new["LKF"]["team_salary"]["amount"] == before["team_salary"]["amount"]
    assert new["PNH"]["team_salary"]["amount"] - old["PNH"]["team_salary"]["amount"] == 3_600_000
    assert [h["name"] for h in new["PNH"]["holds"]["list"]] == ["Florian Wexcombe"]
    assert new["LKF"]["holds"]["status"] == "known"
    assert [h["name"] for h in new["LKF"]["holds"]["list"]] == ["Lucian Thornbury"]
    assert new["PNH"]["apron_salary"] == old["PNH"]["apron_salary"]
    (herons,) = [t for t in answer["moves"][0]["teams"] if t["team"]["id"] == "PNH"]
    assert herons["after"]["team_salary"] == new["PNH"]["team_salary"]


def test_nothing_counts_while_he_plays_abroad(plan):
    answer = plan(("trade", "Foxes", "rights to Wexcombe", "Herons", SECOND))
    old = {s["team"]["id"]: s["team_salary"] for s in answer["started_from"]}
    assert {s["team"]["id"]: s["team_salary"] for s in answer["cap_sheets"]} == old


def test_the_answer_says_when_we_do_not_know_if_he_plays_abroad(trade, words, league):
    move = trade("Foxes", "rights to Wexcombe", "Herons", SECOND, edits=[(HELD[0][0], HELD[0][1], HELD[0][1][:-3])])
    assert move["verdict"] == "legal"
    said = words("trade", "Foxes", "rights to Wexcombe", "Herons", SECOND, "--data", league.folder)
    assert "Florian Wexcombe" in said and "120% of his rookie scale pay" in said


def test_the_cap_sheet_lists_them(words):
    said = words("sheet", "Goats")
    assert "Draft rights" in said and "Bertrand Ashcombe" in said and "picked 38th in 2023" in said


# Signing, and where else his name comes up


def test_someone_whose_rights_a_team_holds_is_not_an_unknown_player(sign, words):
    move = sign("Gulls", "Lindqvist", "minimum", "1")
    assert move["verdict"] == "can't tell" and "The Gulls hold his draft rights" in move["unclear"][0]["what"]
    said = words("player", "Lindqvist")
    assert "He hasn't signed. The Harbor City Gulls hold his draft rights: picked 50th in 2025." in said


def test_a_player_who_signs_leaves_the_list_and_who_sent_his_rights_is_kept(plan):
    """In August, Thornquist is on both lists, because his team can let him be signed. The Goats sent his rights."""
    edits = [("free_agents.csv", "9101,", "9301,0,0,none,,,,none,made up\n9101,")]
    answer = plan(("sign", "Herons", "Thornquist", "minimum", "1"), edits=edits)
    assert answer["moves"][0]["verdict"] in ("legal", "likely legal")
    (herons,) = answer["cap_sheets"]
    assert herons["draft_rights"] == [] and "Caspian Thornquist" in {p["name"] for p in herons["players"]}


def test_a_reported_trade_with_rights_that_have_moved_is_out_of_date(ask, league):
    head = "2026-12-20"
    rows = f"rights,{head},HCG,draft rights to 9301,Some Reporter,https://news.example/1\n"
    rows += f"rights,{head},RDG,2028 second,Some Reporter,https://news.example/1\n"
    with (league.folder / "reported.csv").open("a") as file:
        file.write(rows)
    (question,) = ask("reported", "rights", "--data", league.folder, code=1)["questions"]
    assert "Caspian Thornquist's draft rights are with the Herons now" in question["problem"]


# The file itself


@pytest.mark.parametrize(
    ("old", "new", "says"),
    [
        ("9305,HCG", "9301,HCG", "player_id 9301 is already on line 2"),
        ("9305,HCG", "9001,HCG", "player 9001 has a contract, so nobody holds his draft rights"),
        ("9305,HCG", "9305,XYZ", "team XYZ isn't in teams.csv"),
        ("9305,HCG", "1,HCG", "player_id 1 isn't in players.csv"),
        ("HCG,2025,50", "HCG,2025,61", "pick has to be from 1 to 60"),
        ("HCG,2025,50", "HCG,2026,50", "since is before the draft"),
        ("2025-06-26", "2026-12-27", "since is after the data's own date"),
        ("2025-06-26,,", "2025-06-26,yes,", "hold_off has to be empty for a second-round pick"),
        ("2025-06-25,yes", "2025-06-25,no", "hold_off is no, so holds.csv needs a first-round pick hold for him"),
        ("RDG:2026-06-24:rights", "RDG:2026-06-24", "traded_away_by has to say when and :rights"),
        ("RDG:2026-06-24:rights", "PNH:2026-06-24:rights", "is the one that holds the rights now"),
        ("RDG:2026-06-24:rights", "RDG:2026-06-25:rights", "since has to be the day of the last trade"),
    ],
)
def test_a_wrong_row_is_refused(words, league, old, new, says):
    assert says in words("sheet", "Gulls", "--data", league("draft_rights.csv", old, new), code=1)


def test_a_hold_has_to_be_with_the_team_that_has_his_rights(words, league):
    league("holds.csv", "PNH,2026-27,,none,,,,,,", "PNH,2026-27,9304,first-round pick,3000000,,,,,")
    said = words("sheet", "Gulls", "--data", league.folder, code=1)
    assert "hold_off is yes, but holds.csv has a hold for him" in said and "holds.csv has him with PNH" in said


THORNQUIST_IS_FREE = ("free_agents.csv", "9101,", "9301,0,0,none,,,,none,made up\n9101,")


def test_no_other_team_can_sign_him(sign):
    move = sign("Goats", "Thornquist", "minimum", "1", edits=[THORNQUIST_IS_FREE])
    assert move["verdict"] == "can't tell" and "The Herons hold his draft rights" in move["unclear"][0]["what"]


NO_WORD_ON_HIS_HOLD = ("draft_rights.csv", "9301,PNH,2024,40,", "9301,PNH,2024,5,")


def test_cap_room_he_might_use_up_is_not_counted_on(sign, trade):
    """The Herons sign Dovetail with their $4,000,000 of room, unless the hold of the 5th pick of 2024 is in the way."""
    assert sign("Herons", "Dovetail", "3900000", "1")["verdict"] == "legal"
    move = sign("Herons", "Dovetail", "3900000", "1", edits=[NO_WORD_ON_HIS_HOLD])
    assert move["verdict"] == "can't tell"
    assert any("Caspian Thornquist uses up its cap room" in str(way) for way in [move["way"], *move["tried"]])


def test_a_part_of_a_name_that_fits_several_signed_players_is_nobody(ask, league):
    folder = league("players.csv", "9006,Jasper Fairweather", "9006,Jasper Whitlock")
    sides = ("trade", "Gulls", "draft rights to Whitlock", "Goats", SECOND, "--data", folder)
    assert ask(*sides)["moves"][0]["verdict"] == "can't tell"


def test_a_player_and_draft_rights_with_the_same_name_are_asked_about(ask, league):
    folder = league("players.csv", "9305,Percival Lindqvist", "9305,Jasper Fairweather")
    (question,) = ask("trade", "Gulls", "Jasper Fairweather", "Goats", "9053", "--data", folder, code=1)["questions"]
    assert [option["id"] for option in question["options"]] == ["9006", "9305"]
    assert ask("trade", "Gulls", "9006", "Goats", "9053", "--data", folder)["moves"][0]["verdict"] == "legal"
