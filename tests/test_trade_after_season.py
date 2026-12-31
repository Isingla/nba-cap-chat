"""Trades from the day after the regular season to June 30 (rules T20, T21 and L1), asked through the command line.

The amounts and answers come from the CBA, Article VII 2(e) and 6(j)(4) and (6), and the by-laws, 4.01(a), 6.03 and
6.05. Someone who hadn't seen the code or its answers worked out the same cases from those texts, and agreed.
"""

import pytest
from test_trade import FIRST, NOT_LOCKED, SECOND, M, broken, check, facts, open_rules, team

LAST_DAY, DAY_AFTER = "2027-04-11", "2027-04-12"
MAY = "2027-05-05"
TRADE = ("Gulls", "9006", "Goats", "9053")  # Fairweather for Whitlock
NOBODY_IN = "".join(f"{id_},2026-27,missed,,,,made up\n" for id_ in ("HCG", "HCM", "LKF", "RDG", "PNH"))


@pytest.fixture
def pay(league):
    """Set what a player is paid this season and next, and how much of next season is guaranteed."""

    def change(player, now, later, guaranteed="yes", option=""):
        path, rows = league.folder / "salaries.csv", []
        kind = f'"{option}"' if "," in option else option
        for row in path.open():
            cells = row.split(",")
            if cells[2] != player:
                rows.append(row)
            elif cells[1] == "2026-27":
                cells[4] = str(now)
                rows.append(",".join(cells))
                if later is not None:
                    quoted = f'"{guaranteed}"' if "," in guaranteed else guaranteed
                    rows.append(f"{cells[0]},2027-28,{player},active,{later},,,{kind},{quoted},,,made up\n")
        path.write_text("".join(rows))

    return change


@pytest.fixture
def after(ask, league, pay):
    """Check a trade once the season is over. Nobody is in the playoffs, unless a test says so.

    Fairweather and Whitlock are both paid $12,000,000, this season and next. The data is from the day of the trade.
    """
    pay("9006", 12 * M, 12 * M)
    pay("9053", 12 * M, 12 * M)

    def run(*sides, on=DAY_AFTER, as_of=None, playoffs=NOBODY_IN, edits=()):
        league("league.json", '"2026-12-26"', f'"{as_of or on}"')
        league.folder.joinpath("postseason.csv").write_text(
            "team,season,status,out_on,checked_on,roster,source\n" + playoffs
        )
        for edit in edits:
            league(*edit)
        args = ("trade", *(sides or TRADE), "--on", on, "--data", league.folder)
        (move,) = ask(*args)["moves"]
        run.args = args
        return move

    return run


def playoffs(**teams):
    """The postseason file with these teams in it, such as RDG="still in,,9053", which was checked on May 5."""
    rows = {id_: "missed,," for id_ in ("HCG", "HCM", "LKF", "RDG", "PNH")} | teams
    checked = {id_: MAY if row.startswith("still in") else "" for id_, row in rows.items()}
    parts = {id_: row.rsplit(",", 1) for id_, row in rows.items() if row}  # status and out_on, then the roster
    return "".join(f"{id_},2026-27,{one},{checked[id_]},{two},made up\n" for id_, (one, two) in parts.items())


# The two sides count a player differently (T20)


@pytest.mark.parametrize(("day", "verdict"), [(LAST_DAY, "not legal"), (DAY_AFTER, "legal"), ("2027-06-30", "legal")])
def test_trades_open_again_the_day_after_the_season_and_can_be_legal(after, day, verdict):
    assert after(on=day)["verdict"] == verdict


@pytest.mark.parametrize(
    ("now", "later", "guaranteed", "counts"),
    [
        (20 * M, 15 * M, "yes", 15 * M),
        (20 * M, 25 * M, "partly, $5,000,000", 5 * M),
        (20 * M, 25 * M, "no", 0),
        (20 * M, 25 * M, "no, until 2027-07-15", 0),
        (20 * M, 25 * M, "no, until 2027-04-12", 20 * M),
        (10 * M, 12 * M, "yes", 10 * M),
        (10 * M, 12 * M, "partly, $10,000,001", 10 * M),
    ],
)
def test_a_player_being_sent_counts_at_the_lower_of_two_numbers(after, pay, now, later, guaranteed, counts):
    pay("9053", now, later, guaranteed)
    move = after()
    assert check(move, "RDG")["sends"] == counts
    assert check(move, "HCG")["takes_back"] == now
    (sent,) = team(move, "RDG")["after_season"]["sends"]
    assert (sent["player"], sent["rule"], sent["this_season"], sent["counts"]) == ("9053", "T20", now, counts)
    (got,) = team(move, "HCG")["after_season"]["gets"]
    assert (got["player"], got["counts"], got["on_old_team"]) == ("9053", now, counts)
    assert "T20" in move["rules"]


@pytest.mark.parametrize(("guaranteed", "counts"), [("no", M), ("partly, $4,000,000", 5 * M), ("yes", 10 * M)])
def test_bonuses_he_is_expected_to_earn_stay_in_the_lower_number(after, pay, league, guaranteed, counts):
    """$12,000,000 next season is $11,000,000 of base pay and a $1,000,000 bonus."""
    pay("9053", 10 * M, 12 * M, guaranteed)
    path = league.folder / "bonuses.csv"
    path.write_text(path.read_text() + f"9053,2027-28,{M},yes,yes,none,yes,Plays 60 games,made up\n")
    assert check(after(), "RDG")["sends"] == counts


def test_before_the_season_ends_he_counts_at_this_seasons_pay_on_both_sides(trade, pay):
    pay("9053", 20 * M, 25 * M, "partly, $5,000,000")
    move = trade(*TRADE)
    assert check(move, "RDG")["sends"] == check(move, "HCG")["takes_back"] == 20 * M
    assert team(move, "RDG")["after_season"] is None and "T20" not in move["rules"]


def test_the_lower_number_can_break_a_trade_that_was_fine_before(after, pay):
    """Rule T20's example: over the first apron, $20,000,000 with $5,000,000 guaranteed next season for $10,000,000."""
    pay("9053", 20 * M, 25 * M, "partly, $5,000,000")
    pay("9006", 10 * M, 10 * M)
    move = after()
    assert "salary matching" in broken(move, "RDG")
    assert team(move, "RDG")["fix"]["take_back_less"] == 5 * M


def test_a_new_trade_exception_is_as_big_as_the_lower_number(after, pay):
    pay("9053", 20 * M, 25 * M, "partly, $5,000,000")
    (new,) = check(after("Goats", "9053", "Miners", "2029 second"), "RDG")["new_exceptions"]
    assert (new["amount"], new["sure"], new["expires"]) == (5 * M, True, "2028-04-12")


@pytest.mark.parametrize(
    ("later", "guaranteed", "says"),
    [
        (12 * M, "", "pay next season is guaranteed"),
        (12 * M, "not reported", "guaranteed"),
        ("", "yes", "is paid next"),
    ],
)
def test_not_knowing_next_seasons_pay_gives_cant_tell(after, pay, later, guaranteed, says):
    pay("9053", 12 * M, later, guaranteed)
    move = after()
    assert move["verdict"] == "can't tell"
    (doubt,) = [d for d in team(move, "RDG")["unclear"] if d["rule"] == "T20"]
    assert doubt["missing_fact"] and says in doubt["what"]


def test_not_knowing_next_seasons_pay_does_not_matter_if_none_of_it_is_guaranteed(after, pay):
    pay("9053", 12 * M, "", "no")
    move = after()
    assert check(move, "RDG")["sends"] == 0 and move["verdict"] == "not legal"


def test_a_missing_salary_this_season_is_still_missing(after, pay):
    pay("9053", "", 12 * M)
    move = after()
    assert (check(move, "RDG")["sends"], move["verdict"]) == (None, "can't tell")


# Next season's aprons (L1)


def l1(move, id_):
    return [d["what"] for d in team(move, id_)["unclear"] if d["rule"] == "L1"]


def test_the_bigger_matching_rule_brings_in_next_seasons_apron(after, pay):
    """$13,000,000 for $12,000,000 needs it, and the Goats' plain match doesn't."""
    pay("9053", 13 * M, 13 * M)
    move = after()
    assert (move["verdict"], check(move, "HCG")["way"], check(move, "RDG")["way"]) == ("can't tell", ["T1"], ["T2"])
    assert "first apron" in l1(move, "HCG")[0] and not l1(move, "RDG")
    assert team(move, "HCG")["locks"]["next_season"] and "L1" in move["rules"]


def test_combining_salaries_brings_in_next_seasons_second_apron(after, pay):
    pay("9054", 9 * M, 9 * M)
    pay("9004", 20 * M, 20 * M)
    pay("9050", 25 * M, None)  # so that the Goats are under both aprons
    move = after("Goats", "9053, 9054", "Gulls", "9004")
    assert (check(move, "RDG")["way"], check(move, "RDG")["locks_under"]) == (["T4"], SECOND)
    assert "second apron" in l1(move, "RDG")[0]


@pytest.mark.parametrize(
    ("expires", "lock"),
    [("2027-07-06", FIRST), ("2028-04-11", FIRST), ("2028-04-12", None)],
)
def test_a_trade_exception_from_before_the_season_ended_locks_a_team_under_the_first_apron(after, pay, expires, lock):
    """Table row F. One made after the season belongs to the next one, so it brings no lock yet."""
    pay("9053", 7 * M, 7 * M)
    old = "HCG,2026-27,trade,available,1200000,2027-07-06,none,Made by trading Ansel Rookwood,"
    old += '"Two reports differ by $200,000. This is the lower one"'
    new = f"HCG,2026-27,trade,available,7000000,{expires},none,Made by trading Ansel Rookwood,"
    move = after("Gulls", "2029 second", "Goats", "9053", edits=[("exceptions.csv", old, new), NOT_LOCKED])
    side = check(move, "HCG")
    assert (side["way"], side["locks_under"]) == (["T3"], lock)
    assert bool(l1(move, "HCG")) is bool(lock)


def test_a_team_locked_for_next_season_already_has_to_fit_whatever_the_trade_is(after):
    row = "RDG,2026-27,none,,,,made up\n"
    lock = "RDG,2027-28,second apron,T4,Combined two players in one trade,2027-04-12,made up\n"
    move = after(edits=[("hard_caps.csv", row, row + lock)])
    assert check(move, "RDG")["way"] == ["T2"]
    assert move["verdict"] == "can't tell" and "already locked" in l1(move, "RDG")[0] and not l1(move, "HCG")


def goats_combine(after, pay, *more, edits=()):
    pay("9054", 9 * M, 9 * M)
    pay("9004", 20 * M, 20 * M)
    pay("9050", 25 * M, None)  # so that the Goats are under both aprons
    return after("Goats", ", ".join(["9053", "9054", *more]), "Gulls", "9004", edits=edits)


def test_the_tighter_of_two_locks_is_the_one_it_has_to_fit_under(after, pay):
    """They are held under next season's first apron already, so combining's second-apron lock adds nothing."""
    row = "RDG,2026-27,none,,,,made up\n"
    lock = "RDG,2027-28,first apron,T1,Took back more in one trade,2027-04-12,made up\n"
    move = goats_combine(after, pay, edits=[("hard_caps.csv", row, row + lock)])
    (doubt,) = l1(move, "RDG")
    assert "still fits under next season's first apron" in doubt
    assert check(move, "RDG")["way"] == ["T4"] and team(move, "RDG")["locks"]["new"] is False


def test_sending_cash_already_brings_the_lock_that_combining_does(after, pay):
    side = team(goats_combine(after, pay, "$1,000,000"), "RDG")
    assert side["checks"][0]["way"] == ["T4"] and side["locks"]["new"] is False and side["cash_lock"]["next_season"]
    assert len([d for d in side["unclear"] if d["rule"] == "L1"]) == 1


def test_a_lock_it_may_need_names_l1_too(after, pay):
    """If $11,000,000 of Fairweather's pay is guaranteed, getting $12,000,000 back needs the bigger rule."""
    pay("9006", 12 * M, 12 * M, "not reported")
    move = after()
    assert move["verdict"] == "can't tell" and open_rules(move, "HCG") >= {"T20", "L1"}
    assert "depending on how the salaries match" in l1(move, "HCG")[0]


def test_a_way_without_a_lock_is_picked_even_for_a_team_locked_this_season(after, pay):
    """The Gulls are locked until June 30. Next season's lock would be new, so plain matching is better."""
    pay("9010", 7 * M, 7 * M)  # with the bigger rule he covers it alone, and leaves a bigger trade exception
    move = after("Gulls", "9006, 9010", "Goats", "9053")
    assert (check(move, "HCG")["way"], check(move, "HCG")["locks_under"]) == (["T2"], None)
    assert not l1(move, "HCG")


@pytest.mark.parametrize(("later", "open_"), [(3 * M, True), (9 * M, False)])
def test_who_is_on_the_minimum_goes_by_next_seasons_pay(after, pay, later, open_):
    """6(j)(4)(ii): only one minimum player among three or more combined for fewer. Two at $3,000,000 may be on it."""
    pay(
        "9050", 30 * M, None
    )  # so that the Goats end up between the aprons, and can combine but not use the bigger rule
    for player in ("9055", "9056"):
        pay(player, 9 * M, later)
    pay("9009", 18 * M if open_ else 30 * M, 40 * M)
    move = after("Goats", "9053, 9055, 9056", "Gulls", "9009")
    assert ("L3" in open_rules(move, "RDG")) is open_


# Teams that are still playing (T21)


def test_until_the_playoffs_are_filled_in_we_cant_tell(after):
    move = after(playoffs="")
    assert move["verdict"] == "can't tell"
    for id_, name in (("HCG", "Gulls"), ("RDG", "Goats")):
        (doubt,) = [d for d in team(move, id_)["unclear"] if d["rule"] == "T21"]
        assert doubt["missing_fact"] and f"whether the {name} are still in the playoffs" in doubt["what"]


def test_a_team_still_playing_cant_trade_its_playoff_roster(after, words):
    """Rule T21's example."""
    move = after(on=MAY, playoffs=playoffs(RDG="still in,,9053 9054"))
    assert move["verdict"] == "not legal"
    (held,) = [c for c in team(move, "RDG")["checks"] if c.get("rule") == "T21"]
    assert (held["player"], held["result"], held["first_day"]) == ("9053", "broken", None)
    assert move["first_day"] == {
        "day": None,
        "verdict": None,
        "because": [{"team": "RDG", "name": "Goats"}],
        "rule": "T21",
        "conditions": [],
    }
    said = words(*after.args)
    assert "NOT LEGAL: Abner Whitlock can't be traded while the Goats are still in the playoffs (rule T21)." in said
    assert "It has to wait until the Goats are knocked out, and nobody can say when that is (rule T21)." in said


def test_the_last_finals_game_is_a_longer_wait_than_a_playoff_roster(after):
    """The Gulls traded Whitlock away in July, so the Goats going out doesn't free him for them (rule L13)."""
    away = facts("9053", traded_away_by="HCG:2026-07-10")
    move = after(on=MAY, playoffs=playoffs(RDG="still in,,9053"), edits=[away])
    assert {"T21", "L13"} <= {c.get("rule") for one in move["teams"] for c in one["checks"] if c["result"] == "broken"}
    assert (move["first_day"]["day"], move["first_day"]["rule"]) == (None, "L13")


def test_an_expiring_deal_is_the_reason_that_no_day_will_do(after, pay):
    pay("9053", 12 * M, None)
    move = after(on=MAY, playoffs=playoffs(RDG="still in,,9053"))
    assert {c["rule"] for c in team(move, "RDG")["checks"] if c["about"] == "trade date"} == {"T10", "T21"}
    assert move["first_day"]["rule"] == "T10" and move["verdict"] == "not legal"


@pytest.mark.parametrize("row", ["missed,,", "out,2027-05-03,9053", "still in,,9054"])
def test_a_team_that_is_out_or_a_player_not_on_the_roster_is_free_to_trade(after, row):
    move = after(on=MAY, playoffs=playoffs(RDG=row))
    assert (move["verdict"], broken(move, "RDG")) == ("legal", set())


def test_a_team_still_playing_can_trade_picks_and_get_a_player(after):
    move = after("Gulls", "9006", "Goats", "2029 second", on=MAY, playoffs=playoffs(RDG="still in,,9053"))
    assert not [c for c in team(move, "RDG")["checks"] if c.get("rule") == "T21"]
    assert "T21" not in open_rules(move, "RDG") | open_rules(move, "HCG")


def test_a_playoff_roster_we_dont_have_gives_cant_tell(after):
    move = after(on=MAY, playoffs=playoffs(RDG="still in,,"))
    (doubt,) = [d for d in team(move, "RDG")["unclear"] if d["rule"] == "T21"]
    assert move["verdict"] == "can't tell" and "Abner Whitlock" in doubt["what"]


def test_on_a_later_day_than_the_data_a_team_may_be_out(after):
    move = after(as_of=MAY, on="2027-05-06", playoffs=playoffs(RDG="still in,,9053"))
    (doubt,) = [d for d in team(move, "RDG")["unclear"] if d["rule"] == "T21"]
    assert move["verdict"] == "can't tell" and "May 5, 2027" in doubt["what"]


# When a two-way deal ends (T10). The CBA stops a trade in "the last Season of the player's Contract", Article VII 8(c)

VANTERPOOL = ("Gulls", "2028 second", "Goats", "Lionel Vanterpool")  # he is on a two-way deal
ENDS_UNKNOWN = "9062,no,0,0,no,none,,none,no,none,none,,,,"  # his row in trade_facts.csv, up to the source


def ends(season):
    return ("trade_facts.csv", ENDS_UNKNOWN, ENDS_UNKNOWN[:-1] + season + ",")


@pytest.mark.parametrize("day", [DAY_AFTER, "2027-06-30"])
def test_a_two_way_player_whose_deal_ends_this_season_cant_be_traded(after, words, day):
    move = after(*VANTERPOOL, on=day, edits=[ends("2026-27")])
    assert move["verdict"] == "not legal" and "T10" in move["rules"]
    (broken_,) = [c for c in team(move, "RDG")["checks"] if c["result"] == "broken"]
    assert (broken_["rule"], broken_["player"], broken_["first_day"]) == ("T10", "9062", None)
    assert move["first_day"]["because"] == [{"player": "9062", "name": "Lionel Vanterpool", "can_use_option": False}]
    said = words(*after.args)
    assert (
        "Lionel Vanterpool's deal ends this season or could" in said
        and "T10 Trade deadline (trade date, not fully confirmed) https:" in said
    )


@pytest.mark.parametrize("row", ["missed,,", "still in,,9053", "still in,,", ""])
def test_one_whose_deal_also_covers_next_season_can_even_by_a_playoff_team(after, row):
    """The by-laws keep two-way players off the playoff roster, so rule T21 doesn't hold him either."""
    move = after(*VANTERPOOL, on=MAY, playoffs=playoffs(RDG=row), edits=[ends("2027-28")])
    assert move["verdict"] == "legal"


@pytest.mark.parametrize("row", ["still in,,9053", "still in,,", ""])
def test_not_knowing_when_his_deal_ends_is_cant_tell(after, row):
    move = after(*VANTERPOOL, on=MAY, playoffs=playoffs(RDG=row))
    open_ = {d["rule"]: d for d in team(move, "RDG")["unclear"]}
    assert move["verdict"] == "can't tell" and "Lionel Vanterpool's two-way deal ends" in open_["T10"]["what"]
    assert open_["T10"]["missing_fact"] and "T21" not in open_


@pytest.mark.parametrize("day", [DAY_AFTER, "2027-06-30"])
def test_one_source_saying_his_deal_ends_this_season_is_likely_not_legal(after, words, day):
    move = after(*VANTERPOOL, on=day, edits=[ends('"2026-27, only BALLDONTLIE"')])
    assert move["verdict"] == "likely not legal" and "T10" in move["rules"]
    (broken_,) = [c for c in team(move, "RDG")["checks"] if "broken" in c["result"]]
    assert (broken_["rule"], broken_["result"], broken_["first_day"]) == ("T10", "likely broken", None)
    assert [(fact["rule"], fact["figure"]["source"]) for fact in broken_["rests_on"]] == [("T10", "BALLDONTLIE")]
    assert move["first_day"]["because"] == [{"player": "9062", "name": "Lionel Vanterpool", "can_use_option": False}]
    said = words(*after.args)
    assert "LIKELY NOT LEGAL: Lionel Vanterpool's deal ends this season" in said and "only from BALLDONTLIE" in said
    assert "It likely can't happen this season" in said and "NOT LEGAL: L" not in said.replace("LIKELY NOT LEGAL", "")


def test_one_source_doesnt_soften_a_trade_that_is_out_anyway(after, pay):
    """Fairweather's own deal ends this season, which is confirmed."""
    pay("9006", 12 * M, None)
    move = after("Gulls", "9006", "Goats", "9062", on=MAY, edits=[ends('"2026-27, only BALLDONTLIE"')])
    assert move["verdict"] == "not legal"


@pytest.mark.parametrize("sent", ["9062, 9053", "9053, 9062"])
def test_one_source_only_makes_his_own_line_likely(after, pay, sent):
    """Whitlock's deal ends this season too, and that is confirmed."""
    pay("9053", 12 * M, None)
    move = after("Gulls", "9006", "Goats", sent, on=MAY, edits=[ends('"2026-27, only BALLDONTLIE"')])
    found = {
        c["player"]: (c["result"], len(c["rests_on"])) for c in team(move, "RDG")["checks"] if c.get("rule") == "T10"
    }
    assert found == {"9062": ("likely broken", 1), "9053": ("broken", 0)}
    assert "likely" not in move["first_day"]


def test_a_wait_past_the_deadline_doesnt_make_one_source_sure(after, words):
    """He has to wait until February 20. Only one source says that his deal ends this season."""
    waits = '9062,no,0,0,no,2027-02-20,T11,none,no,none,none,,,"2026-27, only BALLDONTLIE",'
    move = after(*VANTERPOOL, on="2027-02-01", playoffs="", edits=[("trade_facts.csv", ENDS_UNKNOWN, waits)])
    assert move["verdict"] == "not legal" and move["first_day"]["likely"]
    assert "It likely can't happen this season, because Lionel Vanterpool's" in words(*after.args)


def test_one_source_saying_his_deal_covers_next_season_is_likely_legal(after, words):
    move = after(*VANTERPOOL, on=MAY, edits=[ends('"2027-28, only BALLDONTLIE"')])
    assert move["verdict"] == "likely legal"
    assert [fact["figure"]["source"] for fact in team(move, "RDG")["rests_on"]] == ["BALLDONTLIE"]
    assert "that Lionel Vanterpool's two-way deal ends with the 2027-28 season" in words(*after.args)


@pytest.mark.parametrize("season", ["", "2026-27", "2027-28", '"2026-27, only BALLDONTLIE"'])
def test_before_the_deadline_it_doesnt_matter_when_his_deal_ends(after, season):
    move = after(*VANTERPOOL, on="2027-02-11", playoffs="", edits=[ends(season)])
    assert move["verdict"] == "legal"


@pytest.mark.parametrize(
    ("row", "result"),
    [("missed,,", "pass"), ("out,2027-05-03,9001", "pass"), ("still in,,9001", "waive first"), ("", "unclear")],
)
def test_the_roster_limit_goes_up_once_a_team_is_out(after, pay, row, result):
    pay("9055", 4 * M, 4 * M)
    move = after("Gulls", "9006", "Goats", "9053, 9055", on=MAY, playoffs=playoffs(HCG=row))
    assert check(move, "HCG", "roster")["result"] == result


def test_a_team_was_still_in_on_the_day_it_was_checked_not_whenever_the_data_moves_on(after):
    """Someone else's move brings the data to May 8. Nobody has looked at the Goats since May 5."""
    move = after(as_of="2027-05-08", on="2027-05-08", playoffs=playoffs(RDG="still in,,9053"))
    (doubt,) = [d for d in team(move, "RDG")["unclear"] if d["rule"] == "T21"]
    assert move["verdict"] == "can't tell" and "May 5, 2027" in doubt["what"]


def test_a_team_still_playing_can_waive_a_player_from_its_playoff_roster(after):
    waived = ("salaries.csv", "2026-27,9054,active", "2026-27,9054,waived")
    assert after(on=MAY, playoffs=playoffs(RDG="still in,,9054"), edits=[waived])["verdict"] == "legal"


# In words


def test_why_a_player_counts_differently_in_words(after, pay, words):
    pay("9053", 20 * M, 25 * M, "partly, $5,000,000")
    after()
    said = words(*after.args)
    assert (
        "Abner Whitlock counts as $5,000,000 for the team sending him, not $20,000,000, because that is all "
        "of his pay next season that is guaranteed (rule T20)." in said
    )
    assert "Abner Whitlock counts at his full $20,000,000 here, not the $5,000,000 he counts as for the Goats" in said
    assert "It sends $5,000,000 and takes back $12,000,000." in said
    assert "or add a player who counts as $" in said


def test_a_bonus_in_the_lower_number_in_words(after, pay, words, league):
    pay("9053", 10 * M, 12 * M, "no")
    path = league.folder / "bonuses.csv"
    path.write_text(path.read_text() + f"9053,2027-28,{M},yes,yes,none,yes,Plays 60 games,made up\n")
    after()
    said = words(*after.args)
    assert "the guaranteed part of his pay next season plus $1,000,000 in bonuses he is expected to earn (rule" in said


def test_another_way_to_match_says_its_lock_lasts_too(after, pay, words):
    pay("9010", 7 * M, 7 * M)
    after("Gulls", "9006, 9010", "Goats", "9053")
    said = words(*after.args, "--all-ways")
    assert "(rule T1). It locks the team under the first apron for the rest of this season and all of the next" in said


def test_a_lock_that_reaches_into_next_season_in_words(after, pay, words):
    pay("9053", 13 * M, 13 * M)
    after()
    said = words(*after.args)
    assert (
        "locks the team under the first apron for the rest of this season and all of the next (rules M4 and L1)" in said
    )
    assert "Not checked yet: whether it fits under next season's first apron too" in said


# The file


@pytest.mark.parametrize(
    ("rows", "says"),
    [
        ("RDG,2026-27,alive,,,,made up", "status is 'alive'"),
        ("RDG,2026-27,out,,,,made up", "out_on is ''"),
        ("RDG,2026-27,out,2027-05-06,,,made up", "out_on is after the data's own date"),
        ("RDG,2026-27,out,2027-04-11,,,made up", "out_on has to be after the regular season"),
        ("RDG,2026-27,out,2027-05-01,2027-05-01,,made up", "checked_on has to be empty"),
        ("RDG,2026-27,still in,2027-05-01,2027-05-05,,made up", "out_on has to be empty"),
        ("RDG,2026-27,still in,,,,made up", "checked_on is ''"),
        ("RDG,2026-27,still in,,2027-05-06,,made up", "checked_on is after the data's own date"),
        ("RDG,2026-27,missed,,,9053,made up", "roster has to be empty"),
        ("RDG,2026-27,still in,,2027-05-05,9999,made up", "9999"),
        ("RDG,2026-27,still in,,2027-05-05,9062,made up", "two-way"),
        ("RDG,2026-27,still in,,2027-05-05,9001,made up", "9001"),
        ("RDG,2026-27,still in,,2027-05-05," + " ".join(map(str, range(9048, 9064))) + ",made up", "at most 15"),
        ("RDG,2026-27,missed,,,,made up\nRDG,2026-27,out,2027-05-01,,,made up", "already on line 2"),
        ("RDG,2026-27,missed,,,,", "source is empty"),
    ],
)
def test_a_wrong_line_in_the_postseason_file_is_named(words, league, rows, says):
    folder = league("league.json", "2026-12-26", MAY)
    (folder / "postseason.csv").write_text(f"team,season,status,out_on,checked_on,roster,source\n{rows}\n")
    said = words("sheet", "Goats", "--data", folder, code=1)
    assert "postseason.csv line" in said and says in said


def test_the_cap_sheet_says_that_an_older_trade_exception_now_brings_a_lock(ask, league):
    sides = ("trade", "Gulls", "2029 second", "Goats", "2030 second", "--data", league.folder)
    for day, lock in ((LAST_DAY, None), (DAY_AFTER, FIRST)):
        listed = ask(*sides, "--on", day)["cap_sheets"][0]["exceptions"]["list"]
        assert [e["locks_under"] for e in listed if e["exception"] == "trade"] == [lock]
