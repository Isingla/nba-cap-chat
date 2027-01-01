import pytest

from nba_cap.names import is_named, is_named_without_ending


def options(answer):
    (question,) = answer["questions"]
    return [option["id"] for option in question["options"]]


def test_a_team_can_be_named_in_several_ways(ask):
    for name in ["Foxes", "foxes", "LKF", "lakeport", "Lakeport Foxes", " fox "]:
        assert ask("sheet", name)["cap_sheets"][0]["team"] == {"id": "LKF", "name": "Lakeport Foxes"}, name


def test_a_name_that_fits_two_teams_is_asked_about(ask):
    answer = ask("sheet", "Harbor City", code=1)
    assert options(answer) == ["HCG", "HCM"]
    assert answer["questions"][0]["problem"] == "fits several"
    assert answer["cap_sheets"] == []


def test_a_name_that_fits_no_team_is_not_guessed(ask):
    answer = ask("sheet", "Foxs", code=1)
    assert answer["questions"][0]["problem"] == "not found"
    assert options(answer) == ["LKF"]
    assert options(ask("sheet", "", code=1)) == []


def test_a_player_shows_his_contract(ask):
    (player,) = ask("player", "Horace Larkspur")["players"]
    assert player["player"] == {"id": "9002", "name": "Horace Larkspur"}
    assert [(c["season"], c["team"]["id"], c["cap_hit"], c["option"]) for c in player["contracts"]] == [
        ("2026-27", "HCG", 36_000_000, None),
        ("2027-28", "HCG", 37_800_000, None),
        ("2028-29", "HCG", 39_600_000, "player option"),
    ]


def test_a_name_that_fits_two_players_is_asked_about(ask):
    assert options(ask("player", "Larkspur", code=1)) == ["9002", "9027", "9052"]


def test_a_missing_junior_is_asked_about(ask):
    answer = ask("player", "Abner Applewhite", code=1)
    assert options(answer) == ["9001", "9026"]
    assert [option["team"] for option in answer["questions"][0]["options"]] == [
        "Harbor City Gulls",
        "Harbor City Miners",
    ]
    assert ask("player", "Abner Applewhite Jr")["players"][0]["player"]["id"] == "9026"


def test_an_id_always_settles_it(ask):
    assert ask("player", "9001")["players"][0]["player"]["name"] == "Abner Applewhite"


def test_accents_and_punctuation_do_not_matter(ask):
    assert ask("player", "lionel zephyrine")["players"][0]["player"]["id"] == "9010"


def test_two_players_with_the_same_name_stay_apart(ask, league):
    folder = league("players.csv", "9034,Xander Nightingale", "9034,Horace Larkspur")
    assert options(ask("player", "Horace Larkspur", "--data", folder, code=1)) == ["9002", "9034"]
    sheet = ask("sheet", "Foxes", "--data", folder)["cap_sheets"][0]
    assert next(p for p in sheet["players"] if p["player"] == "9034")["cap_hit"] == 40_000_000


def test_letters_with_a_stroke_can_be_typed_plainly(ask, league):
    folder = league("players.csv", "9034,Xander Nightingale", "9034,Xander Đurłø")
    for typed in ("Xander Durlo", "xander đurłø"):
        assert ask("player", typed, "--data", folder)["players"][0]["player"]["id"] == "9034"


def test_la_and_los_angeles_are_the_same_city(ask, league):
    league("teams.csv", "HCG,Harbor City,", "HCG,LA,")
    folder = league("teams.csv", "HCM,Harbor City,", "HCM,Los Angeles,")
    for typed in ("LA", "Los Angeles", "los angeles"):
        assert options(ask("sheet", typed, "--data", folder, code=1)) == ["HCG", "HCM"], typed
    assert ask("sheet", "Los Angeles Gulls", "--data", folder)["cap_sheets"][0]["team"]["id"] == "HCG"


@pytest.mark.parametrize(
    ("text", "named", "bare"),
    [
        ("Shaquille O’Neal Jr.'s deal", True, False),
        ("Shaquille O'Neal, Jr. and Shaquille O’Neal", True, True),
        ("Shaquille O’Neal III", False, False),
        ("Shaquille O’Neal", False, True),
        ("", False, False),
    ],
)
def test_a_name_in_a_text_with_and_without_its_ending(text, named, bare):
    assert is_named("shaquille-oneal-jr", text) == named and is_named_without_ending("shaquille-oneal", text) == bare
