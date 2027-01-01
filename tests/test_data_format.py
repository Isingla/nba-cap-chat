"""Bad data stops the answer and says which line to fix."""

import pytest

TWO_WAY = "9062,no,0,0,no,none,,none,no,none,none,,,"  # up to two_way_ends, which is empty
BAD_YEARS = '9014,yes,0,0,no,none,,none,no,none,none,,3000000,,", only Dunks and Threes",'
REGULAR = "9001,no,0,0,no,none,,none,no,none,none,,,"


@pytest.mark.parametrize(
    ("file", "old", "new", "says"),
    [
        ("league.json", "2026-12-26", "26 Dec", "league.json: as_of"),
        ("league.json", '"format": 21', '"format": 8', "league.json: format"),
        ("league.json", '"made_up": true', '"made_up": "no"', "league.json: made_up"),
        ("teams.csv", "team,city,name", "team,town,name", "teams.csv line 1: needs the columns"),
        ("teams.csv", "LKF,", "HCG,", "teams.csv line 4: team HCG is already on line 2"),
        ("players.csv", "9002,Horace Larkspur", "9002,", "players.csv line 3: name is empty"),
        ("players.csv", "9002,Horace Larkspur", "9002", "players.csv line 3: has 1 cells"),
        ("players.csv", "9002,Horace", "9001,Horace", "players.csv line 3: player_id 9001 is already on line 2"),
        ("salaries.csv", ",active,48000000,", ',active,"48,000,000",', "salaries.csv line 2: cap_hit"),
        ("salaries.csv", ",active,48000000,", ",active,-1,", "salaries.csv line 2: cap_hit"),
        ("salaries.csv", ",active,48000000,", ",here,48000000,", "salaries.csv line 2: status"),
        ("salaries.csv", "HCG,2026-27,9001", "XXX,2026-27,9001", "line 2: team XXX isn't in teams.csv"),
        ("salaries.csv", "HCG,2026-27,9001", "HCG,2026-27,1", "line 2: player_id 1 isn't in players.csv"),
        ("salaries.csv", "HCG,2026-27,9001", "HCG,2026-28,9001", "salaries.csv line 2: season"),
        ("salaries.csv", "HCG,2026-27,9001", "HCG,2025-26,9001", "9001 has a later season but no row for 2026-27"),
        (
            "salaries.csv",
            "HCG,2026-27,9002",
            "HCG,2026-27,9001",
            "line 4: player 9001 already has a contract for 2026-27",
        ),
        ("salaries.csv", "LKF,2026-27,9034", "LKF,2026-27,9001", "9001 already has a contract for 2026-27"),
        ("salaries.csv", "4000000,0,0,,,,", "4000000,0,0,,,Spotrac,", "checking is 'Spotrac'"),
        (
            "salaries.csv",
            "HCG,2026-27,9016,waived,4000000,0,0,,,,",
            "HCG,2026-27,9016,waived,,0,0,,,Capsheets,",
            "cap_hit is empty",
        ),
        (
            "salaries.csv",
            "39600000,,,player option,,,,made up",
            "39600000,,,player option,,,new deal,made up",
            "just_changed is only for pay that isn't confirmed",
        ),
        (
            "salaries.csv",
            "39600000,,,player option,,,,made up",
            "39600000,,,player option,yes unless he was claimed,Capsheets,,made up",
            "guaranteed says 'yes unless he was claimed', which is only for dead money that isn't confirmed",
        ),
        (
            "salaries.csv",
            "39600000,,,player option,,,,made up",
            "39600000,,,player option,,Capsheets,soon,made up",
            "just_changed is 'soon'",
        ),
        ("salaries.csv", "39600000,,,player option,,,,made up", "39600000,,,player option,,,,", "source is empty"),
        ("salaries.csv", "39600000,,,player option", "39600000,,,maybe", "option"),
        ("hard_caps.csv", "first apron,S4", "third apron,S4", "hard_caps.csv line 2: hard_cap"),
        ("hard_caps.csv", "first apron,S4", "first apron,S99", "line 2: rule S99 doesn't lock a team"),
        ("hard_caps.csv", "first apron,S4", "none,S4", "line 2: a team with no hard cap can't have a rule"),
        ("hard_caps.csv", "RDG,2026-27", "LKF,2026-27", "says LKF has no hard cap"),
        ("hard_caps.csv", ",2026-07-06,", ",07/06/2026,", "hard_caps.csv line 2: date"),
        ("hard_caps.csv", ",2026-07-06,", ",2026-12-27,", "line 2: date is after the data's own date"),
        ("hard_caps.csv", ",2026-07-06,", ",2025-06-30,", "line 2: a move on 2025-06-30 can't lock a team in 2026-27"),
        ("hard_caps.csv", "first apron,S4", "second apron,S4", "line 2: rule S4 locks a team under the first apron"),
        ("hard_caps.csv", "first apron,S4", "first apron,S6", "line 2: rule S6 doesn't lock a team"),
        ("salaries.csv", "HCG,2027-28,9001", "LKF,2027-28,9001", "9001 is with LKF in 2027-28 but HCG in 2026-27"),
        ("salaries.csv", "HCG,2026-27,9016", "HCG,2025-26,9016", "HCG pays waived player 9016 in a later season"),
        (
            "exceptions.csv",
            "HCG,2026-27,bi-annual,available,5477000",
            "HCG,2026-27,biannual,available,5477000",
            "line 3: exception is",
        ),
        (
            "exceptions.csv",
            "HCG,2026-27,bi-annual,available,5477000",
            "HCG,2026-27,bi-annual,available,0",
            "line 3: nothing is left",
        ),
        (
            "exceptions.csv",
            "used up,0,2027-04-11,,,,made up,\nHCG",
            "used up,5,2027-04-11,,,,made up,\nHCG",
            "line 2: amount",
        ),
        ("linked_firsts.csv", "HCM-2027,HCM|LKF", "HCM-27,HCM|LKF", "picks has to list picks like PHX-2028"),
        ("linked_firsts.csv", "HCM-2027,HCM|LKF", "RDG-2027,HCM|LKF", "RDG-2027 isn't a first-round pick with an open"),
        ("linked_firsts.csv", "HCM-2027,HCM|LKF", "LKF-2028,HCG|LKF", "LKF-2028 is already on line 2"),
        ("linked_firsts.csv", "HCG LKF|LKF HCG", "HCG LKF|LKF", "each way needs one owner for each pick"),
        ("linked_firsts.csv", "HCM-2027,HCM|LKF", "HCM-2027,HCM|RDG", "HCM-2027 goes to HCM RDG here, but to HCM LKF"),
        ("exceptions.csv", ",5477000,2027-04-11,", ",5477000,April,", "line 3: expires"),
        ("exceptions.csv", ",5477000,2027-04-11,,", ",5477000,2027-04-11,none,", "line 3: locks_under has to be empty"),
        ("exceptions.csv", "2027-02-05,first apron", "2027-02-05,", "line 4: locks_under"),
        (
            "exceptions.csv",
            "PNH,2026-27,bi-annual,",
            "PNH,2026-27,taxpayer mid-level,",
            "PNH already has a mid-level exception",
        ),
        (
            "exceptions.csv",
            "HCM,2026-27,bi-annual,not available,,",
            "HCM,2026-27,bi-annual,not available,5,",
            "amount has to be empty",
        ),
        ("holds.csv", "PNH,2026-27,,none,,,,,,", "PNH,2026-27,9074,sign,1,1,0,,,", "line 5: hold is"),
        ("holds.csv", "PNH,2026-27,,none,,,,,,", "PNH,2026-27,9074,none,,,,,,", "line 5: player_id has to be empty"),
        ("holds.csv", "PNH,2026-27,,none,,,,,,", "PNH,2026-27,9001,minimum,1,1,0,,,", "player 9001 has a contract"),
        ("holds.csv", "PNH,2026-27,,none,,,,,,", "PNH,2026-27,9074,minimum,1,0,0,,,", "line 5: years is 0"),
        ("holds.csv", "PNH,2026-27,,none,,,,,,", "PNH,2026-27,9074,two-way,1,,0,,,", "line 5: pay has to be empty"),
        (
            "holds.csv",
            "PNH,2026-27,,none,,,,,,",
            "PNH,2026-27,9074,rookie deal,1,4,0,5,,",
            "declined_rookie_option has",
        ),
        (
            "holds.csv",
            "PNH,2026-27,,none,,,,,,",
            "PNH,2026-27,9074,non-bird,1,1,0,,early bird,",
            "rights has to be empty",
        ),
        ("holds.csv", "PNH,2026-27,,none,,,,,,", "PNH,2026-27,9074,minimum,1,1,0,,bird,", "line 5: rights is"),
        ("holds.csv", "PNH,2026-27,,none,,,,,,", "HCG,2026-27,9074,minimum,1,1,0,,,", "says HCG has no holds"),
        ("picks.csv", "HCG,2027,2,HCG", "HCG,2027,3,HCG", "line 3: round"),
        ("picks.csv", "HCG,2027,2,HCG", "HCG,2027,1,HCG", "team year round HCG 2027 1 is already on line 2"),
        ("picks.csv", "HCG,2027,2,HCG,,,no,,made up,\n", "", "picks.csv: 2027 has no row for HCG round 2"),
        ("picks.csv", "HCG,2027,2,HCG", "HCG,2027,2,XXX", "line 3: owner XXX isn't in teams.csv"),
        ("trade_facts.csv", "9001,no,", "9001,maybe,", "trade_facts.csv line 2: minimum_deal is 'maybe'"),
        ("trade_facts.csv", "9001,no,0,0,", "9001,no,0,all,", "line 2: trade_bonus is 'all'"),
        *(
            ("trade_facts.csv", "9001,no,0,0,no,none,", f'9001,no,0,0,no,"{cell}",{rule}', f"line 2: {says}")
            for cell, rule, says in [
                ("none, maybe soon", "", "tradeable_from has 'soon' after"),
                ("none, maybe 20270115", "", "tradeable_from has '20270115' after"),
                ("none, maybe ", "", "tradeable_from is 'none, maybe'"),
                (", maybe 2027-01-15", "", "tradeable_from needs a day or none before"),
                ("soon, maybe 2027-01-15", "T11", "tradeable_from is 'soon'"),
                ("2026-12-15,maybe 2027-01-15", "T11", "tradeable_from is '2026-12-15,maybe 2027-01-15'"),
                ("2027-01-15, maybe 2027-01-15", "T11", 'the day after "maybe" in tradeable_from has to be later'),
                ("2027-01-16, maybe 2027-01-15", "T11", 'the day after "maybe" in tradeable_from has to be later'),
                ("none, maybe 2027-01-15", "T11", "wait_rule has to be empty"),
            ]
        ),
        ("trade_facts.csv", "9001,no,0,0,no,none", "9001,no,0,0,no,soon", "line 2: tradeable_from is 'soon'"),
        ("trade_facts.csv", "9001,no,0,0,no,none,", "9001,no,0,0,no,2027-01-15,", "line 2: wait_rule is ''"),
        ("trade_facts.csv", "9001,no,0,0,no,none,", "9001,no,0,0,no,none,T11", "line 2: wait_rule has to be empty"),
        (
            "trade_facts.csv",
            "9001,no,0,0,no,none,,none,no,none,none",
            "9001,no,0,0,no,none,,none,no,none,XYZ",
            "line 2: traded_away_by",
        ),
        ("trade_facts.csv", "9001,no,0,0,no,none,,none,no,none", "9001,no,0,0,no,none,,none,yes,X", "cannot_go_to has"),
        ("trade_facts.csv", "9001,no,0,0,no,none,,none,no,none", "9001,no,0,0,no,none,,none,no,HCG", "can_veto has"),
        ("trade_facts.csv", "9001,no,0,0,", "9001,no,0,15.5,", "line 2: trade_bonus is over 15"),
        ("trade_facts.csv", "9001,no,0,0,", '9001,no,0,"0, up to 500",', "line 2: trade_bonus has a limit"),
        (
            "trade_facts.csv",
            "9001,no,0,0,no,none,,none,no,none,none,,",
            "9001,no,0,0,no,none,,none,no,none,none,40,",
            "max_percent",
        ),
        ("trade_facts.csv", f"{TWO_WAY},", f"{TWO_WAY}2027,", "trade_facts.csv line 61: two_way_ends is '2027'"),
        (
            "trade_facts.csv",
            f"{TWO_WAY},",
            f"{TWO_WAY}2025-26,",
            "line 61: two_way_ends has to be this season or the next",
        ),
        (
            "trade_facts.csv",
            f"{TWO_WAY},",
            f"{TWO_WAY}2028-29,",
            "line 61: two_way_ends has to be this season or the next",
        ),
        ("trade_facts.csv", f"{REGULAR},", f"{REGULAR}2026-27,", "line 2: two_way_ends has to be empty"),
        ("trade_facts.csv", f"{TWO_WAY},", f'{TWO_WAY}"2026-27, only ",', "line 61: two_way_ends is '2026-27, only'"),
        (
            "bonuses.csv",
            "9002,2026-27,1500000",
            "9002,2026-27,1400000",
            "player 9002's add up to 1900000, but his unlikely",
        ),
        ("bonuses.csv", "500000,no,no", "500000,yes,no", "player 9002's add up to 500000, but his likely_bonus is 0"),
        (
            "bonuses.csv",
            "1500000,no,yes,finals",
            "1500000,yes,no,finals",
            "bonuses.csv line 2: counts is yes, but own_part",
        ),
        ("bonuses.csv", "no,yes,finals", "no,yes,the finals", "bonuses.csv line 2: team_part has 'the finals'"),
        ("bonuses.csv", "9002,2026-27,1500000", "9999,2026-27,1500000", "bonuses.csv line 2: player_id"),
        (
            "team_results.csv",
            "HCG,2025-26,50",
            "HCG,2025-26,83",
            "team_results.csv line 2: wins has to be from 0 to 82",
        ),
        ("team_results.csv", "50,round 2", "50,second round", "team_results.csv line 2: reached is 'second round'"),
        ("team_results.csv", "HCM,2025-26", "HCG,2025-26", "team_results.csv line 3: "),
        ("free_agents.csv", "9101,8,", "9001,8,", "free_agents.csv line 2: player 9001 has a contract"),
        ("free_agents.csv", "9102,1,", "9101,1,", "free_agents.csv line 3: player_id 9101 is already on line 2"),
        ("free_agents.csv", "9101,8,", "9999,8,", "free_agents.csv line 2: player_id 9999 isn't in players.csv"),
        ("free_agents.csv", "9101,8,", "9101,eight,", "free_agents.csv line 2: years is 'eight'"),
        ("free_agents.csv", "9101,8,", '9101,"8, only ",', "free_agents.csv line 2: years is '8, only'"),
        ("trade_facts.csv", "9014,yes,0,0,no,none,,none,no,none,none,,3000000,,7,", BAD_YEARS, "years needs a number"),
        (
            "free_agents.csv",
            "9101,8,9000000,none,,",
            "9101,8,9000000,none,2026-12-24,",
            "line 2: free_from has to be empty",
        ),
        (
            "free_agents.csv",
            "2026-12-22,2026-12-24",
            "2026-12-22,2026-12-21",
            "line 4: free_from is before the day he was",
        ),
        ("free_agents.csv", "2026-12-22,2026-12-24", "Tuesday,2026-12-24", "line 4: waived is 'Tuesday'"),
        ("free_agents.csv", "2026-12-24,20000000", "2026-12-24,a lot", "line 4: old_salary is 'a lot'"),
        ("on_waivers.csv", "LKF,2026-27,9104", "XYZ,2026-27,9104", "on_waivers.csv line 2: team XYZ"),
        ("on_waivers.csv", "9104,active", "9104,waived", "on_waivers.csv line 2: status is 'waived'"),
        (
            "on_waivers.csv",
            "2026-27,9104",
            "2027-28,9104",
            "line 2: player 9104 has a later season but no row for 2026-27",
        ),
        ("on_waivers.csv", "2026-27,9104", "2026-27,9101", "line 2: player 9101 has to be in free_agents.csv too"),
        ("on_waivers.csv", "yes,,,no,0", "yes,,,maybe,0", "on_waivers.csv line 2: minimum_deal is 'maybe'"),
        ("last_trades.csv", "9064,LKF,PNH", "9064,LKF,LKF", "line 2: team and traded_to are the same team"),
        ("last_trades.csv", "2026-02-03,,", "2026-02-03,2026-02-01,", "line 2: waived is before the day of the trade"),
        ("last_trades.csv", "2026-02-03,,", "2026-02-03,,2026-27", "line 2: deal_ends has to be empty"),
        ("last_trades.csv", "2026-02-03,,", "2026-02-03,2026-02-05,2026", "line 2: deal_ends is '2026'"),
        ("let_go.csv", "HCG,9016,", "XYZ,9016,", "let_go.csv line 2: team XYZ"),
        ("let_go.csv", "2025-08-29,yes", "2025-08-29,maybe", "let_go.csv line 2: stretched is 'maybe'"),
        ("let_go.csv", "2025-08-29,yes", ",yes", "let_go.csv line 2: ended is ''"),
        (
            "let_go.csv",
            "2026-09-01,no,no,2026-27,",
            "2026-09-01,no,no,2026-27,A reporter",
            "line 3: going_by says whose",
        ),
        (
            "let_go.csv",
            "2026-09-01,no,no,2026-27",
            "2026-09-01,no,no,2025-26",
            "line 3: deal_ends is a season that was",
        ),
        (
            "january_10.csv",
            ",source\n",
            ",source\nHCG,2026-27,trade,9999999,made up\n",
            "a trade exception doesn't shrink",
        ),
        (
            "january_10.csv",
            ",source\n",
            ",source\nPNH,2026-27,bi-annual,1,made up\n",
            "line 2: amount has to be more than what",
        ),
        (
            "january_10.csv",
            ",source\n",
            ",source\nPNH,2026-27,room mid-level,1,made up\n",
            "line 2: isn't an exception in",
        ),
        ("cash.csv", "2026-08-15,LKF", "2026-08-15,XYZ", "cash.csv line 3: from_team XYZ isn't in teams.csv"),
        ("cash.csv", "LKF,HCM,7495000", "LKF,LKF,7495000", "cash.csv line 3: a team can't send cash to itself"),
        ("cash.csv", "7495000", "8495001", "LKF sent $8,495,001 in 2026-27, over the limit of $8,495,000 (rule L11)"),
        ("cash.csv", "7495000", "8495001", "HCM got $8,495,001 in 2026-27, over the limit of $8,495,000 (rule L11)"),
        ("cash.csv", "7495000", "0", "cash.csv line 3: amount is 0"),
        ("cash.csv", "7495000,", "7495000,Hoops Rumors", "cash.csv line 3: checking is 'Hoops Rumors'"),
        ("cash.csv", "3000000,news", ",news", "cash.csv line 4: checking says where amount comes from, and"),
        ("cash.csv", "2026-09-10", "2026-12-27", "cash.csv line 4: date is after the data's own date"),
        ("cash.csv", "2026-08-15,LKF", "2026-08-15,RDG", "hard_caps.csv says RDG has no hard cap, but it sent cash"),
        ("trade_facts.csv", "9002,no", "9001,no", "line 3: player_id 9001 is already on line 2"),
        ("picks.csv", "HCG,2027,2,HCG,,", "HCG,2027,2,,HCM,if", "line 3: with no owner, could_go_to"),
        ("picks.csv", "HCG,2027,2,HCG,,", "HCG,2027,2,,HCM LKF,", "line 3: terms is empty"),
        ("picks.csv", "HCG,2027,2,HCG,,,no,,", "HCG,2027,2,HCG,,,no,why,", "line 3: unclear has to be empty"),
        ("tax_history.csv", "HCG,2025-26,no", "HCG,2025-26,maybe", "line 2: over_tax"),
        ("tax_history.csv", "HCG,2025-26,no", "HCG,2024-25,no", "team season HCG 2024-25 is already on"),
    ],
)
def test_bad_data_is_refused(ask, league, file, old, new, says):
    if file == "league.json" or (league.folder / file).read_text().count(old) == 1:
        folder = league(file, old, new)
    else:  # the text is on several lines, so change the first
        folder = league.folder
        (folder / file).write_text((folder / file).read_text().replace(old, new, 1))
    result = ask("sheet", "Gulls", "--data", folder, code=1)
    assert any(says in problem for problem in result["problems"]), result["problems"]
    assert "cap_sheets" not in result


@pytest.mark.parametrize("season", ["2026-27", "2027-28"])
def test_a_two_way_deals_last_season_is_no_problem_once_the_next_season_starts(ask, league, season):
    """On July 1 nobody has a row for the new season yet, so other lines can be wrong, but not this one."""
    league("trade_facts.csv", f"{TWO_WAY},", f"{TWO_WAY}{season},")
    league("league.json", "2026-12-26", "2027-07-01")
    league("salaries.csv", ",9062,two-way,", ",9062,two way,")  # so that there is a list to look at
    problems = ask("sheet", "Gulls", "--data", league.folder, code=1)["problems"]
    assert problems and not any("two_way_ends" in problem for problem in problems)


def test_every_problem_is_listed_at_once(words, league):
    league("salaries.csv", ",active,48000000,", ",active,lots,")
    folder = league("players.csv", "9034,Xander Nightingale", "9034,")
    said = words("sheet", "Gulls", "--data", folder, code=1)
    assert "salaries.csv line 2" in said and "players.csv line 35" in said


def test_a_missing_file_or_folder_is_named(ask, league):
    (league.folder / "teams.csv").unlink()
    assert ask("sheet", "Gulls", "--data", league.folder, code=1)["problems"] == ["teams.csv is missing"]
    assert ask("sheet", "Gulls", "--data", league.folder / "nope", code=1)["problems"]


def test_a_team_with_no_salaries_is_refused_not_shown_as_zero(ask, league):
    path = league.folder / "salaries.csv"
    path.write_text("".join(row for row in path.open() if not row.startswith("RDG")))
    result = ask("sheet", "Goats", "--data", league.folder, code=1)
    assert result["problems"] == ["salaries.csv: RDG has no salaries for 2026-27"]


def test_the_same_waived_row_twice_is_refused_but_two_different_ones_count(ask, league):
    row = "HCG,2026-27,9016,waived,4000000,0,0,,,,,made up\n"
    folder = league("salaries.csv", row, row + row.replace("4000000", "100000"))
    sheet = ask("sheet", "Gulls", "--data", folder)["cap_sheets"][0]
    assert sheet["dead_money_total"]["amount"] == 4_100_000
    folder = league("salaries.csv", ",waived,100000,", ",waived,4000000,")
    assert "is the same as line" in ask("sheet", "Gulls", "--data", folder, code=1)["problems"][0]


def test_seasons_before_the_current_one_are_ignored(ask, league):
    old = "".join(f"{team},2025-26,9001,active,1000000,0,0,,yes,,,made up\n" for team in ("HCG", "HCM"))
    folder = league("salaries.csv", "HCG,2026-27,9001", old + "HCG,2026-27,9001")
    assert ask("sheet", "Gulls", "--data", folder)["cap_sheets"][0]["team_salary"]["amount"] == 198_000_000
