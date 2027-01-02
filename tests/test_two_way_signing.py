"""Signing a free agent to a two-way deal (rule L14), asked through the command line (#175).

Expected answers are worked out by hand from the CBA, Articles II 11, X 4(d) and XI 5(b).

Applegate has 1 year in the league, Dovetail 8 and Quimby 5. Quimby is on waivers from the Foxes until December 28. The
Goats are over the second apron. Every team has one two-way player or none.
"""

import re

import pytest

ONE_YEAR = "9102,1,1357763,none,,,,none,made up"
THIS, NEXT = "2026-27", "2027-28"


def free_agent(years="1", waived="none", free_from="", old=""):
    cleared = "yes" if free_from else ""
    return ("free_agents.csv", ONE_YEAR, f"9102,{years},,{waived},{free_from},{old},{cleared},none,made up")


def broken(move):
    return [(c["rule"], c["why"], c["result"]) for c in move["checks"] if "broken" in c["result"] and "why" in c]


def told(move, part="unclear"):
    return [one["what"] for one in move[part]]


def test_a_two_way_deal_takes_no_room_and_no_exception(ask, words):
    answer = ask("sign", "Gulls", "Applegate", "two-way", 1)
    (move,), (before,), (after,) = answer["moves"], answer["started_from"], answer["cap_sheets"]
    assert (move["kind"], move["verdict"], move["deal"]["two_way"]) == ("sign", "legal", True)
    assert (move["way"], move["lock"], move["conditions"]) == (None, None, [])
    for total in ("team_salary", "tax_salary", "apron_salary", "exceptions", "hard_cap", "lines"):
        assert before[total] == after[total]
    assert len(after["two_way"]) == len(before["two_way"]) + 1
    said = words("sign", "Gulls", "Applegate", "two-way", 1)
    assert "It takes no cap room and no exception and brings no new lock" in said
    assert "has an open two-way spot" in said and "He can be traded from January 25, 2027 (rule T11)" in said
    assert "L14" in answer["rules"]


def test_a_team_over_the_second_apron_can_do_it(sign):
    move = sign("Goats", "Applegate", "two-way", 2)
    assert (move["verdict"], move["lock"], move["deal"]["seasons"]) == ("legal", None, 2)
    assert move["after"]["two_way"] == 2


def test_it_pays_half_the_minimum_of_a_newcomer_for_the_days_left(sign):
    """December 26 to April 11 is 107 of the season's 174 days: $1,357,763 / 2 x 107 / 174."""
    assert sign("Gulls", "Applegate", "two-way", 1)["deal"]["pays"] == 417_473


def test_a_fourth_two_way_player_needs_a_waiver_first(sign, words, league):
    more = "".join(f"RDG,2026-27,{id_},two-way,,,,,,,,made up\n" for id_ in ("9105", "9106"))
    was = "RDG,2026-27,9062,two-way,,,,,,,,made up\n"
    path = league.folder / "free_agents.csv"
    path.write_text("".join(row for row in path.open() if row[:4] not in ("9105", "9106")))
    move = sign("Goats", "Applegate", "two-way", 1, edits=[("salaries.csv", was, was + more)])
    assert move["verdict"] == "legal"
    assert [(c["rule"], c["players"], c["two_way"]) for c in move["conditions"]] == [("T15", 0, 1)]
    said = words("sign", "Goats", "Applegate", "two-way", 1, "--data", league.folder)
    assert "LEGAL, if the Goats first waive a two-way player (rule T15)" in said and "open two-way spot" not in said


def test_three_is_the_most_before_the_season_too(sign, league):
    """II 11(b)(i) says "at any time". On this day a team can have 21 players."""
    path = league.folder / "free_agents.csv"
    path.write_text("".join(row for row in path.open() if row[:4] not in ("9105", "9106")))
    was = "RDG,2026-27,9062,two-way,,,,,,,,made up\n"
    more = "".join(f"RDG,2026-27,{id_},two-way,,,,,,,,made up\n" for id_ in ("9105", "9106"))
    caps = league.folder / "hard_caps.csv"
    caps.write_text(re.sub(r"2026-1\d-\d\d", "2026-09-01", caps.read_text()))
    edits = [("league.json", "2026-12-26", "2026-10-05"), ("salaries.csv", was, was + more)]
    move = sign("Goats", "Applegate", "two-way", 1, edits=edits)
    assert [(c["rule"], c["players"], c["two_way"]) for c in move["conditions"]] == [("T15", 0, 1)]


def test_march_4_is_the_last_day(sign, words):
    typed = "Gulls", "Applegate", "two-way", 1, "--on"
    assert sign(*typed, "2027-03-04")["verdict"] == "legal"
    move = sign(*typed, "2027-03-05")
    assert (move["verdict"], broken(move)) == ("not legal", [("L14", "too late", "broken")])
    assert move["first_day"] is None
    assert "nobody can sign a two-way deal after March 4, 2027" in words("sign", *typed, "2027-03-05")


# What the deal can be


def test_it_covers_one_or_two_seasons_and_never_an_option(sign):
    assert broken(sign("Gulls", "Applegate", "two-way", 3)) == [("L14", "too long", "broken")]
    assert broken(sign("Gulls", "Applegate", "two-way", 2, "--option")) == [("L14", "option", "broken")]


@pytest.mark.parametrize(
    ("typed", "problem"),
    [
        (["two-way"], "Add 1 or 2"),
        (["two-way", 1, "--raise", 5], "can't be part of a two-way deal"),
        (["two-way", 1, "--unlikely-bonuses", "100,000"], "can't be part of a two-way deal"),
        (["two-way", 1, "--guaranteed", THIS, "no"], "can't be part of a two-way deal"),
    ],
)
def test_what_does_not_go_with_a_two_way_deal_is_asked(sign, typed, problem):
    (question,) = sign("Gulls", "Applegate", *typed, code=1)
    assert problem in question["problem"]


def test_someone_with_a_contract_cannot_sign_one(sign):
    (question,) = sign("Goats", "9062", "two-way", 1, code=1)
    assert question["problem"] == "is on a two-way deal already, so he can't sign another one now"
    (question,) = sign("Goats", "9053", "two-way", 1, code=1)
    assert question["problem"] == "is under contract, so he can't be signed"


# His years in the league


@pytest.mark.parametrize(
    ("years", "seasons", "verdict"),
    [
        ("0", 2, "legal"),
        ("2", 2, "legal"),
        ("3", 1, "legal"),
        ("3", 2, "not legal"),
        ("4", 1, "can't tell"),
        ("4", 2, "not legal"),
        ("5", 1, "not legal"),
        ('"3, only RealGM"', 1, "likely legal"),
        ('"3, only RealGM"', 2, "likely not legal"),
        ("", 1, "can't tell"),
        ("", 3, "not legal"),
    ],
)
def test_he_needs_fewer_than_four_years_for_the_whole_deal(sign, words, league, years, seasons, verdict):
    move = sign("Gulls", "Applegate", "two-way", seasons, edits=[free_agent(years)])
    assert move["verdict"] == verdict
    said = words("sign", "Gulls", "Applegate", "two-way", seasons, "--data", league.folder)
    if years == "4" and seasons == 1:
        assert "spent one of them on a team's roster for the whole regular season without playing" in said
    if "RealGM" in years:
        assert "only from RealGM" in said
    if years == "" and seasons == 3:
        assert move["unclear"] == [] and "no number of years changes this answer" in said


# Seasons with one team (L19)


def two_seasons(by=""):
    was = "9017,HCG,2026-27,,made up\n"
    more = f"9102,HCG,2023-24,,made up\n9102,HCG,2024-25,{by},made up\n"
    return ("two_way_seasons.csv", was, was + more)


def test_two_seasons_with_the_team_leave_room_for_one(sign, words, league):
    edits = [two_seasons(), free_agent("2")]
    move = sign("Gulls", "Applegate", "two-way", 2, edits=edits)
    assert broken(move) == [("L19", "too many two-way seasons", "broken")]
    said = words("sign", "Gulls", "Applegate", "two-way", 2, "--data", league.folder)
    assert "2023-24, 2024-25, 2026-27 and 2027-28" in said
    assert sign("Gulls", "Applegate", "two-way", 1)["verdict"] == "legal"
    assert sign("Goats", "Applegate", "two-way", 2)["verdict"] == "legal"


def test_a_season_from_one_source_makes_it_likely(sign):
    move = sign("Gulls", "Applegate", "two-way", 2, edits=[two_seasons("Hoops Rumors"), free_agent("2")])
    assert (move["verdict"], len(move["rests_on"])) == ("likely not legal", 1)


# What the team did with him before


def let_go(*rows):
    was = "RDG,9061,2026-09-01,no,no,2026-27,,made up\n"
    return ("let_go.csv", was, was + "".join(f"{row}\n" for row in rows))


def owed(amount, team="HCG", checking=""):
    was = "RDG,2026-27,9061,waived,1500000,0,0,,,,,made up\n"
    return ("salaries.csv", was, was + f"{team},2026-27,9102,waived,{amount},0,0,,yes,{checking},,made up\n")


def gone(day="2026-10-30", guaranteed="", limits=",", by="", team="HCG", how="waived", two_way="no", claimed=""):
    """A row of departures.csv: a team let Applegate go. limits is the least and the most it can have guaranteed."""
    row = f"{team},9102,{day},{how},{claimed},{two_way},{guaranteed},{limits},{by},made up\n"
    return ("departures.csv", "RDG,9061,", row + "RDG,9061,")


def test_the_bans_on_getting_him_back_hold_for_a_two_way_deal(sign, words, league):
    edits = [let_go("HCG,9102,2026-02-01,no,yes,2025-26,,made up")]
    move = sign("Gulls", "Applegate", "two-way", 1, edits=edits)
    assert (move["verdict"], [rule for rule, *_ in broken(move)]) == ("not legal", ["L9"])
    assert (move["first_day"]["day"], move["first_day"]["verdict"]) == ("2027-02-01", "legal")
    said = words("sign", "Gulls", "Applegate", "two-way", 1, "--data", league.folder)
    assert "That this also stops a two-way deal is our reading of the CBA" in said
    assert sign("Goats", "Applegate", "two-way", 1)["verdict"] == "legal"


def test_a_team_that_traded_him_to_the_one_that_waived_him_has_to_wait(sign):
    row = "9064,LKF,PNH,2026-02-03,,,made up\n"
    traded = ("last_trades.csv", row, row + "9102,HCG,HCM,2026-12-01,2026-12-10,2026-27,made up\n")
    move = sign("Gulls", "Applegate", "two-way", 1, edits=[traded, free_agent("1", "2026-12-10", "2026-12-12")])
    assert "L13" in [rule for rule, *_ in broken(move)]


def test_every_ban_says_the_same_as_for_a_regular_deal(sign, league):
    row = "9064,LKF,PNH,2026-02-03,,,made up\n"
    league("last_trades.csv", row, row + "9102,HCG,HCM,2026-12-01,2026-12-10,2026-27,made up\n")
    regular, two_way = (sign("Gulls", "Applegate", pay, 1) for pay in ("minimum", "two-way"))
    same = [[c for c in move["checks"] if c["rule"] in ("L9", "L13", "L18")] for move in (regular, two_way)]
    assert same[0] == same[1] != []


@pytest.mark.parametrize("how", ["waived", "traded"])
@pytest.mark.parametrize(
    ("amount", "verdict"),
    [
        (0, "legal"),
        (90_957, "legal"),
        (90_958, "can't tell"),
        (91_000, "can't tell"),
        (91_001, "not legal"),
        (900_000, "not legal"),
    ],
)
def test_a_team_that_let_him_go_may_have_guaranteed_too_much(sign, words, league, amount, how, verdict):
    edits = [gone(guaranteed=amount, how=how)]
    if how == "waived":
        edits.append(free_agent("1", "2026-10-30", "2026-11-01", "1357763"))
    move = sign("Gulls", "Applegate", "two-way", 1, edits=edits)
    assert move["verdict"] == verdict
    assert ("between the two" in str(told(move))) == (90_957 < amount <= 91_000)
    if verdict == "not legal":
        assert broken(move) == [("L14", "too much guaranteed", "broken")]
        said = words("sign", "Gulls", "Applegate", "two-way", 1, "--data", league.folder)
        did = "waived Corwin Applegate" if how == "waived" else "traded Corwin Applegate away"
        assert f"Gulls {did} this season with ${amount:,} of his pay guaranteed" in said
    assert sign("Goats", "Applegate", "two-way", 1)["verdict"] == "legal"  # it only stops the team that did it


@pytest.mark.parametrize(
    ("guaranteed", "limits", "by", "verdict"),
    [
        ("50000", "0,", "Capsheets", "likely legal"),
        ("50000", "0,80000", "Capsheets", "legal"),
        ("200000", "0,", "Capsheets", "likely not legal"),
        ("200000", "180000,220000", "Capsheets", "not legal"),
        ("", "1000000,", "", "not legal"),
        ("", "0,15000", "", "legal"),
        ("", "0,200000", "", "can't tell"),
        ("", "0,0", "Capsheets", "likely legal"),
        ("", "1000000,", "Capsheets", "likely not legal"),
        ("", ",", "", "can't tell"),
    ],
)
def test_a_guarantee_we_only_partly_know(sign, guaranteed, limits, by, verdict):
    """Two limits say how far off it can be. With a source and no figure, the limits are only that source's."""
    edits = [gone("2026-10-30", guaranteed, limits, by), free_agent("1", "2026-10-30", "2026-11-01", "1357763")]
    move = sign("Gulls", "Applegate", "two-way", 1, edits=edits)
    assert move["verdict"] == verdict
    if "likely" in verdict:
        assert "Capsheets" in str(move["rests_on"])
    if verdict == "can't tell":
        assert "how much of his pay Corwin Applegate's contract guaranteed when the Gulls waived him" in told(move)[0]
    assert sign("Goats", "Applegate", "two-way", 1)["verdict"] == "legal"


def test_someone_waived_this_season_who_is_not_in_the_file(sign):
    """Any team could be the one that waived him, so nobody gets a yes."""
    edits = [free_agent("1", "2026-10-30", "2026-11-01", "1357763")]
    move = sign("Gulls", "Applegate", "two-way", 1, edits=edits)
    assert move["verdict"] == "can't tell" and "our data doesn't say what his deals guaranteed" in told(move)[0]


def test_a_small_debt_does_not_hide_a_big_guarantee(sign):
    """He was claimed from the Gulls with $1,400,000 guaranteed, and they owe him nothing."""
    edits = [gone("2026-10-30", 1_400_000, claimed="RDG"), gone("2026-12-01", 1_400_000, team="RDG")]
    edits.append(free_agent("1", "2026-12-01", "2026-12-03", "1357763"))
    for team, verdict in (("Gulls", "not legal"), ("Goats", "not legal"), ("Herons", "legal")):
        assert sign(team, "Applegate", "two-way", 1, edits=edits)["verdict"] == verdict
        edits = []


def test_a_sure_guarantee_decides_before_a_bigger_one_that_is_not_confirmed(sign):
    edits = [gone("2026-10-01", 5_000_000, "0,", "ESPN", how="traded"), gone("2026-11-20", 1_000_000)]
    edits.append(free_agent("1", "2026-11-20", "2026-11-22", "1357763"))
    assert sign("Gulls", "Applegate", "two-way", 1, edits=edits)["verdict"] == "not legal"


def test_an_earlier_deal_counts_when_the_last_one_guaranteed_nothing(sign):
    edits = [gone("2026-07-10", 900_000), gone("2026-12-01", 0)]
    edits.append(free_agent("1", "2026-12-01", "2026-12-03", "1357763"))
    move = sign("Gulls", "Applegate", "two-way", 1, edits=edits)
    assert (move["verdict"], broken(move)) == ("not legal", [("L14", "too much guaranteed", "broken")])


def test_only_what_the_contract_says_counts_and_not_what_is_still_owed(sign, words, league):
    edits = [
        let_go("HCG,9102,2026-11-01,no,no,2026-27,,made up"),
        owed(900_000),
        gone("2026-10-30", 0),
        free_agent("1", "2026-10-30", "2026-11-01", "1357763"),
    ]
    assert sign("Gulls", "Applegate", "two-way", 1, edits=edits)["verdict"] == "legal"
    said = words("sign", "Gulls", "Applegate", "two-way", 1, "--data", league.folder)
    assert "only a written guarantee counts is our reading" in said


def test_a_claimed_player_is_no_debt_and_no_buyout(sign, league):
    """The Gulls waived him and the Goats claimed him, so the stretch and buyout rule (L9) has nothing to say."""
    edits = [gone("2026-10-30", 0, claimed="RDG"), gone("2026-12-01", 0, team="RDG")]
    edits.append(free_agent("1", "2026-12-01", "2026-12-03", "1357763"))
    regular = sign("Gulls", "Applegate", "minimum", 1, edits=edits)
    assert regular["verdict"] == "legal" and "L9" not in str(regular["checks"]) + str(regular["unclear"])


@pytest.mark.parametrize("waived", ["2026-11-10", "2026-10-10"])
def test_a_two_way_deal_can_guarantee_too_much_as_well(sign, waived):
    """Up to $90,957 a season before opening night, October 20, and then up to half of his pay (II 11(c)(i))."""
    edits = [gone(waived, two_way="yes"), free_agent("1", waived, waived, "two-way")]
    move = sign("Gulls", "Applegate", "two-way", 1, edits=edits)
    assert move["verdict"] == "likely legal" and "two-way deal" in told(move, "rests_on")[0]
    assert sign("Goats", "Applegate", "two-way", 1)["verdict"] == "legal"


def test_last_season_does_not_count(sign):
    edits = [gone("2026-06-30", 900_000), free_agent("1", "2026-06-30", "2026-07-02", "1357763")]
    assert sign("Gulls", "Applegate", "two-way", 1, edits=edits)["verdict"] == "legal"


def vanterpool(league, guaranteed="yes", pay=1_400_000, checking=""):
    """He has 1 year in the league here, and the Gulls pay him this much this season, until they waive him."""
    path = league.folder / "salaries.csv"
    rows = [r for r in path.open() if ",9012," not in r]
    path.write_text("".join([*rows, f"HCG,2026-27,9012,active,{pay},0,0,,{guaranteed},{checking},,made up\n"]))
    facts = league.folder / "trade_facts.csv"
    rows = [r for r in facts.open() if not r.startswith("9012,")]
    facts.write_text("".join([*rows, "9012,no,0,0,no,none,,none,no,none,none,,,,1,,made up\n"]))


BACK = "sign", "Gulls", "9012", "two-way", "1", "--on", "2026-12-29"


@pytest.mark.parametrize(
    ("guaranteed", "verdict"),
    [
        ("yes", "not legal"),
        ('"partly, $91,001, until 2027-01-10"', "not legal"),
        ('"partly, $90,980, until 2027-01-10"', "can't tell"),
        ('"partly, $90,957, until 2027-01-10"', "legal"),
        ('"no, until 2027-01-10"', "legal"),
        ("", "can't tell"),
        ('"not reported, until 2027-01-10"', "can't tell"),
        ('"partly, amount not published, until 2027-01-10"', "can't tell"),
    ],
)
def test_what_his_contract_guaranteed_decides(plan, words, league, guaranteed, verdict):
    vanterpool(league, guaranteed)
    moves = ("waive", "Gulls", "9012"), ("sign", "Gulls", "9012", "two-way", "1", "--on", "2026-12-28")
    answer = plan(*moves)
    move = answer["moves"][1]
    assert move["verdict"] == verdict
    if verdict == "not legal":
        assert ("L14", "too much guaranteed", "broken") in broken(move) and move["first_day"] is None
        typed = [w for m in moves for w in ("then", *m)][1:]
        said = words("scenario", *typed, "--data", league.folder)
        assert "can't give him a two-way deal until July 1, 2027" in said
    other = plan(moves[0], ("sign", "Goats", *moves[1][2:]))["moves"][1]
    assert other["verdict"] == "legal"


@pytest.mark.parametrize(
    ("pay", "verdict"), [(100_000, "likely not legal"), (5_000_000, "not legal"), (60_000, "likely legal")]
)
def test_guaranteed_pay_that_is_not_confirmed(plan, league, pay, verdict):
    """BALLDONTLIE's number can be $500,000 off, or 10% if that's more."""
    vanterpool(league, pay=pay, checking="BALLDONTLIE")
    move = plan(("waive", "Gulls", "9012"), BACK)["moves"][1]
    assert (move["verdict"], bool(move["rests_on"])) == (verdict, "likely" in verdict)


def test_his_old_team_after_another_one_claimed_and_waived_him(plan, league):
    vanterpool(league)
    moves = ("waive", "Gulls", "9012"), ("claim", "Herons", "9012"), ("waive", "Herons", "9012"), BACK
    move = plan(*moves)["moves"][3]
    assert move["verdict"] == "not legal" and ("L14", "too much guaranteed", "broken") in broken(move)
    for team, verdict in (("Herons", "not legal"), ("Goats", "legal")):
        assert plan(*moves[:3], ("sign", team, *BACK[2:]))["moves"][3]["verdict"] == verdict


def test_an_earlier_guarantee_still_counts_after_a_new_deal(plan, league):
    """The Gulls waived him with $1,400,000 guaranteed, and then from a deal with nothing guaranteed."""
    vanterpool(league)
    again = "sign", "Gulls", "9012", "minimum", "1", "--guaranteed", THIS, "no", "--on", "2026-12-28"
    away = "waive", "Gulls", "9012"
    move = plan(away, again, away, (*BACK[:-1], "2026-12-30"))["moves"][3]
    assert move["verdict"] == "not legal" and ("L14", "too much guaranteed", "broken") in broken(move)


def test_a_team_that_traded_him_two_trades_ago(plan, league):
    vanterpool(league)
    moves = (
        ("trade", "Gulls", "9012", "Goats", "9055", "--on", "2027-01-02"),
        ("trade", "Goats", "9012", "Herons", "2028 second", "--on", "2027-01-03"),
        ("waive", "Herons", "9012"),
        (*BACK[:-1], "2027-01-07"),
    )
    move = plan(*moves)["moves"][3]
    assert move["verdict"] == "not legal" and [c["did"] for c in move["checks"] if c.get("did")] == ["traded"]
    assert plan(*moves[:3], ("sign", "Goats", *moves[3][2:]))["moves"][3]["verdict"] == "not legal"


@pytest.mark.parametrize(
    ("option", "how", "verdict"),
    [
        ('"team option",yes', "picked up", "not legal"),
        ('"team option",no', "picked up", "can't tell"),
        ('"team option",yes', "turned down", "legal"),
        ('"player option",yes', "turned down", "legal"),
    ],
)
def test_an_option_counts_the_way_the_trade_decided_it(plan, league, option, how, verdict):
    """Nothing of this season is guaranteed, and next season is an option of $3,000,000."""
    vanterpool(league, "no")
    with (league.folder / "salaries.csv").open("a") as file:
        file.write(f"HCG,2027-28,9012,active,3000000,0,0,{option},,,made up\n")
    moves = (
        ("trade", "Gulls", f"9012 with his option {how}", "Goats", "9055", "--on", "2027-01-02"),
        ("trade", "Goats", "9012", "Herons", "2028 second", "--on", "2027-01-03"),
        ("waive", "Herons", "9012"),
        (*BACK[:-1], "2027-01-07"),
    )
    assert plan(*moves)["moves"][3]["verdict"] == verdict


# Players let go from a big deal (S13)


def big_deal(old="20000000"):
    return free_agent("3", "2026-12-10", "2026-12-12", old)


LET_GO = gone("2026-12-10", 0, team="LKF")


def test_a_team_over_the_first_apron_cannot_sign_someone_let_go_from_a_big_deal(sign, words, league):
    move = sign("Goats", "Applegate", "two-way", 1, edits=[big_deal(), LET_GO])
    assert (move["verdict"], broken(move)) == ("not legal", [("S13", "big deal", "broken")])
    said = words("sign", "Goats", "Applegate", "two-way", 1, "--data", league.folder)
    assert "(rule S13, CBA Article VII 2(e)(4) row D and Article I 1(yyy))" in said and "own reading" not in said
    move = sign("Herons", "Applegate", "two-way", 1)
    assert (move["verdict"], move["lock"]["rule"], move["lock"]["line"]) == ("legal", "S13", "first_apron")
    assert move["lock"]["depends_on"] is None and [p["id"] for p in move["by_the_cba"]] == ["S13-two-way-deals"]


def unconfirmed(league, team):
    """The team's biggest salary, from a source that could be any amount off."""
    path = league.folder / "salaries.csv"
    rows = path.read_text().splitlines()
    ours = [i for i, r in enumerate(rows) if r.startswith(f"{team},2026-27,") and ",active," in r]
    at = max(ours, key=lambda i: int(rows[i].split(",")[4]))
    cells = rows[at].split(",")
    cells[-3] = "ESPN"
    rows[at] = ",".join(cells)
    path.write_text("\n".join(rows) + "\n")


@pytest.mark.parametrize(("team", "id_"), [("Goats", "RDG"), ("Herons", "PNH")])
def test_pay_that_is_not_confirmed_makes_a_big_deal_as_sure_as_a_regular_signing(sign, league, team, id_):
    league(*big_deal())
    league(*LET_GO)
    unconfirmed(league, id_)
    regular, two_way = (sign(team, "Applegate", pay, 1) for pay in ("minimum", "two-way"))
    assert regular["verdict"] == two_way["verdict"] == ("likely not legal" if team == "Goats" else "likely legal")
    assert "salary is right" in str(told(two_way, "rests_on"))


def test_the_next_move_says_that_the_lock_may_not_be_there(plan, words, league):
    moves = ("sign", "Herons", "Applegate", "two-way", "1"), ("sign", "Herons", "Dovetail", "minimum", "1")
    (on,) = plan(*moves, edits=[big_deal(""), LET_GO])["moves"][1]["builds_on"]
    assert (on["move"], on["verdict"], on["may_lock"]) == (1, "legal", "first_apron")
    said = words("scenario", *moves[0], "then", *moves[1], "--data", league.folder)
    assert "builds on move 1, which may have locked the team under the first apron" in said


def test_the_full_mid_level_itself_is_not_a_big_deal(sign):
    assert sign("Goats", "Applegate", "two-way", 1, edits=[big_deal("15044000"), LET_GO])["verdict"] == "legal"


# Someone a team has rights to


def test_only_the_team_that_drafted_him_can_sign_him(sign, words):
    move = sign("Herons", "9301", "two-way", 2)
    assert (move["verdict"], broken(move)) == ("legal", [])
    move = sign("Gulls", "9301", "two-way", 2)
    assert (move["verdict"], broken(move)) == ("not legal", [("P5", "draft rights", "broken")])
    assert "so only they can sign him (rule P5)" in words("sign", "Gulls", "9301", "two-way", 2)


def test_a_holder_only_one_source_has_makes_it_likely(sign):
    assert sign("Goats", "9303", "two-way", 1)["verdict"] == "likely legal"
    assert sign("Gulls", "9303", "two-way", 1)["verdict"] == "likely not legal"


def test_an_unsigned_first_round_pick_is_not_settled(sign):
    move = sign("Foxes", "9304", "two-way", 1)
    assert move["verdict"] == "can't tell" and "first-round pick" in told(move)[0]
    assert sign("Gulls", "9304", "two-way", 1)["verdict"] == "not legal"


@pytest.mark.parametrize(("team", "verdict"), [("Gulls", "not legal"), ("Miners", "legal")])
def test_an_offer_sheet_cannot_be_a_two_way_deal(sign, team, verdict):
    held = "HCM,2026-27,9102,minimum,1357763,1,2185116,,non-bird,made up"
    move = sign(team, "Applegate", "two-way", 1, edits=[("holds.csv", "HCM,2026-27,,none,,,,,,made up", held)])
    assert move["verdict"] == verdict
    assert broken(move) == ([("S14", "offer sheet", "broken")] if team == "Gulls" else [])


def test_a_newcomer_who_was_waived_may_be_a_second_round_pick(sign, words, league):
    """The Foxes waived him. If he had signed the offer they had to make him, only they could (X 4(d))."""
    edits = [
        let_go("LKF,9102,2026-11-01,no,no,2026-27,,made up"),
        owed(50_000, team="LKF"),
        gone(guaranteed=50_000, team="LKF"),
        free_agent("0", "2026-10-30", "2026-11-01", "1357763"),
    ]
    move = sign("Gulls", "Applegate", "two-way", 1, edits=edits)
    assert move["verdict"] == "likely legal" and "second-round pick" in told(move, "rests_on")[0]
    # An earlier team may have made him that offer, and our data doesn't say who did
    assert sign("Foxes", "Applegate", "two-way", 1)["verdict"] == "likely legal"


def test_when_we_do_not_know_if_a_newcomer_was_waived(sign):
    move = sign("Gulls", "Applegate", "two-way", 1, edits=[free_agent("0", "")])
    assert "second-round pick" in str(told(move, "rests_on")) and move["verdict"] != "legal"


@pytest.mark.parametrize(
    ("years", "old", "verdict"),
    [("1", "1357763", "legal"), ("0", "two-way", "likely legal"), ("0", "5000000", "likely legal")],
)
def test_only_a_newcomer_can_have_signed_that_offer(sign, years, old, verdict):
    """The offer may have come before the deal he was last waived from."""
    edits = [free_agent(years, "2026-10-30", "2026-11-01", old), gone(guaranteed=0, team="LKF")]
    assert sign("Gulls", "Applegate", "two-way", 1, edits=edits)["verdict"] == verdict


def test_he_has_to_clear_waivers_first(sign):
    move = sign("Gulls", "Quimby", "two-way", 1)
    assert {("S16", "on waivers", "broken"), ("L14", "too many years", "broken")} == set(broken(move))


def test_someone_nobody_has_heard_of(sign):
    assert sign("Gulls", "Zzyzx", "two-way", 1)["verdict"] == "can't tell"


# What the next move knows

TWO_WAY = "sign", "Gulls", "Applegate", "two-way"


def test_he_cannot_be_traded_for_30_days(plan):
    for day, verdict in (("2027-01-24", "not legal"), ("2027-01-25", None)):
        trade = "trade", "Gulls", "Applegate", "Goats", "2028 second", "--on", day
        move = plan((*TWO_WAY, "1"), trade)["moves"][1]
        waits = [c for team in move["teams"] for c in team["checks"] if c.get("why") == "has to wait"]
        assert bool(waits) == (day == "2027-01-24") and (verdict is None or move["verdict"] == verdict)


@pytest.mark.parametrize(
    ("seasons", "said"), [(1, "He can't be traded this season"), (2, "He can't be traded until the team's season is")]
)
def test_the_30_days_can_end_after_the_deadline(words, seasons, said):
    typed = "sign", "Gulls", "Applegate", "two-way", seasons, "--on"
    assert said in words(*typed, "2027-02-01") and "He can be traded from" not in words(*typed, "2027-02-01")
    assert "He can be traded from February 11, 2027" in words(*typed, "2027-01-12")


@pytest.mark.parametrize(("seasons", "how"), [("1", "option"), ("2", "new deal")])
def test_his_team_can_move_him_to_a_regular_deal(plan, seasons, how):
    """He signed as a free agent with one year in the league, so he counts for more in the tax total (M3)."""
    move = plan((*TWO_WAY, seasons), ("sign", "Gulls", "Applegate", "minimum", "1"))["moves"][1]
    assert (move["from_two_way"]["how"], move["from_two_way"]["ends"]) == (how, THIS if seasons == "1" else NEXT)
    assert move["deal"]["top_up"] > 0


def test_a_draft_pick_his_own_team_signed_does_not_count_for_more(plan):
    moves = ("sign", "Herons", "9301", "two-way", "1"), ("sign", "Herons", "9301", "minimum", "1")
    move = plan(*moves)["moves"][1]
    assert (move["deal"]["top_up"], move["deal"]["maybe_top_up"]) == (0, 0)


def test_his_seasons_count_when_another_team_claims_him(plan, league):
    was = "9017,HCG,2026-27,,made up\n"
    more = "9102,LKF,2023-24,,made up\n9102,LKF,2024-25,,made up\n"
    edits = [("two_way_seasons.csv", was, was + more), free_agent("2")]
    moves = (*TWO_WAY, "2"), ("waive", "Gulls", "Applegate"), ("claim", "Foxes", "Applegate")
    move = plan(*moves, edits=edits)["moves"][2]
    assert "L19" in [c["rule"] for c in move["checks"] if "broken" in c["result"]]


def test_after_a_waiver_a_new_two_way_deal_does_not_count_the_season_twice(plan):
    again = "sign", "Gulls", "Applegate", "two-way", "2", "--on", "2026-12-28"
    answer = plan((*TWO_WAY, "1"), ("waive", "Gulls", "Applegate"), again)
    assert "L19" not in [c["rule"] for c in answer["moves"][2]["checks"] if "broken" in c["result"]]


def test_he_cannot_block_a_trade(plan):
    """VII 8(b) gives that say to "a player (other than a Two-Way Player)", also when his old team signs him."""
    held = (
        "holds.csv",
        "HCM,2026-27,,none,,,,,,made up",
        "HCM,2026-27,9102,minimum,1357763,1,2185116,,non-bird,made up",
    )
    trade = "trade", "Miners", "Applegate", "Goats", "2028 second", "--on", "2027-01-27"
    move = plan(("sign", "Miners", "Applegate", "two-way", "1"), trade, edits=[held])["moves"][1]
    assert "T14" not in str(move["unclear"]) + str(move["conditions"])
