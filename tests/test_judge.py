"""Judging one fact: sources that agree, disagree, copy each other or say nothing. The rules are in docs/PRODUCT.md."""

import pytest

from nba_cap.judge import Claim, Limits, judge

ANY = Limits(least=1_000_000, most=2_000_000)  # the pay rules allow anything between these
ONLY = Limits(least=1_612_081, most=1_612_081, best=1_612_081)
LINKS = {
    "news story": "https://news.example/a",
    "Capsheets": "https://caps.example/a",
    "BALLDONTLIE": "https://b.example",
}


def said(source, amount, *credits, rounded_to=0, link=None):
    return Claim(source, link or LINKS[source], amount, rounded_to, credits)


def story(amount, *credits, **more):
    return said("news story", amount, *credits, **more)


def caps(amount):
    return said("Capsheets", amount)


def tracker(amount):
    return said("BALLDONTLIE", amount)


def result(claims, limits=ANY, minimum=None):
    fact = judge(claims, limits, minimum)
    return fact.amount, fact.confirmed, fact.source


@pytest.mark.parametrize(
    ("claims", "limits", "amount", "confirmed", "source"),
    [
        # A story and Capsheets agree.
        ([story(1_612_081), caps(1_612_081)], ANY, 1_612_081, True, "news story"),
        # Each may round to its own dollar. Two dollars apart is more than that.
        ([story(1_612_080), caps(1_612_081)], ANY, 1_612_080, True, "news story"),
        ([story(1_612_079), caps(1_612_081)], ANY, 1_612_079, False, "news story"),
        # A rounded number supports an exact one, and never supplies one.
        ([story(1_600_000, rounded_to=100_000), caps(1_612_081)], ANY, 1_612_081, True, "Capsheets"),
        ([story(1_600_000, rounded_to=100_000), caps(1_650_001)], ANY, 1_650_001, False, "Capsheets"),
        ([story(1_600_000, rounded_to=100_000)], ONLY, 1_612_081, False, "our estimate"),
        # One of them, and a pay rule that allows only that amount.
        ([story(1_612_081)], ONLY, 1_612_081, True, "news story"),
        ([caps(1_612_081)], ONLY, 1_612_081, True, "Capsheets"),
        ([caps(1_612_081)], ANY, 1_612_081, False, "Capsheets"),
        ([caps(1_612_083)], ONLY, 1_612_083, False, "Capsheets"),
        # Capsheets with BALLDONTLIE isn't enough, and neither is BALLDONTLIE with our own math.
        ([caps(1_612_081), tracker(1_612_081)], ANY, 1_612_081, False, "Capsheets"),
        ([tracker(1_612_081)], ONLY, 1_612_081, False, "BALLDONTLIE"),
        # A story that credits a salary site is that site.
        ([story(1_612_081, "Capsheets"), caps(1_612_081)], ANY, 1_612_081, False, "Capsheets"),
        ([story(1_612_081, "Yossi Gozlan"), caps(1_612_081)], ANY, 1_612_081, False, "Capsheets"),
        ([story(1_612_081, "Third Apron"), caps(1_612_081)], ANY, 1_612_081, False, "Capsheets"),
        ([story(1_612_081, "Jake Fischer"), caps(1_612_081)], ANY, 1_612_081, True, "news story"),
        ([story(1_612_081, "Spotrac"), caps(1_612_081)], ANY, 1_612_081, False, "Capsheets"),
        ([story(1_612_081, "Spotrac")], ONLY, 1_612_081, False, "news story"),
        ([story(1_612_081, "Capsheets")], ONLY, 1_612_081, True, "Capsheets"),
        # They disagree: the story shows, then Capsheets, then BALLDONTLIE.
        ([caps(1_500_000), story(1_612_081)], ANY, 1_612_081, False, "news story"),
        ([caps(1_500_000), story(1_612_081)], ONLY, 1_612_081, False, "news story"),
        ([tracker(1_700_000), caps(1_500_000)], ANY, 1_500_000, False, "Capsheets"),
        ([story(1_612_081), story(1_700_000), caps(1_612_081)], ANY, 1_612_081, False, "news story"),
        # Two stories without Capsheets or a rule aren't enough.
        ([story(1_612_081), story(1_612_081)], ANY, 1_612_081, False, "news story"),
        # BALLDONTLIE can't hold up two that agree.
        ([story(1_612_081), caps(1_612_081), tracker(2_449_421)], ANY, 1_612_081, True, "news story"),
        # Two that agree on something the pay rules can't give.
        ([story(2_500_000), caps(2_500_000)], ANY, 2_500_000, False, "news story"),
        ([story(500_000), caps(500_000)], ANY, 500_000, False, "news story"),
        # Nobody says anything.
        ([], ONLY, 1_612_081, False, "our estimate"),
        ([], Limits(), 900_000, False, "minimum"),
        # A season with nothing guaranteed. Nobody prints a zero.
        ([], Limits(0, 0, 0), 0, True, ""),
    ],
)
def test_which_number_shows_and_if_it_is_confirmed(claims, limits, amount, confirmed, source):
    assert result(claims, limits, minimum=900_000) == (amount, confirmed, source)


def test_a_source_that_disagrees_is_named():
    fact = judge([story(1_612_081), caps(1_612_081), tracker(2_449_421)], ANY)
    assert fact.notes == ("BALLDONTLIE says $2,449,421",)
    assert "The pay rules allow $1,000,000 to $2,000,000" in judge([caps(2_500_000)], ANY).notes


def test_a_story_that_rests_on_another_site_says_so():
    assert "The news story credits Spotrac" in judge([story(1_612_081, "Spotrac")], ONLY).notes


def test_a_number_from_espn_says_so_and_still_confirms_like_any_story():
    there, credited = story(1_612_081, link="https://www.espn.com/nba/a"), story(1_612_081, "ESPN's Bobby Marks")
    for one in (there, credited):
        alone, two = judge([one], ANY), judge([one, caps(1_612_081)], ANY)
        assert (alone.source, alone.confirmed, alone.notes) == ("ESPN", False, ())
        assert two.confirmed
    assert judge([story(1_612_081, "ESPN", "Spotrac")], ANY).source == "news story"


def test_the_links_are_the_ones_that_give_the_number():
    fact = judge([story(1_612_081), caps(1_612_081), tracker(1)], ANY)
    assert fact.links == (LINKS["news story"], LINKS["Capsheets"])
    assert judge([story(1_612_081), caps(1_500_000)], ANY).links == (LINKS["news story"],)
    assert judge([story(1_612_081)], ONLY).by_rule and not fact.by_rule
    assert judge([], ONLY).links == ()


def test_with_no_figure_at_all_there_is_no_number():
    assert result([], Limits()) == (None, False, "")
