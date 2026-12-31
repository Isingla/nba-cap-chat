"""An offer to a free agent whose years in the league aren't known, asked through the command line (S8, S9).

Augustin Pemberley's aren't. He made $3,000,000 last season. Whatever they are, the most he can be paid is $57,736,350
(10 years or more), $49,488,300 (7 to 9) or $41,240,250 (fewer). The teams are described at the top of test_signing.py.
On December 26 a minimum deal pays 107/174 of the season's: from $834,946 for a first-year player to $2,383,843 for one
with 10 years.
"""

import pytest
from conftest import NO_CASH_YET
from test_signing import OVER_THE_CAP, broken, doubts, reasons, result
from test_signing_own import PEMBERLEY, hold

BIG_ROOM = ("salaries.csv", "PNH,2026-27,9063,active,45000000", "PNH,2026-27,9063,active,1000000")
MORE_ROOM = ("salaries.csv", "PNH,2026-27,9064,active,35000000", "PNH,2026-27,9064,active,1000000")  # $82,000,000
MAXIMUMS = ("$41,240,250", "$49,488,300")  # what an answer can't call his


@pytest.mark.parametrize("salary", [42_000_000, 50_000_000, 57_736_350, 57_736_351, 60_000_000])
def test_an_offer_too_big_for_any_number_of_years_is_not_legal(ask, sign, words, salary):
    """The Herons have $4,000,000 to spend, whatever his years are."""
    move = sign("Herons", "Pemberley", salary, 2)
    assert (move["verdict"], move["unclear"], move["after"], move["lock"]) == ("not legal", [], None, None)
    assert reasons(move, "S1") == {"too much": salary - 4_000_000}
    assert (move["fix"]["rule"], move["fix"]["most"]) == ("S1", 4_000_000)
    rules = ask("sign", "Herons", "Pemberley", salary, 2)["rules"]
    assert all(rules[rule]["kind"] and rules[rule]["link"].startswith("https://") for rule in ("S1", "S9"))
    said = words("sign", "Herons", "Pemberley", salary, 2)
    assert f"the most is $4,000,000, so this is ${salary - 4_000_000:,} too much" in said
    assert "We don't know how long Augustin Pemberley has been in the league, but no number of years" in said
    assert not any(one in said for one in MAXIMUMS)


def test_over_every_maximum_it_gives_the_highest_and_never_calls_it_his(sign, words, league):
    """With $82,000,000 of room only the maximum stops it."""
    edits = [BIG_ROOM, MORE_ROOM]
    move = sign("Herons", "Pemberley", 57_736_351, 2, edits=edits)
    assert (move["verdict"], broken(move)) == ("not legal", {("S9", "over his maximum")})
    said = words("sign", "Herons", "Pemberley", 57_736_351, 2, "--data", league.folder)
    assert "however long he has been in the league, Augustin Pemberley can't be paid more than $57,736,350" in said
    assert "at least $1 too much (rule S9)" in said and "no way to pay" not in said
    assert not any(one in said for one in MAXIMUMS)
    for salary in (57_736_350, 42_000_000):  # legal with 10 years or more
        assert (sign("Herons", "Pemberley", salary, 2)["verdict"]) == "can't tell"
        assert doubts(sign("Herons", "Pemberley", salary, 2)) == {"S8", "S9"}


def test_under_every_minimum_it_gives_the_lowest(sign, words):
    move = sign("Herons", "Pemberley", 834_945, 1)
    assert (move["verdict"], broken(move)) == ("not legal", {("S8", "under his minimum")})
    said = words("sign", "Herons", "Pemberley", 834_945, 1)
    assert (
        "Augustin Pemberley's minimum for the rest of this season is at least $834,946" in said
        and "at least $1 too little" in said
    )
    assert doubts(sign("Herons", "Pemberley", 834_946, 1)) == {"S8", "S9"}


def test_a_minimum_deal_nobody_could_sign_is_not_legal(sign, words):
    """The Foxes are exactly on the line they are locked under. On a one-year deal anyone counts at least $1,506,253."""
    move = sign("Foxes", "Pemberley", "minimum", 1)
    assert result(move) == ("not legal", None) and set(reasons(move, "S8")) == {"over the line"}
    said = words("sign", "Foxes", "Pemberley", "minimum", 1)
    assert "for 1 season, paid his minimum this season." in said and "None" not in said
    move = sign("Goats", "Pemberley", "minimum", 1, "--on", "2027-04-12")
    assert (move["verdict"], broken(move)) == ("not legal", {("S15", "season over")})
    assert sign("Goats", "Pemberley", "minimum", 1)["verdict"] == "can't tell"


def test_a_different_rule_can_stop_it_for_different_years(sign, words, league):
    """The Gulls have $1,506,252 left under the first apron. Anyone counts at least a two-year player's minimum there,
    $1,506,253, and $1,400,000 is under the minimum of anyone with two years or more."""
    pay = "HCG,2026-27,9006,active,{},"
    move = sign(
        "Gulls", "Pemberley", 1_400_000, 1, edits=[("salaries.csv", pay.format(12000000), pay.format(18417090))]
    )
    assert (move["verdict"], reasons(move, "S7")) == ("not legal", {"over the line": 1})
    assert set(move["rules"]) >= {"S8", "M4"}
    said = words("sign", "Gulls", "Pemberley", 1_400_000, 1, "--data", league.folder)
    assert "which rule stops it depends on how long Augustin Pemberley has been in the league" in said
    assert "For the rest, the team has no way to pay this." in said
    assert "$1,506,253" not in said and "$834,946" not in said


def test_his_own_team_with_full_bird_rights(sign, words, league):
    """They allow any amount up to his maximum, so only that stops it."""
    edits = [hold("RDG", "full bird", player=PEMBERLEY, pay=3_000_000, years="")]
    move = sign("Goats", "Pemberley", 57_736_351, 5, edits=edits)
    assert (move["verdict"], broken(move)) == ("not legal", {("S9", "over his maximum")})
    assert not any(
        one in words("sign", "Goats", "Pemberley", 57_736_351, 5, "--data", league.folder) for one in MAXIMUMS
    )
    assert sign("Goats", "Pemberley", 57_736_350, 5)["verdict"] == "can't tell"


@pytest.mark.parametrize(
    "edits", [[], [OVER_THE_CAP], [BIG_ROOM, MORE_ROOM], [hold("PNH", "non-bird", PEMBERLEY, 3_000_000, "")]]
)
def test_it_agrees_with_every_number_of_years(sign, edits):
    """Not legal when each one is, and never legal when one isn't."""
    typed = [
        (salary, seasons) for salary in ("minimum", 800_000, 1_400_000, 2_400_000, 4_100_000) for seasons in (1, 3)
    ]
    typed += [(salary, 2) for salary in (30_000_000, 45_000_000, 55_000_000, 60_000_000)]
    found = {one: sign("Herons", "Pemberley", *one, edits=edits if one == typed[0] else ())["verdict"] for one in typed}
    each = {one: set() for one in typed}
    old = ""
    held = any("holds.csv" in edit for edit in edits)
    for years in (0, 1, 2, 5, 6, 7, 9, 10)[held:]:  # a team can only hold someone who finished a season
        change = ("free_agents.csv", f"{PEMBERLEY},{old},3000000", f"{PEMBERLEY},{years},3000000")
        for i, one in enumerate(typed):
            each[one].add(sign("Herons", "Pemberley", *one, edits=[change] if not i else ())["verdict"])
        old = years
    for one, verdict in found.items():
        assert (verdict == "not legal") == (each[one] == {"not legal"}), (one, verdict, each[one])
        assert verdict in each[one] or verdict == "can't tell"


@pytest.mark.parametrize("team", ["Herons", "Gulls", "Foxes", "Goats"])
def test_nothing_above_a_certain_most_is_cant_tell(sign, team):
    for seasons in (1, 2, 4):
        most = sign(team, "Pemberley", "most", seasons)
        if most["verdict"] == "can't tell" or most["most_offer"]["above"]:
            continue
        top = most["most_offer"]["salary"] or 0
        for more in (1, 1_000, 900_000, 1_500_000, 2_400_000, 20_000_000, 41_300_000, 52_000_000, 90_000_000):
            assert sign(team, "Pemberley", top + more, seasons)["verdict"] == "not legal", (team, seasons, top + more)


def test_a_player_a_team_holds_has_at_least_one_year(sign, words, league):
    """Before the season nobody with a year is paid under $2,185,116. $1,357,763 is only for someone with none."""
    edits = [
        ("league.json", "2026-12-26", "2026-09-20"),
        ("hard_caps.csv", "2026-12-15", "2026-07-08"),
        hold("RDG", "non-bird", player=PEMBERLEY, pay=3_000_000, years=""),
        *NO_CASH_YET,
    ]
    for salary in (1_300_000, 1_700_000):
        move = sign("Goats", "Pemberley", salary, 2, edits=edits if salary == 1_300_000 else ())
        assert (move["verdict"], broken(move)) == ("not legal", {("S8", "under his minimum")})
        assert "at least $2,185,116" in words("sign", "Goats", "Pemberley", salary, 2, "--data", league.folder)


def test_pay_that_matters_for_some_years_is_named_once(sign):
    """At $18,000,000 for Fairweather a $2,300,000 deal is over the first apron. Below that it could fit for someone
    with few years, but for the rest it's under their minimum whatever he is paid."""
    pay = "HCG,2026-27,9006,active,{},0,0,,yes,{},"
    move = sign(
        "Gulls",
        "Pemberley",
        2_300_000,
        1,
        edits=[("salaries.csv", pay.format(12000000, ""), pay.format(18000000, "Capsheets"))],
    )
    assert move["verdict"] == "likely not legal"
    assert [fact["what"] for fact in move["rests_on"]] == ["whether Jasper Fairweather's salary is right"]
    assert move["also_unconfirmed"] == []


def test_a_draft_pick_who_has_not_signed_can_have_no_years(sign):
    """$1,400,000 is over the $1,357,763 minimum of someone in his first year."""
    edits = [
        ("league.json", "2026-12-26", "2026-09-20"),
        ("hard_caps.csv", "2026-12-15", "2026-07-08"),
        hold("RDG", "first-round pick", player=PEMBERLEY, pay="", years="", offer=""),
        *NO_CASH_YET,
    ]
    assert sign("Goats", "Pemberley", 1_400_000, 2, edits=edits)["verdict"] == "can't tell"


@pytest.mark.parametrize(
    ("kind", "salary", "verdict"),
    [("full bird", 15_000_000, "legal"), ("non-bird", 15_000_000, "not legal"), ("full bird", 41_000_000, "legal")],
)
def test_what_a_teams_rights_allow_is_not_given_when_it_goes_by_his_years(sign, words, league, kind, salary, verdict):
    move = sign("Goats", "Pemberley", salary, 1, edits=[hold("RDG", kind, PEMBERLEY, 3_000_000, "")])
    assert move["verdict"] == verdict and move["fix"] is None
    assert [way["most"] for way in [move["way"], *move["tried"]] if way and way["rule"] == "S3"] == [None]
    said = words("sign", "Goats", "Pemberley", salary, 1, "--data", league.folder)
    assert not any(one in said for one in (*MAXIMUMS, "$2,939,306", "$2,939,305", "None"))


def test_nor_is_what_his_old_team_could_match_with(sign, words, league):
    edits = [hold("RDG", "full bird", PEMBERLEY, 3_000_000, "", offer=3_600_000)]
    move = sign("Herons", "Pemberley", 4_000_000, 2, edits=edits)
    assert (move["match"]["can"], move["match"]["way"]["rule"], move["match"]["way"]["most"]) == ("yes", "S3", None)
    assert "$41,240,250" not in words("sign", "Herons", "Pemberley", 4_000_000, 2, "--data", league.folder)
