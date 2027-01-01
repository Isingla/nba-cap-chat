"""Rule S9: awards that lift a player's maximum salary, asked by command.

The cap is $164,961,000: 25% is $41,240,250, 30% is $49,488,300 and 35% is $57,736,350. The Goats are over every line,
so only their rights to Crispin Dovetail (9101) can pay him. He has 8 years in the league and no awards.
"""

import pytest
from test_signing import broken, doubts, result
from test_signing_own import hold

USUAL, AFTER_FOUR, AFTER_EIGHT = 41_240_250, 49_488_300, 57_736_350
SEASONS = ("2023-24", "2024-25", "2025-26")
FIRST_TEAM = {"2023-24": "9007", "2024-25": "9025", "2025-26": "9033"}  # one of the five, to take the place of
MVP = {"2023-24": "9007", "2024-25": "9025", "2025-26": "9033"}
FOUR = [("free_agents.csv", "9101,8,", "9101,4,"), hold("RDG", "full bird", years=4)]
EIGHT = [hold("RDG", "full bird")]


def all_nba(season, team="first", instead_of=None):
    row = f"{season},All-NBA {team} team,"
    return "awards.csv", f"{row}{instead_of or FIRST_TEAM[season]},", f"{row}9101,"


def mvp(season):
    return "awards.csv", f"{season},MVP,{MVP[season]},", f"{season},MVP,9101,"


def best_defender(season, instead_of):
    row = f"{season},Defensive Player of the Year,"
    return "awards.csv", f"{row}{instead_of},", f"{row}9101,"


def changed_teams(value):
    return "team_changes.csv", "9101,yes", f"9101,{value}"


def note(move):
    return next((one for one in move["notes"] if one["note"] == "awards"), None)


# After four years


def test_all_nba_last_season_lifts_a_fourth_year_player_to_30_percent(sign, words, league):
    move = sign("Goats", "Dovetail", AFTER_FOUR, 4, edits=[*FOUR, all_nba("2025-26")])
    assert result(move) == ("legal", "S3") and "S9" in move["rules"]
    assert note(move)["given"] == [{"season": "2025-26", "award": "All-NBA first team"}]
    said = words("sign", "Goats", "Dovetail", AFTER_FOUR, 4, "--data", league.folder)
    assert (
        "The most Crispin Dovetail could usually be paid is $41,240,250. His own team can go up to $49,488,300" in said
    )
    assert "because he has 4 years in the league and was All-NBA first team in 2025-26 (rule S9)" in said
    more = sign("Goats", "Dovetail", AFTER_FOUR + 1, 4)
    assert (more["verdict"], broken(more)) == ("not legal", {("S9", "over his maximum")})
    assert more["fix"]["most"] == AFTER_FOUR


@pytest.mark.parametrize(
    ("won", "enough"),
    [
        ([all_nba("2024-25")], False),
        ([all_nba("2023-24")], False),
        ([all_nba("2023-24"), all_nba("2024-25")], True),
        ([all_nba("2023-24"), best_defender("2024-25", "9035")], True),  # one of each, in two seasons
        ([all_nba("2024-25"), best_defender("2024-25", "9035")], False),  # both in one season
        ([best_defender("2025-26", "9044")], True),
        ([mvp("2023-24")], True),
        ([mvp("2024-25")], True),
        ([all_nba("2025-26", "third", "9059")], True),
        ([], False),
    ],
)
def test_which_awards_are_enough(sign, won, enough):
    """All-NBA or the best defender last season or in two of the last three, or one MVP in the last three."""
    move = sign("Goats", "Dovetail", USUAL + 1, 4, edits=[*FOUR, *won])
    assert move["verdict"] == ("legal" if enough else "not legal")
    assert "S9" not in doubts(move)
    assert enough or broken(move) == {("S9", "over his maximum")}


def test_the_season_being_played_never_counts(sign):
    edits = [
        *FOUR,
        ("awards.csv", "2025-26,MVP,9033,made up\n", "2025-26,MVP,9033,made up\n2026-27,MVP,9101,made up\n"),
    ]
    assert sign("Goats", "Dovetail", USUAL + 1, 4, edits=edits)["verdict"] == "not legal"


def test_two_seasons_are_both_named(sign):
    move = sign("Goats", "Dovetail", AFTER_FOUR, 5, edits=[*FOUR, all_nba("2023-24"), all_nba("2024-25")])
    assert sorted(one["season"] for one in note(move)["given"]) == ["2023-24", "2024-25"]


def test_pay_that_needs_no_award_does_not_name_any(sign):
    assert note(sign("Goats", "Dovetail", USUAL, 4, edits=[*FOUR, all_nba("2025-26")])) is None


def test_it_takes_four_seasons_without_an_option(sign, words, league):
    """II 7(g)."""
    edits = [*FOUR, all_nba("2025-26")]
    assert sign("Goats", "Dovetail", AFTER_FOUR, 5, "--option", edits=edits)["verdict"] == "legal"
    for typed in ([3], [4, "--option"]):
        move = sign("Goats", "Dovetail", USUAL + 1, *typed)
        assert broken(move) == {("S9", "over his maximum")} and move["checks"][0]["limit"] == USUAL
    said = words("sign", "Goats", "Dovetail", USUAL + 1, 3, "--data", league.folder)
    assert "could raise it to $49,488,300, but only on a deal of at least four seasons, not counting an option" in said


# After eight or nine


@pytest.mark.parametrize("years", [8, 9])
def test_an_mvp_lifts_a_player_to_35_percent_on_exactly_five_seasons(sign, years):
    edits = [("free_agents.csv", "9101,8,", f"9101,{years},"), hold("RDG", "full bird", years=years), mvp("2024-25")]
    assert result(sign("Goats", "Dovetail", AFTER_EIGHT, 5, edits=edits)) == ("legal", "S3")
    assert broken(sign("Goats", "Dovetail", AFTER_EIGHT + 1, 5)) == {("S9", "over his maximum")}
    four = sign("Goats", "Dovetail", AFTER_FOUR + 1, 4)
    assert broken(four) == {("S9", "over his maximum")}
    assert four["checks"][0]["awards"]["because"] == "needs five seasons"


@pytest.mark.parametrize("years", [5, 6, 7])
def test_awards_do_nothing_for_five_to_seven_years(sign, years):
    usual = USUAL if years < 7 else AFTER_FOUR
    edits = [("free_agents.csv", "9101,8,", f"9101,{years},"), hold("RDG", "full bird", years=years), mvp("2025-26")]
    assert broken(sign("Goats", "Dovetail", usual + 1, 5, edits=edits)) == {("S9", "over his maximum")}


def test_it_takes_full_bird_rights(sign):
    """With early Bird rights he can't get five seasons anyway."""
    move = sign("Goats", "Dovetail", AFTER_EIGHT, 5, edits=[hold("RDG", "early bird", pay=40_000_000), mvp("2025-26")])
    assert move["verdict"] == "not legal" and ("S9", "over his maximum") in broken(move)


def test_a_player_who_changed_teams_another_way_cannot(sign, words, league):
    move = sign("Goats", "Dovetail", AFTER_EIGHT, 5, edits=[*EIGHT, mvp("2025-26"), changed_teams("no")])
    assert broken(move) == {("S9", "over his maximum")}
    said = words("sign", "Goats", "Dovetail", AFTER_EIGHT, 5, "--data", league.folder)
    assert "His awards (MVP in 2025-26) could raise it to $57,736,350, but not for a player who changed teams" in said


@pytest.mark.parametrize("row", [changed_teams(""), ("team_changes.csv", "9101,yes,made up\n", "")])
def test_when_we_do_not_know_how_he_changed_teams(sign, words, league, row):
    move = sign("Goats", "Dovetail", AFTER_EIGHT, 5, edits=[*EIGHT, mvp("2025-26"), row])
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S9"})
    said = words("sign", "Goats", "Dovetail", AFTER_EIGHT, 5, "--data", league.folder)
    assert "whether Crispin Dovetail only ever changed teams by trade, in his first four seasons" in said


def test_how_he_changed_teams_does_not_matter_after_four_years(sign):
    edits = [*FOUR, mvp("2025-26"), changed_teams("no")]
    assert sign("Goats", "Dovetail", AFTER_FOUR, 4, edits=edits)["verdict"] == "legal"


# Another team


def test_another_team_cannot_pay_it_and_the_answer_says_why(sign, words, league):
    """The Herons have $4,000,000 of cap room, so the money isn't there either."""
    move = sign("Herons", "Dovetail", AFTER_FOUR, 4, edits=[*FOUR, all_nba("2025-26")])
    assert ("S9", "over his maximum") in broken(move)
    said = words("sign", "Herons", "Dovetail", AFTER_FOUR, 4, "--data", league.folder)
    assert "could raise it to $49,488,300, but only the team that has his rights from his last deal can pay him" in said


def test_a_team_without_rights_may_be_his_last_team(sign, words, league):
    """After four years it only takes his last team (II 7(a)(i)). One that gave up its rights would need cap room."""
    edits = [FOUR[0], all_nba("2025-26")]
    move = sign("Herons", "Dovetail", AFTER_FOUR, 4, edits=edits)
    assert "S9" in doubts(move) and ("S9", "over his maximum") not in broken(move)
    said = words("sign", "Herons", "Dovetail", AFTER_FOUR, 4, "--data", league.folder)
    assert "whether this is the team Crispin Dovetail had his last deal with" in said


def test_after_eight_years_it_takes_his_rights(sign):
    move = sign("Herons", "Dovetail", AFTER_EIGHT, 5, edits=[mvp("2025-26")])
    assert ("S9", "over his maximum") in broken(move)


def test_nothing_is_said_about_awards_above_what_they_could_bring(sign):
    move = sign("Goats", "Dovetail", 60_000_000, 3, edits=[*FOUR, all_nba("2025-26")])
    assert "awards" not in move["checks"][0]


# What the data doesn't say


@pytest.mark.parametrize("season", SEASONS)
def test_a_season_that_is_not_in_the_list_yet_is_named(sign, words, league, season):
    path = league.folder / "awards.csv"
    path.write_text("".join(row for row in path.read_text().splitlines(True) if not row.startswith(season)))
    move = sign("Goats", "Dovetail", AFTER_FOUR, 4, edits=FOUR)
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S9"})
    said = words("sign", "Goats", "Dovetail", AFTER_FOUR, 4, "--data", league.folder)
    assert f"who won every award for {season}, which could raise Crispin Dovetail's maximum" in said


def test_a_missing_award_only_matters_if_it_could_be_enough(sign):
    """All-NBA two seasons ago and three seasons ago are enough, and one of them alone isn't."""
    edits = [*FOUR, ("awards.csv", "2023-24,All-NBA first team,9007,made up\n", "")]
    assert sign("Goats", "Dovetail", AFTER_FOUR, 4, edits=edits)["verdict"] == "not legal"
    assert sign("Goats", "Dovetail", AFTER_FOUR, 4, edits=[all_nba("2024-25")])["verdict"] == "can't tell"
    assert sign("Goats", "Dovetail", AFTER_FOUR, 4, edits=[mvp("2025-26")])["verdict"] == "legal"


@pytest.mark.parametrize("pay", ["0", ""])
def test_a_player_who_sat_out_last_season_is_judged_earlier(sign, pay):
    """As of the July 1 after his fourth season, which can't be told from his years alone."""
    edits = [("free_agents.csv", "9101,8,9000000", f"9101,4,{pay}"), FOUR[1]]
    assert sign("Goats", "Dovetail", AFTER_FOUR, 4, edits=edits)["verdict"] == "not legal"
    move = sign("Goats", "Dovetail", AFTER_FOUR, 4, edits=[all_nba("2024-25")])
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S9"})


@pytest.mark.parametrize("pays", [USUAL + 1, AFTER_FOUR])
def test_data_without_the_list(sign, league, pays):
    for name in ("awards.csv", "team_changes.csv", "format-awards.txt"):
        (league.folder / name).unlink()
    move = sign("Goats", "Dovetail", pays, 4, edits=FOUR)
    assert (move["verdict"], doubts(move)) == ("can't tell", {"S9"})
    assert "S9" not in doubts(sign("Goats", "Dovetail", USUAL, 4))


@pytest.mark.parametrize(
    ("edit", "said"),
    [
        (("awards.csv", "2025-26,MVP,", "2025-26,Best sixth man,"), "award is"),
        (("awards.csv", "2025-26,MVP,", "2025,MVP,"), "season is"),
        (("awards.csv", "2025-26,MVP,", "2025-26,MVP,9101,made up\n2025-26,MVP,"), "more than 1 for MVP"),
        (("awards.csv", "2025-26,All-NBA second team,9052,", "2025-26,All-NBA second team,9033,"), "is also on the"),
        (("team_changes.csv", "9101,yes", "9101,maybe"), "early_trades_only is"),
        (("team_changes.csv", "9101,yes", "1,yes"), "isn't in players.csv"),
    ],
)
def test_a_mistake_in_the_files_is_named(league, capsys, edit, said):
    from nba_cap.cli import main

    league(*edit)
    assert main(["sheet", "Goats", "--data", str(league.folder)]) != 0
    found = capsys.readouterr()
    assert said in found.out + found.err


# The most a team can offer, and what comes after


def test_the_most_goes_up_with_his_awards(sign):
    found = sign("Goats", "Dovetail", edits=[*EIGHT, mvp("2025-26")])["most_offer"]
    assert (found["salary"], found["seasons"], found["above"]) == (AFTER_EIGHT, 5, None)


def test_the_most_without_awards_leaves_nothing_open(sign):
    found = sign("Goats", "Dovetail", edits=EIGHT)["most_offer"]
    assert (found["salary"], found["above"]) == (AFTER_FOUR, None)


@pytest.mark.parametrize(
    ("pays", "rule", "day"), [(AFTER_EIGHT, "T12", "2027-12-26"), (AFTER_FOUR, "T11", "2027-03-26")]
)
def test_he_cannot_be_traded_for_a_year_after_a_deal_that_awards_made_bigger(plan, pays, rule, day):
    """A Designated Veteran Player Contract is above 30% of the cap (CBA Article I and VII 8(f)(ii))."""
    moves = ("sign", "Goats", "Dovetail", pays, 5), ("trade", "Goats", "Dovetail", "Herons", "9063")
    answer = plan(*moves, edits=[*EIGHT, mvp("2025-26")])
    assert answer["moves"][0]["verdict"] == "legal"
    goats = next(team for team in answer["moves"][1]["teams"] if team["team"]["id"] == "RDG")
    assert (rule, day) in {(check.get("rule"), check.get("first_day")) for check in goats["checks"]}


@pytest.mark.parametrize(("pays", "stays"), [(AFTER_FOUR, 1_387_523), (AFTER_EIGHT, 1_618_776)])
def test_a_deal_with_a_year_s_wait_also_starts_on_the_day_he_signed(plan, pays, stays):
    """Signed and waived on December 26, he is owed his days on waivers, whichever wait he has (rule S17)."""
    moves = ("sign", "Goats", "Dovetail", pays, 5, "--guaranteed", "2026-27", "no"), ("waive", "Goats", "Dovetail")
    left = plan(*moves, edits=[*EIGHT, mvp("2025-26")])["moves"][1]["dead_money"][0]
    assert left["least"] == left["most"] and abs(left["most"] - stays) <= 1
