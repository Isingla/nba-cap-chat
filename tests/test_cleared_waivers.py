"""A waived player can sign somewhere else only if nobody claimed him (rule S16). Until that is confirmed, a yes is only
likely.

In the made-up league the Foxes waived Fergus Quimby on December 26, so his waivers end on December 28, and it isn't
known yet if a team claimed him. Roderick Hartsock was waived on December 22 and has cleared.
"""

import json
from pathlib import Path

import pytest
from test_format_changes import drop

from nba_cap.assets import NOT_SAID

CHANGES = Path(__file__).resolve().parents[1] / "format-changes"
AFTER = "--on", "2026-12-29"
LOG = "the NBA's log, with no claim on December 26, 2026"
WAITS = f'"{LOG}"'
NOT_SURE = (
    "that no team claimed Fergus Quimby before his waivers ended on December 28, 2026 (rule S16). "
    f"That is only from {LOG}."
)
DONE = ("free_agents.csv", WAITS, "yes")


def rests_on(move):
    return [(fact["rule"], fact["what"], fact["figure"]["source"]) for fact in move["rests_on"]]


CLAIM = ("S16", "that no team claimed Fergus Quimby before his waivers ended on December 28, 2026", LOG)


@pytest.mark.parametrize("deal", [("minimum", 1), ("5,000,000", 2), ("two-way", 1), ()])
def test_signing_him_is_only_likely_legal_and_says_why(sign, deal):
    edits = [("free_agents.csv", "9104,5", "9104,2")]  # few enough years for a two-way deal
    move = sign("Gulls", "Quimby", *deal, *AFTER, edits=edits)
    assert move["verdict"] == "likely legal" and CLAIM in rests_on(move)


@pytest.mark.parametrize("deal", [("minimum", 1), ()])
def test_the_answer_names_it_in_words(words, deal):
    assert words("sign", "Gulls", "Quimby", *deal, *AFTER).count(NOT_SURE) == 1


@pytest.mark.parametrize("deal", [("minimum", 1), ("5,000,000", 2), ()])
def test_once_it_is_confirmed_he_can_sign(sign, deal):
    move = sign("Gulls", "Quimby", *deal, *AFTER, edits=[DONE])
    assert (move["verdict"], move["rests_on"]) == ("legal", [])


def test_a_two_way_deal_does_not_rest_on_it_once_it_is_confirmed(sign):
    move = sign("Gulls", "Quimby", "two-way", 1, *AFTER, edits=[DONE, ("free_agents.csv", "9104,5", "9104,2")])
    assert CLAIM not in rests_on(move)


@pytest.mark.parametrize("deal", [("60,000,000", 1), ("minimum", 3), ("two-way", 1)])
def test_an_offer_that_is_not_legal_anyway_stays_not_legal(sign, deal):
    move = sign("Gulls", "Quimby", *deal, *AFTER)
    assert move["verdict"] == "not legal" and CLAIM not in rests_on(move)


@pytest.mark.parametrize("deal", [("minimum", 1), ("two-way", 1), ()])
def test_before_his_waivers_end_it_is_not_legal(sign, deal):
    move = sign("Gulls", "Quimby", *deal, "--on", "2026-12-27", edits=[("free_agents.csv", "9104,5", "9104,2")])
    assert move["verdict"] == "not legal" and move["rests_on"] == []
    later = move["most_offer"]["later"] if move["most_offer"] else move["first_day"]
    assert later["verdict"] == "likely legal"


def test_an_empty_cell_means_that_we_do_not_know(sign, words, league):
    move = sign("Gulls", "Quimby", "minimum", 1, *AFTER, edits=[("free_agents.csv", WAITS, "")])
    assert move["verdict"] == "likely legal"
    said = words("sign", "Gulls", "Quimby", "minimum", 1, *AFTER, "--data", league.folder)
    assert "only from the day they ended, because our data doesn't say if a team claimed him." in said


def test_in_a_scenario_it_is_the_same(ask):
    answer = ask("scenario", *"waive Gulls 9014 then sign Gulls Quimby minimum 1".split(), *AFTER)
    assert [move["verdict"] for move in answer["moves"]] == ["legal", "likely legal"]
    assert CLAIM in rests_on(answer["moves"][1])


def test_a_player_waived_in_a_made_up_scenario_is_not_affected(ask):
    typed = "waive Goats 9054 then sign Herons 9054 minimum 1 --on 2027-01-15".split()
    waived, signed = ask("scenario", *typed)["moves"]
    assert (waived["verdict"], signed["verdict"], signed["rests_on"]) == ("legal", "legal", [])


def test_nor_is_he_if_his_real_waiver_was_not_confirmed(ask):
    """He signs, is waived again and signs again. Only the first signing rests on his real waiver."""
    typed = "sign Herons Quimby minimum 1 --on 2026-12-29 then waive Herons Quimby then sign Gulls Quimby minimum 1"
    moves = ask("scenario", *typed.split(), "--on", "2027-01-10")["moves"]
    assert [CLAIM in rests_on(move) for move in moves if move["kind"] == "sign"] == [True, False]


def test_a_claim_after_his_waivers_ended_does_not_say_that_he_cleared(words, league):
    said = words("claim", "Gulls", "Quimby", *AFTER)
    assert "NOT LEGAL: His waivers ended on December 28, 2026, so Fergus Quimby can't be claimed any more" in said
    assert "cleared" not in said
    folder = league(*DONE)
    assert "He cleared waivers on December 28, 2026" in words("claim", "Gulls", "Quimby", *AFTER, "--data", folder)


@pytest.mark.parametrize("cell", ["yes", "a story"])
def test_only_a_waived_player_can_have_it(ask, league, cell):
    folder = league("free_agents.csv", "9101,8,9000000,none,,,,", f"9101,8,9000000,none,,,{cell},")
    (problem,) = ask("sheet", "Gulls", "--data", folder, code=1)["problems"]
    assert "cleared has to be empty unless he was waived this season" in problem


def test_the_offer_that_would_work_is_only_likely_legal(sign, words):
    offer = ("sign", "Gulls", "Quimby", "60,000,000", 1, *AFTER)
    assert "That would only likely be legal, because it isn't confirmed that no team claimed" in words(*offer)
    assert "S16" in sign(*offer[1:])["rules"]
    assert "rests_on" not in sign(*offer[1:], edits=[DONE])["fix"]


@pytest.fixture
def before_the_change(league):
    drop(league.folder, json.loads((CHANGES / "cleared-waivers.json").read_text()), "cleared-waivers")


@pytest.mark.parametrize("deal", [("minimum", 1), ("two-way", 1), ()])
def test_data_without_the_change_says_that_it_is_not_known(before_the_change, sign, deal):
    move = sign("Gulls", "Quimby", *deal, *AFTER, edits=[("free_agents.csv", "9104,5", "9104,2")])
    assert move["verdict"] == "likely legal" and NOT_SAID in str(move["rests_on"])


def test_a_claim_without_the_change_says_that_it_is_not_known(before_the_change, words, league):
    assert "We don't know for sure if a team claimed him" in words(
        "claim", "Gulls", "Hartsock", *AFTER, "--data", league.folder
    )
