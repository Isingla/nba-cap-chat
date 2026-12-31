"""Rule L13: a team can't trade for a player it traded away, asked through the command line.

The days come from by-law 4.05(b) and the by-laws' own meaning of a season, which ends at the end of the day of the last
playoff game. Last season's was June 13, 2026.
"""

import pytest
from test_trade import SWAP, facts

from nba_cap.facts import figures

WHITLOCK = "9053"  # the Goats have him, and SWAP sends him to the Gulls
CIRCLE = ("Goats", "9053 to Gulls", "Gulls", "9006 to Herons", "Herons", "9067 to Goats")


def away(*teams):
    return facts(WHITLOCK, traded_away_by=" ".join(teams))


def ban(move):
    return [c for team in move["teams"] for c in team["checks"] if c.get("rule") == "L13"]


def signed_on(player, team, pay):
    """Give him another season, so the end of his deal doesn't stop a trade after the deadline (rule T10)."""
    row = f"{team},2026-27,{player},active,{pay},0,0,,yes,,,made up\n"
    return ("salaries.csv", row, row + row.replace("2026-27", "2027-28"))


LONGER = [signed_on("9053", "RDG", 13_000_000), signed_on("9006", "HCG", 12_000_000)]


@pytest.fixture
def finals_ended(monkeypatch):
    """Fill in the day of this season's last Finals game, which nobody knows yet."""

    def fill(day):
        monkeypatch.setitem(figures("2026-27"), "finals_ended", day)

    return fill


@pytest.mark.parametrize("sides", [SWAP, CIRCLE], ids=["two teams", "three teams"])
@pytest.mark.parametrize("teams", [["HCG:2026-07-10"], ["HCG:2026-07-10", "LKF:2026-09-01"], ["HCG:2026-06-14"]])
def test_a_team_cannot_trade_for_a_player_it_traded_away(trade, sides, teams):
    """From any team that has him now, and a trade after the last Finals game but before July 1 counts too."""
    move = trade(*sides, edits=[away(*teams)])
    assert move["verdict"] == "not legal" and not any(team["unclear"] for team in move["teams"])
    (check,) = ban(move)
    assert (check["result"], check["name"], check["by"], check["first_day"]) == (
        "broken",
        "Abner Whitlock",
        "Gulls",
        None,
    )
    assert check["traded_on"] == teams[0].split(":")[1] and "L13" in move["rules"]


def test_the_answer_says_when_and_until_when(words, league):
    for edit in (away("HCG:2026-07-10"), *LONGER):
        league(*edit)
    said = words("trade", *SWAP, "--data", league.folder)
    assert "NOT LEGAL: The Gulls traded Abner Whitlock away on July 10, 2026." in said
    assert "They can't get him back until the day after the season's last Finals game (rule L13)." in said
    assert (
        "It can't happen before the day after the season's last Finals game, which isn't known yet (rule L13)." in said
    )
    assert "L13 Getting a player back (trade, not fully confirmed) https://cms.nba.com/" in said


def test_old_data_without_the_day_is_still_not_legal(trade, words, league):
    assert trade(*SWAP, edits=[away("HCG")])["verdict"] == "not legal"
    assert "The Gulls traded Abner Whitlock away earlier this season." in words("trade", *SWAP, "--data", league.folder)


@pytest.mark.parametrize("teams", [["LKF:2026-07-10"], ["HCG:2026-06-13"], ["HCG:2026-02-03"]])
def test_another_team_or_a_trade_from_last_season_stops_nothing(trade, teams):
    move = trade(*SWAP, edits=[away(*teams)])
    assert (move["verdict"], ban(move)) == ("legal", [])


@pytest.mark.parametrize(
    ("team", "says", "source"),
    [
        ("HCG:2026-07-10:waived", "a team he went to later waived him", "Hoops Rumors and cbaguide"),
        ("HCG:2026-06-24:rights", "traded his draft rights, before he signed", "Hoops Rumors"),
    ],
)
def test_what_the_by_law_does_not_say_clearly_is_likely_legal(trade, words, league, team, says, source):
    move = trade(*SWAP, edits=[away(team)])
    assert (move["verdict"], ban(move)) == ("likely legal", [])
    ((fact,),) = [team["rests_on"] for team in move["teams"] if team["rests_on"]]
    assert fact["rule"] == "L13" and says in fact["what"] and fact["figure"]["source"].startswith(source)
    assert "L13" in move["rules"]
    said = words("trade", *SWAP, "--data", league.folder)
    assert says in said and "https://www.hoopsrumors.com/2020/01/" in said


def test_only_the_team_that_traded_him_needs_that(trade):
    move = trade("Goats", "9053 to Herons", "Herons", "9067 to Goats", edits=[away("HCG:2026-07-10:waived")])
    assert (move["verdict"], [team["rests_on"] for team in move["teams"]]) == ("legal", [[], []])


@pytest.mark.parametrize(
    ("day", "verdict"),
    [("2027-02-11", "broken"), ("2027-05-31", "broken"), ("2027-06-01", "open"), ("2027-06-30", "open")],
)
def test_in_june_we_cannot_tell_until_the_last_finals_game_is_filled_in(trade, day, verdict):
    move = trade(*SWAP, "--on", day, edits=[away("HCG:2026-07-10"), *LONGER])
    assert bool(ban(move)) == (verdict == "broken")
    said = [doubt["what"] for team in move["teams"] for doubt in team["unclear"] if doubt["rule"] == "L13"]
    assert bool(said) == (verdict == "open")
    if said:
        assert "last Finals game" in said[0] and "Gulls traded Abner Whitlock away on July 10, 2026" in said[0]


@pytest.mark.parametrize(
    ("traded", "day", "first"),
    [
        ("2026-07-10", "2027-05-01", "2027-06-19"),
        ("2026-07-10", "2027-06-18", "2027-06-19"),  # the day of the game still counts
        ("2026-07-10", "2027-06-19", False),
        ("2027-06-19", "2027-06-25", None),  # that one belongs to next season
    ],
)
def test_the_ban_ends_the_day_after_the_last_finals_game(trade, finals_ended, traded, day, first):
    finals_ended("2027-06-18")
    move = trade(*SWAP, "--on", day, edits=[away(f"HCG:{traded}"), *LONGER])
    assert [check["first_day"] for check in ban(move)] == ([] if first is False else [first])
    assert "L13" not in {doubt["rule"] for team in move["teams"] for doubt in team["unclear"]}
    if first:
        assert move["first_day"]["day"] == first


def test_a_trade_after_the_finals_waits_for_next_seasons(words, league, finals_ended):
    finals_ended("2027-06-18")
    for edit in (away("HCG:2027-06-19"), *LONGER):
        league(*edit)
    said = words("trade", *SWAP, "--on", "2027-06-25", "--data", league.folder)
    assert "They can't get him back until the day after next season's last Finals game (rule L13)." in said
    assert "No day this season would do." in said


def test_a_deal_that_could_end_cannot_wait_for_the_finals(trade):
    """After the deadline he can't be traded at all (rule T10), so June is too late."""
    move = trade(*SWAP, edits=[away("HCG:2026-07-10")])
    assert [player["name"] for player in move["first_day"]["because"]] == ["Jasper Fairweather", "Abner Whitlock"]


@pytest.mark.parametrize("team", ["XYZ:2026-07-10", "HCG:July", "HCG:2026-07-10:lost", "HCG:2026-07-10 HCG:2026-08-01"])
def test_a_wrong_cell_stops_the_load(ask, league, team):
    league(*away(team))
    (problem,) = ask("trade", *SWAP, "--data", league.folder, code=1)["problems"]
    assert "trade_facts.csv line 53: traded_away_by" in problem
