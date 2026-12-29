def test_a_cap_sheet_in_words(words):
    said = words("sheet", "Gulls")
    for line in [
        "Harbor City Gulls, 2026-27",
        "Made-up league, not real teams.",
        "Data from December 26, 2026. Moves after that day aren't counted.",
        "Abner Applewhite $48,000,000",
        "Horace Larkspur $36,000,000 $2,000,000 more in unlikely bonuses",
        "Ulric Eventide $1,357,763 $1,091,658 top-up",
        "Dead money $4,000,000",
        "Basil Pennyfeather $4,000,000",
        "Team salary $198,000,000",
        "Salary cap $164,961,000 over by $33,039,000",
        "Luxury tax $200,428,000 under by $1,336,342",
        "First apron $209,015,000 under by $7,923,342",
        "Locked under the first apron until June 30, 2027.",
        "Used the full mid-level to sign a free agent on July 6, 2026 (rule S4, Full mid-level)",
        "Horace Larkspur $39,600,000 player option",
        "Not counted yet",
        "holds for the team's own unsigned free agents (rule M5): could change the cap and tax totals",
        "Not shown yet: the exceptions the team has left, and the draft picks it owns and owes.",
        "The tax total is an estimate until the season ends",
        "M4 Hard caps (apron) https://",
    ]:
        assert line in " ".join(said.split()), line


def test_missing_amounts_are_said_out_loud(words):
    said = " ".join(words("sheet", "Miners").split())
    assert "Dov Jellicoe missing" in said
    assert "Team salary at least $148,348,263" in said
    assert "Salary cap $164,961,000 can't tell, a salary is missing" in said
    assert "Missing: Dov Jellicoe's salary" in said


def test_an_unknown_bonus_is_said_beside_the_player(words, league):
    folder = league("salaries.csv", "9002,active,36000000,2000000,", "9002,active,36000000,,")
    said = " ".join(words("sheet", "Gulls", "--data", folder).split())
    assert "Horace Larkspur $36,000,000 unlikely bonuses missing" in said
    assert "First apron $209,015,000 can't tell, an amount is missing" in said


def test_exactly_on_the_line(words):
    assert "First apron $209,015,000 exactly on the line" in " ".join(words("sheet", "Foxes").split())


def test_no_lock_and_unknown_lock(words, league):
    assert "Not locked under an apron." in words("sheet", "Goats")
    folder = league("hard_caps.csv", "RDG,2026-27,none,,,,made up\n", "")
    assert "We don't know if this team is locked under an apron." in words("sheet", "Goats", "--data", folder)


def test_a_question_lists_the_choices(words):
    said = words("sheet", "Harbor City", code=1)
    assert '"Harbor City" fits more than one team. Which one?' in said
    assert "Data from December 26, 2026." in said
    assert "Harbor City Gulls (HCG)" in said and "Harbor City Miners (HCM)" in said
    said = words("player", "Abner Applewhite", code=1)
    assert "Abner Applewhite Jr., Harbor City Miners (9026)" in said
    assert 'No team is called "Foxs". Did you mean:' in words("sheet", "Foxs", code=1)
    assert words("sheet", "zzzz", code=1).startswith('No team is called "zzzz".\n')


def test_a_long_list_of_choices_is_cut_and_says_so(words, league):
    with (league.folder / "players.csv").open("a") as file:
        file.writelines(f"{number},Number{number} Applewhite\n" for number in range(9101, 9111))
    said = words("player", "Applewhite", "--data", league.folder, code=1)
    assert said.count("Applewhite") == 11  # the question and ten choices
    assert "and 3 more. Type more of the name." in said


def test_a_contract_in_words(words):
    said = " ".join(words("player", "Horace Larkspur").split())
    assert "2028-29 Harbor City Gulls $39,600,000 player option" in said
    assert "Data from December 26, 2026." in said
    waived = " ".join(words("player", "Basil Pennyfeather").split())
    assert "2026-27 Harbor City Gulls $4,000,000 waived, dead money" in waived


def test_broken_on_purpose_to_see_github_turn_red():
    assert "GITHUB_ACTIONS" not in __import__("os").environ
