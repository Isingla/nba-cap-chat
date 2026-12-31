"""Checks on the files themselves, not on behaviour."""

import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIGURES = json.loads((ROOT / "rules" / "figures.json").read_text())
RULES = {rule["id"]: rule for rule in json.loads((ROOT / "rules" / "rules.json").read_text())["rules"]}


def test_every_figure_matches_the_quote_in_its_rule():
    for season, figures in FIGURES.items():
        rule = RULES[figures["rule"]]
        assert rule["season"] == season
        assert len({link.split("/")[2] for link in figures["sources"]}) >= 2
        quotes = " ".join(quote["text"] for quote in rule["quotes"])
        for line in ("cap", "tax", "first_apron", "second_apron"):
            assert f"${figures[line] / 1_000_000:.3f} million" in quotes, (season, line)


def test_the_trade_figures_match_their_rules():
    """The latest season only, because a rule holds one season's numbers."""
    season = max(FIGURES)
    figures = FIGURES[season]
    assert RULES["T1"]["season"] == season
    for name in ("matching_extra", "bigger_matching_extra"):
        assert f"${figures[name]:,}" in RULES["T1"]["figures"], name
    for id_, name in [
        ("L3", "combining_minimums_opens"),
        ("L2", "full_pay_counts_from"),
        ("S17", "pay_guaranteed_from"),
    ]:
        day = date.fromisoformat(figures[name])
        assert f"{day:%B} {day.day}" in RULES[id_]["summary"], name


def test_the_signing_figures_match_their_rules():
    figures = FIGURES[max(FIGURES)]
    for id_, name in [
        ("S4", "full_mid_level"),
        ("S13", "full_mid_level"),
        ("S5", "taxpayer_mid_level"),
        ("S6", "room_mid_level"),
        ("S7", "bi_annual"),
        ("S8", "highest_minimum"),
        ("L8", "estimated_average_salary"),
    ]:
        assert RULES[id_]["season"] == max(FIGURES) and f"${figures[name]:,}" in RULES[id_]["figures"], (id_, name)
    for id_, name in [
        ("S12", "exceptions_shrink_from"),
        ("S15", "moratorium_ends"),
        ("S15", "regular_season_ends"),
        ("S13", "playoffs_waived_by"),
    ]:
        day = date.fromisoformat(figures[name])
        assert f"{day:%B} {day.day}" in RULES[id_]["summary"], (id_, name)


def test_no_season_or_cap_figure_is_written_in_the_code():
    for path in (ROOT / "src").rglob("*.py"):
        code = path.read_text()
        assert not re.search(r"\b20\d\d-\d\d\b(?!-)", code), path
        assert not re.search(r"\b\d{1,3}(?:_?\d{3}){2,}\b", code), path


def test_the_two_lists_of_minimums_agree():
    for figures in FIGURES.values():
        if full := figures.get("full_minimum_by_years"):
            assert full[:3] == figures["minimum_by_years"] and full[-1] == figures["highest_minimum"]


def test_every_season_has_the_day_the_last_finals_ended():
    for figures in FIGURES.values():
        assert date.fromisoformat(figures["last_finals_ended"]) < date.fromisoformat(figures["finals_not_over_before"])
