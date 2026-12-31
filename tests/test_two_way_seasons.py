"""At most three seasons on two-way deals with one team (rule L19), asked through the command line (#123).

Lionel Vanterpool (9062) is on a two-way deal with the Goats this season, 2026-27. The Gulls want him.
"""

import pytest

VANTERPOOL = "Gulls", "2028 second", "Goats", "Lionel Vanterpool"
FACTS = "9062,no,0,0,no,none,,none,no,none,none,,,"  # up to two_way_ends, which is empty
THIS, NEXT = "2026-27", "2027-28"
QUIMBY = "LKF,2026-27,9104,active,4200000,0,0,,yes,,,no,0,,made up\n"  # he is on waivers
CLAIM = "claim", "Gulls", "Quimby"


def had(*seasons, player="9062", team="HCG", by=""):
    """Rows for seasons he already had on two-way deals with a team."""
    return "".join(f"{player},{team},{season},{by},made up\n" for season in seasons)


@pytest.fixture
def he(league):
    """Give Vanterpool these seasons, and his deal this last season."""

    def set_up(rows, ends=THIS):
        league("trade_facts.csv", f"{FACTS},", f"{FACTS}{ends},")
        with (league.folder / "two_way_seasons.csv").open("a") as file:
            file.write(rows)

    return set_up


@pytest.fixture
def on_waivers(league):
    """Put Quimby on waivers from a two-way deal, with these seasons."""

    def set_up(rows, ends=THIS):
        league("on_waivers.csv", QUIMBY, f"LKF,2026-27,9104,two-way,,0,0,,,,,no,0,{ends},made up\n")
        league("free_agents.csv", "2026-12-28,4200000", "2026-12-28,two-way")
        with (league.folder / "two_way_seasons.csv").open("a") as file:
            file.write(rows)

    return set_up


def ours(move):
    every = [*move["checks"], *(check for team in move["teams"] for check in team["checks"])]
    return [(check["result"], check["seasons"]) for check in every if check.get("rule") == "L19"]


def open_facts(move):
    every = [*move["unclear"], *(doubt for team in move["teams"] for doubt in team["unclear"])]
    return {doubt["what"] for doubt in every if doubt["rule"] == "L19"}


def rests_on(move):
    every = [*move.get("rests_on", ()), *(fact for team in move["teams"] for fact in team["rests_on"])]
    every += [fact for team in move["teams"] for check in team["checks"] for fact in check["rests_on"]]
    return list(dict.fromkeys(fact["what"] for fact in every if fact["rule"] == "L19"))


# Trades


def test_a_trade_that_makes_a_fourth_season_is_not_legal(he, trade, words, league):
    he(had("2021-22", "2023-24", "2024-25"))
    move = trade(*VANTERPOOL)
    assert (move["verdict"], ours(move)) == ("not legal", [("broken", ["2021-22", "2023-24", "2024-25", THIS])])
    assert move["first_day"]["day"] is None
    said = words("trade", *VANTERPOOL, "--data", league.folder)
    assert "NOT LEGAL: Lionel Vanterpool can't go to the Gulls on a two-way deal" in said
    assert "2021-22, 2023-24, 2024-25 and 2026-27" in said and "(rule L19)" in said


def test_a_third_season_is_fine(he, trade):
    he(had("2023-24", "2024-25"))
    move = trade(*VANTERPOOL)
    assert (move["verdict"], ours(move), open_facts(move)) == ("legal", [], set())


def test_two_seasons_and_a_deal_through_next_season_make_four(he, trade):
    he(had("2023-24", "2024-25"), ends=NEXT)
    move = trade(*VANTERPOOL)
    assert (move["verdict"], ours(move)) == ("not legal", [("broken", ["2023-24", "2024-25", THIS, NEXT])])


def test_one_season_and_a_deal_through_next_season_are_fine(he, trade):
    he(had("2024-25"), ends=NEXT)
    assert trade(*VANTERPOOL)["verdict"] == "legal"


def test_not_knowing_when_the_deal_ends_leaves_it_open(he, trade, words, league):
    he(had("2023-24", "2024-25"), ends="")
    move = trade(*VANTERPOOL)
    assert (move["verdict"], ours(move)) == ("can't tell", [])
    (what,) = open_facts(move)
    assert what.startswith("whether Lionel Vanterpool's two-way deal also covers 2027-28")
    assert "2023-24, 2024-25 and 2026-27" in words("trade", *VANTERPOOL, "--data", league.folder)


@pytest.mark.parametrize(
    ("seasons", "verdict"), [(("2024-25",), "legal"), (("2022-23", "2023-24", "2024-25"), "not legal")]
)
def test_the_end_does_not_matter_when_the_count_settles_it(he, trade, seasons, verdict):
    he(had(*seasons), ends="")
    move = trade(*VANTERPOOL)
    assert (move["verdict"], open_facts(move)) == (verdict, set())


def test_this_season_counts_once_for_a_player_who_was_there_already(he, trade):
    he(had("2023-24", "2024-25", THIS))
    assert trade(*VANTERPOOL)["verdict"] == "legal"


def test_seasons_with_another_team_do_not_count(he, trade):
    he(had("2022-23", "2023-24", "2024-25", team="RDG") + had("2022-23", "2023-24", "2024-25", player="9047"))
    assert trade(*VANTERPOOL)["verdict"] == "legal"


def test_a_player_on_a_regular_deal_is_not_stopped(he, trade):
    he(had("2022-23", "2023-24", "2024-25", player="9006", team="RDG"))
    move = trade("Gulls", "9006", "Goats", "9053")
    assert (move["verdict"], ours(move)) == ("legal", [])


def test_it_counts_in_a_trade_of_three_teams(he, trade):
    he(had("2022-23", "2023-24", "2024-25"))
    move = trade("Gulls", "9006 to Goats", "Goats", "9053 to Herons, 9062 to Gulls", "Herons", "9067 to Gulls")
    assert move["verdict"] == "not legal" and [result for result, _ in ours(move)] == ["broken"]


# Facts from one source


def test_a_season_only_one_source_has_makes_it_likely(he, trade, words, league):
    he(had("2022-23", "2023-24") + had("2024-25", by="the league's log"))
    move = trade(*VANTERPOOL)
    assert move["verdict"] == "likely not legal"
    assert rests_on(move) == ["that Lionel Vanterpool was on a two-way deal with the Gulls in 2024-25"]
    said = words("trade", *VANTERPOOL, "--data", league.folder)
    assert "LIKELY NOT LEGAL: Lionel Vanterpool can't go to the Gulls" in said and "the league's log" in said


def test_a_season_that_changes_nothing_is_not_named(he, trade):
    he(had("2021-22", "2022-23", "2023-24") + had("2024-25", by="the league's log"))
    move = trade(*VANTERPOOL)
    assert (move["verdict"], rests_on(move)) == ("not legal", [])


@pytest.mark.parametrize(
    ("ends", "verdict", "what"),
    [
        (THIS, "likely legal", "that Lionel Vanterpool's two-way deal ends with the 2026-27 season"),
        (NEXT, "likely not legal", "that Lionel Vanterpool's two-way deal ends with the 2027-28 season"),
    ],
)
def test_an_end_only_one_source_gives_makes_it_likely(he, trade, ends, verdict, what):
    he(had("2023-24", "2024-25"), ends=f'"{ends}, only Hoops Rumors"')
    move = trade(*VANTERPOOL)
    assert (move["verdict"], rests_on(move)) == (verdict, [what])


def test_that_end_is_not_named_when_it_changes_nothing(he, trade):
    he(had("2024-25"), ends=f'"{THIS}, only Hoops Rumors"')
    move = trade(*VANTERPOOL)
    assert (move["verdict"], rests_on(move)) == ("legal", [])


# Claims


def quimby(*seasons, by=""):
    return had(*seasons, player="9104", by=by)


@pytest.mark.parametrize(
    ("rows", "ends", "verdict"),
    [
        (quimby("2022-23", "2023-24", "2024-25"), THIS, "not legal"),
        (quimby("2023-24", "2024-25"), THIS, "legal"),
        (quimby("2023-24", "2024-25"), NEXT, "not legal"),
        (quimby("2023-24", "2024-25"), "", "can't tell"),
        (quimby("2024-25"), "", "legal"),
        (quimby("2022-23", "2023-24") + quimby("2024-25", by="the league's log"), THIS, "likely not legal"),
        (quimby("2023-24", "2024-25"), f'"{THIS}, only Hoops Rumors"', "likely legal"),
        (quimby("2023-24", "2024-25"), f'"{NEXT}, only Hoops Rumors"', "likely not legal"),
    ],
)
def test_a_claim_counts_the_same_way(on_waivers, ask, league, rows, ends, verdict):
    on_waivers(rows, ends)
    (move,) = ask(*CLAIM, "--data", league.folder)["moves"]
    assert move["verdict"] == verdict
    assert bool([fact for fact in move["rests_on"] if fact["rule"] == "L19"]) == ("likely" in verdict)
    assert bool([doubt for doubt in move["unclear"] if doubt["rule"] == "L19"]) == (verdict == "can't tell")


def test_the_claim_says_which_seasons(on_waivers, words, league):
    on_waivers(quimby("2022-23", "2023-24", "2024-25"))
    said = words(*CLAIM, "--data", league.folder)
    assert "NOT LEGAL: Fergus Quimby can't go to the Gulls on a two-way deal" in said
    assert "2022-23, 2023-24, 2024-25 and 2026-27" in said and "(rule L19)" in said


def test_he_can_still_be_signed_to_a_regular_deal(on_waivers, ask, league):
    on_waivers(quimby("2022-23", "2023-24", "2024-25"))
    typed = "sign", "Gulls", "Quimby", "minimum", "1", "--on", "2026-12-28", "--data", league.folder
    assert ask(*typed)["moves"][0]["verdict"] in ("legal", "likely legal")


def test_a_claim_of_someone_not_waived_yet_counts_his_deal(he, ask, league):
    he(had("2023-24", "2024-25"), ends=NEXT)
    (move,) = ask("claim", "Gulls", "9062", "--data", league.folder)["moves"]
    assert move["verdict"] == "not legal"


# Several moves in a row


def test_a_made_up_waiver_keeps_when_his_deal_ends(he, ask, league):
    he(had("2023-24", "2024-25"), ends=NEXT)
    typed = "waive", "Goats", "9062", "then", "claim", "Gulls", "9062"
    moves = ask("scenario", *typed, "--data", league.folder)["moves"]
    assert [move["verdict"] for move in moves] == ["legal", "not legal"]


# The file


@pytest.mark.parametrize(
    ("row", "problem"),
    [
        ("9062,XYZ,2024-25,,made up\n", "team XYZ"),
        ("9062,HCG,2027-28,,made up\n", "season is later than this one"),
        ("9062,HCG,2024,,made up\n", "season is '2024'"),
        ("9062,HCG,2024-25,,\n", "source is empty"),
        (",HCG,2024-25,,made up\n", "player_id is empty"),
        ("9062,HCG,2024-25,,made up\n9062,HCG,2024-25,,made up\n", "9062"),
    ],
)
def test_a_wrong_row_is_named(league, words, row, problem):
    with (league.folder / "two_way_seasons.csv").open("a") as file:
        file.write(row)
    said = words("sheet", "Gulls", "--data", league.folder, code=1)
    assert "two_way_seasons.csv" in said and problem in said


def test_someone_who_is_not_in_the_league_now_can_be_listed(league, words):
    with (league.folder / "two_way_seasons.csv").open("a") as file:
        file.write("9999,HCG,2019-20,,made up\n")
    assert "Gulls" in words("sheet", "Gulls", "--data", league.folder)
