"""The most a team can offer a free agent, asked through the command line by leaving out the salary.

Expected answers are worked out by hand from the CBA, Articles II 7, VII 5 and 6, and IX. The teams and players are
described at the top of test_signing.py and test_signing_own.py. A minimum deal on December 26 pays 107/174 of the
season's: $2,156,394 for Dovetail (8 years) and $1,750,054 for Quimby (5).
"""

import pytest
from conftest import LEAGUE
from test_signing import FIRST, HERONS_FULL, OVER_THE_CAP, SECOND, broken, doubts, goats_at, reasons
from test_signing_own import APPLEGATE, NONE, STEP_DOWN, called, hold

from nba_cap.data import load
from nba_cap.engine import answer

DOVETAILS_MINIMUM = 2_156_394
FULL_MID_LEVEL = [OVER_THE_CAP, (*HERONS_FULL, "PNH,2026-27,full mid-level,available,15044000")]
LEGAL = {"legal", "likely legal", "we say legal"}


def most(move):
    found = move["most_offer"]
    return move["verdict"], found["salary"], found["seasons"], move["way"] and move["way"]["rule"]


@pytest.mark.parametrize(
    ("team", "salary", "seasons", "raises", "rule", "edits"),
    [
        ("Gulls", 5_477_000, 2, 5, "S7", []),
        ("Herons", 4_000_000, 4, 5, "S1", []),
        ("Herons", 15_044_000, 4, 5, "S4", FULL_MID_LEVEL),
        ("Goats", 6_064_000, 2, 5, "S5", [goats_at(210_000_000)]),
        ("Goats", 5_000_000, 2, 5, "S5", [goats_at(216_686_000)]),  # all that fits under the second apron
        ("Goats", DOVETAILS_MINIMUM, 2, 0, "S8", []),
        ("Goats", 49_488_300, 5, 8, "S3", [hold("RDG", "full bird")]),
        ("Goats", 15_750_000, 4, 8, "S3", [hold("RDG", "early bird")]),
        ("Goats", 10_800_000, 4, 5, "S3", [hold("RDG", "non-bird")]),
        ("Gulls", 7_923_342, 5, 8, "S3", [hold("HCG", "full bird")]),  # up to the first apron, where they are locked
        ("Goats", 12_000_000, 5, 8, "S3", [hold("RDG", "full bird", declined=12_000_000)]),
    ],
)
def test_the_most_to_the_dollar(sign, team, salary, seasons, raises, rule, edits):
    move = sign(team, "Dovetail", edits=edits)
    assert most(move) == ("legal", salary, seasons, rule)
    assert move["most_offer"]["raise_percent"] == raises
    typed = salary, seasons, *(("--raise", raises) if raises else ())
    assert sign(team, "Dovetail", *typed)["verdict"] == "legal"
    for longer in range(1, 6):
        assert sign(team, "Dovetail", salary + 1, longer)["verdict"] not in LEGAL
    if seasons < 5:
        assert sign(team, "Dovetail", salary, seasons + 1)["verdict"] == "not legal"


@pytest.mark.parametrize("team", ["Gulls", "Herons", "Goats", "Foxes", "Miners"])
@pytest.mark.parametrize(
    ("player", "day"),
    [
        ("Dovetail", "2027-02-15"),
        ("Applegate", "2026-12-28"),
        ("Hartsock", "2027-02-15"),
        ("Pemberley", "2026-12-28"),
        ("Oldcastle", "2026-12-28"),
    ],
)
def test_nothing_bigger_is_legal(sign, team, player, day):
    """Amounts all the way up, for each length, on days before and after exceptions shrink."""
    found = sign(team, player, "--on", day)["most_offer"]
    if found["salary"]:
        assert sign(team, player, found["salary"], found["seasons"], "--on", day)["verdict"] in LEGAL
    for seasons in (1, 2, 4):
        for more in (1, 700_000, 9_000_000):
            assert (
                sign(team, player, (found["salary"] or 2_400_000) + more, seasons, "--on", day)["verdict"] not in LEGAL
            )


def test_the_most_for_a_deal_of_one_length(sign):
    """The bi-annual is only for two seasons. Early Bird rights need two, and non-Bird ones pay 120%."""
    assert most(sign("Gulls", "Dovetail", "most", 1)) == ("legal", 5_477_000, 1, "S7")
    move = sign("Gulls", "Dovetail", "most", 3)
    assert most(move) == ("not legal", None, None, None)
    assert move["most_offer"]["asked_seasons"] == 3
    move = sign("Goats", "Dovetail", "most", 1, edits=[hold("RDG", "early bird")])
    assert most(move) == ("legal", 10_800_000, 1, "S3")
    assert move["most_offer"]["raise_percent"] is None


# Locks


def test_an_offer_that_locks_the_team_comes_with_the_most_that_does_not(sign, words, league):
    move = sign("Herons", "Dovetail", edits=FULL_MID_LEVEL)
    assert move["lock"]["line"] == FIRST
    without = move["most_offer"]["without_lock"]
    assert (without["deal"]["pays"], without["deal"]["seasons"], without["way"]["rule"]) == (DOVETAILS_MINIMUM, 2, "S8")
    assert without["lock"] is None and sign("Herons", "Dovetail", DOVETAILS_MINIMUM + 1, 2)["lock"]["line"] == FIRST
    said = words("sign", "Herons", "Dovetail", "--data", league.folder)
    assert "The most the Pinewood Herons can offer Crispin Dovetail is $15,044,000 this season, on a deal of 4" in said
    assert "It locks the team under the first apron for the rest of the season (rule S4)." in said
    assert "The most it can offer without that lock is $2,156,394 this season, on a deal of 2 seasons" in said


def test_a_lock_under_the_second_apron_counts_too(sign):
    move = sign("Goats", "Dovetail", edits=[goats_at(210_000_000)])
    assert move["lock"]["line"] == SECOND
    assert move["most_offer"]["without_lock"]["deal"]["pays"] == DOVETAILS_MINIMUM


def test_when_every_offer_locks_the_team_it_says_so(sign, words):
    """Hartsock was let go from a big deal, so signing him for anything is a lock (S13)."""
    move = sign("Herons", "Hartsock")
    assert most(move) == ("legal", 4_000_000, 4, "S1")
    assert move["lock"]["rule"] == "S13" and move["most_offer"]["without_lock"] is None
    assert "We found no offer that surely avoids that lock" in words("sign", "Herons", "Hartsock")


def test_no_lock_no_second_offer(sign, words):
    assert sign("Gulls", "Dovetail")["most_offer"]["without_lock"] is None
    assert "that lock" not in words("sign", "Gulls", "Dovetail")


# Nothing at all


def test_a_team_that_can_offer_nothing_says_why(sign, words):
    """The Foxes are exactly on the line they are locked under, and a minimum deal counts $1,506,253."""
    move = sign("Foxes", "Dovetail")
    assert most(move) == ("not legal", None, None, None)
    assert reasons(move, "S8") == {"over the line": 1_506_253}
    said = words("sign", "Foxes", "Dovetail")
    assert "The Lakeport Foxes can't offer Crispin Dovetail anything." in said
    assert "it would be $1,506,253 over" in said


def test_nobody_can_be_signed_after_the_season(sign, words):
    move = sign("Goats", "Dovetail", "--on", "2027-04-12")
    assert (most(move)[:2], broken(move)) == (("not legal", None), {("S15", "season over")})
    assert move["most_offer"]["later"] is None


def test_a_player_on_waivers_shows_the_most_from_the_day_he_is_free(sign, words):
    move = sign("Herons", "Quimby")
    assert (most(move)[:2], broken(move)) == (("not legal", None), {("S16", "on waivers")})
    later = move["most_offer"]["later"]
    assert (later["day"], *most(later)) == ("2026-12-28", "likely legal", 4_000_000, 4, "S1")
    assert "From December 28, 2026 the most is $4,000,000 this season" in words("sign", "Herons", "Quimby")


def test_a_minimum_that_is_the_most_later_goes_by_the_later_day(sign):
    """105 of 174 days are left on December 28, at $2,845,877 a season."""
    assert sign("Goats", "Quimby")["most_offer"]["later"]["most_offer"]["salary"] == 1_717_343


def test_a_later_most_shows_its_lock_and_what_it_rests_on(sign, words, league):
    pay = "PNH,2026-27,9063,active,{},0,0,,yes,{},"
    row = ("salaries.csv", pay.format(45000000, ""), pay.format(55000000, "ESPN"))
    later = sign("Herons", "Quimby", edits=[row, FULL_MID_LEVEL[1]])["most_offer"]["later"]
    assert most(later) == ("likely legal", 15_044_000, 4, "S4") and later["lock"]["line"] == FIRST
    said = words("sign", "Herons", "Quimby", "--data", league.folder)
    assert "From December 28, 2026 the most is $15,044,000 this season, on a deal of 4 seasons, with its full" in said
    assert "It locks the team under the first apron" in said and "The most it can offer without that lock is" in said
    assert "Leopold Marchbanks's salary is right" in said


def test_a_later_day_we_cannot_tell_about_is_still_named(words):
    assert "From December 28, 2026 we can't tell what the most is." in words("sign", "Miners", "Quimby")


# How sure it is


def test_a_most_that_rests_on_an_unconfirmed_amount_names_it(sign, words, league):
    pay = "PNH,2026-27,9063,active,{},0,0,,yes,{},"
    row = ("salaries.csv", pay.format(45000000, ""), pay.format(45000000, "ESPN"))
    move = sign("Herons", "Dovetail", edits=[row])
    assert most(move)[0] == "likely legal" and move["rests_on"][0]["figure"]["amount"] == 45_000_000
    assert move["most_offer"]["above"]["verdict"] == "likely not legal"
    said = words("sign", "Herons", "Dovetail", "--data", league.folder)
    assert "can offer Crispin Dovetail is likely $4,000,000" in said
    assert "Leopold Marchbanks's salary is right" in said and "the real limit could be higher" in said


def test_a_most_that_is_our_own_call_shows_it(sign, words, league):
    """For one season, giving up a restricted player's early Bird rights is all that can pay him so much."""
    move = sign("Goats", "Dovetail", "most", 1, edits=[hold("RDG", "early bird", offer=5_000_000)])
    assert most(move) == ("we say legal", 10_800_000, 1, "S3") and called(move) == [STEP_DOWN]
    assert "Our own call, not confirmed" in words("sign", "Goats", "Dovetail", "most", 1, "--data", league.folder)


def test_a_bigger_offer_we_cannot_rule_out_is_named(sign, words, league):
    """After 8 years, awards can lift a player with full Bird rights to 35% of the cap on a five-season deal."""
    edits = [hold("RDG", "full bird"), ("awards.csv", "2025-26,MVP,9033,made up\n", "")]
    move = sign("Goats", "Dovetail", edits=edits)
    above = move["most_offer"]["above"]
    assert (above["verdict"], above["salary"], above["seasons"]) == ("can't tell", 57_736_350, 5)
    assert {doubt["rule"] for doubt in above["unclear"]} == {"S9"} and "S9" in move["rules"]
    said = words("sign", "Goats", "Dovetail", "--data", league.folder)
    assert "It may be able to offer more, up to $57,736,350" in said and "who won every award for 2025-26" in said


def test_when_a_fact_is_missing_for_any_offer_the_most_is_cant_tell(sign, words):
    move = sign("Miners", "Dovetail")
    assert most(move)[:2] == ("can't tell", None) and "M2" in doubts(move)
    assert "We can't tell what the most is" in words("sign", "Miners", "Dovetail")


def test_a_player_whose_years_are_not_known(sign):
    """Any number of years gives the Herons the same $4,000,000. For the Goats only his minimum is left."""
    assert most(sign("Herons", "Pemberley")) == ("legal", 4_000_000, 4, "S1")
    assert sign("Herons", "Pemberley")["most_offer"]["above"] is None
    assert (most(sign("Goats", "Pemberley"))[:2], doubts(sign("Goats", "Pemberley"))) == (("can't tell", None), {"S8"})


def test_a_player_who_is_not_on_the_list_gives_cant_tell(sign, words):
    for name in ("Dexter Coalbrook", "Zorgblat"):
        assert (sign("Herons", name)["verdict"], doubts(sign("Herons", name))) == ("can't tell", {"S8"})
        assert "how long" in (said := words("sign", "Herons", name)) or "who Zorgblat is" in said


def test_no_ceiling_is_given_when_nothing_we_know_sets_one(sign, words, league):
    """105% of pay nobody has reported could be any amount (S9)."""
    edits = [
        ("salaries.csv", "PNH,2026-27,9063,active,45000000", "PNH,2026-27,9063,active,1000000"),
        ("salaries.csv", "PNH,2026-27,9064,active,35000000", "PNH,2026-27,9064,active,1000000"),
        ("free_agents.csv", "9101,8,9000000", "9101,8,"),
    ]
    move = sign("Herons", "Dovetail", edits=edits)
    assert most(move)[:3] == ("legal", 49_488_300, 4)
    assert move["most_offer"]["above"]["verdict"] == "can't tell" and move["most_offer"]["above"]["salary"] is None
    assert "It may be able to offer more, but we can't tell:" in words(
        "sign", "Herons", "Dovetail", "--data", league.folder
    )


def test_the_ceiling_counts_every_number_of_years_he_may_have(sign, words, league):
    """With 10 years or more in the league Pemberley's maximum is $57,736,350."""
    move = sign("Goats", "Pemberley", edits=[("holds.csv", NONE.format("RDG") + "\n", "")])
    assert most(move)[:2] == ("can't tell", None)
    assert move["most_offer"]["up_to"]["salary"] == 57_736_350
    said = words("sign", "Goats", "Pemberley", "--data", league.folder)
    assert "At the very most it's $57,736,350" in said and "how long Augustin Pemberley has been in the league" in said


# Offer sheets


def test_an_offer_sheet_has_its_own_most(sign, words, league):
    """With one year in the league, $15,044,000 is the most, whatever room the team has (S14)."""
    edits = [
        hold("HCG", "minimum", player=APPLEGATE, pay=1_357_763, years=1, offer=2_185_116, rights="early bird"),
        ("salaries.csv", "PNH,2026-27,9063,active,45000000", "PNH,2026-27,9063,active,5000000"),
    ]
    move = sign("Herons", "Applegate", edits=edits)
    assert most(move) == ("legal", 15_044_000, 4, "S1")
    assert move["most_offer"]["stopped_by"]["rule"] == "S14"
    assert "S14" in [condition["rule"] for condition in move["conditions"]]
    said = words("sign", "Herons", "Applegate", "--data", league.folder)
    assert "An offer sheet can't be bigger for a player with one or two years in the league (rule S14)." in said


# What it says


def test_it_names_what_stops_a_bigger_offer(words, league):
    folder = league(*hold("HCG", "full bird"))
    assert "A dollar more would put the team over the first apron (rule M4)." in words(
        "sign", "Gulls", "Dovetail", "--data", folder
    )


def test_every_answer_names_its_rules_and_never_what_he_is_worth(ask, words):
    for typed in (("Gulls", "Dovetail"), ("Herons", "Hartsock"), ("Foxes", "Dovetail"), ("Goats", "Quimby")):
        answer = ask("sign", *typed)
        (move,) = answer["moves"]
        assert move["rules"] and set(move["rules"]) <= set(answer["rules"])
        assert all(rule["kind"] and rule["link"].startswith("https://") for rule in answer["rules"].values())
        said = words("sign", *typed).lower()
        assert not any(word in said for word in ("worth", "accept", "overpaid", "underpaid"))


def test_the_cap_sheet_afterwards_has_him_at_that_pay(ask):
    (sheet,) = ask("sign", "Gulls", "Dovetail")["cap_sheets"]
    assert sheet["apron_salary"]["amount"] == 206_568_658
    (sheet,) = ask("sign", "Foxes", "Dovetail")["cap_sheets"]
    assert sheet["apron_salary"]["amount"] == 209_015_000


@pytest.mark.parametrize("extra", [("--raise", 5), ("--option",), ("--unlikely-bonuses", 100_000)])
def test_terms_without_a_salary_are_a_question(sign, extra):
    (question,) = sign("Gulls", "Dovetail", *extra, code=1)
    assert "needs a salary" in question["problem"]


def test_a_salary_of_zero_is_not_the_most():
    """A caller that isn't the command line can send a number."""
    league = load(LEAGUE)
    for asked in ({"salary": 0, "seasons": 2}, {"salary": "most", "seasons": 0}):
        found = answer(league, moves=[{"kind": "sign", "team": "Gulls", "player": "Dovetail"} | asked])
        assert found["questions"] and not found["moves"]


def test_a_salary_without_years_is_a_question(sign):
    assert [question["about"] for question in sign("Gulls", "Dovetail", 5_000_000, code=1)] == ["seasons"]


def test_an_ordinary_signing_has_no_most(sign):
    assert sign("Gulls", "Dovetail", 5_000_000, 2)["most_offer"] is None


def test_the_most_when_his_years_are_not_known_but_his_last_pay_was_near_the_maximum(sign):
    """The Herons have room. 25% of the cap is fine for any number of years, so it has to be tried."""
    edits = [
        ("free_agents.csv", "9105,,3000000", "9105,,52000000"),
        ("salaries.csv", "9063,active,45000000,", "9063,active,3000000,"),
        ("salaries.csv", "9064,active,35000000,", "9064,active,3000000,"),
    ]
    assert sign("Herons", "Pemberley", edits=edits)["most_offer"]["salary"] == 41_240_250
    assert sign("Herons", "Pemberley", 41_240_250, 4)["verdict"] == "legal"
