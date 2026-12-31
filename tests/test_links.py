"""Linking the names on other sites to the NBA's players. A name that fits no player, or two, is never guessed."""

import pytest

from nba_cap.data import BadData
from nba_cap.links import Links

HEAD = "source,theirs,player_id,how\n"
NAMES = {
    "1": "Júlio Brambleton",
    "2": "Orson Winterbourne III",
    "3": "Basil Birdsong",
    "4": "Basil Birdsong",
    "5": "C.J. Underbough",
    "6": "Gus Trent Jr.",
    "7": "Gus Trent",
}
TEAMS = {"1": {"PNH"}, "2": {"PNH"}, "3": {"PNH"}, "4": {"LKF"}, "5": {"PNH"}, "6": {"LKF"}, "7": {"LKF"}}


def links(rows=""):
    return Links(HEAD + rows, NAMES, TEAMS)


@pytest.mark.parametrize(
    ("printed", "team", "player"),
    [
        ("Julio Brambleton", "PNH", "1"),  # accents don't matter
        ("CJ Underbough", "PNH", "5"),
        ("Orson Winterbourne", "PNH", "2"),
        ("Gus Trent", "LKF", "7"),  # the whole name wins over the one with a suffix
        ("Gus Trent Jr.", "LKF", "6"),
    ],
)
def test_a_name_that_fits_one_player_is_linked_and_kept(printed, team, player):
    found = links()
    assert found.player("Capsheets", printed, printed, team) == player
    assert found.unmatched == [] and f"Capsheets,{printed},{player},name\n" in found.text()
    assert Links(found.text(), {}, {}).player("Capsheets", printed, printed, team) == player


@pytest.mark.parametrize(
    ("printed", "team", "why"),
    [
        ("Basil Birdsong", "PNH", "fits 2 players (3, 4)"),  # even though one of them is on that team
        ("Orson Winterbourne", "LKF", "fits only player 2, who isn't on that team"),
        ("Julio Brambleton", "LKF", "fits only player 1, who isn't on that team"),  # it could be someone new
        ("Orson Winterbourne Jr.", "PNH", "fits no player"),  # his father, or his son
        ("Julio Bramblton", "PNH", "fits no player"),
        ("Brambleton", "PNH", "fits no player"),
        ("...", "PNH", "fits no player"),
    ],
)
def test_a_name_that_fits_nobody_or_two_is_reported(printed, team, why):
    found = links()
    assert found.player("Capsheets", printed, printed, team) is None
    assert why in found.unmatched[0] and found.text() == HEAD


def test_a_link_added_by_hand_settles_it():
    found = links("Capsheets,Basil Birdsong,4,by hand\nCapsheets,Julio Bramblton,1,by hand\n")
    assert found.player("Capsheets", "Basil Birdsong", "Basil Birdsong", "PNH") == "4"
    assert found.player("Capsheets", "Julio Bramblton", "Julio Bramblton", "PNH") == "1"


def test_a_link_from_a_shorter_name_gives_way_to_the_player_with_that_name():
    found = links("Capsheets,Gus Trent,6,name\n")  # made when only his son was known
    assert found.player("Capsheets", "Gus Trent", "Gus Trent", "LKF") == "7"


def test_only_links_made_by_hand_are_taken_from_another_copy():
    found = links("Capsheets,Basil,4,name\n")
    found.settle(HEAD + "Capsheets,Basil,3,by hand\nCapsheets,Orson,2,name\n")
    assert found.text() == HEAD + "Capsheets,Basil,3,by hand\n"


def test_a_link_from_a_name_stops_when_a_second_player_has_that_name():
    found = links("Capsheets,Basil Birdsong,3,name\nBALLDONTLIE,77,3,name\n")
    assert found.player("Capsheets", "Basil Birdsong", "Basil Birdsong", "PNH") is None
    assert found.player("BALLDONTLIE", "77", "Basil Birdsong", "PNH") == "3"  # a site's own id is still one player


@pytest.mark.parametrize(
    "text",
    [
        "",
        "source,theirs\n",
        HEAD + "Capsheets,A,,name\n",
        HEAD + "Capsheets,A,1,guess\n",
        HEAD + "Capsheets,A,1\n",
        HEAD + "Capsheets,A,1,name\nCapsheets,A,2,name\n",
    ],
)
def test_a_broken_links_file_is_an_error(text):
    with pytest.raises(BadData):
        Links(text, NAMES, TEAMS)
