"""Trade bonuses (rule T9) and other bonuses judged again on the new team (rule M9), asked through the command line.

The amounts were worked out by hand from the CBA: Article XXIV 2(a) for the size of a trade bonus, VII 3(b)(2) for how
it is spread, II 7(f) for the maximum, and VII 3(d)(1) for the rest. Someone who hadn't seen the code read the same
rules the same way. On December 26, 2026, 107 of the season's 174 days are left, counting that day.
"""

import pytest
from test_trade import SWAP, M, check, facts, open_rules, team

# Abner Whitlock goes from the Goats to the Gulls. At $17,400,000, he still has $10,700,000 to earn this season.
PAID = ("salaries.csv", "9053,active,13000000", "9053,active,17400000")
NOW = "RDG,2026-27,9053,active,"
MISSED = "RDG,2025-26,47,round 1,made up"


def later(*rows):
    """Seasons after this one, each as (season, pay, option, guaranteed)."""
    text = "".join(
        f"RDG,{season},9053,active,{pay},,,{option},{sure},,,made up\n" for season, pay, option, sure in rows
    )
    return ("salaries.csv", NOW, text + NOW)


def bonus(player, amount, counts, own="yes", needs="round 1", known="yes", condition="His team makes the playoffs"):
    row = f"{player},2026-27,{amount},{counts},{own},{needs},{known},{condition},made up\n"
    head = "player_id,season,amount,counts,own_part,team_part,all_known,condition,source\n"
    return ("bonuses.csv", head, head + row)


def adds(move, id_="HCG"):
    (one,) = team(move, id_)["counts"]
    return one["trade_bonus"]["adds"]


def salaries(move):
    """What Whitlock counts for on the team that sends him, and on the one that gets him."""
    return team(move, "RDG")["sends"][0]["salary"], team(move, "HCG")["gets"][0]["salary"]


# Trade bonuses


def test_a_trade_bonus_counts_only_for_the_team_that_gets_him(trade):
    move = trade(*SWAP, edits=[PAID, facts("9053", trade_bonus="10")])
    assert (move["verdict"], move["conditions"]) == ("legal", [])
    assert salaries(move) == (17_400_000, 18_470_000)
    assert (check(move, "RDG")["sends"], check(move, "HCG")["takes_back"]) == (17_400_000, 18_470_000)
    assert team(move, "HCG")["after"]["apron_salary"]["amount"] == 201_091_658 - 12 * M + 18_470_000
    assert "T9" in move["rules"]


@pytest.mark.parametrize(
    ("rows", "this_season"),
    [
        ([("2027-28", 20 * M, "", "yes")], 1_535_000),  # 10% of $30,700,000, half of it each season
        ([("2027-28", 20 * M, "player option", "yes")], 1_070_000),  # nobody has picked it up, so it doesn't count
        ([("2027-28", 20 * M, '"team option, picked up"', "yes")], 1_535_000),
        ([("2027-28", 14_300_000, "", "no")], 2_500_000),  # it adds to the bonus, but takes no share of it
        ([("2027-28", 14_300_000, "", '"partly, $7,150,000"')], 1_666_667),  # shares of 100% and 50%
    ],
)
def test_how_a_trade_bonus_is_spread_over_the_seasons_left(trade, rows, this_season):
    assert adds(trade(*SWAP, edits=[later(*rows), PAID, facts("9053", trade_bonus="10")])) == this_season


@pytest.mark.parametrize(
    ("bonus", "this_season"),
    [
        ("10", 1_690_000),  # 10% of $50,700,000, a third of it each season
        ("15, up to 1000000", 333_333),  # 15% is $7,605,000
        ("10, up to 6000000", 1_690_000),  # the limit isn't reached
    ],
)
def test_a_bonus_added_with_an_extension_counts_before_the_extension_starts(trade, bonus, this_season):
    """CBA VII 3(b)(3)(iv): what is left of this season and the new seasons together, spread over all of them. The
    Third Apron counted the same way for Mikal Bridges, whose extension hadn't started."""
    extension = later(("2027-28", 20 * M, "", "yes"), ("2028-29", 20 * M, "", "yes"))
    move = trade(*SWAP, edits=[extension, PAID, facts("9053", trade_bonus=f'"{bonus}"')])
    assert (adds(move), salaries(move)) == (this_season, (17_400_000, 17_400_000 + this_season))


PARTLY = '"at least $3,500,000"'


@pytest.mark.parametrize(
    ("rows", "usual"),
    [
        # 10% of $28,200,000. By 100% and 20% this season gets $2,350,000, and less if more is guaranteed by now
        ([("2027-28", 17_500_000, "", PARTLY)], 2_350_000),
        # 10% of $48,200,000. It's a third if all of it is guaranteed, and half if next to nothing of the last season is
        ([("2027-28", 20 * M, "", "yes"), ("2028-29", 17_500_000, "", "partly")], 1_606_667),
    ],
)
def test_a_season_partly_guaranteed_only_leaves_open_what_it_can_change(trade, rows, usual):
    move = trade(*SWAP, edits=[later(*rows), PAID, facts("9053", trade_bonus="10")])
    assert (move["verdict"], move["conditions"], adds(move)) == ("legal", [], usual)  # there is room for $2,523,342
    (one,) = team(move, "HCG")["counts"]
    assert "how much of Abner Whitlock's pay is guaranteed" in str(one["trade_bonus"]["unclear"])


def test_a_season_partly_guaranteed_can_still_decide_it(trade):
    edits = [later(("2027-28", 17_500_000, "", "partly")), PAID, facts("9053", trade_bonus="10")]
    move = trade(*SWAP, edits=edits)  # $1,410,000, or up to $2,820,000
    (condition,) = move["conditions"]
    assert (condition["amount"], adds(move) + condition["amount"]) == (2_820_000 - 2_523_342, 1_410_000)


def test_a_bonus_that_his_maximum_leaves_nothing_of_says_no_size_we_do_not_know(trade, words, league):
    """Like a star whose new deal is a share of a cap that isn't out yet: what the bonus would be rests on that pay."""
    edits = [later(("2027-28", "35%", "", "yes"), ("2028-29", "", "", "yes")), PAID]
    edits += [facts("9053", trade_bonus="15", max_percent="25", pay_last_season="13000000")]
    edits += [("salaries.csv", "9053,active,17400000", "9053,active,42000000")]
    move = trade("Gulls", "nothing", "Goats", "9053", edits=edits)
    assert adds(move) == 0
    said = words("trade", "Gulls", "nothing", "Goats", "9053", "--data", league.folder)
    assert "Abner Whitlock's trade bonus adds nothing, because he is already at his maximum salary (rule T9)." in said
    after = words("trade", "Gulls", "nothing", "Goats", "9053", "--on", "2027-06-25", "--data", league.folder)
    assert "Abner Whitlock's trade bonus adds nothing, because he is already at his maximum salary (rule T9)." in after


SAME_PAY = (
    "salaries.csv",
    "2026-27,9001,active,48000000",
    "2026-27,9001,active,40900000",
)  # Applewhite, so that the salaries match


def test_a_bonus_that_leaves_this_season_out_does_not_blame_his_maximum(trade, words, league):
    """This season isn't guaranteed and the next one is, so all of it goes there (VII 3(b)(2))."""
    edits = [later(("2027-28", "", "", "yes")), facts("9053", trade_bonus="10")]
    edits += [("salaries.csv", "9053,active,13000000,0,0,,yes", "9053,active,13000000,0,0,,no")]
    trade("Gulls", "nothing", "Goats", "9053", edits=edits)
    said = words("trade", "Gulls", "nothing", "Goats", "9053", "--data", league.folder)
    assert "Abner Whitlock has a trade bonus, and none of it counts this season (rule T9)." in said


def test_a_bonus_his_maximum_cuts_says_no_full_size_we_do_not_know(trade, words, league):
    edits = [later(("2027-28", "35%", "", "yes"), ("2028-29", "", "", "yes")), PAID]
    edits += [facts("9053", trade_bonus="15", max_percent="25", pay_last_season="13000000")]
    edits += [("salaries.csv", "9053,active,17400000", "9053,active,41000000"), SAME_PAY]
    move = trade("Gulls", "9001", "Goats", "9053", edits=edits)
    said = words("trade", "Gulls", "9001", "Goats", "9053", "--data", league.folder)
    assert adds(move) == 240_250 and "It would be more without his maximum salary" in said
    assert "cut from" not in said


def test_later_pay_stays_open_when_only_this_seasons_part_is_sure(trade, ask, league):
    """His maximum leaves $240,250 this season however it's spread. Next season's part depends on what gets guaranteed,
    and on whether what the maximum cuts is gone then too."""
    edits = [later(("2027-28", 42 * M, "", '"at least $8,400,000"')), PAID]
    edits += [facts("9053", trade_bonus="15", max_percent="25", pay_last_season="13000000")]
    edits += [("salaries.csv", "9053,active,17400000", "9053,active,41000000"), SAME_PAY]
    move = trade("Gulls", "9001", "Goats", "9053", edits=edits)
    assert adds(move) == 240_250
    (gulls,) = [
        s
        for s in ask("trade", "Gulls", "9001", "Goats", "9053", "--data", league.folder)["cap_sheets"]
        if s["team"]["id"] == "HCG"
    ]
    (season,) = [s for s in gulls["later_seasons"] if s["season"] == "2027-28"]
    (him,) = [p for p in season["players"] if p["player"] == "9053"]
    assert him["being_checked"]
    (now,) = [p for p in gulls["players"] if p["player"] == "9053"]
    assert not now["being_checked"]


def test_the_later_seasons_get_their_share_too(ask, league):
    for edit in (later(("2027-28", 20 * M, "", "yes")), PAID, facts("9053", trade_bonus="10")):
        league(*edit)
    (gulls,) = [s for s in ask("trade", *SWAP, "--data", league.folder)["cap_sheets"] if s["team"]["id"] == "HCG"]
    (season,) = [s for s in gulls["later_seasons"] if s["season"] == "2027-28"]
    assert [p["cap_hit"] for p in season["players"] if p["player"] == "9053"] == [21_535_000]


@pytest.mark.parametrize(("day", "left"), [("2026-12-27", 106), ("2027-01-15", 87), ("2027-02-11", 60)])
def test_a_trade_bonus_shrinks_by_a_day_each_day(ask, league, day, left):
    for edit in (PAID, facts("9053", trade_bonus="10")):
        league(*edit)
    (move,) = ask("trade", *SWAP, "--on", day, "--data", league.folder)["moves"]
    assert adds(move) == left * 10_000


def test_bonuses_he_is_expected_to_earn_are_not_part_of_what_the_percent_is_taken_from(trade):
    edits = [("salaries.csv", "9053,active,13000000", "9053,active,18400000"), bonus("9053", 1 * M, "yes")]
    move = trade(*SWAP, edits=[*edits, facts("9053", trade_bonus="10", likely_bonus="1000000")])
    assert adds(move) == 1_070_000


BIG = ("Goats", "9048", "Herons", "9063")  # $55,000,000 for $45,000,000


@pytest.mark.parametrize(
    ("pay", "unlikely", "percent", "last", "cut_to"),
    [
        (45 * M, 0, "30", 40 * M, None),  # 15% of 107/174 of $45,000,000 is $4,150,862. He has $4,488,300 of space
        (46 * M, 0, "30", 40 * M, 3_488_300),  # his maximum is 30% of the cap, $49,488,300
        (45 * M, 1 * M, "30", 40 * M, 3_488_300),  # unlikely bonuses count toward it
        (46 * M, 0, "30", 47_500_000, 3_875_000),  # 105% of last season's pay is more, at $49,875,000
        (50 * M, 0, "30", 47 * M, 0),
        (45 * M, 0, "35", "", None),  # $57,736,350, so last season's pay can't matter
    ],
)
def test_a_trade_bonus_is_cut_at_the_players_maximum(trade, pay, unlikely, percent, last, cut_to):
    edits = [("salaries.csv", "9063,active,45000000,0", f"9063,active,{pay},{unlikely}")]
    edits += [facts("9063", trade_bonus="15", max_percent=percent, pay_last_season=str(last))]
    (one,) = team(trade(*BIG, edits=edits), "RDG")["counts"]
    whole = round(pay * 15 * 107 / 17400)
    assert one["trade_bonus"]["before_maximum"] == whole
    assert one["trade_bonus"]["adds"] == (whole if cut_to is None else cut_to)


def test_not_knowing_his_maximum_matters_only_when_it_could_change_the_answer(trade):
    """At $45,000,000 the Goats have $55,000,000 to match him with. At $53,000,000, only a low maximum would save it."""
    unknown = facts("9063", trade_bonus="15")
    assert not open_rules(trade(*BIG, edits=[unknown]), "RDG")
    move = trade(*BIG, edits=[("salaries.csv", "9063,active,45000000", "9063,active,53000000")])
    assert "T9" not in open_rules(move, "RDG")  # he could give it up, whatever it is
    assert move["conditions"][0]["rule"] == "T9"


def test_a_trade_that_only_works_without_part_of_the_bonus_is_legal_on_that_condition(trade):
    """The Gulls are locked under the first apron and have room for $19,923,342. He would count $20,470,000."""
    rows = [("2027-28", 20 * M, "", "no")]  # so all $3,070,000 of it counts this season
    move = trade(*SWAP, edits=[later(*rows), PAID, facts("9053", trade_bonus="10")])
    needs = {"rule": "T9", "player": "9053", "name": "Abner Whitlock", "what": "gives up some of his trade bonus"}
    assert (move["verdict"], move["conditions"]) == (
        "legal",
        [needs | {"amount": 546_658, "whole": False, "by_promise": False, "or_shared_with": []}],
    )
    assert team(move, "HCG")["after"]["apron_salary"]["amount"] == 209_015_000


def test_a_dollar_less_room_takes_a_dollar_more_of_the_bonus(trade):
    edits = [later(("2027-28", 20 * M, "", "no")), PAID, facts("9053", trade_bonus="10")]
    move = trade(*SWAP, edits=[*edits, ("salaries.csv", "9001,active,48000000", "9001,active,48000001")])
    assert [c["amount"] for c in move["conditions"]] == [546_659]


def test_when_giving_it_all_up_is_not_enough_it_is_not_legal(trade, words, league):
    edits = [("salaries.csv", "9053,active,13000000", "9053,active,21096001"), facts("9053", trade_bonus="10")]
    move = trade(*SWAP, edits=edits)
    assert (move["verdict"], move["conditions"]) == ("not legal", [])
    assert team(move, "HCG")["fix"]["take_back_less"] == 1_172_659  # what's over the first apron, without the bonus
    said = words("trade", *SWAP, "--data", league.folder)
    assert "leave it out, because the trade doesn't work even if he gives it up (rule T9)." in said


def test_two_players_give_up_only_what_is_needed(trade):
    edits = [PAID, facts("9053", trade_bonus="15"), ("trade_facts.csv", "9058,yes,0,0,", "9058,no,0,15,")]
    move = trade("Gulls", "9006, 9010", "Goats", "9053, 9058", edits=edits)
    # $201,091,658 - $15,300,000 + $17,400,000 + $2,449,421, with bonuses of $1,605,000 and $225,938
    assert team(move, "HCG")["after"]["apron_salary"]["amount"] == 207_472_017
    assert move["conditions"] == []
    more = ("salaries.csv", "9001,active,48000000", "9001,active,49600000")
    move = trade("Gulls", "9006, 9010", "Goats", "9053, 9058", edits=[more])
    (condition,) = move["conditions"]
    assert (condition["amount"], condition["or_shared_with"]) == (57_017, ["Abner Whitlock"])
    assert team(move, "HCG")["after"]["apron_salary"]["amount"] == 209_015_000


def test_not_knowing_if_he_has_a_trade_bonus_matters_only_when_one_could_change_the_answer(trade):
    unknown = facts("9053", trade_bonus="")
    assert trade(*SWAP, edits=[PAID, unknown])["verdict"] == "legal"  # at most $1,605,000, and there is $2,523,342
    move = trade(*SWAP, edits=[("salaries.csv", "9053,active,17400000", "9053,active,18400000")])
    assert (move["verdict"], open_rules(move, "HCG")) == ("can't tell", {"T9"})


def test_later_pay_we_do_not_know_leaves_the_size_of_his_trade_bonus_open(trade):
    edits = [later(("2027-28", "", "", "yes")), PAID, facts("9053", trade_bonus="10")]
    move = trade(*SWAP, edits=edits)
    assert move["conditions"][0]["whole"]  # without it the trade works, whatever it would have been
    assert move["verdict"] == "legal"


def test_another_missing_fact_does_not_make_him_give_up_his_trade_bonus(trade, words, league):
    move = trade(*SWAP, edits=[PAID, facts("9053", trade_bonus="10", rookie_extension="")])
    assert (move["verdict"], adds(move)) == ("can't tell", 1_070_000)
    assert "gives it up" not in words("trade", *SWAP, "--data", league.folder)


def test_this_season_counts_as_guaranteed_once_all_pay_does(ask, league):
    """From January 8 all of this season's pay counts. On January 15, 87 days are left: $8,700,000 of $17,400,000."""
    for edit in (later(("2027-28", 20 * M, "", "yes")), PAID, facts("9053", trade_bonus="10")):
        league(*edit)
    league("salaries.csv", "9053,active,17400000,0,0,,yes", "9053,active,17400000,0,0,,no")
    (move,) = ask("trade", *SWAP, "--on", "2027-01-15", "--data", league.folder)["moves"]
    assert adds(move) == 1_435_000  # half of 10% of $28,700,000
    (move,) = ask("trade", *SWAP, "--data", league.folder)["moves"]
    assert team(move, "HCG")["counts"] == []  # only next season is guaranteed


def test_a_minimum_player_whose_trade_bonus_counts_later_still_has_one(trade):
    row = "RDG,2026-27,9058,active,2449421,0,0,,"
    after = "RDG,2027-28,9058,active,2449421,,,,yes,,,made up\n"
    edits = [("salaries.csv", row + "yes", after + row + "no"), ("trade_facts.csv", "9058,yes,0,0,", "9058,yes,0,10,")]
    move = trade("Foxes", "nothing", "Goats", "9058", edits=edits)
    assert move["verdict"] != "legal"
    assert "T9" in open_rules(move, "LKF")


def test_a_trade_bonus_we_cannot_size_says_so(trade, words, league):
    edits = [later(("2027-28", "", "", "yes")), PAID, facts("9053", trade_bonus="10", likely_bonus="")]
    move = trade(*SWAP, edits=edits)
    (one,) = team(move, "HCG")["counts"]
    assert len(one["trade_bonus"]["unclear"]) == 1
    assert "The size of that bonus is our best figure. We don't know" in words("trade", *SWAP, "--data", league.folder)


def test_a_trade_bonus_in_words(words, league):
    for edit in (later(("2027-28", 20 * M, "", "no")), PAID, facts("9053", trade_bonus="10")):
        league(*edit)
    said = words("trade", *SWAP, "--data", league.folder)
    assert "LEGAL, if Abner Whitlock gives up at least $546,658 of his trade bonus (rule T9), checked as of" in said
    assert "Abner Whitlock's trade bonus adds $2,523,342 to his salary this season, only on the Gulls." in said
    assert "This is after giving up $546,658 (rule T9)." in said


# Other bonuses, judged by each team's own last season. The Gulls and Goats made the playoffs. The Foxes didn't.
TO_FOXES = ("Foxes", "9037", "Goats", "9052")  # $17,000,000 for $19,000,000


def test_a_playoff_bonus_counts_for_one_team_and_not_the_other(trade, words, league):
    edits = [bonus("9052", 1 * M, "yes"), facts("9052", likely_bonus="1000000")]
    move = trade(*TO_FOXES, edits=edits)
    assert (team(move, "RDG")["sends"][0]["salary"], team(move, "LKF")["gets"][0]["salary"]) == (19 * M, 18 * M)
    after = team(move, "LKF")["after"]
    assert after["apron_salary"]["amount"] - after["team_salary"]["amount"] == 1 * M  # unlikely, so only in the aprons
    said = words("trade", *TO_FOXES, "--data", league.folder)
    assert "Tobias Larkspur's $1,000,000 bonus doesn't count in his salary on the Foxes, because it wouldn't" in said
    assert "M9" in move["rules"]


def test_a_playoff_bonus_can_start_to_count(trade):
    """Vanterpool's bonus is on top of his $17,000,000 on the Foxes. The Goats made the playoffs."""
    edits = [bonus("9037", 1 * M, "no"), ("salaries.csv", "9037,active,17000000,0", "9037,active,17000000,1000000")]
    move = trade(*TO_FOXES, edits=edits)
    assert (team(move, "LKF")["sends"][0]["salary"], team(move, "RDG")["gets"][0]["salary"]) == (17 * M, 18 * M)


@pytest.mark.parametrize(
    ("own", "needs", "counts"),
    [
        ("yes", "none", False),  # his own results move with him, so it stays the way it was
        ("", "none", False),
        ("no", "round 1", False),
        ("", "round 2", False),  # the Goats went out in round 1, whatever he did himself
        ("yes", '"47 wins, round 1"', True),
        ("yes", '"48 wins, round 1"', False),
        ("yes", "champion", False),
    ],
)
def test_what_a_bonus_needs(trade, own, needs, counts):
    edits = [bonus("9037", 1 * M, "no", own, needs)]
    edits += [("salaries.csv", "9037,active,17000000,0", "9037,active,17000000,1000000")]
    move = trade(*TO_FOXES, edits=edits)
    assert team(move, "RDG")["gets"][0]["salary"] == (18 * M if counts else 17 * M)
    assert "M9" not in open_rules(move, "RDG")


def test_the_example_of_an_illegal_trade_in_the_rules_list(one_side_with_a_bonus):
    """Rule M9: a team over the first apron that missed the playoffs sends $20,000,000 and a $1,000,000 playoff bonus,
    and takes back $20,500,000. It sent only $20,000,000."""
    move = one_side_with_a_bonus(20_500_000)
    assert (move["verdict"], team(move, "RDG")["fix"]["take_back_less"]) == ("not legal", 500_000)
    assert check(move, "RDG")["sends"] == 20 * M
    assert "M9" in move["rules"]  # the Gulls, who made the playoffs, count him at $21,000,000
    assert one_side_with_a_bonus(20 * M)["verdict"] == "legal"


@pytest.fixture
def one_side_with_a_bonus(trade, league):
    path = league.folder / "salaries.csv"
    start = path.read_text()
    league("team_results.csv", MISSED, MISSED.replace("round 1", "missed"))
    league(*bonus("9052", 1 * M, "no"))

    def run(back):
        rows = start.replace("9052,active,19000000,0", "9052,active,20000000,1000000")
        path.write_text(rows.replace("9004,active,20000000", f"9004,active,{back}"))
        return trade("Goats", "9052", "Gulls", "9004")

    return run


# When a bonus isn't fully known
TIGHT = ("salaries.csv", "9055,active,4000000,0", "9055,active,4900000,300000")
SMALL = ("Gulls", "9012", "Goats", "9055")  # the Gulls can take up to $5,148,842 for $2,449,421


@pytest.fixture
def small(trade, league):
    league("exceptions.csv", *(x + "HCG,2026-27,trade,available,6500000" for x in ("", "")))
    rows = (league.folder / "exceptions.csv").read_text().splitlines(keepends=True)
    none = "HCG,2026-27,bi-annual,not available,,,,Used last season,,made up,\n"
    kept = [row for row in rows if not row.startswith("HCG")]
    (league.folder / "exceptions.csv").write_text("".join([*kept, none]))
    return lambda *edits: trade(*SMALL, edits=[TIGHT, *edits])


def test_a_bonus_nobody_has_explained_gives_cant_tell(small):
    move = small(bonus("9055", 300_000, "no", "", "", "no", ""))
    assert (move["verdict"], open_rules(move, "HCG")) == ("can't tell", {"M9"})


def test_a_partly_reported_bonus_gives_a_likely_answer_that_says_what_it_rests_on(small, words, league):
    move = small(bonus("9055", 300_000, "no", "yes", "finals", "no", "Among others the Finals"))
    assert (move["verdict"], open_rules(move, "HCG")) == ("likely legal", set())
    assert [doubt["rule"] for doubt in team(move, "HCG")["rests_on"]] == ["M9"]
    said = words("trade", *SMALL, "--data", league.folder)
    assert "LIKELY LEGAL, checked as of" in said
    assert "This rests on a fact that isn't confirmed: what the rest of Osgood Thistlewood's bonuses are for." in said


def test_several_partly_reported_bonuses_are_one_fact(small):
    move = small(*(bonus("9055", paid, "no", "yes", "finals", "no", "The Finals") for paid in (100_000, 200_000)))
    (fact,) = team(move, "HCG")["rests_on"]
    assert (move["verdict"], fact["figure"]["amount"]) == ("likely legal", 300_000)


def test_a_partly_reported_bonus_that_cannot_change_the_answer_is_not_mentioned(trade):
    edits = [("salaries.csv", "9055,active,4000000,0", "9055,active,4000000,300000")]
    move = trade(*SMALL, edits=[*edits, bonus("9055", 300_000, "no", "yes", "finals", "no", "The Finals")])
    assert (move["verdict"], team(move, "HCG")["rests_on"]) == ("legal", [])


def test_a_partly_reported_bonus_the_new_team_could_earn_is_not_guessed(small, league):
    league("team_results.csv", "HCG,2025-26,50,round 2", "HCG,2025-26,50,finals")
    assert small(bonus("9055", 300_000, "no", "yes", "finals", "no", "The Finals"))["verdict"] == "can't tell"


def test_a_team_with_no_result_from_last_season_gives_cant_tell(small, league):
    league("team_results.csv", "HCG,2025-26,50,round 2,made up\n", "")
    assert small(bonus("9055", 300_000, "no"))["verdict"] == "can't tell"
