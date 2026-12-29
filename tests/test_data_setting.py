"""Where the data sits is a setting, so no path to the private data is ever in the code."""

import pytest


@pytest.fixture
def other_league(league):
    return league("league.json", "Made-up league", "Another league")


def test_the_setting_says_which_folder_to_read(ask, other_league, monkeypatch):
    monkeypatch.setenv("NBA_CAP_DATA", str(other_league))
    assert ask("sheet", "Gulls")["data"]["name"] == "Another league"


@pytest.mark.parametrize("setting", [None, ""])
def test_without_the_setting_the_made_up_league_is_used(ask, monkeypatch, setting):
    if setting is not None:
        monkeypatch.setenv("NBA_CAP_DATA", setting)
    assert ask("sheet", "Gulls")["data"] == {"name": "Made-up league", "made_up": True, "as_of": "2026-12-26"}


def test_a_folder_typed_in_the_command_wins_over_the_setting(ask, other_league, monkeypatch, tmp_path):
    monkeypatch.setenv("NBA_CAP_DATA", str(tmp_path / "nowhere"))
    assert ask("sheet", "Gulls", "--data", other_league)["data"]["name"] == "Another league"


def test_a_wrong_setting_is_an_error_and_never_falls_back_to_the_made_up_league(ask, monkeypatch, tmp_path):
    monkeypatch.setenv("NBA_CAP_DATA", str(tmp_path / "nowhere"))
    missing, where = ask("sheet", "Gulls", code=1)["problems"]
    assert "nowhere" in missing and "NBA_CAP_DATA" in where
