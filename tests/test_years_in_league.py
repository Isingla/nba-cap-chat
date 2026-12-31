"""How long each player has been in the league, so that one a made-up move lets go can be signed again (#137).

Nestor Silverthorn has 7 years and made $3,000,000 last season, and Gideon Hollyhock's years aren't known. Both are on
minimum deals with the Gulls. On January 5 there are 97 of the season's 174 days left.
"""

import pytest
from test_scenario import sheet

SILVERTHORN = "9014,yes,0,0,no,none,,none,no,none,none,,3000000,,"
ONE_SOURCE = ("trade_facts.csv", f"{SILVERTHORN}7,", f'{SILVERTHORN}"7, only Dunks and Threes",')
# The Herons have $26,500,000 in cap room with these, and rule M7 takes their exceptions
ROOM = ("salaries.csv", "PNH,2026-27,9065,active,25000000", "PNH,2026-27,9065,active,2500000")
# And enough for anyone's maximum
MORE_ROOM = [
    ROOM,
    ("salaries.csv", "PNH,2026-27,9063,active,45000000", "PNH,2026-27,9063,active,2500000"),
]


def let_go(plan, *offer, player="9014", edits=()):
    """The Gulls waive him and the Herons sign him on January 5. The second move, and the whole answer."""
    sign = ("sign", "Herons", player, *offer, "--on", "2027-01-05")
    answer = plan(("waive", "Gulls", player), sign, edits=edits)
    return answer["moves"][1], answer


def test_a_waived_player_signs_for_the_minimum_his_years_give_him(plan):
    move, answer = let_go(plan, "minimum", "1")
    assert (move["verdict"], move["left_out"]) == ("legal", False)
    # Rule S8: 97/174 of $3,286,399 for 7 years. The league pays what is over 97/174 of the 2-year $2,449,421
    assert (move["deal"]["pays"], move["deal"]["counts"], move["deal"]["top_up"]) == (1_832_073, 1_365_482, 0)
    assert "9014" in [p["player"] for p in sheet(answer, "PNH")["players"]]


def test_a_first_year_player_brings_the_tax_top_up(plan):
    # Rule M3: Ulric Eventide has no years. 97/174 of $1,357,763 and of $2,449,421
    move, _ = let_go(plan, "minimum", "1", player="9015")
    assert (move["deal"]["pays"], move["deal"]["counts"], move["deal"]["top_up"]) == (756_914, 756_914, 608_568)


@pytest.mark.parametrize(("years", "most"), [(6, 41_240_250), (7, 49_488_300), (10, 57_736_350)])
def test_his_maximum_goes_by_his_years(plan, years, most):
    # Rule S9: 25, 30 or 35% of the $164,961,000 cap
    his = ("trade_facts.csv", f"{SILVERTHORN}7,", f"{SILVERTHORN}{years},")
    assert let_go(plan, f"{most}", "1", edits=[*MORE_ROOM, his])[0]["verdict"] == "legal"
    move, _ = let_go(plan, f"{most + 1}", "1")
    assert move["verdict"] == "not legal"
    assert [(c["rule"], c["by"]) for c in move["checks"] if c["result"] == "broken"] == [("S9", 1)]


def test_a_dollar_over_a_first_year_players_maximum_is_not_legal(plan):
    # Ulric Eventide's pay last season is empty, but with no years he can't have had any
    assert let_go(plan, "41,240,250", "1", player="9015", edits=MORE_ROOM)[0]["verdict"] == "legal"
    assert let_go(plan, "41,240,251", "1", player="9015")[0]["verdict"] == "not legal"


def test_the_most_a_team_can_offer_him(plan):
    move, _ = let_go(plan, edits=MORE_ROOM)
    assert (move["verdict"], move["most_offer"]["salary"]) == ("legal", 49_488_300)


def test_unknown_years_are_still_cant_tell_and_say_so(plan):
    move, answer = let_go(plan, "minimum", "1", player="9013")
    assert (move["verdict"], move["left_out"]) == ("can't tell", True)
    assert "how long Gideon Hollyhock has been in the league" in move["unclear"][0]["what"]


def test_years_from_one_source_are_likely_when_they_could_change_the_verdict(plan):
    move, _ = let_go(plan, "49,488,300", "1", edits=[*MORE_ROOM, ONE_SOURCE])
    assert move["verdict"] == "likely legal"
    (fact,) = move["rests_on"]
    assert fact["what"] == "that Nestor Silverthorn has been in the league for 7 years"
    assert fact["figure"]["source"] == "Dunks and Threes"
    # A dollar more is legal for someone with ten years
    assert let_go(plan, "49,488,301", "1")[0]["verdict"] == "likely not legal"
    # And more than anyone can get is not legal whatever his years are
    move, _ = let_go(plan, "57,736,351", "1")
    assert (move["verdict"], move["rests_on"]) == ("not legal", [])


def test_years_from_one_source_that_cant_change_the_verdict_are_named(plan):
    move, _ = let_go(plan, "minimum", "1", edits=[ONE_SOURCE])
    assert (move["verdict"], move["rests_on"]) == ("legal", [])
    assert [fact["what"] for fact in move["also_unconfirmed"]] == [
        "that Nestor Silverthorn has been in the league for 7 years"
    ]


def test_the_answer_names_the_one_source(words, league):
    league(*ONE_SOURCE)
    for edit in MORE_ROOM:
        league(*edit)
    line = ["scenario", "waive", "Gulls", "9014", "then", "sign", "Herons", "9014"]
    more = ["1", "--on", "2027-01-05", "--data", league.folder]
    assert "in the league for 7 years (rule S9). That is only from Dunks and Threes." in words(*line, "49488300", *more)
    said = words(*line, "minimum", *more)
    assert "only from Dunks and Threes. Another number can't change the verdict, but it can change what a min" in said


def test_cant_tell_for_another_reason_still_names_the_one_source(plan):
    # The Miners' own salaries aren't all known
    sign = ("sign", "Miners", "9014", "minimum", "1", "--on", "2027-01-05")
    move = plan(("waive", "Gulls", "9014"), sign, edits=[ONE_SOURCE])["moves"][1]
    assert move["verdict"] == "can't tell"
    assert "7 years" in move["also_unconfirmed"][0]["what"]


def test_a_free_agents_years_can_rest_on_one_source_too(sign):
    one = ("free_agents.csv", "9101,8,", '9101,"8, only Dunks and Threes",')
    assert sign("Herons", "Dovetail", "4,000,000", "1", edits=[one])["verdict"] == "legal"
    move = sign("Herons", "Dovetail", "49,488,300", "1", edits=MORE_ROOM)
    assert (move["verdict"], len(move["rests_on"])) == ("likely legal", 1)


def test_the_most_for_years_from_one_source(plan):
    move, _ = let_go(plan, edits=[*MORE_ROOM, ONE_SOURCE])
    assert (move["verdict"], move["most_offer"]["salary"]) == ("likely legal", 49_488_300)
    assert move["most_offer"]["above"]["verdict"] == "likely not legal"


def test_his_years_go_with_him_through_a_claim_and_a_signing(plan):
    waive, on = ("waive", "Gulls", "9014"), ("--on", "2027-01-05")
    claimed = plan(
        waive, ("claim", "Herons", "9014"), ("waive", "Herons", "9014"), ("sign", "Goats", "9014", "minimum", "1", *on)
    )
    assert claimed["moves"][3]["deal"]["pays"] == 1_832_073
    signed = plan(
        waive,
        ("sign", "Herons", "9014", "minimum", "1", "--on", "2026-12-29"),
        ("waive", "Herons", "9014"),
        ("sign", "Goats", "9014", "minimum", "1", *on),
    )
    assert signed["moves"][3]["deal"]["pays"] == 1_832_073


def test_a_player_claimed_off_the_real_list_keeps_his_years(plan):
    # Fergus Quimby is on waivers with 5 years, so 97/174 of $2,845,883
    again = ("sign", "Goats", "9104", "minimum", "1", "--on", "2027-01-05")
    answer = plan(("claim", "Herons", "9104"), ("waive", "Herons", "9104"), again)
    assert answer["moves"][2]["deal"]["pays"] == 1_586_498
