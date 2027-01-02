"""Getting back a player the team bought out or stretched (rule L9).

The days come from the CBA's own text, VII 7(d)(5) and 7(d)(6)(iii)(B). A buyout: the later of a year after the deal
ended or the July 1 after its last season. A stretch: that July 1, for a trade too.
"""

from datetime import date

import pytest

from nba_cap import facts

NEITHER = "9061,2026-09-01,no,no,2026-27,,made up\n"
JAKE = "Jake Fischer, through Hoops Rumors"


def let_go(*rows):
    """Quimby is a free agent from December 28, and Whitlock plays for the Goats."""
    return ("let_go.csv", f"RDG,{NEITHER}", f"RDG,{NEITHER}" + "".join(f"{row}\n" for row in rows))


def owed(player="9104", team="HCG"):
    was = "RDG,2026-27,9061,waived,1500000,0,0,,,,,made up\n"
    return ("salaries.csv", was, was + f"{team},2026-27,{player},waived,1000000,0,0,,,,,made up\n")


@pytest.fixture
def move(ask, league):
    def run(*typed, edits=()):
        for edit in edits:
            league(*edit)
        (answer,) = ask(*typed, "--data", league.folder)["moves"]
        return answer

    return run


@pytest.fixture
def on_july_1(monkeypatch, league):
    """The same league a season later, on July 1, 2027. We don't have the cap figures for 2027-28, so it uses this
    season's with every day a year later."""

    def later(value):
        try:
            day = date.fromisoformat(value)
        except (TypeError, ValueError):
            return value
        return day.replace(year=day.year + 1).isoformat()

    known = facts._figures()
    more = {name: later(value) for name, value in known["2026-27"].items()}
    monkeypatch.setattr(facts, "_figures", lambda: known | {"2027-28": more})

    def run():
        for file in ("salaries.csv", "exceptions.csv", "holds.csv", "bonuses.csv"):
            path = league.folder / file
            kept = [row for row in path.read_text().splitlines(keepends=True) if "2027-28" not in row]
            path.write_text("".join(kept).replace("2026-27", "2027-28"))
        for file in ("hard_caps.csv", "on_waivers.csv", "postseason.csv"):
            path = league.folder / file
            path.write_text(path.read_text().splitlines(keepends=True)[0])
        league("league.json", "2026-12-26", "2027-07-01")

    return run


CLAIM = "claim", "Gulls", "Quimby"
SIGN = "sign", "Gulls", "Quimby", "minimum", "1"
TRADE = "trade", "Gulls", "Fairweather", "Goats", "9053"
BOUGHT_OUT = "HCG,9104,2026-01-20,no,yes,2025-26,{},made up"


def checks(answer):
    every = [*answer["checks"], *(check for team in answer["teams"] for check in team["checks"])]
    return [(c["why"], c["result"], c["first_day"]) for c in every if c.get("rule") == "L9"]


def doubts(answer):
    every = [*answer["unclear"], *(doubt for team in answer["teams"] for doubt in team["unclear"])]
    return [doubt["what"] for doubt in every if doubt["rule"] == "L9"]


def test_a_team_cannot_sign_a_player_it_bought_out_for_a_year(move):
    answer = move(*SIGN, "--on", "2027-01-19", edits=[let_go(BOUGHT_OUT.format(""))])
    assert answer["verdict"] == "not legal"
    assert checks(answer) == [("bought him out", "broken", "2027-01-20")]
    assert answer["first_day"]["day"] == "2027-01-20"
    assert answer["first_day"]["verdict"] in ("legal", "likely legal")
    assert "L9" in answer["rules"]


@pytest.mark.parametrize(
    ("row", "day"),
    [
        (BOUGHT_OUT.format(""), "2027-01-20"),  # a year after his deal ended
        ("HCG,9104,2026-01-20,yes,no,2025-26,,made up", "2026-12-28"),  # stretched only, and that deal is over
        ("HCG,9104,2025-12-28,no,yes,2025-26,,made up", "2026-12-28"),
        ("HCG,9104,2026-01-20,no,no,,,made up", "2026-12-28"),  # neither
        ("RDG,9104,2026-10-20,no,yes,2026-27,,made up", "2026-12-28"),  # another team did
    ],
)
def test_on_the_first_day_it_can_nothing_stops_it(move, row, day):
    answer = move(*SIGN, "--on", day, edits=[let_go(row), owed(team=row[:3])])
    assert answer["verdict"] in ("legal", "likely legal")
    assert not checks(answer) and not doubts(answer) and "L9" not in answer["rules"]
    assert "L9" not in [part["rule"] for part in answer["not_counted_yet"]]


@pytest.mark.parametrize(
    ("row", "why", "first"),
    [
        ("HCG,9104,2025-08-31,yes,no,2026-27,,made up", "stretched him", "2027-07-01"),
        # A year on is before the July 1 after his deal's last season
        ("HCG,9104,2026-01-20,no,yes,2026-27,,made up", "bought him out", "2027-07-01"),
        # Both, on a deal that ended in 2027: the year comes later than that July 1
        ("HCG,9104,2026-10-10,yes,yes,2026-27,,made up", "bought him out", "2027-10-10"),
        ("HCG,9104,2025-08-31,yes,yes,2027-28,,made up", "stretched him", "2028-07-01"),
    ],
)
def test_the_later_of_the_days_counts(move, on_july_1, row, why, first):
    answer = move(*SIGN, "--on", "2027-06-30", edits=[let_go(row)])
    assert (answer["verdict"], checks(answer)) == ("not legal", [(why, "broken", first)])
    on_july_1()
    assert checks(move(*SIGN)) == ([] if first == "2027-07-01" else [(why, "broken", first)])


def test_a_team_cannot_claim_a_player_it_let_go(move):
    answer = move(*CLAIM, edits=[let_go(BOUGHT_OUT.format(""))])
    assert (answer["verdict"], checks(answer)) == ("not legal", [("bought him out", "broken", "2027-01-20")])
    assert answer["after"] is None


WHITLOCK = "HCG,9053,2026-08-31,{},2026-27,{},made up"


def test_a_stretch_stops_a_trade_too(move):
    answer = move(*TRADE, edits=[let_go(WHITLOCK.format("yes,no", ""))])
    assert (answer["verdict"], checks(answer)) == ("not legal", [("stretched him", "broken", "2027-07-01")])
    assert "L9" in answer["rules"]


def test_after_a_stretch_the_first_day_for_a_trade_is_july_1(move, on_july_1):
    row = WHITLOCK.format("yes,no", "")
    assert checks(move(*TRADE, "--on", "2027-06-30", edits=[let_go(row)]))
    on_july_1()
    answer = move(*TRADE)
    assert answer["teams"] and not checks(answer) and not doubts(answer)


@pytest.mark.parametrize("ways", ["no,yes", ",yes"])
def test_a_buyout_alone_does_not_stop_a_trade(move, ways):
    """The CBA only names signing him and claiming him (VII 7(d)(5))."""
    answer = move(*TRADE, edits=[let_go(WHITLOCK.format(ways, ""))])
    assert not checks(answer) and bool(doubts(answer)) == ways.startswith(",")


@pytest.mark.parametrize("typed", [CLAIM, (*SIGN, "--on", "2026-12-28")])
def test_a_fact_from_one_source_is_only_likely(move, words, league, typed):
    answer = move(*typed, edits=[let_go(BOUGHT_OUT.format(f'"{JAKE}"'))])
    assert (answer["verdict"], checks(answer)) == (
        "likely not legal",
        [("bought him out", "likely broken", "2027-01-20")],
    )
    (fact,) = answer["rests_on"]
    assert (fact["rule"], fact["figure"]["source"]) == ("L9", JAKE)
    said = words(*typed, "--data", league.folder)
    assert "LIKELY NOT LEGAL: the Gulls bought Fergus Quimby out" in said
    assert "They can't sign or claim him before January 20, 2027 (rule L9)" in said
    assert f"That is only from {JAKE}" in said
    assert ": the team has no" not in said


def test_a_trade_that_rests_on_one_source_is_only_likely(move, words, league):
    answer = move(*TRADE, edits=[let_go(WHITLOCK.format("yes,no", f'"{JAKE}"'))])
    assert (answer["verdict"], checks(answer)) == (
        "likely not legal",
        [("stretched him", "likely broken", "2027-07-01")],
    )
    said = words(*TRADE, "--data", league.folder)
    assert "LIKELY NOT LEGAL: the Gulls stretched what they owe Abner Whitlock" in said
    assert "They can't trade for him before July 1, 2027 (rule L9)" in said and f"only from {JAKE}" in said


def test_one_source_cannot_hide_that_the_team_cannot_pay_him(move):
    row = BOUGHT_OUT.format("Someone")
    typed = ("sign", "Gulls", "Quimby", "30,000,000", "1", "--on", "2026-12-28")
    assert move(*typed, edits=[let_go(row)])["verdict"] == "not legal"


def test_a_confirmed_ban_comes_before_a_longer_one_from_one_source(move):
    answer = move(*CLAIM, edits=[let_go(BOUGHT_OUT.format(""), "HCG,9104,2026-10-01,yes,no,2027-28,Someone,made up")])
    assert (answer["verdict"], checks(answer)[0][2]) == ("not legal", "2027-01-20")


@pytest.mark.parametrize("typed", [CLAIM, (*SIGN, "--on", "2026-12-28")])
@pytest.mark.parametrize(
    "edits",
    [
        [owed()],  # they still pay him, and no row says how he left
        [let_go("HCG,9104,2026-10-01,,,2026-27,,made up")],
        [let_go("HCG,9104,2026-10-01,no,,2026-27,,made up")],
        [let_go("HCG,9104,2026-10-01,,no,,,made up")],
        [let_go("HCG,9104,2026-10-01,yes,no,,,made up")],  # stretched, and nobody knows until when
        [let_go("HCG,9104,2025-10-01,no,yes,,,made up")],  # the year is over, and the July 1 could still be to come
    ],
)
def test_what_we_do_not_know_is_never_legal(move, typed, edits):
    answer = move(*typed, edits=edits)
    assert (answer["verdict"], len(doubts(answer)), checks(answer)) == ("can't tell", 1, [])


def test_a_trade_for_a_player_nobody_knows_about_is_unclear(move):
    answer = move(*TRADE, edits=[owed("9053")])
    assert (answer["verdict"], len(doubts(answer))) == ("can't tell", 1)


def test_without_the_deals_last_season_a_buyout_still_lasts_a_year(move, words, league):
    answer = move(*SIGN, "--on", "2026-12-28", edits=[let_go("HCG,9104,2026-01-20,no,yes,,,made up")])
    assert (answer["verdict"], checks(answer)[0][2]) == ("not legal", "2027-01-20")
    assert (answer["first_day"]["day"], answer["first_day"]["verdict"]) == ("2027-01-20", "can't tell")
    assert "before January 20, 2027, and maybe later" in words(*SIGN, "--on", "2026-12-28", "--data", league.folder)


def test_a_player_who_would_be_waived_now_was_neither(move):
    answer = move("claim", "Gulls", "Greywater")
    assert not doubts(answer) and not checks(answer)


UNUSED = "2026-27, an unused option"


@pytest.mark.parametrize(
    ("row", "typed", "what"),
    [
        # The one thing nobody has said is if they stretched him, and a buyout alone doesn't stop a trade
        (WHITLOCK.format(",yes", ""), TRADE, "whether the Gulls stretched what they owe Abner Whitlock."),
        ("HCG,9104,2026-01-20,yes,,2025-26,,made up", CLAIM, "whether the Gulls bought Fergus Quimby out."),
        # The day is open, and that he was stretched rests on one reporter
        (f"HCG,9104,2026-10-01,yes,no,,{JAKE.replace(',', '')},made up", CLAIM, f"going by {JAKE.replace(',', '')}"),
    ],
)
def test_a_doubt_says_what_is_open(move, row, typed, what):
    answer = move(*typed, edits=[let_go(row)])
    (said,) = doubts(answer)
    assert answer["verdict"] == "can't tell" and what in said


def test_a_stretch_counts_an_option_nobody_used_because_the_cba_says_so(move, words, league):
    """ "including, for clarity, any Option Year" (VII 7(d)(6)(iii)(B)), and I 1(tt) makes that any option."""
    row = f'HCG,9104,2025-08-31,yes,no,"{UNUSED}",,made up'
    answer = move(*CLAIM, edits=[let_go(row)])
    assert (answer["verdict"], checks(answer)) == (
        "not legal",
        [("stretched him", "broken", "2027-07-01")],
    )
    assert [point["id"] for point in answer["by_the_cba"]] == ["L9-unused-option"]
    said = words(*CLAIM, "--data", league.folder)
    assert "The CBA itself settles this: an option year counts as the last season of a stretched deal" in said
    assert "(rule L9, CBA Article VII 7(d)(6)(iii)(B)" in said


def test_a_stretch_one_reporter_says_stays_likely_though_the_cba_settles_the_rule(move):
    row = f'HCG,9104,2025-08-31,yes,no,"{UNUSED}",Someone,made up'
    answer = move(*CLAIM, edits=[let_go(row)])
    assert (answer["verdict"], checks(answer)) == (
        "likely not legal",
        [("stretched him", "likely broken", "2027-07-01")],
    )
    assert [fact["rule"] for fact in answer["rests_on"]] == ["L9"]


def test_an_unused_option_counts_while_the_deal_would_run_anyway(move):
    row = 'HCG,9104,2026-10-01,yes,no,"2027-28, an unused option",,made up'
    answer = move(*CLAIM, edits=[let_go(row)])
    assert (answer["verdict"], checks(answer)) == ("not legal", [("stretched him", "broken", "2028-07-01")])
    assert [point["id"] for point in answer["by_the_cba"]] == ["L9-unused-option"]


@pytest.mark.parametrize(
    ("ended", "verdict", "first"),
    [("2026-01-20", "not legal", "2027-01-20"), ("2025-10-01", "can't tell", None)],
)
def test_a_buyout_with_an_unused_option_lasts_a_year_and_then_nobody_knows(move, ended, verdict, first):
    """The CBA doesn't say if the option year counts there (VII 7(d)(5))."""
    answer = move(*CLAIM, edits=[let_go(f'HCG,9104,{ended},no,yes,"{UNUSED}",,made up')])
    assert (answer["verdict"], [day for *_, day in checks(answer)]) == (verdict, [first] if first else [])
    assert len(doubts(answer)) == (first is None)


@pytest.mark.parametrize("how", ["no,yes", "no,"])
def test_a_trade_for_a_player_it_bought_out_is_likely_legal(move, words, league, how):
    """The CBA only names signing and claiming him (VII 7(d)(5)). It also matters while nobody has said if they did."""
    answer = move(*TRADE, edits=[let_go(WHITLOCK.format(how, ""))])
    assert answer["verdict"] == "likely legal" and "L9" in answer["rules"]
    (fact,) = [fact for team in answer["teams"] for fact in team["rests_on"]]
    assert fact["both_sides"]["for"] and fact["both_sides"]["against"]
    said = words(*TRADE, "--data", league.folder)
    assert "bought him out" in said and "  Against: The CBA never says that a trade is fine" in said


@pytest.mark.parametrize(
    ("ours", "his", "said"),
    [("9004", "9049", "Likely no day this season would do"), ("9005", "9053", "It likely can't happen this season")],
)
def test_a_day_that_rests_on_one_source_stays_likely_when_the_money_fails(move, words, league, ours, his, said):
    """A trade that isn't legal for another reason still can't say for sure that no day would do."""
    typed = ("trade", "Gulls", ours, "Goats", his)
    answer = move(*typed, edits=[let_go(f"HCG,{his},2026-08-31,yes,no,2026-27,Someone,made up")])
    assert (answer["verdict"], checks(answer)[0][1]) == ("not legal", "likely broken")
    assert said in words(*typed, "--data", league.folder)


def test_a_deal_can_end_just_after_its_last_season(move):
    """Waived on June 30, he clears waivers on July 2."""
    answer = move(*SIGN, "--on", "2026-12-28", edits=[let_go("HCG,9104,2026-07-02,no,yes,2025-26,,made up")])
    assert checks(answer) == [("bought him out", "broken", "2027-07-02")]
