"""Next season's aprons (rule L1), asked through the command line.

The rule is CBA Article VII 2(e)(2)(ii) and 2(e)(3), with the moves in rows E to J of its table. Someone who
hadn't seen the code worked out the same cases from that text. Before July 1 the lines are this season's:
$209,015,000 and $221,686,000.

Next season the Gulls pay Applewhite $50,400,000, 9002 $37,800,000, 9004 $21,000,000 and $4,000,000 in dead money. The
Goats pay 9048 $57,750,000, 9049 $47,250,000 and 9051 $27,300,000. Fairweather and Whitlock make $12,000,000.
"""

import pytest
from conftest import DAY_AFTER
from test_trade import FIRST, NOT_LOCKED, SECOND, M, check, facts, team

FIRST_LINE, SECOND_LINE = 209_015_000, 221_686_000
GULLS_OTHERS = 37_800_000 + 21_000_000 + 4_000_000  # without Applewhite
GOATS_OTHERS = 47_250_000 + 27_300_000  # without 9048
NO_LOCK = "RDG,2026-27,none,,,,made up\n"


def next_pay(player, team_, now, amount, *, unlikely=0, top_up=0, option="", guaranteed="yes", checking=""):
    """His row for next season, with this amount in place of the one he has."""
    row = f"{team_},2027-28,{player},active,"
    return (
        "salaries.csv",
        f"{row}{now},0,0,,yes,,",
        f"{row}{amount},{unlikely},{top_up},{option},{guaranteed},{checking},",
    )


def gulls_at(total, incoming, **row):
    """Applewhite's pay next season, so that they end up at this total."""
    return next_pay("9001", "HCG", 50_400_000, total - GULLS_OTHERS - incoming, **row)


def goats_at(total, incoming, **row):
    return next_pay("9048", "RDG", 57_750_000, total - GOATS_OTHERS - incoming, **row)


def locked_next(line, rule="T1"):
    lock = f"RDG,2027-28,{line},{rule},Made up,2027-04-12,made up\n"
    return ("hard_caps.csv", NO_LOCK, NO_LOCK + lock)


def then(move, id_):
    return team(move, id_)["next_season"]


# Each kind of move on the list: exactly on the line is fine, and a dollar over isn't


@pytest.mark.parametrize(("over", "verdict"), [(0, "legal"), (1, "not legal")])
def test_the_bigger_matching_rule_needs_next_seasons_first_apron(after, pay, words, over, verdict):
    """$13,000,000 for $12,000,000 needs it."""
    pay("9053", 13 * M, 13 * M)
    move = after(edits=[gulls_at(FIRST_LINE + over, 13 * M)])
    assert move["verdict"] == verdict and "L1" in move["rules"]
    said = words(*after.args)
    if over:
        (tried,) = [way for way in check(move, "HCG")["tried"] if way["rule"] == "T1"]
        assert (tried["over_that_by"], tried["over_next_season_by"]) == (0, 1)
        assert "can't end up over the first apron next season either, and it would be $1 over (rule L1)" in said
    else:
        part = then(move, "HCG")
        assert (part["line"], part["line_amount"], part["room"]) == (FIRST, FIRST_LINE, 0)
        assert (part["season"], part["apron_salary"]["amount"]) == ("2027-28", FIRST_LINE)
        assert "Next season (2027-28) its apron salary would be $209,015,000" in said
        assert "Until July 1 that goes by this season's cap and aprons (rule L1)" in said


@pytest.mark.parametrize(("over", "verdict"), [(0, "legal"), (1, "not legal")])
def test_combining_salaries_needs_next_seasons_second_apron(after, pay, over, verdict):
    pay("9054", 9 * M, 9 * M)
    pay("9004", 20 * M, 21 * M)
    move = after(
        *("Goats", "9053, 9054", "Gulls", "9004"),
        edits=[
            ("salaries.csv", "RDG,2026-27,9050,active,3", "RDG,2026-27,9050,active,2"),
            goats_at(SECOND_LINE + over, 21 * M),
        ],
    )
    assert move["verdict"] == verdict
    if not over:
        assert (check(move, "RDG")["way"], then(move, "RDG")["line"]) == (["T4"], SECOND)


def with_exception(amount, expires, lock):
    old = "HCG,2026-27,trade,available,1200000,2027-07-06,none,Made by trading Ansel Rookwood,"
    old += '"Two reports differ by $200,000. This is the lower one"'
    return (
        "exceptions.csv",
        old,
        f"HCG,2026-27,trade,available,{amount},{expires},{lock},Made by trading Ansel Rookwood,",
    )


@pytest.mark.parametrize(("over", "verdict"), [(0, "legal"), (1, "not legal")])
@pytest.mark.parametrize(
    ("expires", "lock", "line", "amount"),
    [("2027-07-06", "none", FIRST, FIRST_LINE), ("2028-05-01", "second apron", SECOND, SECOND_LINE)],
)
def test_a_trade_exception_from_before_the_season_ended_or_from_a_sign_and_trade(
    after, pay, expires, lock, line, amount, over, verdict
):
    pay("9053", 7 * M, 7 * M)
    edits = [with_exception(7 * M, expires, lock), NOT_LOCKED, gulls_at(amount + over, 7 * M + 12 * M)]
    move = after("Gulls", "2028 second", "Goats", "9053", edits=edits)
    assert move["verdict"] == verdict
    if not over:
        assert (check(move, "HCG")["way"], then(move, "HCG")["line"]) == (["T3"], line)


@pytest.mark.parametrize(("over", "verdict"), [(0, "legal"), (1, "not legal")])
def test_sending_cash_needs_next_seasons_second_apron(after, words, over, verdict):
    """The Goats match the plain way, so only the cash brings the line in."""
    edits = [
        ("salaries.csv", "RDG,2026-27,9050,active,3", "RDG,2026-27,9050,active,2"),
        goats_at(SECOND_LINE + over, 12 * M),
    ]
    move = after("Gulls", "9006", "Goats", "9053, $1,000,000", edits=edits)
    assert (move["verdict"], check(move, "RDG", "next season")["over_by"]) == (verdict, over or None)
    if over:
        said = words(*after.args)
        assert "NOT LEGAL: it sends cash, so it has to be under the second apron next season too" in said
        assert "would be $1 over it (rule L1)" in said


def test_the_cbas_own_example(after, pay):
    """2(e)(5), example 2: on June 20 a team uses an exception from that season, and ends $1.5 million under the first
    apron this season and $3.5 million under it next season, by this season's line. The trade is allowed."""
    pay("9053", 7 * M, 7 * M)
    edits = [with_exception(7 * M, "2027-07-06", "none"), NOT_LOCKED, gulls_at(FIRST_LINE - 3_500_000, 7 * M + 12 * M)]
    move = after("Gulls", "2028 second", "Goats", "9053", on="2027-06-20", edits=edits)
    assert (move["verdict"], then(move, "HCG")["room"]) == ("legal", 3_500_000)


# What isn't on the list


@pytest.mark.parametrize(
    ("day", "verdict"), [("2027-04-11", "not legal"), (DAY_AFTER, "legal"), ("2027-06-30", "legal")]
)
def test_plain_matching_isnt_stopped_by_it(after, day, verdict):
    """Far over both lines next season. On April 11 trades are closed, and L1 isn't there yet."""
    move = after(on=day, edits=[gulls_at(300 * M, 12 * M), goats_at(300 * M, 12 * M)])
    assert move["verdict"] == verdict and "L1" not in move["rules"]
    assert (then(move, "HCG") is None) is (day == "2027-04-11")
    assert day == "2027-04-11" or then(move, "HCG")["line"] is None


def test_cap_room_isnt_stopped_by_it(after, pay):
    pay("9063", 5 * M, 5 * M)  # the Herons have cap room without him
    pay("9072", 1_200_000, 300 * M)
    move = after("Herons", "2028 second", "Gulls", "9006")
    assert (check(move, "PNH")["way"], move["verdict"], then(move, "PNH")["line"]) == (["T6"], "legal", None)


def test_a_way_that_isnt_on_the_list_is_used_when_next_seasons_line_rules_one_out(after, pay, words):
    """One of the two covers him alone with the bigger rule, and the other one the plain way."""
    pay("9010", 7 * M, 7 * M)
    # The Goats need room for $7,000,000 more than they send
    room = ("salaries.csv", "RDG,2026-27,9050,active,3", "RDG,2026-27,9050,active,1")
    move = after("Gulls", "9006, 9010", "Goats", "9053", edits=[room, gulls_at(FIRST_LINE + 1, 12 * M)])
    assert (check(move, "HCG")["way"], move["verdict"]) == (["T2"], "legal")
    assert "(rule T1)" not in words(*after.args, "--all-ways").split("Goats")[0].split("OK")[1]


# What counts next season


@pytest.mark.parametrize("kind", ["player option", "team option"])
def test_an_option_counts_as_picked_up_and_the_answer_says_so(after, pay, words, kind):
    pay("9053", 13 * M, 13 * M)
    move = after(edits=[gulls_at(FIRST_LINE + 1, 13 * M, option=kind)])
    assert move["verdict"] == "not legal"
    assert then(move, "HCG")["options_counted"] == [{"player": "9001", "name": "Abner Applewhite", "option": kind}]
    assert f"every open option as picked up: Abner Applewhite ({kind})" in words(*after.args)


def test_one_that_is_picked_up_isnt_named(after, pay):
    pay("9053", 13 * M, 13 * M)
    move = after(edits=[gulls_at(FIRST_LINE, 13 * M, option='"team option, picked up"')])
    assert (move["verdict"], then(move, "HCG")["options_counted"]) == ("legal", [])


@pytest.mark.parametrize("extra", [{"unlikely": 1}, {"top_up": 1}])
def test_unlikely_bonuses_and_minimum_top_ups_count(after, pay, extra):
    pay("9053", 13 * M, 13 * M)
    assert after(edits=[gulls_at(FIRST_LINE, 13 * M, **extra)])["verdict"] == "not legal"


@pytest.mark.parametrize(
    ("share", "counts"), [("35%", 57_736_350), ("25% to 30%", 49_488_300), ("27.5%", 45_364_275), ("25%", 41_240_250)]
)
def test_a_deal_set_as_a_share_of_the_cap_goes_by_this_seasons(after, pay, share, counts):
    """Of $164,961,000. An award that isn't announced yet counts as won, so it's the higher one."""
    pay("9053", 13 * M, 13 * M)
    pay("9009", 5 * M, FIRST_LINE - counts - GULLS_OTHERS - 13 * M)
    move = after(edits=[next_pay("9001", "HCG", 50_400_000, share)])
    assert (move["verdict"], then(move, "HCG")["room"]) == ("legal", 0)


@pytest.mark.parametrize(("now", "sends"), [(41_240_250, 41_240_250), (41_240_251, None)])
def test_a_share_of_the_cap_is_never_less_than_the_same_share_of_this_seasons(after, pay, now, sends):
    """The cap can't fall (Article VII 2(a)), so a player who makes no more than that now counts in full (rule T20)."""
    pay("9006", now, "25%")
    move = after("Gulls", "9006", "Goats", "9053")
    assert check(move, "HCG")["sends"] == sends


def test_pay_we_dont_know_is_named_and_only_matters_if_it_could_change_the_verdict(after, pay):
    pay("9053", 13 * M, 13 * M)
    move = after(edits=[next_pay("9001", "HCG", 50_400_000, "")])
    (doubt,) = team(move, "HCG")["unclear"]
    assert (move["verdict"], doubt["what"]) == ("can't tell", "Abner Applewhite's 2027-28 salary")
    assert then(move, "HCG")["apron_salary"] == {"amount": None, "at_least": GULLS_OTHERS + 13 * M}


def test_without_a_lock_next_season_pay_we_dont_know_doesnt_matter(after):
    assert after(edits=[next_pay("9001", "HCG", 50_400_000, "")])["verdict"] == "legal"


def test_pay_we_dont_know_doesnt_matter_once_the_rest_is_over(after, pay):
    pay("9053", 13 * M, 13 * M)
    pay("9009", 5 * M, FIRST_LINE)
    assert after(edits=[next_pay("9001", "HCG", 50_400_000, "")])["verdict"] == "not legal"


def test_next_seasons_pay_from_one_source_gives_likely(after, pay, words):
    pay("9053", 13 * M, 13 * M)
    move = after(edits=[gulls_at(FIRST_LINE - 20 * M, 13 * M, checking="BALLDONTLIE")])
    assert move["verdict"] == "likely legal"
    assert "whether Abner Applewhite's 2027-28 salary is right" in words(*after.args)


@pytest.mark.parametrize(("under", "verdict"), [(1_500_000, "legal"), (1_499_999, "likely legal")])
def test_they_can_be_15_percent_of_his_pay_at_most(after, pay, under, verdict):
    """Rule S11. 9009 makes $10,000,000 next season, with no such bonuses this season."""
    pay("9053", 13 * M, 13 * M)
    pay("9009", 5 * M, 10 * M)
    edits = [next_pay("9009", "HCG", 10 * M, 10 * M, unlikely=""), gulls_at(FIRST_LINE - 10 * M - under, 13 * M)]
    assert after(edits=edits)["verdict"] == verdict


@pytest.mark.parametrize(("over", "verdict"), [(0, "likely legal"), (1, "likely not legal")])
def test_bonuses_nobody_has_reported_for_next_season_are_taken_as_this_seasons(after, pay, words, over, verdict):
    pay("9053", 13 * M, 13 * M)
    now = "HCG,2026-27,9001,active,48000000,"
    edits = [
        ("salaries.csv", now + "0,", now + "1000000,"),
        gulls_at(FIRST_LINE - M + over, 13 * M, unlikely=""),
        ("salaries.csv", "HCG,2026-27,9002,active,36", "HCG,2026-27,9002,active,30"),
    ]
    assert after(edits=edits)["verdict"] == verdict
    assert "whether Abner Applewhite's 2027-28 unlikely bonuses are what they are this season (rule M3)" in words(
        *after.args
    )


def test_a_bonus_the_new_team_makes_likely_still_counts_next_season(after):
    """9002 has $2,000,000 of unlikely bonuses this season, and nobody has reported next season's. $1,500,000 is for the
    Finals, which the Miners reached (M9). His pay then is $37,800,000 without them, so the $2,000,000 is on top."""
    unknown = ("salaries.csv", "HCG,2027-28,9002,active,37800000,0,", "HCG,2027-28,9002,active,37800000,,")
    move = after("Gulls", "9002", "Miners", "9018", edits=[unknown])
    miners = then(move, "HCM")["apron_salary"]["at_least"]
    assert miners == 37_800_000 + 2_000_000 + 31_500_000 + 18_900_000


def test_what_it_takes_to_fix_it_says_when_next_seasons_line_is_in_the_way(after, ask, league, pay):
    """$1,000,000 over the first apron in both seasons. Without the bigger rule it's $1,750,000 less, but with a smaller
    change that gets it under in both, the bigger rule works."""
    pay("9053", 14 * M, 14 * M)
    now = team(after(edits=[gulls_at(FIRST_LINE + 500_000, 14 * M)]), "HCG")["after"]["apron_salary"]["at_least"]
    raised = 48 * M + FIRST_LINE + M - now
    league("salaries.csv", "HCG,2026-27,9001,active,48000000", f"HCG,2026-27,9001,active,{raised}")
    (move,) = ask(*after.args)["moves"]
    fix = check(move, "HCG")
    assert (fix["take_back_less"], fix["at_least"], fix["smaller_change_by"]) == (1_750_000, True, ["L1"])


@pytest.mark.parametrize(("under", "verdict"), [(449_421, "legal"), (449_420, "can't tell")])
def test_a_minimum_top_up_we_dont_know_lifts_him_to_the_2_year_minimum_at_most(after, pay, league, under, verdict):
    """Rule M3. 9009 makes $2,000,000 next season, and that minimum is $2,449,421."""
    pay("9053", 13 * M, 13 * M)
    pay("9009", 5 * M, 2 * M)
    edits = [
        ("salaries.csv", "HCG,2026-27,9009,active,5000000,0,0,", "HCG,2026-27,9009,active,5000000,0,,"),
        next_pay("9009", "HCG", 2 * M, 2 * M, top_up=""),
        gulls_at(FIRST_LINE - 2 * M - under, 13 * M),
    ]
    assert after(edits=edits)["verdict"] == verdict


def test_a_trade_bonus_counts_in_next_seasons_total_too(after, pay):
    """10% of $13,000,000 for next season. The regular season is over, so this one has no pay left to earn. It is spread
    evenly over the two, because both are guaranteed."""
    pay("9053", 13 * M, 13 * M)
    move = after(edits=[facts("9053", trade_bonus="10", max_percent="25", pay_last_season="13000000")])
    assert then(move, "HCG")["apron_salary"]["amount"] == 50_400_000 + GULLS_OTHERS + 13 * M + 650_000


@pytest.mark.parametrize(("under", "verdict"), [(3_300_000, "legal"), (3_299_999, "likely legal"), (-1, "not legal")])
def test_what_his_maximum_cuts_from_a_trade_bonus_is_only_likely_gone_next_season(after, pay, words, under, verdict):
    """15% of $44,000,000 is $6,600,000, half of it each season. He is at his maximum, so this season gets nothing, and
    that next season gets nothing either is only our reading. Applewhite goes the other way for the same pay."""
    pay("9053", 42 * M, 44 * M)
    edits = [facts("9053", trade_bonus="15", max_percent="25", pay_last_season="13000000")]
    edits += [("salaries.csv", "HCG,2026-27,9001,active,48000000", "HCG,2026-27,9001,active,40000000")]
    edits += [next_pay("9002", "HCG", 37_800_000, FIRST_LINE - under - 44 * M - 37 * M)]
    move = after("Gulls", "9001", "Goats", "9053", edits=edits)
    assert move["verdict"] == verdict
    assert ("that his maximum cuts is gone for later seasons too" in words(*after.args)) == (verdict == "likely legal")


# After the lock


@pytest.mark.parametrize(("over", "verdict"), [(0, "legal"), (1, "not legal")])
def test_a_team_locked_for_next_season_cant_go_over_with_any_trade(after, words, over, verdict):
    """The trade itself is plain matching."""
    move = after(edits=[locked_next("first apron"), goats_at(FIRST_LINE + over, 12 * M)])
    assert (move["verdict"], check(move, "RDG")["way"]) == (verdict, ["T2"])
    assert not over or "NOT LEGAL: it is already locked under the first apron next season too" in words(*after.args)
    assert then(move, "HCG")["line"] is None


def test_the_tighter_of_two_locks_is_the_one(after, pay):
    pay("9053", 13 * M, 13 * M)
    pay("9006", 14 * M, 14 * M)
    move = after(edits=[locked_next("second apron", "T4"), goats_at(SECOND_LINE, 14 * M)])
    assert check(move, "RDG", "next season")["result"] == "pass" and then(move, "RDG")["line"] == SECOND


def test_the_next_move_in_a_row_sees_the_lock(ask, league, after, pay):
    """The Gulls use the bigger rule. Then they take back a player who puts them over next season, by plain matching."""
    pay("9053", 13 * M, 13 * M)
    pay("9009", 5 * M, 5 * M)
    pay("9054", 5 * M, FIRST_LINE)
    after()
    said = ask(
        *("scenario", "trade", "Gulls", "9006", "Goats", "9053", "then", "trade", "Gulls", "9009", "Goats", "9054"),
        *("--on", DAY_AFTER, "--data", league.folder),
    )
    first, second = said["moves"]
    assert first["verdict"] == "legal" and second["verdict"] == "not legal"
    assert check(second, "HCG", "next season")["line"] == FIRST


def test_a_lock_from_after_the_season_needs_a_row_for_next_season_too(words, league):
    lock = "RDG,2026-27,second apron,M4,Sent cash,2027-04-12,made up\n"
    league("league.json", '"2026-12-26"', '"2027-04-20"')
    folder = league("hard_caps.csv", NO_LOCK, lock)
    said = words("sheet", "Goats", "--data", folder, code=1)
    assert "a move after the regular season locks RDG in 2027-28 too. Add a row for it (rule L1)" in said


# Claims


def claim(ask, league, team_, pay_next, *edits, on="2027-05-05"):
    """Quimby is waived again in May, with $4,200,000 this season."""
    later = f"LKF,2027-28,9104,active,{pay_next},0,0,,yes,,,,,,made up\n"
    path = league.folder / "on_waivers.csv"
    path.write_text(path.read_text() + later)
    free = league.folder / "free_agents.csv"
    free.write_text(free.read_text().replace("2026-12-26,2026-12-28", "2027-05-04,2027-05-06"))
    league("league.json", '"2026-12-26"', f'"{on}"')
    for edit in edits:
        league(*edit)
    return ask("claim", team_, "Quimby", "--data", league.folder)["moves"][0]


@pytest.mark.parametrize("over", [0, 1])
def test_a_claim_with_an_older_trade_exception_needs_next_seasons_first_apron(ask, words, league, over):
    edits = [
        with_exception(5 * M, "2027-07-06", "none"),
        ("salaries.csv", "HCG,2026-27,9002,active,36", "HCG,2026-27,9002,active,26"),
        next_pay("9001", "HCG", 50_400_000, FIRST_LINE + over - GULLS_OTHERS - 4 * M),
    ]
    move = claim(ask, league, "Gulls", 4 * M, *edits)
    said = words("claim", "Gulls", "Quimby", "--data", league.folder)
    if over:
        assert move["verdict"] == "not legal" and "L1" in move["rules"]
        assert "can't end up over the first apron next season, and it would be $1 over" in said
        assert move["next_season"]["line"] == FIRST and "Until July 1 that goes by this season's cap" in said
    else:
        assert move["way"]["rule"] == "T3" and move["next_season"]["room"] == 0
        assert "for the rest of this season and all of the next" in said


# The file


@pytest.mark.parametrize("wrong", ["36%", "0%", "30% to 25%", "35 %", "about 30%"])
def test_a_wrong_share_of_the_cap_is_named(words, league, wrong):
    folder = league(*next_pay("9001", "HCG", 50_400_000, wrong))
    said = words("sheet", "Gulls", "--data", folder, code=1)
    assert "salaries.csv line 3: " in said


def test_this_seasons_pay_cant_be_a_share_of_the_cap(words, league):
    folder = league("salaries.csv", "HCG,2026-27,9001,active,48000000", "HCG,2026-27,9001,active,30%")
    assert "only for a season whose cap isn't out yet" in words("sheet", "Gulls", "--data", folder, code=1)


def test_the_cap_sheet_shows_the_share(ask, words, league):
    folder = league(*next_pay("9001", "HCG", 50_400_000, "25% to 30%"))
    assert "25% to 30% of that season's cap" in words("sheet", "Gulls", "--data", folder)
    assert "25% to 30% of that season's cap" in words("player", "9001", "--data", folder)
