"""Which teams come first when several claim the same player (rule S16, by-laws 5.05), asked through the command line.

The Foxes waived Quimby on December 26, 2026, and the Gulls ask. Every record here is made up and counted by hand.
"""

from datetime import date, timedelta

import pytest

ON_NOVEMBER = [  # waived on this day instead
    ("free_agents.csv", "2026-12-22,2026-12-24,20000000,yes", "none,,,"),
    ("hard_caps.csv", "2026-12-15", "2026-11-15"),
]


PLACES = ("worse", "same", "depends", "after", "unknown")


def records(**teams):
    """Games against the Foxes, one a day from opening night, that give each team this many wins and losses."""
    day, games = date(2026, 10, 20), []
    for team, (won, lost) in teams.items():
        for winner in [team] * won + ["LKF"] * lost:
            games.append(f"{day},{team},LKF,{winner}")
            day += timedelta(days=1)
    return games


@pytest.fixture
def first(ask, words, league):
    """Who comes before the Gulls. first.words is the same answer in words."""

    def run(*games, through="2026-12-25", on=None, edits=(), team="Gulls", player="Quimby"):
        ends = [f"{through},none,none,none"] if through else []
        lines = ["day,home,away,winner,source", *(f"{one},made up" for one in [*games, *ends])]
        (league.folder / "games.csv").write_text("\n".join(lines) + "\n")
        for edit in edits:
            league(*edit)
        typed = ("claim", team, player, *(("--on", on) if on else ()), "--data", league.folder)
        (move,) = ask(*typed)["moves"]
        run.words, run.verdict = words(*typed), move["verdict"]
        return move["who_first"]

    return run


def ids(first, place="worse"):
    return [team["id"] for team in first[place]]


def test_the_worst_percentage_comes_first_and_not_the_fewest_wins(first):
    said = first(*records(HCG=(2, 2), RDG=(2, 3), PNH=(2, 1), HCM=(3, 4)))
    assert ids(said) == ["RDG", "HCM"]  # .400 and .429, before the Gulls' .500. The Herons have .667
    assert (said["record"], [team["record"] for team in said["worse"]]) == ("2-2", ["2-3", "3-4"])
    assert (said["standings"], said["through"], said["rule"]) == ("this season", "2026-12-25", "S16")
    assert "through the games of December 25, 2026 (rule S16, by-laws 5.05)" in first.words
    assert "Ahead of this team: Ridgemont Goats and Harbor City Miners." in first.words


def test_the_team_that_waived_him_is_not_in_the_order(first):
    said = first(*records(HCG=(2, 3), RDG=(6, 0), PNH=(6, 0), HCM=(6, 0)))  # so the Foxes are 3-20
    assert not any(said[place] for place in PLACES)
    assert "Nobody comes before this team." in first.words


OTHERS = {"PNH": (9, 0), "HCM": (9, 0)}


@pytest.mark.parametrize(
    ("gulls", "goats", "between", "worse", "same"),
    [
        ((2, 3), (3, 2), ["HCG"], ["RDG"], []),  # both 3-3, and the Goats lost to the Gulls
        ((3, 2), (2, 3), ["RDG"], [], []),
        ((2, 2), (2, 2), ["HCG", "RDG"], [], ["RDG"]),  # an even split
        ((2, 2), (2, 2), [], [], ["RDG"]),  # no games yet
        ((1, 1), (3, 3), [], [], ["RDG"]),  # the same percentage from other numbers
    ],
)
def test_two_tied_teams_go_by_their_own_games(first, gulls, goats, between, worse, same):
    games = [f"2026-12-{10 + n},HCG,RDG,{winner}" for n, winner in enumerate(between)]
    said = first(*records(HCG=gulls, RDG=goats, **OTHERS), *games)
    assert (ids(said), ids(said, "same"), said["depends"]) == (worse, same, [])
    assert ids(said, "after") == ([] if worse or same else ["RDG"])
    assert ("coin toss decides: Ridgemont Goats." in first.words) == bool(same)
    assert ("Ridgemont Goats by the games of the teams with this team's record" in first.words) == bool(worse)


@pytest.mark.parametrize(
    ("records_", "between", "worse", "depends"),
    [
        # Gulls 2-0, Herons 1-1 and Goats 0-2 against each other, whoever claims
        (dict(HCG=(1, 3), PNH=(2, 2), RDG=(3, 1)), ["HCG RDG HCG", "PNH RDG PNH", "HCG PNH HCG"], ["PNH", "RDG"], []),
        # Each beat one of the others. Alone the Goats come before the Gulls, and with all three it's even
        (dict(HCG=(2, 2), PNH=(2, 2), RDG=(2, 2)), ["HCG RDG HCG", "PNH RDG RDG", "HCG PNH PNH"], [], ["PNH", "RDG"]),
        # The Herons have played neither. The Goats lost to the Gulls either way
        (dict(HCG=(2, 3), PNH=(3, 3), RDG=(3, 2)), ["HCG RDG HCG"], ["RDG"], ["PNH"]),
    ],
)
def test_three_tied_teams_depend_on_who_claims(first, records_, between, worse, depends):
    games = [f"2026-12-{10 + n},{game.replace(' ', ',')}" for n, game in enumerate(between)]
    said = first(*records(**records_, HCM=(9, 0)), *games)
    assert (ids(said), ids(said, "depends"), said["same"]) == (worse, depends, [])


def test_three_tied_teams_that_have_not_played_each_other_toss_a_coin(first):
    said = first(*records(HCG=(1, 1), PNH=(2, 2), RDG=(1, 1), HCM=(9, 0)))
    assert (ids(said, "same"), said["depends"]) == (["PNH", "RDG"], [])


def test_a_team_that_has_not_played_is_not_placed(first):
    said = first(*records(HCG=(1, 1), PNH=(2, 0), RDG=(2, 0)))
    assert ids(said, "unknown") == ["HCM"] and "We don't have the records to compare with" in first.words


GAMES = records(HCG=(2, 2), RDG=(2, 1), PNH=(9, 0), HCM=(9, 0))


def test_a_game_after_the_day_he_was_waived_changes_nothing(first):
    """The Goats lose three games from December 27 on, and would then be ahead."""
    later = [f"2026-12-{day},RDG,LKF,LKF" for day in (27, 28, 29)]
    edits = [("league.json", "2026-12-26", "2026-12-28")]
    assert first(*GAMES, *later, through="2026-12-29", edits=edits) == first(*GAMES)


def test_a_game_of_that_day_that_changes_the_order_is_named(first):
    games = [*GAMES, "2026-12-26,RDG,LKF,LKF"]  # it makes them 2-2, with no games against the Gulls
    said = first(*games, through="2026-12-26")
    assert (ids(said), said["through"]) == ([], "2026-12-25")
    assert ids(said["with_that_day"], "same") == ["RDG"]
    assert "We don't know the hour he was waived" in first.words
    games[-1] = "2026-12-26,RDG,LKF,RDG"
    assert first(*games, through="2026-12-26")["with_that_day"] is None


def test_the_order_with_that_days_games_has_its_own_records(first):
    """The Goats lost to the Gulls. Another loss on the day itself makes both 3-3."""
    games = [*records(HCG=(2, 3), RDG=(3, 1), **OTHERS), "2026-12-10,HCG,RDG,HCG", "2026-12-26,RDG,LKF,LKF"]
    said = first(*games, through="2026-12-26")
    assert ids(said) == []
    (goats,) = said["with_that_day"]["worse"]
    assert (goats["id"], goats["record"], goats["same_record"]) == ("RDG", "3-3", True)


@pytest.mark.parametrize(("day", "clears", "standings"), [("11-30", "12-02", "last"), ("12-01", "12-03", "this")])
def test_december_1_is_the_first_day_of_this_seasons_record(first, day, clears, standings):
    waived = ("free_agents.csv", "2026-12-26,2026-12-28", f"2026-{day},2026-{clears}")
    edits = [*ON_NOVEMBER, ("league.json", "2026-12-26", f"2026-{day}"), waived]
    said = first(*GAMES[:16], through=f"2026-{day}", edits=edits)
    assert said["standings"] == f"{standings} season"
    # Last season: Gulls 50 wins, Goats 47, Herons 24. This one: Gulls 2-2, Goats 2-1, Herons 9-0
    assert ids(said) == (["PNH", "RDG"] if standings == "last" else [])


def test_a_tie_in_last_seasons_record_stays_open(first):
    waived = ("free_agents.csv", "2026-12-26,2026-12-28", "2026-11-30,2026-12-02")
    same = ("team_results.csv", "RDG,2025-26,47", "RDG,2025-26,50")  # the Gulls' 50
    said = first(through=None, edits=[*ON_NOVEMBER, ("league.json", "2026-12-26", "2026-11-30"), waived, same])
    assert (ids(said), ids(said, "depends")) == (["PNH"], ["RDG"])


@pytest.mark.parametrize("today", ["2026-12-26", "2026-12-27"])
def test_results_that_stop_too_early_say_so(first, today):
    said = first(*GAMES, through="2026-12-20", edits=[("league.json", "2026-12-26", today)] * (today[-1] == "7"))
    assert (said["through"], said["older"], said["can_change"]) == ("2026-12-20", True, False)
    assert "through the games of December 20, 2026" in first.words and "Our results stop there" in first.words


def test_without_results_the_order_is_unknown_and_the_verdict_stays(first):
    said = first(through=None)
    assert (first.verdict, said["through"]) == ("legal", None)
    assert not any(said[place] for place in PLACES)
    assert "We don't have this season's results, so we can't say who that is." in first.words
    first(*records(HCG=(0, 20), RDG=(1, 0)))
    assert first.verdict == "legal"


def test_a_player_not_waived_yet_goes_by_the_newest_results(first):
    said = first(*GAMES, on="2027-01-20", player="9043", edits=[("league.json", '"made_up": true', '"made_up": false')])
    assert (said["through"], said["older"], said["can_change"]) == ("2026-12-25", False, True)
    assert "the order can change by the time he is waived" in first.words


def test_after_the_season_its_final_record_counts(first):
    """April 11 is the last day. Nothing after it can change the order."""
    waived = ("free_agents.csv", "2026-12-26,2026-12-28", "2027-04-20,2027-04-22")
    edits = [("league.json", "2026-12-26", "2027-04-20"), waived]
    said = first(*GAMES, through="2027-04-11", edits=edits)
    assert (said["through"], said["older"], said["can_change"]) == ("2027-04-11", False, False)


@pytest.mark.parametrize(
    ("row", "problem"),
    [
        ("2026-12-01,HCG,XXX,HCG", "away XXX isn't in teams.csv"),
        ("2026-12-01,HCG,HCG,HCG", "can't play itself"),
        ("2026-12-01,HCG,RDG,PNH", "winner is 'PNH'"),
        ("2026-10-01,HCG,RDG,HCG", "isn't in the regular season"),
        ("2026-12-25,HCG,RDG,HCG", "is after 2026-12-24"),
        ("2026-10-20,RDG,HCG,HCG", "HCG already has a game that day"),
        ("2026-12-24,none,none,none", "needs one row with none"),
        ("2026-12-23,none,none,none", "needs one row with none"),
    ],
)
def test_results_that_are_wrong_stop_the_load(words, league, row, problem):
    path = league.folder / "games.csv"
    path.write_text(f"day,home,away,winner,source\n2026-10-20,HCG,LKF,HCG,x\n{row},x\n2026-12-24,none,none,none,x\n")
    assert problem in words("sheet", "Gulls", "--data", league.folder, code=1)
