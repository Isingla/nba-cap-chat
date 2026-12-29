"""Checks on the files themselves, not on behaviour."""

import json
import re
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


def test_no_season_or_cap_figure_is_written_in_the_code():
    for path in (ROOT / "src").rglob("*.py"):
        code = path.read_text()
        assert not re.search(r"\b20\d\d-\d\d\b(?!-)", code), path
        assert not re.search(r"\b\d{1,3}(?:_?\d{3}){2,}\b", code), path
