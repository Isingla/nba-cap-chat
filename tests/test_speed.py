"""Hard trades have to stay fast enough for the website (#170). These count how often a team is worked out, because
seconds depend on the computer. checks/speed.py has the seconds."""

import importlib.util
from pathlib import Path

import pytest
from test_trade_options import in_the_league, option  # noqa: F401
from test_trade_promised_cash import THREE

from nba_cap import matching
from nba_cap import trade as trades

PROMISED = "2027 second top-40 protected to Herons, then $1,100,000"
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
@pytest.mark.parametrize(("name", "most"), [("2 teams", 110), ("3 teams", 75), ("6 teams", 125)])
def test_a_team_is_not_worked_out_again_for_an_amount_it_does_not_depend_on(
    ask, speed, big_league, worked_out, name, most
):
    (move,) = ask("trade", *speed.HARD[name], "--data", big_league)["moves"]
    assert len(move["teams"]) == int(name[0])
    assert len(worked_out) <= most


@pytest.fixture
def same_every_time(words, monkeypatch):
    """Whether a trade's answer is the one from working every team out again for each try."""

    def run(*typed):
        remembered = words(*typed, "--json")
        with monkeypatch.context() as change:
            change.setattr(trades, "remembering", lambda work_out: work_out)
            return words(*typed, "--json") == remembered

    return run


@pytest.mark.parametrize("name", ["2 teams", "3 teams", "6 teams"])
def test_a_hard_trade_gets_the_answer_from_working_everything_out_each_time(speed, big_league, same_every_time, name):
    assert same_every_time("trade", *speed.HARD[name], "--data", big_league)


def test_so_does_one_with_an_option_that_we_guess_is_guaranteed(option, same_every_time):  # noqa: F811
    move = option(kind="team option", sure="no", edits=in_the_league("1"))
    assert {"T10", "T20"} <= {fact["rule"] for team in move["teams"] for fact in team["rests_on"]}
    assert same_every_time(*option.args)


def test_so_does_one_that_needs_our_own_call(ask, same_every_time):
    typed = "trade", "Gulls", f"9006 to Goats, {PROMISED}", *THREE
    (move,) = ask(*typed)["moves"]
    assert [lean["id"] for lean in move["leans"]] == ["T19-promised-cash"]
    assert same_every_time(*typed)


def test_how_far_off_a_team_is_only_gets_worked_out_for_an_answer_that_shows_it(ask, speed, big_league, monkeypatch):
    seen, real = [], matching.send_more
    monkeypatch.setattr(matching, "send_more", lambda case: seen.append(case) or real(case))
    (move,) = ask("trade", *speed.HARD["3 teams"], "--data", big_league)["moves"]
    off = [team for team in move["teams"] if "broken" in team["checks"][0]["result"]]
    assert off and all(team["checks"][0]["or_send_more"] is not None for team in off)
    assert len(seen) <= 20  # 129 before #170
