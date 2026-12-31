"""A team signing its own free agent, and an offer sheet to another team's restricted one, asked by command.

Expected answers are worked out by hand from the CBA: Articles I, II 7(a), VII 5(a), 6(b) and 6(n), IX 1 and XI 5.

Goats: $221,686,001 against the aprons, over the second one ($221,686,000), no lock. Gulls: $7,923,342 under the first
apron, which they are locked under. Herons: $4,000,000 of cap room.
Crispin Dovetail has 8 years in the league and made $9,000,000. Applegate has 1, Oldcastle 12, and made $56,000,000.
"""

import pytest
from conftest import NO_CASH_YET
from test_signing import broken, doubts, goats_at, reasons, result

NONE = "{0},2026-27,,none,,,,,,made up"
DOVETAIL, APPLEGATE, OLDCASTLE = "9101", "9102", "9106"
PEMBERLEY = "9105"


def hold(team, kind, player=DOVETAIL, pay=9_000_000, years=8, offer=0, declined="", rights=""):
    row = f"{team},2026-27,{player},{kind},{pay},{years},{offer},{declined},{rights},made up"
    return ("holds.csv", NONE.format(team), row)


def rights(move):
    return move["way"] and move["way"]["rights"]


# How much, how long and which raises (S3, S9)


def test_full_bird_rights_go_up_to_his_maximum_even_over_the_second_apron(sign):
    """30% of the cap for 8 years in the league is $49,488,300."""
    move = sign("Goats", "Dovetail", 49_488_300, 5, "--raise", 8, edits=[hold("RDG", "full bird")])
    assert (result(move), rights(move), move["lock"]) == (("legal", "S3"), "full bird", None)
    assert move["way"]["most"] == 49_488_300
    assert broken(sign("Goats", "Dovetail", 49_488_300, 6)) == {("S10", "too many seasons")}
    assert broken(sign("Goats", "Dovetail", 49_488_300, 5, "--raise", 8.1)) == {("S10", "raises too big")}


@pytest.mark.parametrize(
    ("kind", "pay", "most"),
    [
        ("early bird", 9_000_000, 15_750_000),  # 175%
        ("early bird", 5_000_000, 15_235_500),  # 105% of last season's average salary
        ("non-bird", 9_000_000, 10_800_000),  # 120%
        ("non-bird", 2_000_000, 4_207_991),  # 120% of an 8-year player's $3,506,659 for a full season
    ],
)
def test_early_and_non_bird_rights_to_the_dollar(sign, kind, pay, most):
    move = sign("Goats", "Dovetail", most, 2, edits=[hold("RDG", kind, pay=pay)])
    assert (result(move), rights(move), move["way"]["most"]) == (("legal", "S3"), kind, most)
    move = sign("Goats", "Dovetail", most + 1, 2)
    assert move["verdict"] == "not legal" and move["fix"]["less"] == 1


def test_a_restricted_free_agent_can_always_get_his_qualifying_offer(sign):
    move = sign("Goats", "Dovetail", 11_000_000, 1, edits=[hold("RDG", "non-bird", offer=11_000_000)])
    assert result(move) == ("legal", "S3")
    assert sign("Goats", "Dovetail", 11_000_001, 1)["verdict"] == "not legal"


@pytest.mark.parametrize(
    ("kind", "seasons", "percent", "verdict"),
    [
        ("full bird", 1, 0, "legal"),
        ("early bird", 4, 8, "legal"),
        ("early bird", 5, 8, "not legal"),
        ("early bird", 4, 8.5, "not legal"),
        ("non-bird", 4, 5, "legal"),
        ("non-bird", 5, 5, "not legal"),
        ("non-bird", 4, 6, "not legal"),
    ],
)
def test_the_longest_deal_and_the_biggest_raise(sign, kind, seasons, percent, verdict):
    move = sign("Goats", "Dovetail", 10_000_000, seasons, "--raise", percent, edits=[hold("RDG", kind)])
    assert move["verdict"] == verdict


def test_one_season_plus_an_option_is_not_allowed_with_early_bird_rights(sign, words, league):
    move = sign("Goats", "Dovetail", 12_000_000, 2, "--option", edits=[hold("RDG", "early bird")])
    assert move["verdict"] == "not legal"
    whys = [{why["why"] for why in way["why_not"]} for way in move["tried"] if way["rule"] == "S3"]
    assert whys == [{"too short"}, {"too much"}]
    said = words("sign", "Goats", "Dovetail", 12_000_000, 2, "--option", "--data", league.folder)
    assert "it needs at least 2 seasons, not counting an option" in said
    assert sign("Goats", "Dovetail", 12_000_000, 1)["verdict"] == "not legal"
    assert result(sign("Goats", "Dovetail", 12_000_000, 3, "--option")) == ("legal", "S3")


def test_early_bird_rights_can_be_given_up_for_non_bird_ones(sign, words, league):
    """120% of $9,000,000. The CBA lets a team do that with written notice (VII 4(d)(3))."""
    move = sign("Goats", "Dovetail", 10_800_000, 2, "--option", edits=[hold("RDG", "early bird")])
    assert (result(move), rights(move), move["way"]["steps_down"]) == (("legal", "S3"), "non-bird", True)
    said = words("sign", "Goats", "Dovetail", 10_800_000, 2, "--option", "--data", league.folder)
    assert "First it has to give up its early Bird rights" in said
    assert sign("Goats", "Dovetail", 10_800_000, 1, "--raise", 0)["way"]["most_seasons"] == 4


STEP_DOWN, FULL_AMOUNT = "S3-step-down-while-restricted", "S12-full-amount-for-an-offer-sheet"


@pytest.fixture
def our_calls(change_leans):
    """Switch our calls on signings on or off, or turn them the other way."""

    def run(agreed="2026-12-31", turned=False):
        def change(lean):
            if lean["id"] in (STEP_DOWN, FULL_AMOUNT):
                lean["agreed"] = agreed
                if turned:
                    other = "legal" if lean["leans"] == "not legal" else "not legal"
                    lean["leans"] = lean["second_check"]["leans"] = other

        change_leans(change)

    return run


def called(move):
    return [call["id"] for call in move["leans"]]


def test_giving_up_a_restricted_players_early_rights_is_our_own_call(sign, words, league):
    move = sign("Goats", "Dovetail", 10_000_000, 1, edits=[hold("RDG", "early bird", offer=5_000_000)])
    assert (result(move), rights(move), called(move)) == (("we say legal", "S3"), "non-bird", [STEP_DOWN])
    said = words("sign", "Goats", "Dovetail", 10_000_000, 1, "--data", league.folder)
    assert "Our own call, not confirmed" in said and "First it has to give up its early Bird rights" in said
    move = sign("Goats", "Dovetail", 10_800_001, 1)  # 120% of $9,000,000 is the most
    assert (move["verdict"], called(move), move["fix"]) == ("not legal", [], None)  # $10,800,000 is only our own call
    move = sign("Goats", "Dovetail", 10_000_000, 2)  # his early Bird rights are enough for two seasons
    assert (result(move), rights(move), called(move)) == (("legal", "S3"), "early bird", [])


def test_without_our_call_a_step_down_is_open(sign, our_calls):
    our_calls(agreed=None)
    move = sign("Goats", "Dovetail", 10_000_000, 1, edits=[hold("RDG", "early bird", offer=5_000_000)])
    assert (move["verdict"], doubts(move), called(move)) == ("can't tell", {"S3"}, [])


def test_with_the_other_call_a_step_down_is_not_legal(sign, our_calls):
    our_calls(turned=True)
    edits = [hold("RDG", "early bird", offer=5_000_000)]
    assert sign("Goats", "Dovetail", 10_000_000, 1, edits=edits)["verdict"] == "we say not legal"


def test_an_option_needs_a_season_before_it(sign):
    (question,) = sign("Goats", "Dovetail", 5_000_000, 1, "--option", code=1)
    assert question["about"] == "option"


def test_a_team_with_cap_room_keeps_the_long_deal_and_big_raise_for_its_own_player(sign):
    """IX 1 and VII 5(a)(2) go by who he is, not by how he is paid. A mid-level has its own limits (VII 6(e)(4))."""
    move = sign("Herons", "Dovetail", 3_600_000, 5, "--raise", 8, "--all-ways", edits=[hold("PNH", "full bird")])
    assert move["verdict"] == "legal" and "S1" in {way["rule"] for way in [move["way"], *move["other_ways"]]}


def test_an_exception_keeps_its_own_limits_for_a_teams_own_player(sign):
    move = sign("Gulls", "Dovetail", 5_000_000, 2, "--raise", 8, edits=[hold("HCG", "full bird")])
    assert result(move) == ("legal", "S3") and reasons(move, "S7") == {"raises too big": None}


def test_a_team_locked_under_an_apron_still_cannot_pass_it(sign):
    assert result(sign("Gulls", "Dovetail", 7_923_342, 4, edits=[hold("HCG", "full bird")])) == ("legal", "S3")
    move = sign("Gulls", "Dovetail", 7_923_343, 4)
    assert move["verdict"] == "not legal" and reasons(move, "S3") == {"over the line": 1}


def test_another_team_gets_nothing_from_his_old_teams_rights(sign):
    assert sign("Herons", "Dovetail", 4_000_001, 2, edits=[hold("RDG", "full bird")])["verdict"] == "not legal"
    assert broken(sign("Herons", "Dovetail", 3_000_000, 2, "--raise", 8)) == {("S10", "raises too big")}


# Who has them (S2)


def test_a_minimum_hold_says_which_rights_come_with_it(sign):
    """120% of a 1-year player's $2,185,116 is $2,622,139."""
    data = {"player": APPLEGATE, "pay": 1_357_763, "years": 1}
    move = sign("Goats", "Applegate", 15_235_500, 2, edits=[hold("RDG", "minimum", **data, rights="early bird")])
    assert (result(move), rights(move)) == (("legal", "S3"), "early bird")
    assert "S2" in move["rules"]


def test_rights_nobody_has_confirmed_are_at_least_non_bird_ones(sign):
    data = {"player": APPLEGATE, "pay": "", "years": 1}
    assert result(sign("Goats", "Applegate", 2_622_139, 4, edits=[hold("RDG", "minimum", **data)])) == ("legal", "S3")
    move = sign("Goats", "Applegate", 2_622_140, 4)
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S2"})
    assert sign("Goats", "Applegate", 41_240_251, 4)["verdict"] == "not legal"


def test_a_team_whose_holds_are_not_known_may_still_have_his_rights(sign):
    move = sign("Goats", "Dovetail", 9_000_000, 4, edits=[("holds.csv", NONE.format("RDG") + "\n", "")])
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S2"})


def test_last_seasons_pay_only_matters_above_the_amount_everyone_can_get(sign):
    edits = [hold("RDG", "early bird", pay="")]
    assert result(sign("Goats", "Dovetail", 15_235_500, 2, edits=edits)) == ("legal", "S3")
    move = sign("Goats", "Dovetail", 15_235_501, 2)
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S3"})


def test_an_unsigned_first_round_pick_is_paid_by_the_rookie_scale(sign):
    edits = [hold("RDG", "first-round pick", years="", offer="")]
    move = sign("Goats", "Dovetail", 9_000_000, 4, edits=edits)
    assert (move["verdict"], doubts(move)) == ("can't tell", {"M6"})


def test_a_turned_down_rookie_option_is_the_most_his_team_can_pay(sign):
    """VII 6(n)(3) covers any new deal with that team, so the room and the exceptions don't help."""
    edits = [hold("PNH", "early bird", declined=3_800_000)]
    assert result(sign("Herons", "Dovetail", 3_800_000, 2, "--raise", 8, edits=edits)) == ("legal", "S3")
    move = sign("Herons", "Dovetail", 3_800_001, 2)
    assert broken(move) == {("S3", "over his old option")} and move["fix"]["most"] == 3_800_000


# The maximum (S9)


def test_awards_could_lift_his_maximum_on_a_five_year_deal(sign, words, league):
    """With 8 or 9 years, all with this team, up to 35% of the cap, $57,736,350, on exactly five seasons (II 7)."""
    move = sign("Goats", "Dovetail", 49_488_301, 5, edits=[hold("RDG", "full bird")])
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S9"})
    assert "All-NBA" in words("sign", "Goats", "Dovetail", 57_736_350, 5, "--data", league.folder)
    assert broken(sign("Goats", "Dovetail", 57_736_351, 5)) == {("S9", "over his maximum")}
    assert broken(sign("Goats", "Dovetail", 49_488_301, 4)) == {("S9", "over his maximum")}


def test_awards_could_lift_a_fourth_year_players_maximum(sign):
    """25% to 30% of the cap, on at least four seasons without an option (II 7(a)(i) and 7(g))."""
    edits = [("free_agents.csv", "9101,8,", "9101,4,"), hold("RDG", "rookie deal", years=4)]
    move = sign("Goats", "Dovetail", 41_240_251, 4, edits=edits)
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S9"})
    assert broken(sign("Goats", "Dovetail", 41_240_251, 4, "--option")) == {("S9", "over his maximum")}
    assert broken(sign("Goats", "Dovetail", 49_488_301, 5)) == {("S9", "over his maximum")}
    assert result(sign("Goats", "Dovetail", 41_240_250, 1)) == ("legal", "S3")


def test_awards_never_help_another_team(sign):
    edits = [("free_agents.csv", "9101,8,", "9101,4,"), hold("RDG", "rookie deal", years=4)]
    assert ("S9", "over his maximum") in broken(sign("Herons", "Dovetail", 41_240_251, 4, edits=edits))


def test_105_percent_of_his_last_pay_can_be_his_maximum(sign):
    edits = [hold("RDG", "full bird", player=OLDCASTLE, pay=56_000_000, years=12)]
    assert result(sign("Goats", "Oldcastle", 58_800_000, 5, edits=edits)) == ("legal", "S3")
    assert broken(sign("Goats", "Oldcastle", 58_800_001, 5)) == {("S9", "over his maximum")}


# Shrinking from January 10 (S12)


@pytest.mark.parametrize(
    ("kind", "whole", "february_12"),
    [
        ("non-bird", 10_800_000, 8_689_655),  # 140/174 of it
        ("early bird", 15_750_000, 12_672_414),
        ("full bird", 49_488_300, 39_818_172),
    ],
)
def test_bird_rights_shrink_after_the_trade_deadline(sign, kind, whole, february_12):
    edits = [hold("RDG", kind)]
    assert result(sign("Goats", "Dovetail", whole, 2, "--on", "2027-02-11", edits=edits)) == ("legal", "S3")
    move = sign("Goats", "Dovetail", february_12, 2, "--on", "2027-02-12")
    assert result(move) == ("legal", "S3") and move["way"]["shrunk"] and "S12" in move["rules"]
    assert sign("Goats", "Dovetail", february_12 + 1, 2, "--on", "2027-02-12")["verdict"] == "not legal"


# Offer sheets to a restricted free agent (S14)

RESTRICTED = hold("HCG", "non-bird", offer=9_500_000)


def test_another_teams_offer_is_legal_if_his_old_team_does_not_match_it(sign, words, league):
    """Received before noon on December 26 they have until the 27th, and from noon until the 28th (XI 5(g))."""
    move = sign("Herons", "Dovetail", 4_000_000, 2, edits=[RESTRICTED])
    assert result(move) == ("legal", "S1")
    assert [(c["rule"], c["team"]) for c in move["conditions"]] == [("S14", "HCG")]
    match = move["match"]
    day = move["day"]
    assert match["team"]["id"] == "HCG" and match["can"] == "yes" and match["way"]["rule"] == "S3"
    assert day == "2026-12-26" and match["until"] == {"before noon": "2026-12-27", "from noon": "2026-12-28"}
    said = words("sign", "Herons", "Dovetail", 4_000_000, 2, "--data", league.folder)
    assert "LEGAL, if the Harbor City Gulls don't match it (rule S14)" in said
    assert "until 11:59 p.m. ET on December 27, 2026 if they get it before noon ET" in said
    assert "S14" in move["rules"]


def test_his_old_team_cannot_match_past_its_hard_cap(sign, words, league):
    """The Gulls have $7,923,342 left under the first apron, once his own $9,500,000 offer is off the books."""
    edits = [
        RESTRICTED,
        ("salaries.csv", "PNH,2026-27,9063,active,45000000", "PNH,2026-27,9063,active,35000000"),
    ]
    assert sign("Herons", "Dovetail", 7_923_342, 2, edits=edits)["match"]["can"] == "yes"
    move = sign("Herons", "Dovetail", 7_923_343, 2)
    assert (move["verdict"], move["match"]["can"]) == ("legal", "no")
    assert "As things stand they can't" in words("sign", "Herons", "Dovetail", 7_923_343, 2, "--data", league.folder)


@pytest.mark.parametrize(
    ("offer", "can", "sure"), [(7_423_342, "yes", True), (7_423_343, "yes", False), (8_423_343, "no", True)]
)
def test_how_far_off_a_salary_can_be_counts_for_matching_too(sign, words, league, offer, can, sure):
    """The same, with one Gull paid $2,449,421 whose pay isn't confirmed. That can be $500,000 off."""
    gull = "HCG,2026-27,9012,active,2449421,0,0,,yes,"
    edits = [
        RESTRICTED,
        ("salaries.csv", "PNH,2026-27,9063,active,45000000", "PNH,2026-27,9063,active,35000000"),
        ("salaries.csv", gull + ",", gull + "Capsheets,"),
    ]
    match = sign("Herons", "Dovetail", offer, 2, edits=edits)["match"]
    assert (match["can"], not match["rests_on"], bool(match["also_unconfirmed"])) == (can, sure, sure)
    said = words("sign", "Herons", "Dovetail", offer, 2, "--data", league.folder)
    assert ("have to be off by more than $500,000 to change that" in said) == sure


def test_rights_do_not_shrink_for_matching(sign):
    """120% of his full minimum is $4,207,991. On February 12 a signing could only use $3,385,740 of it."""
    edits = [
        hold("RDG", "non-bird", pay=3_000_000, offer=3_600_000),
        (
            "exceptions.csv",
            "RDG,2026-27,taxpayer mid-level,available,6064000,",
            "RDG,2026-27,taxpayer mid-level,used up,0,",
        ),
    ]
    move = sign("Herons", "Dovetail", 4_000_000, 2, "--on", "2027-02-12", edits=edits)
    assert (move["verdict"], move["match"]["can"], move["match"]["way"]["rule"]) == ("legal", "yes", "S3")


def test_an_offer_sheet_is_for_two_seasons_without_an_option(sign):
    assert broken(sign("Herons", "Dovetail", 4_000_000, 1, edits=[RESTRICTED])) == {("S14", "offer sheet too short")}
    assert broken(sign("Herons", "Dovetail", 4_000_000, 2, "--option")) == {("S14", "offer sheet too short")}
    assert sign("Herons", "Dovetail", 4_000_000, 3, "--option")["verdict"] == "legal"


def test_an_offer_sheet_paid_with_the_minimum_exception_is_not_clear(sign):
    """It needs "Room", which is cap room or an exception in VII 6(c) to (g) or (j) (Article I), so not the minimum one.
    But a real one, the Knicks' to Moussa Cisse in July 2026, was reported as paid with it."""
    row = "RDG,2026-27,taxpayer mid-level,{0},"
    edits = [RESTRICTED, ("exceptions.csv", row.format("available,6064000"), row.format("used up,0"))]
    move = sign("Goats", "Dovetail", "minimum", 2, edits=edits)
    assert (move["verdict"], doubts(move), move["fix"]) == ("can't tell", {"S14"}, None)
    assert sign("Goats", "Dovetail", 5_000_000, 2)["verdict"] == "not legal"
    assert result(sign("Herons", "Dovetail", "minimum", 2)) == ("legal", "S1")


OVER_THE_FIRST_APRON = [RESTRICTED, goats_at(210_000_000)]


def test_an_offer_sheet_that_needs_the_whole_exception_after_the_deadline_is_our_own_call(sign, words, league):
    """140/174 of the Goats' $6,064,000 is $4,879,080 on February 12. Nothing says a new offer sheet gets it all."""
    move = sign("Goats", "Dovetail", 6_064_000, 2, "--on", "2027-02-11", edits=OVER_THE_FIRST_APRON)
    assert (result(move), called(move)) == (("legal", "S5"), [])
    move = sign("Goats", "Dovetail", 4_879_080, 2, "--on", "2027-02-12")
    assert (result(move), called(move)) == (("legal", "S5"), [])
    move = sign("Goats", "Dovetail", 4_879_081, 2, "--on", "2027-02-12")
    assert (move["verdict"], called(move), move["fix"]["less"]) == ("we say not legal", [FULL_AMOUNT], 1)
    assert "S12" in move["rules"]
    said = words("sign", "Goats", "Dovetail", 4_879_081, 2, "--on", "2027-02-12", "--data", league.folder)
    assert "WE SAY NOT LEGAL" in said and "Our own call, not confirmed" in said
    move = sign("Goats", "Dovetail", 6_064_001, 2, "--on", "2027-02-12")
    assert (move["verdict"], called(move)) == ("not legal", [])


def test_more_than_the_whole_of_a_disputed_exception_is_plainly_not_legal(sign):
    row = "RDG,2026-27,taxpayer mid-level,available,6064000,2027-04-11,,,"
    edits = [*OVER_THE_FIRST_APRON, ("exceptions.csv", row, f"{row}Two reports differ")]
    move = sign("Goats", "Dovetail", 6_064_001, 2, "--on", "2027-02-12", edits=edits)
    assert (move["verdict"], move["rests_on"], called(move)) == ("not legal", [], [])


def test_the_whole_exception_is_never_in_doubt_for_a_player_who_is_not_restricted(sign):
    move = sign("Goats", "Dovetail", 4_879_081, 2, "--on", "2027-02-12", edits=[goats_at(210_000_000)])
    assert (move["verdict"], called(move)) == ("not legal", [])


def test_without_our_call_the_whole_exception_is_open(sign, our_calls):
    our_calls(agreed=None)
    move = sign("Goats", "Dovetail", 6_064_000, 2, "--on", "2027-02-12", edits=OVER_THE_FIRST_APRON)
    assert (move["verdict"], doubts(move), called(move)) == ("can't tell", {"S12"}, [])


def test_with_the_other_call_an_offer_sheet_gets_the_whole_exception(sign, our_calls):
    our_calls(turned=True)
    move = sign("Goats", "Dovetail", 6_064_000, 2, "--on", "2027-02-12", edits=OVER_THE_FIRST_APRON)
    assert (result(move), called(move), move["way"]["most"]) == (("we say legal", "S5"), [FULL_AMOUNT], 6_064_000)


def test_offer_sheets_end_on_march_1(sign):
    move = sign("Herons", "Dovetail", 3_000_000, 2, "--on", "2027-03-01", edits=[RESTRICTED])
    assert move["verdict"] == "legal"
    move = sign("Herons", "Dovetail", 3_000_000, 2, "--on", "2027-03-02")
    assert broken(move) == {("S14", "too late for an offer sheet")} and move["first_day"] is None


def test_a_player_with_two_years_or_fewer_can_be_offered_the_full_mid_level_at_most(sign):
    room = ("salaries.csv", "PNH,2026-27,9063,active,45000000", "PNH,2026-27,9063,active,25000000")
    edits = [hold("HCG", "non-bird", player=APPLEGATE, pay=1_357_763, years=1, offer=2_400_000), room]
    assert result(sign("Herons", "Applegate", 15_044_000, 2, edits=edits)) == ("legal", "S1")
    move = sign("Herons", "Applegate", 15_044_001, 2)
    assert broken(move) == {("S14", "offer sheet too big")} and move["fix"]["most"] == 15_044_000


def test_a_maximum_offer_after_a_rookie_deal_would_need_three_seasons(sign):
    edits = [hold("HCG", "rookie deal", offer=9_500_000)]
    move = sign("Herons", "Dovetail", 4_000_000, 2, edits=edits)
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S14"})
    assert sign("Herons", "Dovetail", 4_000_000, 3)["verdict"] == "legal"


def test_an_offer_sheet_can_be_signed_in_the_july_freeze(sign):
    """From July 1 at 12:01 p.m. (II 15). The old team then has until the end of July 7 (XI 5(i))."""
    edits = [
        ("league.json", "2026-12-26", "2026-07-02"),
        *NO_CASH_YET,
        *[("hard_caps.csv", day, "2026-07-02") for day in ("2026-12-15", "2026-07-06", "2026-07-10", "2026-07-08")],
        RESTRICTED,
    ]
    move = sign("Herons", "Dovetail", 4_000_000, 2, edits=edits)
    assert ("S15", "moratorium") not in broken(move)
    assert move["match"]["until"] == {"in the freeze": "2026-07-07"}


# Cases the review found


def test_an_unsigned_first_round_pick_is_not_called_with_cap_room_either(sign):
    edits = [hold("PNH", "first-round pick", years="", offer="")]
    move = sign("Herons", "Dovetail", 4_000_000, 4, "--raise", 5, edits=edits)
    assert (move["verdict"], doubts(move)) == ("can't tell", {"M6"})


def test_the_suggested_amount_is_one_that_works(sign):
    """140/174 of $49,488,300. A higher maximum would need awards, so it isn't suggested."""
    move = sign("Goats", "Dovetail", 50_000_000, 5, "--on", "2027-02-12", edits=[hold("RDG", "full bird")])
    assert (move["verdict"], move["fix"]["most"]) == ("not legal", 39_818_172)
    assert sign("Goats", "Dovetail", 39_818_172, 5, "--on", "2027-02-12")["verdict"] == "legal"


def test_no_cheaper_deal_is_suggested_for_an_offer_sheet_that_is_too_short(sign):
    assert sign("Herons", "Dovetail", 9_000_000, 1, edits=[RESTRICTED])["fix"] is None


ROOM_FOR_16M = ("salaries.csv", "PNH,2026-27,9063,active,45000000", "PNH,2026-27,9063,active,33000000")


def test_an_old_team_that_turned_down_his_option_cannot_match_more_than_it(sign):
    row = hold("RDG", "early bird", offer=1_000_000, declined=3_800_000)
    assert sign("Herons", "Dovetail", 3_800_000, 2, edits=[row])["match"]["can"] == "yes"
    assert sign("Herons", "Dovetail", 3_800_001, 2)["match"]["can"] == "no"


def test_matching_can_need_a_waiver(sign, words, league):
    """The Gulls have 15 players, the most a team can have (T15). The Goats have 13."""
    match = sign("Herons", "Dovetail", 4_000_000, 2, edits=[RESTRICTED])["match"]
    assert match["waives_first"]
    said = words("sign", "Herons", "Dovetail", 4_000_000, 2, "--data", league.folder)
    assert "They would first have to waive a player (rule T15)." in said


def test_his_old_team_can_match_with_a_mid_level(sign, words, league):
    """The CBA's "Room" includes it (Article I), and Hoops Rumors says so. Only $6,064,000 fits, not 120%."""
    edits = [hold("RDG", "non-bird", pay=3_000_000, offer=3_600_000), ROOM_FOR_16M, goats_at(210_000_000)]
    move = sign("Herons", "Dovetail", 6_064_000, 2, edits=edits)
    assert (move["verdict"], move["match"]["can"], move["match"]["way"]["rule"]) == ("legal", "yes", "S5")
    said = words("sign", "Herons", "Dovetail", 6_064_000, 2, "--data", league.folder)
    assert "They could match it with its taxpayer mid-level exception (rule S5)" in said
    assert "Only the CBA's own text" not in said
    assert sign("Herons", "Dovetail", 6_064_001, 2)["match"]["can"] == "no"


def test_matching_with_the_bi_annual_says_it_has_one_source(sign, words, league):
    edits = [hold("HCG", "non-bird", pay=3_000_000, offer=3_600_000), ROOM_FOR_16M]
    match = sign("Herons", "Dovetail", 5_477_000, 2, edits=edits)["match"]
    assert (match["can"], match["way"]["rule"], match["one_source"]) == ("yes", "S7", True)
    said = words("sign", "Herons", "Dovetail", 5_477_000, 2, "--data", league.folder)
    assert "Only the CBA's own text says a bi-annual exception can be used to match (rule S14)." in said


def test_an_old_team_is_not_ruled_out_when_his_years_are_not_known(sign):
    """120% of a full minimum is $2,622,139 for a 1-year player and $4,651,835 for one with 10."""
    row = hold("HCG", "non-bird", player=PEMBERLEY, pay=3_000_000, years="", offer=3_500_000)
    no_bi_annual = ("exceptions.csv", "HCG,2026-27,bi-annual,available,5477000", "HCG,2026-27,bi-annual,used up,0")
    match = sign("Herons", "Pemberley", 4_000_000, 2, edits=[row, no_bi_annual])["match"]
    assert match["can"] == "not sure"


def test_the_rules_named_cover_his_maximum_and_the_match(sign):
    assert "S9" in sign("Goats", "Dovetail", 49_488_300, 5, edits=[hold("RDG", "full bird")])["rules"]


def test_what_the_old_team_matches_with_is_named(sign, words, league):
    move = sign("Herons", "Dovetail", 4_000_000, 2, "--on", "2027-02-12", edits=[RESTRICTED])
    assert move["match"]["not_shrunk"] and {"S2", "S3", "S12", "S14", "T15"} <= set(move["rules"])
    said = words("sign", "Herons", "Dovetail", 4_000_000, 2, "--on", "2027-02-12", "--data", league.folder)
    assert "hasn't shrunk since January 10" in said


# Pay that isn't confirmed

PAY = "HCG,2026-27,9006,active,12000000,0,0,,yes,"
NOT_SURE = ("salaries.csv", f"{PAY},", f"{PAY}BALLDONTLIE,")


@pytest.mark.parametrize(("salary", "can"), [(7_923_342, "could likely match"), (7_923_343, "likely can't")])
def test_whether_his_old_team_can_match_names_the_pay_it_rests_on(sign, words, league, salary, can):
    """A dollar each side of the first apron, with a Gull whose pay isn't confirmed. The signing itself is legal."""
    move = sign("Herons", "Dovetail", salary, 2, edits=[RESTRICTED, ROOM_FOR_16M, NOT_SURE])
    assert (move["verdict"], move["rests_on"]) == ("legal", [])
    assert [fact["what"] for fact in move["match"]["rests_on"]] == ["whether Jasper Fairweather's salary is right"]
    assert can in words("sign", "Herons", "Dovetail", salary, 2, "--data", league.folder)


def test_full_bird_rights_do_not_rest_on_what_others_are_paid(sign):
    """They work over every line, and bring no lock."""
    row = "RDG,2026-27,9048,active,55000000,0,0,,yes,"
    unconfirmed = ("salaries.csv", f"{row},", f"{row}BALLDONTLIE,")
    move = sign("Goats", "Dovetail", 20_000_000, 5, edits=[hold("RDG", "full bird"), unconfirmed])
    assert (result(move), move["rests_on"]) == (("legal", "S3"), [])
