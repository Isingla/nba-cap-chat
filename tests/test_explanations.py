"""The plain words for each rule, next to its name and link."""

from conftest import SWAP

from nba_cap import facts


def test_an_answer_explains_its_rules_with_the_seasons_amounts(ask, monkeypatch):
    def plain_matching():
        return ask("trade", *SWAP)["rules"]["T2"]["explanation"]

    before = plain_matching()
    assert "$250,000" in before and "{" not in before
    season, amounts = next(iter(facts._figures().items()))
    monkeypatch.setattr(facts, "_figures", lambda: {season: amounts | {"matching_extra": 300_000}})
    assert plain_matching() == before.replace("$250,000", "$300,000")


def test_every_kind_of_figure_is_written_out():
    amounts = {
        "cap": 1_500_000,
        "by_years": {"7": 20_000},
        "pay": [5, 6_000],
        "day": "2027-02-11",
        "drafts": [2027, 2028, 2029],
    }
    said = facts.fill("{cap}, {by_years.7}, {pay.1}, {day}, {drafts}", amounts)
    assert said == "$1,500,000, $20,000, $6,000, February 11, 2027, 2028 and 2029"


def test_a_figure_that_isnt_out_leaves_no_explanation():
    amounts = {"cap": 1, "by_years": {"7": 2}, "pay": [5_000], "time": "15:00"}
    for missing in ("{tax}", "{by_years.9}", "{pay.4}", "{cap.1}", "{by_years}", "{pay}", "{time}"):
        assert facts.fill(f"The line is {missing}.", amounts) is None
    assert facts.fill("No amount here.", None) == "No amount here."
