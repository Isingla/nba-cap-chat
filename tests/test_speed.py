"""Hard trades have to stay fast enough for the website (#170). These count how often a team is worked out, because
seconds depend on the computer. checks/speed.py has the seconds."""

import importlib.util
from pathlib import Path

import pytest

from nba_cap import matching
from nba_cap import trade as trades

SPEED = Path(__file__).resolve().parent.parent / "checks" / "speed.py"


@pytest.fixture(scope="module")
def speed():
    spec = importlib.util.spec_from_file_location("speed", SPEED)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def big_league(speed, tmp_path_factory):
    return speed.make_league(tmp_path_factory.mktemp("big") / "league")


@pytest.fixture
def worked_out(monkeypatch):
    """The team each time one team's half of a trade is worked out."""
    seen, real = [], trades._team
    monkeypatch.setattr(
        trades, "_team", lambda league, deal, id_, *rest: seen.append(id_) or real(league, deal, id_, *rest)
    )
    return seen


# Before #170 every team was worked out again for each amount that isn't confirmed: 192, 210 and 1,122 times in all.
@pytest.mark.parametrize(("name", "most"), [("2 teams", 120), ("3 teams", 110), ("6 teams", 200)])
def test_a_team_is_not_worked_out_again_for_an_amount_it_does_not_depend_on(
    ask, speed, big_league, worked_out, name, most
):
    (move,) = ask("trade", *speed.HARD[name], "--data", big_league)["moves"]
    assert len(move["teams"]) == int(name[0])
    assert len(worked_out) <= most


@pytest.mark.parametrize("name", ["2 teams", "3 teams"])
def test_the_answer_is_the_one_from_working_everything_out_each_time(words, speed, big_league, monkeypatch, name):
    typed = "trade", *speed.HARD[name], "--data", big_league, "--json"
    remembered = words(*typed)
    monkeypatch.setattr(trades, "remembering", lambda work_out: work_out)
    assert words(*typed) == remembered


def test_how_far_off_a_team_is_only_gets_worked_out_for_an_answer_that_shows_it(ask, speed, big_league, monkeypatch):
    seen, real = [], matching.send_more
    monkeypatch.setattr(matching, "send_more", lambda case: seen.append(case) or real(case))
    (move,) = ask("trade", *speed.HARD["3 teams"], "--data", big_league)["moves"]
    off = [team for team in move["teams"] if "broken" in team["checks"][0]["result"]]
    assert off and all(team["checks"][0]["or_send_more"] is not None for team in off)
    assert len(seen) <= 20  # 129 before #170
