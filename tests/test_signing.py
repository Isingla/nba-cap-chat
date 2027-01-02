"""Signing a free agent, asked through the command line.

Expected answers are worked out by hand from the CBA, Articles II 7, VII 2(e), 3, 5 and 6, and IX.

Gulls: $201,091,658 against the aprons, locked under the first one ($209,015,000), 15 players, bi-annual $5,477,000.
Herons: $160,961,000, no lock, $4,000,000 under the cap, 11 players. $3,000,000 of the full mid-level and $1,000,001 of
the bi-annual are left. Goats: $221,686,001, no lock, 13 players, the taxpayer mid-level unused.
Crispin Dovetail has 8 years in the league, Applegate 1, Hartsock 11, Quimby 5, Oldcastle 12. Pemberley's aren't known.
"""

import pytest
from conftest import NO_CASH_YET

FIRST, SECOND = "first_apron", "second_apron"
HERONS_FULL = ("exceptions.csv", "PNH,2026-27,full mid-level,available,3000000")
HERONS_BI_ANNUAL = ("exceptions.csv", "PNH,2026-27,bi-annual,available,1000001,2027-04-11,,")
NO_BI_ANNUAL = (*HERONS_BI_ANNUAL, "PNH,2026-27,bi-annual,not available,,,,Used last season")
OVER_THE_CAP = ("salaries.csv", "PNH,2026-27,9063,active,45000000", "PNH,2026-27,9063,active,55000000")  # by $6,000,000
GULLS_ROOM = ("salaries.csv", "HCG,2026-27,9015", "PNH,2026-27,9015")


def goats_at(apron):
    """The Goats with that much against the aprons before the signing."""
    return ("salaries.csv", "RDG,2026-27,9048,active,55000000", f"RDG,2026-27,9048,active,{apron - 166_686_001}")


def reasons(move, rule):
    (way,) = [way for way in move["tried"] if way["rule"] == rule]
    return {why["why"]: why["by"] for why in way["why_not"]}


def result(move):
    return move["verdict"], move["way"] and move["way"]["rule"]


def broken(move):
    return {(check["rule"], check.get("why")) for check in move["checks"] if check["result"] == "broken"}


def doubts(move):
    return {doubt["rule"] for doubt in move["unclear"]}


# One dollar on either side of each exception


@pytest.mark.parametrize(
    ("team", "most", "years", "rule", "lock", "edits"),
    [
        ("Herons", 4_000_000, 4, "S1", None, []),
        (
            "Herons",
            15_044_000,
            4,
            "S4",
            FIRST,
            [OVER_THE_CAP, (*HERONS_FULL, "PNH,2026-27,full mid-level,available,15044000")],
        ),
        ("Goats", 6_064_000, 2, "S5", SECOND, [goats_at(210_000_000)]),
        ("Gulls", 5_477_000, 2, "S7", None, []),
        (
            "Herons",
            9_366_000,
            3,
            "S6",
            None,
            [OVER_THE_CAP, NO_BI_ANNUAL, (*HERONS_FULL, "PNH,2026-27,room mid-level,available,9366000")],
        ),
    ],
)
def test_each_tool_to_the_dollar(sign, team, most, years, rule, lock, edits):
    move = sign(team, "Dovetail", most, years, edits=edits)
    assert result(move) == ("legal", rule)
    assert move["way"]["left"] == 0
    assert (move["lock"] and move["lock"]["line"]) == lock
    move = sign(team, "Dovetail", most + 1, years)
    assert result(move) == ("not legal", None)
    assert reasons(move, rule)["too much"] == 1
    assert (move["fix"]["rule"], move["fix"]["most"], move["fix"]["less"]) == (rule, most, 1)


@pytest.mark.parametrize(
    ("team", "pay", "most_years", "rule", "edits"),
    [
        ("Herons", 4_000_000, 4, "S1", []),
        ("Herons", 3_000_000, 4, "S4", [OVER_THE_CAP]),
        ("Goats", 6_000_000, 2, "S5", [goats_at(210_000_000)]),
        ("Gulls", 5_000_000, 2, "S7", []),
        (
            "Herons",
            9_000_000,
            3,
            "S6",
            [OVER_THE_CAP, NO_BI_ANNUAL, (*HERONS_FULL, "PNH,2026-27,room mid-level,available,9366000")],
        ),
        ("Goats", "minimum", 2, "S8", []),
    ],
)
def test_each_tool_has_a_longest_deal(sign, team, pay, most_years, rule, edits):
    assert result(sign(team, "Dovetail", pay, most_years, edits=edits)) == ("legal", rule)
    move = sign(team, "Dovetail", pay, most_years + 1)
    assert move["verdict"] == "not legal"
    assert (rule, 1) in {
        (way["rule"], why["by"]) for way in move["tried"] for why in way["why_not"] if why["why"] == "too long"
    }


# The aprons


def test_the_full_mid_level_needs_the_team_to_end_up_at_or_under_the_first_apron(sign, league):
    edits = [goats_at(203_015_000)]  # $6,000,000 below it
    assert result(sign("Goats", "Dovetail", 6_000_000, 4, edits=edits)) == ("legal", "S4")
    move = sign("Goats", "Dovetail", 6_000_001, 4)
    assert result(move) == ("not legal", None)
    assert reasons(move, "S4") == {"over the line": 1}
    assert (move["fix"]["rule"], move["fix"]["most"]) == ("S4", 6_000_000)
    move = sign("Goats", "Dovetail", 6_000_001, 2)  # over it, he fits the taxpayer one instead
    assert result(move) == ("legal", "S5")
    assert reasons(move, "S4") == {"over the line": 1}


def test_the_taxpayer_mid_level_is_only_for_a_team_over_the_first_apron_afterwards(sign):
    move = sign("Goats", "Dovetail", 6_000_000, 2, "--all-ways", edits=[goats_at(203_015_000)])
    assert result(move) == ("legal", "S4")
    assert move["other_ways"] == []
    assert reasons(move, "S5") == {"not over the line": 0}


def test_the_taxpayer_mid_level_needs_the_team_to_end_up_at_or_under_the_second_apron(sign):
    edits = [goats_at(216_686_000)]  # $5,000,000 below it
    assert result(sign("Goats", "Dovetail", 5_000_000, 2, edits=edits)) == ("legal", "S5")
    move = sign("Goats", "Dovetail", 5_000_001, 2)
    assert result(move) == ("not legal", None)
    assert reasons(move, "S5") == {"over the line": 1}
    assert move["fix"]["less"] == 1


def test_a_team_locked_under_the_first_apron_cannot_go_over_it_with_a_minimum_deal(sign, league):
    """The Foxes are exactly on it."""
    move = sign("Foxes", "Dovetail", "minimum", 1)
    assert result(move) == ("not legal", None)
    assert reasons(move, "S8") == {"over the line": 1_506_253}
    assert move["fix"] is None


def test_a_team_over_the_second_apron_can_still_sign_for_the_minimum(sign):
    move = sign("Goats", "Dovetail", "minimum", 1)
    assert (result(move), move["lock"]) == (("legal", "S8"), None)
    move = sign("Goats", "Dovetail", 5_000_000, 1)
    assert result(move) == ("not legal", None)
    assert (move["fix"]["rule"], move["fix"]["most"]) == ("S8", 2_156_394)


def test_the_way_that_locks_the_team_least_comes_first(sign):
    """Cap room locks nothing. The full mid-level and the bi-annual both lock the team under the first apron."""
    move = sign(
        "Herons",
        "Dovetail",
        2_500_000,
        2,
        "--all-ways",
        edits=[(*HERONS_BI_ANNUAL, "PNH,2026-27,bi-annual,available,2600000,2027-04-11,,")],
    )
    assert [way["rule"] for way in [move["way"], *move["other_ways"]]] == ["S1", "S4", "S7"]
    assert [way["new_lock"] for way in [move["way"], *move["other_ways"]]] == [False, True, True]
    assert move["lock"] is None
    move = sign("Herons", "Dovetail", 2_500_000, 2)
    assert (move["way"]["rule"], move["other_ways"], move["more_ways"]) == ("S1", [], 2)


def test_words_say_when_the_signing_locks_the_team(words, sign, league):
    sign("Herons", "Dovetail", 3_000_000, 3, edits=[OVER_THE_CAP])
    said = words("sign", "Herons", "Dovetail", "$3M", 3, "--data", league.folder)
    assert "It locks the team under the first apron for the rest of the season (rule S4)." in said
    assert "S4 Full mid-level (signing) https://" in said
    said = words("sign", "Gulls", "Dovetail", 5_000_000, 2)  # already locked there
    assert "It locks" not in said
    assert "LEGAL, if the Gulls first waive a player (rule T15)" in said


def test_a_team_that_used_the_taxpayer_mid_level_has_no_first_apron_tool(sign):
    edits = [
        goats_at(200_000_000),
        (
            "exceptions.csv",
            "RDG,2026-27,taxpayer mid-level,available,6064000",
            "RDG,2026-27,taxpayer mid-level,used up,0",
        ),
        (
            "exceptions.csv",
            "RDG,2026-27,trade,available,2000000,2027-01-20,first apron,Made by trading Ulysses Thornbury",
            "RDG,2026-27,bi-annual,available,5477000,2027-04-11,,",
        ),
        ("hard_caps.csv", "RDG,2026-27,none,,,", "RDG,2026-27,second apron,S5,Used the taxpayer mid-level,2026-07-10"),
    ]
    move = sign("Goats", "Dovetail", 5_000_000, 2, edits=edits)
    assert result(move) == ("not legal", None)
    (way,) = [way for way in move["tried"] if way["rule"] == "S7"]
    assert way["barred_by"] == "S5"


def test_a_team_never_over_the_first_apron_can_still_use_the_rest_of_its_full_mid_level(sign):
    """CBA VII 6(f)(1): the taxpayer one is only used by a team that is over the first apron right after the signing."""
    edits = [
        goats_at(200_000_000),
        (
            "exceptions.csv",
            "RDG,2026-27,taxpayer mid-level,available,6064000",
            "RDG,2026-27,full mid-level,available,8980000",
        ),
        ("hard_caps.csv", "RDG,2026-27,none,,,", "RDG,2026-27,second apron,S5,Used the taxpayer mid-level,2026-07-10"),
    ]
    move = sign("Goats", "Dovetail", 8_980_000, 4, edits=edits)
    assert result(move) == ("legal", "S4")
    assert move["lock"]["line"] == FIRST
    move = sign("Goats", "Dovetail", 8_980_001, 4)
    assert reasons(move, "S4") == {"too much": 1}


def test_a_full_mid_level_barely_used_could_still_count_as_the_taxpayer_one(sign):
    """$1,000,000 used leaves $5,064,000 of the taxpayer one. We don't know how long those deals were."""
    edits = [
        goats_at(206_000_000),
        (
            "exceptions.csv",
            "RDG,2026-27,taxpayer mid-level,available,6064000",
            "RDG,2026-27,full mid-level,available,14044000",
        ),
    ]
    move = sign("Goats", "Dovetail", 5_064_000, 2, edits=edits)
    assert (result(move), doubts(move)) == (("can't tell", None), {"S5"})
    assert result(sign("Goats", "Dovetail", 5_064_001, 2)) == ("not legal", None)


def test_a_team_locked_only_by_its_full_mid_level_may_be_able_to_switch(sign):
    edits = [
        goats_at(206_000_000),
        (
            "exceptions.csv",
            "RDG,2026-27,taxpayer mid-level,available,6064000",
            "RDG,2026-27,full mid-level,available,14044000",
        ),
        ("hard_caps.csv", "RDG,2026-27,none,,,", "RDG,2026-27,first apron,S4,Signed someone,2026-07-10"),
    ]
    move = sign("Goats", "Dovetail", 5_000_000, 2, edits=edits)
    assert (result(move), doubts(move)) == (("can't tell", None), {"S5"})


def test_a_team_that_used_the_taxpayer_mid_level_cannot_sign_a_buyout_player_at_all(sign):
    edits = [
        goats_at(200_000_000),
        (
            "exceptions.csv",
            "RDG,2026-27,taxpayer mid-level,available,6064000",
            "RDG,2026-27,taxpayer mid-level,used up,0",
        ),
        ("hard_caps.csv", "RDG,2026-27,none,,,", "RDG,2026-27,second apron,S5,Used the taxpayer mid-level,2026-07-10"),
    ]
    assert result(sign("Goats", "Hartsock", "minimum", 1, edits=edits)) == ("not legal", None)
    assert result(sign("Goats", "Dovetail", "minimum", 1)) == ("legal", "S8")


# Cap room (S1) and the room mid-level (S6)


def test_using_cap_room_gives_up_the_exceptions_that_fill_it(sign):
    move = sign("Herons", "Dovetail", 4_000_000, 4)
    assert move["way"]["gives_up"] == [
        {"exception": "full mid-level", "amount": 3_000_000},
        {"exception": "bi-annual", "amount": 1_000_001},
    ]
    assert {"M7", "S1"} <= set(move["rules"])


@pytest.mark.parametrize(
    ("salary", "verdict"), [(3_371_034, "likely legal"), (3_371_035, "not legal"), (3_040_000, "legal")]
)
def test_room_that_is_only_there_if_a_picks_hold_gets_smaller_is_likely(sign, words, league, salary, verdict):
    """$4,000,000 of room less a hold of $960,000, or $628,966 after 60 of 174 days on March 10 (rule M6)."""
    hold = ("holds.csv", "PNH,2026-27,,none,,,,,,made up", "PNH,2026-27,9074,first-round pick,800000,,,,,made up")
    move = sign("Herons", "Dovetail", salary, 4, "--on", "2027-03-10", edits=[hold])
    assert move["verdict"] == verdict
    if verdict == "likely legal":
        (fact,) = move["rests_on"]
        assert fact["rule"] == "M6" and fact["both_sides"]["for"] and fact["both_sides"]["against"]


def test_cap_room_counts_the_players_a_team_holds(sign, league):
    """A $1,506,253 player and a hold of $2,449,421 for Quimby. Giving up its rights to him opens that much again."""
    hold = ("holds.csv", "PNH,2026-27,,none,,,,,,made up", "PNH,2026-27,9104,minimum,4000000,5,0,,,made up")
    move = sign("Herons", "Dovetail", 1_550_579, 4, edits=[hold])  # rather no lock with his rights lost than a lock
    assert move["way"]["renounces"] == []
    assert move["way"]["most"] == 1_550_579
    move = sign("Herons", "Dovetail", 3_900_000, 4)
    assert (result(move), move["way"]["most"]) == (("legal", "S1"), 4_000_000)
    assert [p["name"] for p in move["way"]["renounces"]] == ["Fergus Quimby"]


def test_a_team_under_the_cap_with_unused_exceptions_can_swap_them_for_the_room_mid_level(sign):
    unused = [
        (*HERONS_FULL, "PNH,2026-27,full mid-level,available,15044000"),
        (*HERONS_BI_ANNUAL, "PNH,2026-27,bi-annual,available,5477000,2027-04-11,,"),
    ]
    move = sign("Herons", "Dovetail", 9_366_000, 3, edits=unused)
    assert (result(move), len(move["way"]["gives_up"])) == (("legal", "S6"), 2)
    move = sign("Herons", "Dovetail", 9_366_001, 3)
    assert result(move) == ("legal", "S4")


def test_a_team_that_used_some_of_its_mid_level_never_gets_the_room_one(sign):
    move = sign("Herons", "Dovetail", 5_000_000, 3)
    assert "S6" not in {way["rule"] for way in move["tried"]}


# Minimum deals (S8). 107 of the season's 174 days are left on December 26, counting that day.


@pytest.mark.parametrize(
    ("player", "years", "pays", "counts", "top_up"),
    [
        ("Dovetail", 1, 2_156_394, 1_506_253, 0),  # $3,506,659 for 8 years, and the 2-year minimum of $2,449,421
        ("Dovetail", 2, 2_156_394, 2_156_394, 0),  # the league only helps with one-year deals
        ("Hartsock", 1, 2_383_843, 1_506_253, 0),  # $3,876,529 for 10 years or more
        ("Applegate", 1, 1_343_721, 1_343_721, 162_532),  # $2,185,116 for 1 year, counted at the 2-year minimum
        ("Applegate", 2, 1_343_721, 1_343_721, 162_532),
    ],
)
def test_what_a_minimum_deal_pays_and_counts(sign, player, years, pays, counts, top_up):
    deal = sign("Herons", player, "minimum", years)["deal"]
    assert (deal["pays"], deal["counts"], deal["top_up"]) == (pays, counts, top_up)


def test_a_minimum_deal_shrinks_by_the_day(sign):
    """106 of 174 days on December 27, and the last one on April 11, at $2,449,421 a season."""
    assert sign("Goats", "Dovetail", "minimum", 1, "--on", "2026-12-27")["deal"]["counts"] == 1_492_176
    assert sign("Goats", "Dovetail", "minimum", 1, "--on", "2027-04-11")["deal"]["counts"] == 14_077


def test_a_dollar_under_or_over_the_minimum(sign):
    assert broken(sign("Goats", "Dovetail", 2_156_393, 1)) == {("S8", "under his minimum")}
    assert result(sign("Goats", "Dovetail", 2_156_394, 1)) == ("legal", "S8")
    move = sign("Goats", "Dovetail", 2_156_395, 1)
    assert (move["verdict"], reasons(move, "S8")) == ("not legal", {"not the minimum": None})


# The deal itself: S9, S10 and S11


@pytest.mark.parametrize(
    ("player", "most"), [("Dovetail", 49_488_300), ("Applegate", 41_240_250), ("Oldcastle", 58_800_000)]
)
def test_the_maximum_goes_by_years_or_his_last_pay(sign, player, most):
    """105% of Oldcastle's $56,000,000 is more than the $57,736,350 for 10 years. The Herons get room for all of it."""
    edits = [
        ("salaries.csv", f"PNH,2026-27,{id_},active,{pay}", f"PNH,2026-27,{id_},active,1000000")
        for id_, pay in ((9063, 45000000), (9064, 35000000))
    ]
    assert result(sign("Herons", player, most, 4, edits=edits)) == ("legal", "S1")
    move = sign("Herons", player, most + 1, 4)
    assert broken(move) == {("S9", "over his maximum")}
    assert (move["fix"]["most"], move["fix"]["less"]) == (most, 1)


def test_unlikely_bonuses_count_in_the_exception_and_have_a_limit_of_15_percent(sign):
    assert result(sign("Herons", "Dovetail", 3_500_000, 2, "--unlikely-bonuses", "$500,000")) == ("legal", "S1")
    move = sign("Herons", "Dovetail", 3_500_000, 2, "--unlikely-bonuses", "$500,001")
    assert (move["verdict"], reasons(move, "S1")) == ("not legal", {"too much": 1})
    assert result(sign("Herons", "Dovetail", 3_000_000, 2, "--unlikely-bonuses", 450_000)) == ("legal", "S1")
    assert broken(sign("Herons", "Dovetail", 3_000_000, 2, "--unlikely-bonuses", 450_001)) == {
        ("S11", "bonuses too big")
    }


@pytest.mark.parametrize(
    ("raises", "verdict"), [("5", "legal"), ("-5%", "legal"), ("5.1", "not legal"), ("-5.1", "not legal")]
)
def test_raises_are_five_percent_at_most(sign, raises, verdict):
    move = sign("Herons", "Dovetail", 3_000_000, 2, f"--raise={raises}")
    assert move["verdict"] == verdict
    assert broken(move) == (set() if verdict == "legal" else {("S10", "raises too big")})


def test_five_seasons_are_too_many(sign):
    assert ("S10", "too many seasons") in broken(sign("Herons", "Dovetail", 3_000_000, 5))


# Dates: S12, S15 and S16


def test_exceptions_shrink_after_the_trade_deadline(sign):
    """February 12 is day 34 of 174. 34/174 of $5,477,000 is $1,070,218."""
    last = ["--on", "2027-02-11"], ["--on", "2027-02-12"]
    assert result(sign("Gulls", "Dovetail", 5_477_000, 2, *last[0])) == ("legal", "S7")
    assert result(sign("Gulls", "Dovetail", 4_406_782, 2, *last[1])) == ("legal", "S7")
    move = sign("Gulls", "Dovetail", 4_406_783, 2, *last[1])
    assert (move["verdict"], reasons(move, "S7")) == ("not legal", {"too much": 1})


def test_an_exception_used_since_january_10_shrinks_by_what_it_held_then(sign, league):
    """$5,477,000 then and $3,000,000 now: the same $1,070,218 comes off, which leaves $1,929,782."""
    with (league.folder / "january_10.csv").open("a") as file:
        file.write("HCG,2026-27,bi-annual,5477000,made up\n")
    edits = [("exceptions.csv", "HCG,2026-27,bi-annual,available,5477000", "HCG,2026-27,bi-annual,available,3000000")]
    assert result(sign("Gulls", "Dovetail", 1_929_782, 1, "--on", "2027-02-12", edits=edits)) == ("legal", "S7")
    assert reasons(sign("Gulls", "Dovetail", 1_929_783, 1, "--on", "2027-02-12"), "S7") == {"too much": 1}
    assert result(sign("Gulls", "Dovetail", 3_000_000, 1, "--on", "2027-02-11")) == ("legal", "S7")


def test_nobody_signs_once_the_regular_season_is_over(sign):
    move = sign("Goats", "Dovetail", "minimum", 1, "--on", "2027-04-11")
    assert result(move) == ("legal", "S8")
    assert [note["note"] for note in move["notes"]] == ["last day"]
    for day in ("2027-04-12", "2027-06-30"):
        move = sign("Goats", "Dovetail", "minimum", 1, "--on", day)
        assert (move["verdict"], broken(move)) == ("not legal", {("S15", "season over")})


def test_only_minimum_deals_can_be_signed_before_july_6(sign):
    summer = [
        ("league.json", "2026-12-26", "2026-07-05"),
        *NO_CASH_YET,
        ("hard_caps.csv", "2026-12-15", "2026-07-02"),
        ("hard_caps.csv", "2026-07-06", "2026-07-02"),
        ("hard_caps.csv", "2026-07-10", "2026-07-02"),
        ("hard_caps.csv", "2026-07-08", "2026-07-02"),
    ]
    move = sign("Herons", "Dovetail", 4_000_000, 2, edits=summer)
    assert (move["verdict"], broken(move)) == ("not legal", {("S15", "moratorium")})
    assert move["first_day"] == {"day": "2026-07-06", "verdict": "legal", "conditions": []}
    assert result(sign("Herons", "Dovetail", "minimum", 2)) == ("legal", "S8")
    assert sign("Herons", "Dovetail", "minimum", 2)["deal"]["pays"] == 3_506_659  # the whole season's
    move = sign("Herons", "Dovetail", 4_000_000, 2, "--on", "2026-07-06")
    assert (move["verdict"], [note["note"] for note in move["notes"]]) == ("legal", ["from noon"])


def test_a_player_on_waivers_can_only_be_claimed(sign, words):
    move = sign("Goats", "Quimby", "minimum", 1, "--on", "2026-12-27")
    assert (move["verdict"], broken(move)) == ("not legal", {("S16", "on waivers")})
    assert move["first_day"]["day"] == "2026-12-28"
    assert result(sign("Goats", "Quimby", "minimum", 1, "--on", "2026-12-28")) == ("likely legal", "S8")
    assert "The first day he could sign is December 28, 2026 (rule S16)." in words("sign", "Goats", "Quimby", "min", 1)


# The buyout rule (S13)


def test_a_player_let_go_from_a_big_deal_needs_a_team_under_the_first_apron(sign):
    """The 11-year minimum counts $1,506,253, so $207,508,747 is the most a team can have before it signs Hartsock."""
    move = sign("Goats", "Hartsock", "minimum", 1, edits=[goats_at(207_508_747)])
    assert result(move) == ("legal", "S8")
    assert move["lock"] == {"line": FIRST, "rule": "S13", "may_be_avoided_by": [], "depends_on": None}


def test_a_dollar_over_the_first_apron_the_buyout_rule_stops_it(sign):
    move = sign("Goats", "Hartsock", "minimum", 1, edits=[goats_at(207_508_748)])
    assert result(move) == ("not legal", None)
    assert reasons(move, "S8") == {"over the line": 1}
    assert "S13" in move["rules"]
    assert result(sign("Goats", "Dovetail", "minimum", 1)) == ("legal", "S8")  # he wasn't waived


@pytest.mark.parametrize(("old", "verdict"), [("15044000", "legal"), ("15044001", "not legal"), ("", "can't tell")])
def test_the_buyout_rule_starts_a_dollar_above_the_full_mid_level(sign, old, verdict):
    move = sign(
        "Goats", "Hartsock", "minimum", 1, edits=[("free_agents.csv", "2026-12-24,20000000", f"2026-12-24,{old}")]
    )
    assert move["verdict"] == verdict
    assert ("S13" in doubts(move)) == (old == "")


@pytest.mark.parametrize(("waived", "verdict"), [("2026-10-19", "legal"), ("2026-10-20", "not legal")])
def test_the_buyout_rule_is_only_for_players_let_go_during_the_season(sign, waived, verdict):
    edits = [("free_agents.csv", "2026-12-22,2026-12-24", f"{waived},2026-12-24")]
    assert sign("Goats", "Hartsock", "minimum", 1, edits=edits)["verdict"] == verdict


@pytest.mark.parametrize(("waived", "plays"), [("2027-03-01", True), ("2027-03-02", False)])
def test_a_player_waived_after_march_1_misses_the_playoffs(sign, waived, plays):
    edits = [
        ("league.json", "2026-12-26", "2027-03-04"),
        ("free_agents.csv", "2026-12-26,2026-12-28", f"{waived},2027-03-04"),
    ]
    move = sign("Goats", "Quimby", "minimum", 1, edits=edits)
    assert move["verdict"] == "likely legal"
    assert ("no playoffs" not in {note["note"] for note in move["notes"]}) == plays


# Players, teams and what isn't known


def test_a_player_who_is_not_on_the_list_gives_cant_tell(sign, words):
    for name in ("Dexter Coalbrook", "Zorgblat"):
        move = sign("Herons", name, 4_000_000, 1)
        assert (move["verdict"], doubts(move)) == ("can't tell", {"S8"})
        assert "S8 Minimum contracts (signing) https://" in words("sign", "Herons", name, 4_000_000, 1)


def test_a_player_with_a_contract_is_a_question(sign, words):
    (question,) = sign("Herons", "Horace Larkspur", 4_000_000, 1, code=1)
    assert question["options"][0]["team"] == "Harbor City Gulls"
    assert "can't be signed. Horace Larkspur plays for the Harbor City Gulls." in words(
        "sign", "Herons", "9002", 1, 1, code=1
    )


@pytest.mark.parametrize(
    ("typed", "about"),
    [
        (("Herons", "Dovetail", "lots", 1), "salary"),
        (("Herons", "Dovetail", "$0", 1), "salary"),
        (("Herons", "Dovetail", "$1,00", 1), "salary"),
        (("Herons", "Dovetail", 4_000_000, "two"), "seasons"),
        (("Herons", "Dovetail", 4_000_000, 0), "seasons"),
        (("Herons", "Dovetail", 4_000_000, 1, "--raise", "some"), "raise"),
        (("Herons", "Dovetail", 4_000_000, 1, "--unlikely-bonuses", "-1"), "bonuses"),
        (("Herrings", "Dovetail", 4_000_000, 1), "team"),
        (("Nowhere", "Zorgblat", 4_000_000, 1), "team"),
        (("Herons", "Dovetail", 4_000_000, 1, "--on", "tomorrow"), "day"),
    ],
)
def test_what_cannot_be_read_is_a_question(sign, typed, about):
    assert about in {question["about"] for question in sign(*typed, code=1)}


def test_unknown_years_only_matter_near_the_minimum_and_maximum(sign):
    assert result(sign("Herons", "Pemberley", 4_000_000, 1)) == ("legal", "S1")
    move = sign("Herons", "Pemberley", "minimum", 1)
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S8"})
    assert doubts(sign("Herons", "Pemberley", 1_500_000, 1)) == {"S8", "S9"}


def test_a_missing_salary_only_matters_when_it_could_change_the_answer(sign):
    """The Miners are locked under the second apron and one salary isn't known."""
    move = sign("Miners", "Dovetail", "minimum", 1)
    assert (move["verdict"], "M2" in doubts(move)) == ("can't tell", True)
    edits = [
        (
            "hard_caps.csv",
            "HCM,2026-27,second apron,T4,Combined two players in one trade,2026-07-10",
            "HCM,2026-27,none,,,",
        ),
        *NO_CASH_YET,
    ]
    assert result(sign("Miners", "Dovetail", "minimum", 1, edits=edits)) == ("legal", "S8")


def test_a_team_whose_exceptions_are_not_known_gives_cant_tell(sign, league):
    path = league.folder / "exceptions.csv"
    path.write_text("".join(row for row in path.open() if not row.startswith("PNH")))
    move = sign("Herons", "Dovetail", 5_000_000, 2)
    assert (move["verdict"], "S4" in doubts(move)) == ("can't tell", True)


def test_an_injured_player_exception_is_not_checked_yet(sign):
    edits = [
        (
            "exceptions.csv",
            "HCG,2026-27,bi-annual,available,5477000,2027-04-11,,",
            "HCG,2026-27,disabled player,available,5000000,2027-03-10,,For an injured player",
        )
    ]
    move = sign("Gulls", "Dovetail", 5_000_000, 1, edits=edits)
    assert (move["verdict"], doubts(move)) == ("can't tell", {"L15"})
    assert sign("Gulls", "Dovetail", 5_000_001, 1)["verdict"] == "not legal"
    assert sign("Gulls", "Dovetail", 5_000_000, 2)["verdict"] == "not legal"


def test_only_his_own_team_can_pay_more_than_its_exceptions(sign):
    """Rule S3. The rest of it is in test_signing_own.py."""
    hold = ("holds.csv", "HCG,2026-27,,none,,,,,,made up", "HCG,2026-27,9101,full bird,9000000,8,0,,,made up")
    move = sign("Gulls", "Dovetail", 7_000_000, 4, edits=[hold])
    assert result(move) == ("legal", "S3")
    assert sign("Goats", "Dovetail", 7_000_000, 4)["verdict"] == "not legal"


def test_a_player_who_may_be_restricted_is_not_called(sign):
    hold = ("holds.csv", "HCG,2026-27,,none,,,,,,made up", "HCG,2026-27,9101,full bird,9000000,8,,,,made up")
    move = sign("Herons", "Dovetail", 4_000_000, 2, edits=[hold])
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S14"})


# The roster (T15), and the team afterwards


def test_a_full_roster_first_has_to_waive_someone(sign):
    move = sign("Gulls", "Dovetail", 5_000_000, 1)
    assert [(c["rule"], c["players"]) for c in move["conditions"]] == [("T15", 1)]
    move = sign("Goats", "Dovetail", "minimum", 1)
    assert move["conditions"] == []


def test_the_cap_sheet_afterwards_has_him_and_what_he_used(ask):
    answer = ask("sign", "Gulls", "Dovetail", 4_000_000, 2, "--raise", 5, "--unlikely-bonuses", 100_000)
    (sheet,) = answer["cap_sheets"]
    assert sheet["apron_salary"]["amount"] == 205_191_658
    assert ("bi-annual", 1_377_000) in {(e["exception"], e["amount"]) for e in sheet["exceptions"]["list"]}
    later = {s["season"]: {p["name"]: p["cap_hit"] for p in s["players"]} for s in sheet["later_seasons"]}
    assert later["2027-28"]["Crispin Dovetail"] == 4_200_000
    (sheet,) = ask("sign", "Herons", "Dovetail", 4_000_000, 2)["cap_sheets"]
    assert sheet["cap_room"]["amount"] == 0
    assert {e["status"] for e in sheet["exceptions"]["list"]} == {"not available"}


def test_a_signing_that_is_not_legal_changes_nothing(ask):
    (sheet,) = ask("sign", "Gulls", "Dovetail", 9_000_000, 2)["cap_sheets"]
    assert sheet["apron_salary"]["amount"] == 201_091_658


def test_every_answer_names_its_rules_with_kind_and_link(ask):
    for typed in (
        ("Gulls", "Dovetail", 5_477_001, 2),
        ("Goats", "Hartsock", "minimum", 1),
        ("Herons", "Quimby", "min", 1),
    ):
        answer = ask("sign", *typed)
        (move,) = answer["moves"]
        assert move["rules"] and set(move["rules"]) <= set(answer["rules"])
        assert all(rule["kind"] and rule["link"].startswith("https://") for rule in answer["rules"].values())


# Cases the review found


NO_HOLDS = "{0},2026-27,,none,,,,,,made up"
HOLD = "{0},2026-27,9101,full bird,9000000,8,{1},,,made up"


@pytest.mark.parametrize(("salary", "seasons", "less"), [(5_477_000, 3, 0), (6_000_000, 4, 523_000)])
def test_a_shorter_deal_can_pay_more_than_the_minimum(sign, words, salary, seasons, less):
    fix = sign("Gulls", "Dovetail", salary, seasons)["fix"]
    assert fix == {"rule": "S7", "most": 5_477_000, "less": less, "seasons": 2, "rights": None, "steps_down": False}
    said = words("sign", "Gulls", "Dovetail", salary, seasons)
    cut = f"offer 2 seasons instead of {seasons}" + (" and $523,000 less" if less else "")
    assert f"To make it work, {cut}. The most the team can pay him for 2 seasons is $5,477,000" in said


def test_no_minimum_is_suggested_for_a_player_whose_years_are_not_known(sign):
    move = sign("Goats", "Pemberley", 5_000_000, 1)
    assert (move["verdict"], move["fix"]) == ("not legal", None)


def test_giving_up_a_held_player_opens_an_empty_spot_before_the_season(sign):
    """Ten players and a $2,449,421 hold on October 1. Without him it's one empty spot more, $1,357,763 (M6)."""
    edits = [
        ("league.json", "2026-12-26", "2026-10-01"),
        ("hard_caps.csv", "2026-12-15", "2026-07-08"),
        ("salaries.csv", "PNH,2026-27,9073,active,2449421,0,0,,yes,,,made up\n", ""),
        ("holds.csv", NO_HOLDS.format("PNH"), "PNH,2026-27,9104,minimum,4000000,5,0,,,made up"),
    ]
    move = sign("Herons", "Dovetail", 5_091_658, 4, edits=edits)
    assert result(move) == ("legal", "S1") and [p["name"] for p in move["way"]["renounces"]] == ["Fergus Quimby"]
    assert result(sign("Herons", "Dovetail", 5_091_659, 4))[0] == "not legal"


def test_exceptions_lost_to_real_room_stay_lost(ask, league):
    """$14,000,000 under the cap, the Herons have already lost their $4,000,001 of exceptions (M7)."""
    folder = league("salaries.csv", "PNH,2026-27,9063,active,45000000", "PNH,2026-27,9063,active,35000000")
    answer = ask("sign", "Herons", "Dovetail", 11_000_000, 4, "--data", folder)
    assert result(answer["moves"][0]) == ("legal", "S1")
    left = {e["exception"]: e["status"] for e in answer["cap_sheets"][0]["exceptions"]["list"]}
    assert left == {"full mid-level": "not available", "bi-annual": "not available"}


@pytest.mark.parametrize("offer", ["9500000", ""])
def test_no_other_team_has_to_match_when_his_own_team_signs_him(sign, offer):
    """His open $9,500,000 offer goes when he signs, so the Gulls end up at $206,091,658."""
    move = sign(
        "Gulls", "Dovetail", 5_000_000, 2, edits=[("holds.csv", NO_HOLDS.format("HCG"), HOLD.format("HCG", offer))]
    )
    if offer:
        assert result(move) == ("legal", "S3") and move["after"]["apron_salary"]["amount"] == 206_091_658
    assert "S14" not in doubts(move)


def test_a_lock_that_may_come_is_named(sign, words, league):
    move = sign("Herons", "Hartsock", "minimum", 1, edits=[("free_agents.csv", "2026-12-24,20000000", "2026-12-24,")])
    assert result(move) == ("legal", "S8")
    assert (move["lock"]["line"], move["lock"]["rule"]) == (FIRST, "S13") and "S13" in move["rules"]
    said = words("sign", "Herons", "Hartsock", "minimum", 1, "--data", league.folder)
    assert (
        "It may lock the team under the first apron for the rest of the season (rule S13). We don't know what" in said
    )


def test_a_lock_is_named_when_the_way_is_unclear(words):
    said = words("sign", "Miners", "Dovetail", 3_000_000, 1)
    assert "depends on what is unclear, and it would lock the team under the first apron (rule S4)" in said


def test_a_raise_is_not_a_minimum_deal(sign):
    move = sign("Goats", "Dovetail", "minimum", 2, "--raise", 5)
    assert move["verdict"] == "not legal" and reasons(move, "S8") == {"not the minimum": None}
    assert result(sign("Goats", "Dovetail", "minimum", 1, "--raise", 5)) == ("legal", "S8")  # there is no second season


def test_a_team_whose_lock_is_not_known_may_have_used_the_taxpayer_mid_level(sign, league):
    edits = [
        goats_at(200_000_000),
        ("hard_caps.csv", "RDG,2026-27,none,,,,made up\n", ""),
        (
            "exceptions.csv",
            "RDG,2026-27,taxpayer mid-level,available,6064000,",
            "RDG,2026-27,taxpayer mid-level,used up,0,",
        ),
        (
            "exceptions.csv",
            "RDG,2026-27,trade,",
            "RDG,2026-27,bi-annual,available,5477000,2027-04-11,,,,made up,\nRDG,2026-27,trade,",
        ),
    ]
    move = sign("Goats", "Dovetail", 5_000_000, 1, edits=edits)
    assert move["verdict"] == "not legal" and "barred" in reasons(move, "S7")
    assert sign("Goats", "Hartsock", "minimum", 1)["verdict"] == "not legal"
    league("exceptions.csv", "RDG,2026-27,taxpayer mid-level,used up,0,2027-04-11,,,,made up,\n", "")
    move = sign("Goats", "Dovetail", 5_000_000, 1)
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S5"})
    assert "S5" in doubts(sign("Goats", "Hartsock", "minimum", 1))


def test_signing_a_player_another_team_holds_says_nothing_new_about_holds(ask, league):
    league("holds.csv", NO_HOLDS.format("PNH") + "\n", "")
    folder = league("holds.csv", NO_HOLDS.format("HCG"), HOLD.format("HCG", "0"))
    before = ask("sheet", "Herons", "--data", folder)["cap_sheets"][0]["holds"]["status"]
    after = ask("sign", "Herons", "Dovetail", "minimum", 1, "--data", folder)["cap_sheets"][0]["holds"]["status"]
    assert before == after == "unknown"


def test_a_later_day_says_when_a_player_has_to_go_first(words):
    said = words("sign", "Gulls", "Quimby", "minimum", 1, "--on", "2026-12-27")
    assert "On December 28, 2026 it would likely be legal, if the Gulls first waive a player (rule T15)." in said


def test_an_exception_that_has_shrunk_names_the_rule(ask, words):
    typed = ("Gulls", "Dovetail", 4_400_000, 2, "--on", "2027-02-12")
    assert "S12" in ask("sign", *typed)["moves"][0]["rules"]
    assert "$4,406,782, counting what it has lost since January 10 (rule S12)" in words("sign", *typed)
    assert "S12" not in ask("sign", *typed[:-1], "2027-02-11")["moves"][0]["rules"]


def test_a_dollar_over_a_first_years_minimum_still_counts_as_two_years(sign):
    """Applegate's minimum is $1,343,721. Two years' is $1,506,253."""
    assert sign("Herons", "Applegate", 1_343_722, 1)["deal"]["top_up"] == 162_531


def test_how_far_a_deal_is_under_the_minimum_or_over_the_maximum(sign):
    (check,) = [c for c in sign("Goats", "Dovetail", 2_000_000, 1)["checks"] if c.get("why") == "under his minimum"]
    assert (check["limit"], check["by"]) == (2_156_394, 156_394)
    move = sign("Goats", "Dovetail", 49_000_000, 1, "--unlikely-bonuses", 488_301)  # his maximum is $49,488,300
    (check,) = [c for c in move["checks"] if c.get("why") == "over his maximum"]
    assert check["by"] == 1


def test_july_1_starts_a_season_the_data_does_not_have(sign, words):
    assert sign("Goats", "Dovetail", "minimum", 1, "--on", "2027-06-30")["verdict"] == "not legal"
    said = words("sign", "Goats", "Dovetail", "minimum", 1, "--on", "2027-07-01", code=1)
    assert "days up to June 30, 2027" in said
