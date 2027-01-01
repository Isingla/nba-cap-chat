"""Expected dollars are worked out by hand from the made-up league and the lines in rule M1, never by our own code."""


def test_team_total_and_distance_to_each_line(ask):
    sheet = ask("sheet", "Gulls")["cap_sheets"][0]
    # Rule M3's worked example: $198,000,000 of team salary, a $2,000,000 bonus and a $1,091,658 top-up.
    assert sheet["team_salary"]["amount"] == 198_000_000
    assert sheet["tax_salary"]["amount"] == 199_091_658
    assert sheet["apron_salary"]["amount"] == 201_091_658
    assert {line["line"]: line["room"] for line in sheet["lines"]} == {
        "cap": -33_039_000,
        "tax": 1_336_342,
        "first_apron": 7_923_342,
        "second_apron": 20_594_342,
    }


def test_every_salary_is_listed_with_dead_money_and_two_way_players_apart(ask):
    sheet = ask("sheet", "Gulls")["cap_sheets"][0]
    assert len(sheet["players"]) == 15
    assert sheet["players"][0] == {
        "player": "9001",
        "name": "Abner Applewhite",
        "cap_hit": 48_000_000,
        "unlikely_bonus": 0,
        "min_top_up": 0,
        "option": None,
        "guaranteed": "yes",
        "being_checked": None,
    }
    assert [(p["name"], p["cap_hit"]) for p in sheet["dead_money"]] == [("Basil Pennyfeather", 4_000_000)]
    assert sheet["dead_money_total"]["amount"] == 4_000_000
    assert [p["name"] for p in sheet["two_way"]] == ["Ignatius Birdsong"]


def test_a_missing_salary_is_never_counted_as_zero(ask):
    sheet = ask("sheet", "Miners")["cap_sheets"][0]
    assert {"player": "9020", "name": "Dov Jellicoe", "fact": "cap_hit"} in sheet["team_salary"]["missing"]
    assert next(p for p in sheet["players"] if p["player"] == "9020")["cap_hit"] is None
    for total in ("team_salary", "tax_salary", "apron_salary"):
        assert sheet[total]["amount"] is None
        assert sheet[total]["at_least"] == 148_348_263
    assert [line["room"] for line in sheet["lines"]] == [None] * 4
    assert {line["side"] for line in sheet["lines"]} == {"unknown"}


def test_a_missing_salary_still_shows_a_line_the_team_is_certainly_over(ask, league):
    folder = league("salaries.csv", "HCM,2026-27,9018,active,42000000,", "HCM,2026-27,9018,active,62000000,")
    cap = ask("sheet", "Miners", "--data", folder)["cap_sheets"][0]["lines"][0]
    # $168,348,263 counted so far, against $164,961,000
    assert (cap["room"], cap["room_at_most"], cap["side"]) == (None, -3_387_263, "over")


def test_a_missing_bonus_leaves_only_the_apron_total_unknown(ask, league):
    folder = league("salaries.csv", "HCG,2026-27,9002,active,36000000,2000000,", "HCG,2026-27,9002,active,36000000,,")
    sheet = ask("sheet", "Gulls", "--data", folder)["cap_sheets"][0]
    assert sheet["team_salary"]["amount"] == 198_000_000
    assert sheet["tax_salary"]["amount"] == 199_091_658
    assert sheet["apron_salary"]["amount"] is None
    assert sheet["apron_salary"]["missing"] == [{"player": "9002", "name": "Horace Larkspur", "fact": "unlikely_bonus"}]


def test_one_dollar_on_either_side_of_a_line(ask, league):
    def sides(folder):
        lines = ask("sheet", "Goats", "--data", folder)["cap_sheets"][0]["lines"]
        return next((line["room"], line["side"]) for line in lines if line["line"] == "second_apron")

    assert sides(league.folder) == (-1, "over")
    assert sides(league("salaries.csv", ",active,55000000,", ",active,54999999,")) == (0, "at")
    assert sides(league("salaries.csv", ",active,54999999,", ",active,54999998,")) == (1, "under")


def test_later_seasons_show_contracts_but_no_distance_to_the_lines(ask):
    first, second = ask("sheet", "Gulls")["cap_sheets"][0]["later_seasons"]
    assert first["season"] == "2027-28"
    assert [(p["name"], p["cap_hit"]) for p in first["players"]] == [
        ("Abner Applewhite", 50_400_000),
        ("Horace Larkspur", 37_800_000),
        ("Vernon Inkwell", 21_000_000),
    ]
    assert [p["cap_hit"] for p in first["dead_money"]] == [4_000_000]
    assert [(p["name"], p["option"]) for p in second["players"]] == [
        ("Horace Larkspur", "player option"),
        ("Vernon Inkwell", "team option"),
    ]
    assert set(first) == {"season", "players", "dead_money"}


def test_a_later_salary_nobody_knows_yet_shows_as_missing(ask):
    first = ask("sheet", "Miners")["cap_sheets"][0]["later_seasons"][0]
    assert first["players"][-1]["name"] == "Percival Merriweather"
    assert first["players"][-1]["cap_hit"] is None


def test_an_apron_lock_says_why_and_until_when(ask):
    lock = ask("sheet", "Gulls")["cap_sheets"][0]["hard_cap"]
    assert (lock["status"], lock["line"], lock["until"]) == ("locked", "first_apron", "2027-06-30")
    assert lock["causes"] == [
        {
            "line": "first_apron",
            "cause": "Used the full mid-level to sign a free agent",
            "date": "2026-07-06",
            "rule": "S4",
        }
    ]


def test_a_team_locked_twice_is_held_to_the_lower_line(ask):
    lock = ask("sheet", "Foxes")["cap_sheets"][0]["hard_cap"]
    assert lock["line"] == "first_apron"
    assert [cause["rule"] for cause in lock["causes"]] == ["T4", "T1"]


def test_no_lock_and_an_unknown_lock_are_different(ask, league):
    assert ask("sheet", "Goats")["cap_sheets"][0]["hard_cap"]["status"] == "not locked"
    folder = league("hard_caps.csv", "RDG,2026-27,none,,,,made up\n", "")
    assert ask("sheet", "Goats", "--data", folder)["cap_sheets"][0]["hard_cap"]["status"] == "unknown"


def test_a_lock_from_another_season_does_not_count(ask, league):
    league("hard_caps.csv", "HCG,2026-27,first", "HCG,2025-26,first")
    folder = league("hard_caps.csv", ",2026-07-06,", ",2025-07-06,")
    assert ask("sheet", "Gulls", "--data", folder)["cap_sheets"][0]["hard_cap"]["status"] == "unknown"


def test_a_team_over_the_line_it_is_locked_under_gets_a_warning(ask, league):
    assert ask("sheet", "Foxes")["cap_sheets"][0]["warnings"] == []  # exactly on its line, which is allowed
    folder = league("salaries.csv", ",active,52000000,", ",active,52000001,")
    (warning,) = ask("sheet", "Foxes", "--data", folder)["cap_sheets"][0]["warnings"]
    assert "over the first apron" in warning


def test_a_season_without_cap_figures_gets_no_distances(ask, league):
    for row in ("HCG", "HCM", "LKF", "RDG", "PNH"):
        text = (league.folder / "salaries.csv").read_text().replace(f"{row},2026-27", f"{row},2035-36")
        (league.folder / "salaries.csv").write_text(text)
    folder = league("league.json", "2026-12-26", "2035-12-26")
    sheet = ask("sheet", "Gulls", "--data", folder)["cap_sheets"][0]
    assert sheet["team_salary"]["amount"] == 198_000_000
    assert sheet["lines"] == []
    assert "2035-36" in sheet["warnings"][0]


def test_the_answer_carries_its_date_and_the_rules_it_rests_on(ask):
    answer = ask("sheet", "Gulls")
    assert answer["data"] == {"name": "Made-up league", "made_up": True, "as_of": "2026-12-26"}
    assert {"M1", "M2", "M3", "M4", "M7", "M8", "P5", "S4", "S7", "T3"} == set(answer["rules"])
    assert answer["rules"]["M4"]["kind"] == "apron"
    assert answer["rules"]["M4"]["link"].startswith("https://")


def test_what_a_waived_player_adds_to_the_apron_total_is_shown(ask, words, league):
    folder = league(
        "salaries.csv", "HCG,2026-27,9016,waived,4000000,0,0,", "HCG,2026-27,9016,waived,4000000,500000,1091658,"
    )
    sheet = ask("sheet", "Gulls", "--data", folder)["cap_sheets"][0]
    assert sheet["apron_salary"]["amount"] == 202_683_316  # $201,091,658 + $500,000 + $1,091,658
    (dead,) = sheet["dead_money"]
    assert (dead["unlikely_bonus"], dead["min_top_up"]) == (500_000, 1_091_658)
    assert "$500,000 more in unlikely bonuses, $1,091,658 top-up" in words("sheet", "Gulls", "--data", folder)


def test_the_sheet_says_what_it_leaves_out_and_which_total_that_changes(ask, league):
    def parts(team):
        sheet = ask("sheet", team, "--data", league.folder)["cap_sheets"][0]
        return [(part["rule"], part["changes"]) for part in sheet["not_counted_yet"]]

    assert parts("Gulls") == [("M8", ["tax_salary"]), ("M3", ["apron_salary"])]
    assert parts("Goats") == parts("Gulls")
    league("holds.csv", "RDG,2026-27,,none,,,,,,made up\n", "")  # nobody has said if they hold any players
    assert parts("Goats") == [("M5", ["team_salary", "apron_salary"]), *parts("Gulls")]


NOW, NEXT = "HCG,2026-27,9016,waived", "HCG,2027-28,9016,waived"


def test_an_amount_being_checked_says_so_and_names_its_source(ask, words, league):
    folder = league("salaries.csv", f"{NOW},4000000,0,0,,,,", f"{NOW},4000000,0,0,,,Capsheets,")
    league("salaries.csv", "9010,active,3300000,0,0,,yes,,", "9010,active,3300000,0,0,,yes,our estimate,")
    league("salaries.csv", f"{NEXT},4000000,0,0,,,,", f"{NEXT},4000000,0,0,,,news story,")
    sheet = ask("sheet", "Gulls", "--data", folder)["cap_sheets"][0]
    assert sheet["dead_money"][0]["being_checked"] == {"source": "Capsheets", "at_least": False}
    assert sheet["players"][0]["being_checked"] is None
    assert [(p["name"], p["source"]) for p in sheet["being_checked"]] == [
        ("Lionel Zéphyrine", "our estimate"),
        ("Basil Pennyfeather", "Capsheets"),
    ]
    assert sheet["later_seasons"][0]["dead_money"][0]["being_checked"]["source"] == "news story"
    said = words("sheet", "Gulls", "--data", folder)
    assert "$4,000,000  still being checked, from Capsheets" in said
    assert "$3,300,000  still being checked, our own estimate" in said
    assert "dead money, still being checked, from a news story" in said
    assert "Still being checked: Lionel Zéphyrine's and Basil Pennyfeather's pay. The totals use the numbers" in said
    assert "being checked, from Capsheets" in words("player", "Basil Pennyfeather", "--data", folder)
    assert "being checked" not in words("sheet", "Gulls")


def test_a_minimum_nobody_reported_shows_as_at_least(ask, words, league):
    folder = league("salaries.csv", f"{NOW},4000000,0,0,,,,", f"{NOW},900000,0,0,,,minimum,")
    checked = ask("sheet", "Gulls", "--data", folder)["cap_sheets"][0]["being_checked"]
    assert checked == [{"player": "9016", "name": "Basil Pennyfeather", "source": "minimum", "at_least": True}]
    said = words("sheet", "Gulls", "--data", folder)
    assert "at least $900,000  still being checked, nobody has reported it" in said
    assert "so the real totals can be higher" in said
    assert "at least $900,000" in words("player", "Basil Pennyfeather", "--data", folder)
