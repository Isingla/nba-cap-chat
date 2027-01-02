"""The July freeze on trades, rule L17, asked through the command line.

The days come from the CBA (Article I (mm)) and the by-laws (4.01(a)(ii)): no trade from July 1 until noon ET on July 6.
"""

import pytest
from conftest import NO_CASH_YET
from test_trade import SWAP, broken, facts

from nba_cap.facts import figures

CIRCLE = ("Gulls", "9006 to Goats", "Goats", "9053 to Herons", "Herons", "9067 to Gulls")


@pytest.fixture
def summer(ask, league):
    """Check a trade in the made-up league as if its rosters were from July 1, 2026."""
    league("league.json", "2026-12-26", "2026-07-01")
    for day in ("2026-12-15", "2026-07-06", "2026-07-10", "2026-07-08"):
        league("hard_caps.csv", day, "2026-07-01")
    for edit in NO_CASH_YET:
        league(*edit)

    def run(*sides, on="2026-07-01", edits=()):
        for edit in edits:
            league(*edit)
        (move,) = ask("trade", *sides, "--on", on, "--data", league.folder)["moves"]
        return move

    return run


NO_TEAM = {"team": None, "amount": None, "others": []}


@pytest.mark.parametrize("day", ["2026-07-01", "2026-07-05"])
@pytest.mark.parametrize("sides", [SWAP, CIRCLE], ids=["two teams", "three teams"])
def test_no_trade_can_be_completed_in_the_july_freeze(summer, sides, day):
    move = summer(*sides, on=day)
    assert move["verdict"] == "not legal"
    assert [(c["rule"], c["result"], c["first_day"]) for c in move["checks"]] == [("L17", "broken", "2026-07-06")]
    assert (move["first_day"]["day"], move["first_day"]["verdict"]) == ("2026-07-06", "legal")
    assert move["unclear"] == [] and "L17" in move["rules"]
    assert move["reason"] == {"text": "Nobody can make a trade until July 6", "rule": "L17", **NO_TEAM}


def test_july_6_is_checked_like_any_other_day_but_only_after_noon(summer, ask, words, league):
    move = summer(*SWAP, on="2026-07-06")
    assert (move["verdict"], move["checks"], move["unclear"]) == ("legal", [], [])
    assert [note["rule"] for note in move["notes"]] == ["L17"]
    assert "L17" in move["rules"] and "T18" not in move["rules"]
    said = words("trade", *SWAP, "--on", "2026-07-06", "--data", league.folder)
    assert "has to be after noon ET (rule L17)" in said
    assert "L17 July freeze on trades (trade date) https://" in said
    assert {"L17", "T18", "T19"} <= set(summer(*CIRCLE, on="2026-07-06")["rules"])


@pytest.mark.parametrize("day", ["2026-07-07", "2027-06-30"])
def test_no_other_day_mentions_the_freeze(summer, day):
    """June 30 comes just before the next freeze."""
    move = summer(*SWAP, on=day)
    assert "L17" not in move["rules"] and move["checks"] == move["notes"] == []


@pytest.mark.parametrize(
    "sides",
    [("Gulls", "2029 first", "Goats", "2029 second"), ("Foxes", "draft rights to Ivo Santangelo", "Gulls", "nothing")],
    ids=["picks", "draft rights"],
)
def test_picks_and_draft_rights_wait_too(summer, sides):
    move = summer(*sides, on="2026-07-05")
    assert (move["verdict"], [c["rule"] for c in move["checks"]]) == ("not legal", ["L17"])


def test_the_first_day_is_one_when_every_wait_is_over(summer):
    """Someone signed on July 1 waits until December 15 (rule T11)."""
    move = summer(*SWAP, edits=[facts("9053", tradeable_from="2026-12-15", wait_rule="T11")])
    assert {"L17", "T11"} <= set(move["rules"]) and broken(move, "RDG") == {"trade date"}
    assert (move["first_day"]["day"], move["first_day"]["verdict"]) == ("2026-12-15", "legal")


def test_a_trade_that_breaks_a_money_rule_too_names_both(summer, words, league):
    """The Goats can't take $15,000,000 for $13,000,000 on any day."""
    move = summer("Gulls", "9005", "Goats", "9053")
    assert [c["rule"] for c in move["checks"]] == ["L17"] and "salary matching" in broken(move, "RDG")
    assert (move["first_day"]["day"], move["first_day"]["verdict"]) == ("2026-07-06", "not legal")
    said = words("trade", "Gulls", "9005", "Goats", "9053", "--data", league.folder)
    assert "NOT LEGAL: teams can't complete a trade until noon ET on July 6, 2026 (rule L17)." in said
    assert "The dates allow it from July 6, 2026, but it still wouldn't be legal then." in said


@pytest.mark.parametrize(("day", "open_"), [("2026-07-03", {"L17"}), ("2026-12-26", set())])
def test_a_season_without_the_date_is_cant_tell_until_its_games_start(summer, monkeypatch, day, open_):
    monkeypatch.delitem(figures("2026-27"), "moratorium_ends")
    move = summer(*SWAP, on=day)
    assert (move["verdict"], {d["rule"] for d in move["unclear"]}) == ("can't tell" if open_ else "legal", open_)
    assert all(d["missing_fact"] and "July freeze" in d["what"] for d in move["unclear"])
