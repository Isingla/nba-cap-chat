"""An option that is picked up or turned down as part of a trade (T10, T20 and T9), asked through the command line.

Answers come from the CBA: Article VII 6(j)(6), 7(d)(4) and 8(c), Article XII 1, 2 and 4, and Article XXIV 2(a). Someone
who hadn't seen the code or its answers worked out the same cases from those texts.
"""

import pytest
from conftest import DAY_AFTER
from test_trade import M, broken, check, open_rules, team

from nba_cap.data import load
from nba_cap.engine import answer

PICKED = ("Gulls", "9006", "Goats", "Abner Whitlock with his option picked up")
PLAIN = ("Gulls", "9006", "Goats", "Abner Whitlock")
DOWN = ("Gulls", "9006", "Goats", "Abner Whitlock with his option turned down")


@pytest.fixture
def option(after, pay, ask):
    """Whitlock is paid $12,000,000 both seasons, and next season is an option nobody has picked up."""

    def run(*sides, kind="player option", later=12 * M, now=12 * M, sure="yes", **more):
        pay("9053", now, later, sure, kind)
        move = after(*(sides or PICKED), **more)
        run.args = after.args
        return move

    run.again = lambda: ask(*run.args)["moves"][0]
    return run


def rests_on(move):
    return {fact["rule"]: fact for fact in team(move, "RDG")["rests_on"]}


@pytest.mark.parametrize("kind", ["player option", "team option", "mutual option"])
def test_an_option_picked_up_in_the_trade_makes_it_likely_legal(option, kind):
    move = option(kind=kind)
    assert move["verdict"] == "likely legal"
    (condition,) = move["conditions"]
    assert condition == {
        "rule": "T10",
        "player": "9053",
        "name": "Abner Whitlock",
        "option": kind,
        "season": "2027-28",
        "what": "picks up",
        "within_hours": 48,
    }
    both = rests_on(move)["T10"]["both_sides"]
    assert "48 hours" in both["for"][0]["text"] and both["against"] and both["would_settle"] and both["sure_way"]
    assert "T10" in move["rules"] and not team(move, "RDG")["unclear"]


def test_it_says_who_has_to_agree_and_both_sides_in_words(option, words):
    option(kind="team option")
    said = words(*option.args)
    assert (
        "LIKELY LEGAL, if Abner Whitlock agrees to pick up his 2027-28 team option as part of the trade and the trade "
        "follows within 48 hours of that (rule T10), checked as of April 12, 2027" in said
    )
    for part in (
        "  For: The CBA allows it",
        "  Against: Another line says",
        "What would settle it:",
        "The sure way: pick",
    ):
        assert part in said


def test_without_it_the_answer_is_not_legal_and_names_both_ways_to_fix_it(option, words):
    move = option(*PLAIN)
    assert (move["verdict"], move["conditions"], move["first_day"]["day"]) == ("not legal", [], None)
    said = words(*option.args)
    assert "pick up his player option first, then trade him" in said
    assert '"Abner Whitlock with his option picked up"' in said
    assert "with it unless his option is picked up (rule T10)" in said


def test_an_option_doesnt_help_while_someone_else_in_the_trade_has_an_expiring_deal(option, words):
    """Inkwell has no deal after this season."""
    move = option("Gulls", "9006", "Goats", "Abner Whitlock, Horace Inkwell")
    assert move["verdict"] == "not legal" and "unless" not in words(*option.args)


def test_the_option_is_simply_picked_up_once_the_trade_is_done(option, league):
    option(kind="team option", sure="no")
    asked = {"kind": "trade", "sends": [("Gulls", ["9006"]), ("Goats", [PICKED[3]])], "day": DAY_AFTER}
    (player,) = answer(load(league.folder), players=["9053"], moves=[asked])["players"]
    later = player["contracts"][-1]
    assert (later["season"], later["team"]["name"], later["option"]) == (
        "2027-28",
        "Harbor City Gulls",
        "team option, picked up",
    )
    assert later["guaranteed"] == "not reported"


def test_a_deal_with_no_option_has_no_such_fix(after, pay, words):  # noqa: F811
    pay("9053", 12 * M, None)
    assert after(*PLAIN)["verdict"] == "not legal"
    assert "Two ways to fix it" not in words(*after.args)


def test_turning_it_down_after_the_season_doesnt_help(option, words):
    move = option(*DOWN)
    assert (move["verdict"], broken(move, "RDG"), move["conditions"]) == ("not legal", {"trade date"}, [])
    assert "Turning down his option in the trade doesn't help, because his deal then ends." in words(*option.args)


@pytest.mark.parametrize("how", [PICKED, DOWN])
def test_before_the_deadline_the_answer_is_firm_but_he_still_has_to_agree(trade, pay, how):  # noqa: F811
    pay("9006", 12 * M, 12 * M)
    pay("9053", 12 * M, 12 * M, "yes", "player option")
    move = trade(*how)
    assert (move["verdict"], [c["rule"] for c in move["conditions"]]) == ("legal", ["T10"])


@pytest.mark.parametrize("sides", [PICKED, PLAIN])
def test_an_option_picked_up_before_the_trade_changes_nothing(option, sides):
    move = option(*sides, kind="player option, picked up")
    assert (move["verdict"], move["conditions"], rests_on(move)) == ("legal", [], {})


def test_any_other_broken_rule_still_gives_not_legal(option, words):
    move = option(now=40 * M, later=40 * M)
    assert move["verdict"] == "not legal" and "salary matching" in broken(move, "HCG")
    assert "It would also need this: Abner Whitlock agrees to pick up his 2027-28 player option" in words(*option.args)


# What he counts for


def test_he_counts_at_next_seasons_pay_with_the_option_picked_up(option):
    """The lower of $20,000,000 now and $15,000,000 in the option year. The team getting him counts $20,000,000."""
    move = option(now=20 * M, later=15 * M)
    assert (check(move, "RDG")["sends"], check(move, "HCG")["takes_back"]) == (15 * M, 20 * M)


def test_only_the_guaranteed_part_of_the_option_year_counts(option):
    assert check(option(now=20 * M, later=20 * M, sure="partly, $5,000,000"), "RDG")["sends"] == 5 * M


def in_the_league(years):
    row = "9053,no,0,0,no,none,,none,no,none,none,,,,{},,"
    return [("trade_facts.csv", row.format("11"), row.format(years))]


@pytest.mark.parametrize(
    ("kind", "sure"), [("team option", "no"), ("player option", ""), ("team option", "not reported")]
)
def test_an_option_year_is_guaranteed_like_the_season_before_when_nobody_has_reported_it(option, words, kind, sure):
    """The CBA says so outright (XII 1(v) and 2(a)(v))."""
    move = option(kind=kind, sure=sure, edits=in_the_league("2"))
    assert (check(move, "RDG")["sends"], set(rests_on(move))) == (12 * M, {"T10"})
    assert [point["id"] for point in team(move, "RDG")["by_the_cba"]] == ["T20-option-year"]
    assert "(rule T20, CBA Article XII 1(v) and 2(a)(v))" in words(*option.args)


@pytest.mark.parametrize("years", ["1", "", '"2, only BALLDONTLIE"'])
def test_the_third_season_of_a_rookie_scale_deal_is_only_likely_guaranteed(option, words, years):
    """There the CBA only asks for 80% of the scale (VIII 1). With two seasons behind him it can't be that one."""
    move = option(kind="team option", sure="no", edits=in_the_league(years))
    assert (move["verdict"], check(move, "RDG")["sends"]) == ("likely legal", 12 * M)
    assert "guaranteed once the option is picked up" in rests_on(move)["T20"]["what"]
    assert "80% of the rookie scale" in words(*option.args) and not team(move, "RDG")["by_the_cba"]


def test_a_minimum_deal_can_have_another_share_so_we_cant_tell(option, pay):  # noqa: F811
    """The second-round pick exception doesn't have to follow the season before (Article XII 1(v))."""
    pay("9006", 3 * M, 3 * M)
    move = option(kind="team option", now=3 * M, later=3 * M, sure="no")
    assert move["verdict"] == "can't tell" and "T20" in open_rules(move, "RDG")


def test_pay_that_was_only_guaranteed_from_a_day_doesnt_settle_the_option_year(option, league):
    option(kind="team option", sure="no")
    path = league.folder / "salaries.csv"
    rows = [
        r.replace(",yes,", ',"no, until 2027-01-10",') if r.startswith("RDG,2026-27,9053") else r for r in path.open()
    ]
    path.write_text("".join(rows))
    assert option.again()["verdict"] == "can't tell"


@pytest.mark.parametrize(
    ("sure", "kind"),
    [("no", "player option"), ("no, until 2027-07-15", "team option"), ("no, even if picked up", "team option")],
)
def test_a_reported_share_is_used_as_it_is(option, sure, kind):
    assert check(option(kind=kind, sure=sure), "RDG")["sends"] == 0


def test_a_trade_bonus_on_the_option_year_isnt_settled_and_only_matters_near_a_line(option, league, words):
    """15% of $12,000,000, half of it this season, if it counts. Nothing if it doesn't (XXIV 2(a)(ii))."""
    text = (league.folder / "trade_facts.csv").read_text().splitlines()
    old = next(row for row in text if row.startswith("9053,"))
    cells = old.split(",")
    cells[text[0].split(",").index("trade_bonus")] = "15"
    league("trade_facts.csv", old, ",".join(cells))
    move = option()
    (counts,) = team(move, "HCG")["counts"]
    assert counts["trade_bonus"]["adds"] == 900_000 and move["verdict"] == "likely legal"
    said = words(*option.args)
    assert "We don't know whether an option year picked up in the trade itself counts toward Abner Whitlock's" in said


# The last day


def test_the_option_can_be_picked_up_until_june_29(option):
    move = option(on="2027-06-29")
    assert move["verdict"] == "likely legal" and "restricted free agent" in move["notes"][0]["what"]


def test_on_june_30_it_is_too_late(option, words):
    move = option(on="2027-06-30")
    assert (move["verdict"], move["conditions"], move["notes"]) == ("not legal", [], [])
    said = words(*option.args)
    assert "had to be picked up by June 29, 2027" in said and "unless" not in said


# How it can be typed


@pytest.mark.parametrize(
    "typed",
    [
        "9053 with his option picked up",
        "Whitlock, with his player option picked up",
        "Abner Whitlock (option exercised)",
        "Abner Whitlock picks up his option",
        "Whitlock opts in",
        "Whitlock after exercising his player option",
        "Whitlock to the Gulls with his option picked up",
        "Whitlock with his option picked up to the Gulls",
    ],
)
def test_ways_to_say_it(option, typed):
    move = option("Gulls", "9006", "Goats", typed)
    assert (move["verdict"], move["conditions"][0]["what"]) == ("likely legal", "picks up")


@pytest.mark.parametrize(
    "typed", ["Whitlock opts out", "Whitlock declines his option", "Whitlock, option not picked up"]
)
def test_ways_to_say_it_is_turned_down(trade, pay, typed):  # noqa: F811
    pay("9053", 12 * M, 12 * M, "yes", "player option")
    assert [c["what"] for c in trade("Gulls", "9006", "Goats", typed)["conditions"]] == ["turns down"]


@pytest.mark.parametrize(
    ("typed", "says"),
    [
        ("Inkwell with his option picked up", "has no option in our data"),
        ("Whitlock with his early termination option picked up", "early termination option"),
        ("Whitlock with his ETO declined", "early termination option"),
    ],
)
def test_what_cant_be_done_is_asked_about(words, league, typed, says):
    said = words("trade", "Gulls", "9006", "Goats", typed, "--data", league.folder, code=1)
    assert says in said and "LEGAL" not in said


def test_an_option_already_picked_up_cant_be_turned_down(words, pay, league):  # noqa: F811
    pay("9053", 12 * M, 12 * M, "yes", "player option, picked up")
    assert "already had his option picked up" in words("trade", *DOWN, "--data", league.folder, code=1)


def test_an_option_after_next_season_isnt_checked(words, pay, league):  # noqa: F811
    """A rookie deal's fourth season can't be picked up until its second is over (Article VIII 1(a))."""
    pay("9053", 12 * M, 12 * M)
    with (league.folder / "salaries.csv").open("a") as file:
        file.write("RDG,2028-29,9053,active,12000000,,,team option,no,,,made up\n")
    assert "has no option on 2027-28" in words("trade", *PICKED, "--data", league.folder, code=1)


def test_in_a_three_team_trade(option):
    move = option(
        *("Gulls", "9006 to Goats", "Goats", "Whitlock to the Herons with his option picked up"),
        *("Herons", "2029 second to Gulls"),
    )
    assert [c["what"] for c in move["conditions"]] == ["picks up"]


def test_while_trades_are_closed_the_first_day_is_the_one_after_the_season(option):
    """On March 1 trades are closed. The first day is the day after the season, and it's still only likely then."""
    move = option(as_of="2027-03-01", on="2027-03-01", playoffs="")
    assert move["verdict"] == "not legal"
    assert move["first_day"]["day"] == DAY_AFTER
    assert [c["rule"] for c in move["first_day"]["conditions"]] == ["T10"]
