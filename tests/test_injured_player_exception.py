"""Rule L15: what an exception for an injured player takes in by trade, and what becomes of it.

Amounts are worked out by hand from the CBA: up to the exception and $100,000, for one player whose deal ends this
season. In one_side the Goats send 9048 and up, and get 9063 (Leopold Marchbanks) and up. The season's first apron is
$209,015,000.
"""

import pytest

DPE = "disabled player,available,4000000,2027-03-10"
OVER_BOTH = 240_000_000
HURT = "9050"  # on the Goats, and not in the trade unless a test sends more than two players


@pytest.fixture
def goats(one_side, ask, league):
    """The Goats' part, for a team that can't match with the bigger rule and has no $250,000. If they send no player,
    they send a pick. The Herons have twelve others, who are never in the trade."""
    for id_ in range(9801, 9813):
        add_row(league, "players.csv", f"{id_},Somebody {id_}")

    def run(sends, gets, exception=DPE, injured=HURT, before=OVER_BOTH, **more):
        one_side(before, sends, gets, exception=exception, injured=injured, **more)
        for id_ in range(9801, 9813):
            add_row(league, "salaries.csv", f"PNH,2026-27,{id_},active,0,0,0,,yes,,,made up")
        if not sends:
            one_side.sides = "Goats", "2028 second", *one_side.sides[2:]
        (run.move,) = ask("trade", *one_side.sides, "--data", league.folder)["moves"]
        return next(team for team in run.move["teams"] if team["team"]["id"] == "RDG")

    return run


def match(team):
    return team["checks"][0]


def came_to(team):
    return match(team)["result"], match(team)["way"]


def facts(team):
    return [fact["what"] for fact in team["rests_on"]]


def by_the_cba(team):
    return [point["id"] for point in team["by_the_cba"]]


def made(team):
    return [(e["name"], e["amount"]) for e in match(team)["new_exceptions"]]


@pytest.fixture
def again(ask, league, one_side):
    """The same trade once more, after a change to the data."""

    def run(*edits, sides=None, on=None):
        for edit in edits:
            league(*edit)
        day = ("--on", on) if on else ()
        (move,) = ask("trade", *(sides or one_side.sides), *day, "--data", league.folder)["moves"]
        again_team = next(team for team in move["teams"] if team["team"]["id"] == "RDG")
        run.move = move
        return again_team

    return run


def add_row(league, file, row):
    path = league.folder / file
    path.write_text(path.read_text() + row + "\n")


# What fits


@pytest.mark.parametrize("before", [170_000_000, 200_000_000, 215_000_000, OVER_BOTH])
@pytest.mark.parametrize(("pay", "result"), [(4_100_000, ("pass", ["L15"])), (4_100_001, ("broken", []))])
def test_it_takes_in_a_player_paid_up_to_100000_more_over_any_apron(goats, before, pay, result):
    """Over the first apron only the CBA itself says that the $100,000 is still there, and it says so outright."""
    team = goats([], [pay], before=before)
    assert came_to(team) == result
    assert goats.move["verdict"] == ("legal" if result[1] else "not legal") and facts(team) == []
    over = before > 205_000_000
    assert by_the_cba(team) == (["L15-extra-over-the-apron"] if result[1] and over else [])


def test_an_answer_that_rests_on_the_cba_alone_names_the_article(goats, words, league, one_side):
    goats([], [4_100_000])
    said = words("trade", *one_side.sides, "--data", league.folder)
    assert "LEGAL, checked" in said and "LIKELY" not in said
    assert "The CBA itself settles this: a team over the first apron still gets the extra $100,000" in said
    assert "(rule L15, CBA Article VII 6(c)(1)(iii) and 6(j)(3))" in said


def test_an_exception_from_one_report_is_still_only_likely(goats, league, again):
    """What the CBA settles is the rule. That the team has the exception is a fact, and needs more than one source."""
    goats([], [4_100_000])
    team = again(one_report())
    assert again.move["verdict"] == "likely legal"
    assert facts(team) == ["that the Goats can use their injured player exception"]


def test_what_it_is_worth_without_the_100000_is_sure_over_the_apron_too(goats):
    assert goats([], [4_000_000]) and goats.move["verdict"] == "legal"


def test_it_takes_one_player_and_nothing_is_left(goats):
    (piece,) = match(goats([], [1_500_000]))["pieces"]
    assert (piece["exception"]["had"], piece["exception"]["left"]) == (4_000_000, 0)
    assert piece["most_it_can_take"] == 4_100_000
    assert came_to(goats([], [2_500_000, 1_500_000]))[0] == "broken"


def test_the_gap_to_a_legal_trade_goes_by_one_player(goats):
    """Without the smaller one, the other still has to be $900,000 cheaper. Without the bigger one it works."""
    team = goats([], [5_000_000, 3_000_000])
    assert team["fix"]["take_back_less"] == 3_900_000


@pytest.mark.parametrize("guaranteed", ["yes", "no"])
def test_a_deal_that_runs_past_this_season_does_not_fit(goats, league, again, guaranteed):
    goats([], [4_000_000])
    add_row(league, "salaries.csv", f"PNH,2027-28,9063,active,4200000,0,0,,{guaranteed},,,made up")
    assert came_to(again()) == ("broken", [])
    assert again.move["verdict"] == "not legal"


@pytest.mark.parametrize("option", ["team option", "player option"])
def test_an_open_option_next_season_is_likely_not_legal(goats, league, again, words, one_side, option):
    goats([], [4_000_000])
    add_row(league, "salaries.csv", f"PNH,2027-28,9063,active,4200000,,,{option},,,,made up")
    team = again()
    assert match(team)["result"] == "likely broken" and again.move["verdict"] == "likely not legal"
    assert facts(team) == ["that Leopold Marchbanks's deal counts as running past this season while his option is open"]
    assert "never mentions options" in words("trade", *one_side.sides, "--data", league.folder)


def test_an_open_option_changes_nothing_if_he_is_paid_too_much_anyway(goats, league, again):
    goats([], [4_100_001])
    add_row(league, "salaries.csv", "PNH,2027-28,9063,active,4200000,,,team option,,,,made up")
    again()
    assert again.move["verdict"] == "not legal"


def test_an_open_option_is_not_what_an_answer_goes_by_if_he_matches_another_way(goats, league, again):
    goats([4_000_000], [4_000_000])
    add_row(league, "salaries.csv", "PNH,2027-28,9063,active,4200000,,,team option,,,,made up")
    assert came_to(again()) == ("pass", ["T2"])
    assert again.move["verdict"] == "legal"


def test_an_option_that_was_picked_up_is_another_season(goats, league, again):
    goats([], [4_000_000])
    add_row(league, "salaries.csv", 'PNH,2027-28,9063,active,4200000,0,0,"team option, picked up",yes,,,made up')
    again()
    assert again.move["verdict"] == "not legal"


def test_he_fits_once_the_trade_turns_his_option_down(goats, league, again):
    goats([], [4_000_000])
    add_row(league, "salaries.csv", "PNH,2027-28,9063,active,4200000,,,team option,,,,made up")
    sides = "Goats", "2028 second", "Herons", "9063 with his option turned down"
    assert came_to(again(sides=sides)) == ("pass", ["L15"])


# Bonuses


@pytest.fixture
def bonus(league):
    """He has a bonus of this much, and how it counts is known and the same on his new team."""

    def run(amount, counts):
        add_row(league, "bonuses.csv", f"9063,2026-27,{amount},{counts},{counts},none,yes,Made up,made up")

    return run


def unlikely(pay, bonus):
    return "salaries.csv", f"PNH,2026-27,9063,active,{pay},0,", f"PNH,2026-27,9063,active,{pay},{bonus},"


def test_unlikely_bonuses_do_not_have_to_fit(goats, again, bonus):
    goats([], [4_000_000])
    bonus(100_001, "no")
    team = again(unlikely(4_000_000, 100_001))
    assert came_to(team) == ("pass", ["L15"]) and again.move["verdict"] == "legal"
    assert by_the_cba(team) == ["L15-unlikely-bonuses"] and facts(team) == []


def test_unlikely_bonuses_that_fit_too_settle_it(goats, again, bonus):
    goats([], [4_000_000], before=200_000_000)
    bonus(100_000, "no")
    again(unlikely(4_000_000, 100_000))
    assert again.move["verdict"] == "legal"


def test_likely_bonuses_are_in_his_pay(goats, again, bonus):
    """They are part of the $4,100,001 already."""
    goats([], [4_100_001])
    bonus(500_000, "yes")
    again(("trade_facts.csv", "9063,no,0,", "9063,no,500000,"))
    assert again.move["verdict"] == "not legal"


@pytest.mark.parametrize(("percent", "gives_up"), [("4", []), ("5", [22_989])])
def test_his_trade_bonus_counts(goats, again, percent, gives_up):
    """It is a share of what he is still owed: 107 of the season's 174 days. 4% of that is $98,391, and 5% is $122,989,
    so then he gives up $22,989 to fit."""
    goats([], [4_000_000])
    team = again(("trade_facts.csv", "9063,no,0,0,", f"9063,no,0,{percent},"))
    assert came_to(team) == ("pass", ["L15"])
    assert [part["amount"] for part in again.move["conditions"] if part["rule"] == "T9"] == gives_up


# Hard caps, and other ways to match in the same trade


def test_it_sets_no_hard_cap(goats):
    team = goats([], [4_000_000], before=200_000_000)
    assert team["locks"] is None and match(team)["locks_under"] is None


@pytest.mark.parametrize(("before", "verdict"), [(204_915_000, "legal"), (204_915_001, "not legal")])
def test_a_team_with_a_hard_cap_cannot_go_over_it(goats, before, verdict):
    """$204,915,000 and $4,100,000 is the first apron exactly."""
    goats([], [4_100_000], before=before, lock="first apron,T1,Bigger matching,2026-12-15")
    assert goats.move["verdict"] == verdict


def test_it_sits_beside_plain_matching(goats):
    """$9,000,000 for $9,000,000, and the exception for the other."""
    team = goats([9_000_000], [9_000_000, 4_100_000])
    assert came_to(team)[0] == "pass" and set(came_to(team)[1]) == {"T2", "L15", "T5"}
    by = {piece["rule"]: [p["player"] for p in piece["gets"]] for piece in match(team)["pieces"]}
    assert by == {"T2": ["9063"], "L15": ["9064"]}


def test_it_cannot_be_added_to_another_players_pay(goats):
    """$9,000,000 and $4,100,000 would cover $13,100,000."""
    assert came_to(goats([9_000_000], [13_100_000]))[0] == "broken"


def test_it_cannot_be_added_to_a_saved_exception(goats, league, again):
    goats([], [6_000_000])
    add_row(league, "exceptions.csv", "RDG,2026-27,trade,available,3000000,2027-05-01,none,Made by a trade,,made up,")
    assert came_to(again())[0] == "broken"


def test_two_of_them_take_in_two_players(goats, league, again):
    goats([], [4_100_000, 2_000_000])
    add_row(league, "exceptions.csv", "RDG,2026-27,disabled player,available,2000000,2027-03-10,,,,made up,9051")
    team = again()
    assert came_to(team)[0] == "pass"
    assert sorted(piece["exception"]["had"] for piece in match(team)["pieces"]) == [2_000_000, 4_000_000]


# The Grizzlies' trade of February 2024, rebuilt: an expiring player into the exception for one injured player, and
# another injured player out, whose own exception is lost and whose pay becomes a trade exception


def test_the_grizzlies_trade(goats, league, again, ask, one_side):
    goats([13_000_000], [9_500_000], "disabled player,available,12000000,2027-03-10", "9050")
    row = "RDG,2026-27,disabled player,available,6500000,2027-03-10,,,,made up,9048"
    add_row(league, "exceptions.csv", row)
    team = again()
    assert came_to(team) == ("pass", ["L15"]) and again.move["verdict"] == "legal"
    (piece,) = match(team)["pieces"]
    assert piece["exception"]["had"] == 12_000_000 and piece["gets"][0]["player"] == "9063"
    assert made(team) == [("Rufus Ravenscroft", 13_000_000)]
    assert [lost["amount"] for lost in match(team)["injured"]["loses"]] == [6_500_000]


def test_plain_matching_is_the_other_way_to_do_it(goats, league, ask, one_side):
    """It would leave $3,500,000 and the injured player exception."""
    goats([13_000_000], [9_500_000], "disabled player,available,12000000,2027-03-10")
    (move,) = ask("trade", *one_side.sides, "--all-ways", "--data", league.folder)["moves"]
    team = next(team for team in move["teams"] if team["team"]["id"] == "RDG")
    (other,) = [way for way in match(team)["other_ways"] if way["way"] == ["T2"]]
    assert [e["amount"] for e in other["new_exceptions"]] == [3_500_000]


# The injured player himself


def test_sending_him_in_the_trade_that_uses_it_is_likely_legal(goats, words, league, one_side):
    """Plain matching can't do it: he is paid $3,000,000."""
    team = goats([3_000_000], [4_000_000], injured="9048")
    assert came_to(team) == ("pass", ["L15"]) and goats.move["verdict"] == "likely legal"
    assert facts(team) == ["that the Goats can use the exception for Rufus Ravenscroft in the trade he leaves in"]
    assert made(team) == []
    assert [one["name"] for one in match(team)["injured"]["no_exception_for"]] == ["Rufus Ravenscroft"]
    said = words("trade", *one_side.sides, "--data", league.folder)
    assert "It gets no trade exception for Rufus Ravenscroft" in said


def test_his_pay_and_his_exception_cannot_both_take_someone_in(goats):
    """$8,000,000 for him and $4,000,000 in the exception. By the CBA, using it leaves his pay with no use."""
    team = goats([8_000_000], [8_000_000, 4_000_000], injured="9048")
    assert match(team)["result"] == "broken" and goats.move["verdict"] == "not legal"
    assert by_the_cba(team) == ["L15-pay-of-the-injured"]


def test_matching_with_his_pay_instead_loses_it(goats, words, league, one_side):
    team = goats([8_000_000], [6_000_000], injured="9048")
    assert came_to(team) == ("pass", ["T2"]) and goats.move["verdict"] == "legal"
    assert made(team) == [("Rufus Ravenscroft", 2_000_000)]
    said = words("trade", *one_side.sides, "--data", league.folder)
    assert "It loses the $4,000,000 exception it has for Rufus Ravenscroft's injury" in said


def test_trading_him_first_cancels_it(goats, league, ask):
    goats([8_000_000], [6_000_000], injured="9048", others=3_500_000)
    first = ["trade", "Goats", "9048", "Herons", "9063"]
    second = ["trade", "Goats", "2028 second", "Herons", "9064"]
    (alone,) = ask(*second, "--data", league.folder)["moves"]
    assert alone["verdict"] == "legal"
    moves = ask("scenario", *first, "then", *second, "--data", league.folder)["moves"]
    after = next(team for team in moves[1]["teams"] if team["team"]["id"] == "RDG")
    assert (moves[0]["verdict"], "L15" in match(after)["way"]) == ("legal", False)


def test_using_it_first_leaves_no_exception_for_him_later(goats, league, ask):
    goats([8_000_000], [4_000_000], injured="9048", others=3_000_000)
    first = ["trade", "Goats", "2028 second", "Herons", "9063"]
    second = ["trade", "Goats", "9048", "Herons", "2027 second"]
    moves = ask("scenario", *first, "then", *second, "--data", league.folder)["moves"]
    after = next(team for team in moves[1]["teams"] if team["team"]["id"] == "RDG")
    assert moves[1]["verdict"] == "legal" and made(after) == []
    (alone,) = ask(*second, "--data", league.folder)["moves"]
    assert made(next(t for t in alone["teams"] if t["team"]["id"] == "RDG")) == [("Rufus Ravenscroft", 8_000_000)]


def test_one_that_rests_on_one_report_is_gone_too_once_it_is_used(goats, league, words):
    goats([8_000_000], [4_000_000], injured="9048", others=3_000_000)
    league(*one_report(injured="9048"))
    first = ["trade", "Goats", "2028 second", "Herons", "9063"]
    said = words("scenario", *first, "then", "trade", "Goats", "9048", "Herons", "2027 second", "--data", league.folder)
    assert "It gets no trade exception for Rufus Ravenscroft" in said and "It loses" not in said


USED = "disabled player,used up,0,2027-03-10"


def test_once_it_is_used_his_pay_brings_nobody_back(goats):
    team = goats([8_000_000], [8_000_000], USED, "9048")
    assert match(team)["result"] == "broken" and goats.move["verdict"] == "not legal"
    assert by_the_cba(team) == ["L15-pay-of-the-injured"]
    assert goats([8_000_000], [8_000_000], USED, "9050") and goats.move["verdict"] == "legal"


def test_that_lasts_after_the_exceptions_own_last_day(goats, again, league):
    """Trades open again after the season. March 10 is long gone by then."""
    goats([8_000_000], [], USED, "9048")
    league("league.json", "2026-12-26", "2027-06-20")
    sides = "Goats", "9048", "Herons", "2027 second"
    assert made(again(sides=sides)) == []


def test_using_it_where_matching_works_too_leaves_a_later_move_open(goats, league, ask):
    """Each way is legal. Matching $2,000,000 for $2,000,000 would have kept the $12,000,000."""
    goats([2_000_000], [2_000_000], "disabled player,available,12000000,2027-03-10", others=10_000_000)
    first = ["trade", "Goats", "9048", "Herons", "9063"]
    second = ["trade", "Goats", "2028 second", "Herons", "9064"]
    moves = ask("scenario", *first, "then", *second, "--data", league.folder)["moves"]
    after = next(team for team in moves[1]["teams"] if team["team"]["id"] == "RDG")
    assert moves[1]["verdict"] == "likely not legal"
    assert facts(after) == ["that the Goats have nothing left of their injured player exception"]


def test_one_that_may_be_used_up_is_named(goats, league, again):
    """$3,000,000 would fit in all of it. Nobody knows if it's gone."""
    team = goats([], [3_000_000], USED)
    assert goats.move["verdict"] == "not legal"
    row = f"RDG,2026-27,{USED},,"
    team = again(("exceptions.csv", row + ",,made up", row + ",Two reports differ,made up"))
    assert again.move["verdict"] == "likely not legal"
    assert facts(team) == ["that the Goats have nothing left of their injured player exception"]


def test_the_exception_he_ends_does_not_keep_another_one(goats, league):
    """Rule M7. The Goats end up $30,000,000 under the cap of $164,961,000, by more than the exception he leaves. The
    one for his injury goes with him, so it doesn't count."""
    team = goats([25_000_000], [], "disabled player,available,12000000,2027-03-10", "9048", before=159_961_000)
    assert match(team)["injured"]["loses"] and made(team) == []


def test_an_injured_player_who_was_waived(goats, league, again):
    """The CBA doesn't say, and Hoops Rumors says he has to be on the roster."""
    goats([], [4_000_000], injured="9050")
    path = league.folder / "salaries.csv"
    path.write_text("".join(row for row in path.open() if not row.startswith("RDG,2026-27,9050,")))
    again()
    assert again.move["verdict"] == "can't tell"


# How sure it is that the team has one


REPORTED = "Only one reporter says the league granted it"


def one_report(amount=4_000_000, injured=""):
    old = f"RDG,2026-27,disabled player,available,{amount},2027-03-10,,,,made up,{injured}"
    return "exceptions.csv", old, old.replace(",,made up,", f",{REPORTED},made up,")


def test_one_that_rests_on_one_report_is_likely(goats, again, words, league, one_side):
    goats([], [4_000_000])
    team = again(one_report())
    assert came_to(team) == ("pass", ["L15"]) and again.move["verdict"] == "likely legal"
    assert facts(team) == ["that the Goats can use their injured player exception"]
    said = words("trade", *one_side.sides, "--data", league.folder)
    assert "LIKELY LEGAL" in said.upper() and REPORTED in said
    assert "which allows one player paid up to $4,100,000" in said and "rule L15" in said


def test_a_report_does_not_make_a_player_who_costs_too_much_likely(goats, again):
    goats([], [4_100_001])
    again(one_report())
    assert again.move["verdict"] == "not legal"


def test_an_answer_does_not_rest_on_the_report_if_another_way_works(goats, again):
    goats([13_000_000], [4_000_000])
    team = again(one_report())
    assert came_to(team) == ("pass", ["T2"]) and again.move["verdict"] == "legal"
    assert made(team) == [("Rufus Ravenscroft", 9_000_000)]


def test_one_the_league_has_not_answered_is_cant_tell(goats):
    asked = "disabled player,asked for,4000000,2027-03-10"
    team = goats([], [4_100_000], asked)
    assert goats.move["verdict"] == "can't tell"
    assert {doubt["rule"] for doubt in team["unclear"]} == {"L15"}
    goats([], [4_100_001], asked)
    assert goats.move["verdict"] == "not legal"


def test_it_works_through_march_10(goats, again):
    """No trade is allowed then, but whether the money works goes by the exception's own last day."""
    goats([], [4_000_000])
    assert match(again(on="2027-03-10"))["result"] == "pass"
    assert match(again(on="2027-03-11"))["result"] == "broken"


# Whose injury it is for isn't known


def test_it_is_cant_tell_if_it_may_be_for_a_player_it_sends(goats, words, league, one_side):
    goats([1_000_000], [4_000_000], injured="")
    assert goats.move["verdict"] == "can't tell"
    assert came_to(goats([], [4_000_000], injured="")) == ("pass", ["L15"])


def test_the_answer_says_when_that_is_not_known(goats, words, league, one_side):
    team = goats([4_000_000], [4_000_000], injured="")
    assert came_to(team) == ("pass", ["T2"])
    assert "our data doesn't say which player that is" in words("trade", *one_side.sides, "--data", league.folder)


def test_only_an_injured_player_exception_has_an_injured_player(words, league):
    league(
        "exceptions.csv",
        "2027-01-20,first apron,Made by trading Ulysses Thornbury,,made up,",
        "2027-01-20,first apron,Made by trading Ulysses Thornbury,,made up,9050",
    )
    assert "injured_player" in words("sheet", "Goats", "--data", league.folder, code=1)


def test_every_answer_names_the_rule_with_its_kind_and_link(goats, ask, league, one_side):
    goats([], [4_000_000])
    rule = ask("trade", *one_side.sides, "--data", league.folder)["rules"]["L15"]
    assert rule["kind"] == "salary cap" and rule["link"].startswith("https://")


def test_a_trade_is_not_sure_if_we_do_not_know_whose_exception_was_used(goats, ask, league, one_side):
    """If it was for him, his pay likely brings nobody back and he leaves no exception."""
    team = goats([8_000_000], [8_000_000], USED, "")
    assert goats.move["verdict"] == "likely legal"
    assert facts(team) == ["that the Goats don't send the player they used an injured player exception for"]
    goats([8_000_000], [7_500_000], USED, "")
    first = ["trade", "Goats", "9048", "Herons", "2027 second"]
    moves = ask("scenario", *first, "then", "trade", "Goats", "2028 second", "Herons", "9063", "--data", league.folder)
    (new,) = next(t for t in moves["moves"][0]["teams"] if t["team"]["id"] == "RDG")["checks"][0]["new_exceptions"]
    assert (new["amount"], new["sure"]) == (8_000_000, False)
    assert moves["moves"][1]["verdict"] == "likely legal"


def test_it_is_likely_if_we_do_not_know_that_the_injured_player_is_still_there(goats):
    team = goats([], [4_000_000], injured="")
    assert came_to(team) == ("pass", ["L15"]) and goats.move["verdict"] == "likely legal"
    assert facts(team) == ["that the Goats still have the player their injured player exception is for"]


def test_one_that_may_be_used_up_leaves_it_open_what_the_injured_player_leaves(goats, ask, league, words):
    """If it's used up, he leaves nothing, and $7,500,000 on a longer deal fits nowhere. Else he leaves $8,000,000."""
    goats([8_000_000], [7_500_000], USED, "9048")
    league("exceptions.csv", f"RDG,2026-27,{USED},,,,made up", f"RDG,2026-27,{USED},,,Two reports differ,made up")
    add_row(league, "salaries.csv", "PNH,2027-28,9063,active,7500000,0,0,,yes,,,made up")
    first = ["trade", "Goats", "9048", "Herons", "2027 second"]
    moves = ask("scenario", *first, "then", "trade", "Goats", "2028 second", "Herons", "9063", "--data", league.folder)
    (new,) = next(t for t in moves["moves"][0]["teams"] if t["team"]["id"] == "RDG")["checks"][0]["new_exceptions"]
    assert (new["amount"], new["sure"]) == (8_000_000, False)
    assert [move["verdict"] for move in moves["moves"]] == ["legal", "likely legal"]
    assert "It may have used the exception for Rufus Ravenscroft's injury already" in words(
        *first, "--data", league.folder
    )


def test_a_kept_exception_is_lost_when_its_player_goes_later(goats, ask, league):
    """Matching $2,000,000 for $2,000,000 would have kept it. He is traded next, so then his pay leaves an exception."""
    goats([2_000_000], [2_000_000], "disabled player,available,12000000,2027-03-10", HURT, others=7_500_000)
    league("salaries.csv", f"RDG,2026-27,{HURT},active,0,", f"RDG,2026-27,{HURT},active,8000000,")
    add_row(league, "salaries.csv", "PNH,2027-28,9064,active,7500000,0,0,,yes,,,made up")
    one = ["trade", "Goats", "9048", "Herons", "9063"]
    two = ["trade", "Goats", HURT, "Herons", "2027 second"]
    three = ["trade", "Goats", "2028 second", "Herons", "9064"]
    moves = ask("scenario", *one, "then", *two, "then", *three, "--data", league.folder)["moves"]
    assert moves[2]["verdict"] != "not legal"
