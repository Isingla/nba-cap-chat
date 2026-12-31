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
        "late trade bonuses (rule M8): could change the tax total",
        "Cap room: none. Luxury tax: none as things stand. This is an estimate until the season ends.",
        "Bi-annual $5,477,000 until April 11, 2027, using it locks the team under the first apron",
        "Trade exception $1,200,000 until July 6, 2027. Made by trading Ansel Rookwood. Two reports differ by $200,000",
        "Full mid-level used up",
        "Draft picks it owns 2027 own second 2028 own second, Harbor City Miners second",
        "Picks it owes 2027 first to the Ridgemont Goats",
        "2028 own first, Lakeport Foxes first: Gulls get the better of the Gulls and Foxes picks",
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
        file.writelines(f"{number},Number{number} Applewhite\n" for number in range(9201, 9211))
    said = words("player", "Applewhite", "--data", league.folder, code=1)
    assert said.count("Applewhite") == 11  # the question and ten choices
    assert "and 3 more. Type more of the name." in said


def test_a_contract_in_words(words):
    said = " ".join(words("player", "Horace Larkspur").split())
    assert "2028-29 Harbor City Gulls $39,600,000 player option" in said
    assert "Data from December 26, 2026." in said
    waived = " ".join(words("player", "Basil Pennyfeather").split())
    assert "2026-27 Harbor City Gulls $4,000,000 waived, dead money" in waived


def test_a_tax_bill_and_what_a_team_over_an_apron_cannot_use(words, league):
    folder = league("holds.csv", "RDG,2026-27,,none,,,,,,made up\n", "")
    said = " ".join(words("sheet", "Goats", "--data", folder).split())
    for line in [
        "Luxury tax: about $91,947,507, an estimate until the season ends. It is $21,258,001 over the line and "
        "pays the repeat rate (over the tax in 3 of the last 4 seasons).",
        "Taxpayer mid-level $6,064,000 until April 11, 2027, can't be used while over the second apron",
        "own first (frozen, so it can be used but not traded)",
        "Picks with an unclear owner 2028 Pinewood Herons first: One of them gets it.",
        "Why it's unclear: One report says the Miners get it, another says the Goats",
        "holds for the team's own unsigned players and open offers to them, because we don't know if it has any",
    ]:
        assert line in said, line


def test_an_unknown_tax_rate_gives_both_bills(words, league):
    folder = league("tax_history.csv", "LKF,2024-25,no,made up\n", "")
    said = words("sheet", "Foxes", "--data", folder)
    assert "$9,217,750 at the normal rate or $26,391,750 at the repeat rate" in said
    assert "we don't know if it was over the tax in 2024-25" in said


def test_cap_room_says_why(words, league):
    said = words("sheet", "Herons")
    assert "Cap room: none. It is $4,000,000 under the cap, but its unused exceptions add up to $4,000,001" in said
    assert "Giving them up would open $4,000,000." in said
    assert "first to the Harbor City Miners or Ridgemont Goats (unclear which: One report says" in said
    folder = league("exceptions.csv", ",1000001,", ",1000000,")
    said = words("sheet", "Herons", "--data", folder)
    assert "Cap room: $4,000,000." in said and "lost, because the team has cap room" in said
    folder = league("holds.csv", "PNH,2026-27,,none,,,,,,made up\n", "")
    said = words("sheet", "Herons", "--data", folder)
    assert "Cap room: can't tell. We don't know whether it holds unsigned players." in said


def test_holds_are_listed(words, league):
    folder = league("holds.csv", "PNH,2026-27,,none,,,,,,made up", "PNH,2026-27,9074,non-bird,8000000,5,0,,,made up")
    said = " ".join(words("sheet", "Herons", "--data", folder).split())
    assert "Holds, which use up cap room Dexter Coalbrook $9,600,000 unsigned, non-bird" in said


def test_doubts_are_said_out_loud(words, league):
    league(
        "exceptions.csv",
        "HCG,2026-27,full mid-level,used up,0,2027-04-11,,,",
        "HCG,2026-27,full mid-level,used up,0,2027-04-11,,,Reports disagree",
    )
    said = " ".join(words("sheet", "Gulls", "--data", league.folder).split())
    assert "Full mid-level used up Reports disagree" in said
    assert "M8 Luxury tax bill (luxury tax, not fully confirmed)" in said
    league("tax_history.csv", "LKF,2023-24,yes,made up\n", "")
    said = words("sheet", "Foxes", "--data", league.folder)
    assert "at least 1 of the last 4 seasons, and we don't know about 2023-24" in said


def test_an_offer_is_shown_where_the_hold_is(words, league):
    folder = league(
        "holds.csv", "PNH,2026-27,,none,,,,,,made up", "PNH,2026-27,9074,full bird,10000000,4,9000000,,,made up"
    )
    said = " ".join(words("sheet", "Herons", "--data", folder).split())
    assert "Dexter Coalbrook $19,000,000 unsigned, full bird, $9,000,000 offer counts toward the aprons" in said
