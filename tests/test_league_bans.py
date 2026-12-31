"""Players the league has barred a team from getting (rule L18), with made-up bans.

What a ban stops comes from the league's words in the one real case: the team may not "re-sign or re-acquire" him.
The real bans are in rules/bans.json.
"""

import json
import shutil

import pytest
from test_signing_own import IN_THE_FREEZE, RESTRICTED, ROOM_FOR_16M

from nba_cap import facts

LINK = "https://www.nba.com/news/a-made-up-release"
BAN = {
    "player_id": "9006",
    "name": "Jasper Fairweather",
    "team": "RDG",
    "announced": "2026-12-19",
    "last_day": None,
    "words": "The Goats may not re-acquire Mr. Fairweather.",
    "url": LINK,
}
QUIMBY = {"player_id": "9104", "name": "Fergus Quimby", "team": "HCG"}
SWAP = "Gulls", "9006", "Goats", "9053"


@pytest.fixture
def bans(monkeypatch, tmp_path):
    """Use these bans instead of the real ones. Each has what differs from BAN."""

    def run(*changes):
        copy = tmp_path / "rules"
        shutil.copytree(facts.RULES, copy)
        (copy / "bans.json").write_text(json.dumps({"bans": [BAN | change for change in changes]}))
        monkeypatch.setattr(facts, "RULES", copy)

    return run


def barred(move):
    every = [*move["checks"], *(check for team in move["teams"] for check in team["checks"])]
    return [(check["result"], check["first_day"]) for check in every if check.get("rule") == "L18"]


def test_a_team_cannot_trade_for_a_player_it_is_barred_from_getting(ask, bans):
    bans({})
    answer = ask("trade", *SWAP)
    (move,) = answer["moves"]
    assert (move["verdict"], barred(move)) == ("not legal", [("broken", None)])
    assert move["first_day"]["day"] is None
    assert answer["rules"]["L18"]["kind"] == "league"
    assert answer["rules"]["L18"]["link"].startswith("https://www.nba.com/")


def test_the_same_trade_is_legal_with_no_ban_or_a_ban_on_another_team_or_player(ask, bans):
    bans({"team": "PNH"}, {"player_id": "9005", "name": "Cormac Thistlewood"})
    (move,) = ask("trade", *SWAP)["moves"]
    assert (move["verdict"], barred(move)) == ("legal", [])


def test_a_barred_team_can_still_send_him_away(ask, bans):
    bans({"team": "HCG"})
    (move,) = ask("trade", *SWAP)["moves"]
    assert (move["verdict"], barred(move)) == ("legal", [])


@pytest.mark.parametrize("taker", ["Goats", "Herons"])
def test_it_counts_in_a_trade_of_three_teams(ask, bans, taker):
    bans({})
    sides = "Gulls", f"9006 to {taker}", "Goats", "9053 to Herons", "Herons", "9067 to Gulls"
    (move,) = ask("trade", *sides)["moves"]
    assert barred(move) == ([("broken", None)] if taker == "Goats" else [])


def test_he_is_not_asked_to_agree_to_a_trade_he_cannot_be_in(ask, bans):
    sides = "Foxes", "Nestor Eventide", "Herons", "Ashgrove"
    assert [c["player"] for c in ask("trade", *sides)["moves"][0]["conditions"]] == ["9040"]
    bans({"player_id": "9040", "name": "Nestor Eventide", "team": "PNH"})
    (move,) = ask("trade", *sides)["moves"]
    assert (move["verdict"], move["conditions"]) == ("not legal", [])


@pytest.mark.parametrize("pay", [("minimum", "1"), ("5,477,000", "2"), ("90,000,000", "4")])
def test_a_barred_team_cannot_sign_him_at_any_salary(ask, bans, pay):
    bans(QUIMBY)
    (move,) = ask("sign", "Gulls", "Quimby", *pay, "--on", "2026-12-28")["moves"]
    assert move["verdict"] == "not legal"
    assert barred(move) == [("broken", None)]
    assert move["first_day"] is None and move["after"] is None


def test_another_team_can_sign_him(ask, bans):
    typed = "sign", "Herons", "Quimby", "minimum", "1", "--on", "2026-12-28"
    before = ask(*typed)["moves"]
    bans(QUIMBY)
    assert ask(*typed)["moves"] == before
    assert before[0]["verdict"] in ("legal", "likely legal")


@pytest.mark.parametrize("team", ["Goats", "Herons"])
@pytest.mark.parametrize(
    ("who", "gone"),
    [
        ({"player_id": "9106", "name": "Hamish Oldcastle"}, True),  # he isn't on the list of players who can be signed
        ({"player_id": "9105", "name": "Augustin Pemberley"}, False),  # how long he has been in the league is unknown
    ],
)
def test_signing_someone_we_know_too_little_about_is_still_not_legal_for_the_barred_team(
    ask, bans, words, league, team, who, gone
):
    bans(who)
    row = next(row for row in (league.folder / "free_agents.csv").open() if row.startswith(who["player_id"]))
    folder = league("free_agents.csv", row, "" if gone else row)
    typed = "sign", team, who["player_id"], "minimum", "1", "--data", folder
    (move,) = ask(*typed)["moves"]
    assert move["deal"] is None and move["unclear"]
    assert move["verdict"] == ("not legal" if team == "Goats" else "can't tell")
    assert ("The ban has no end date (rule L18)" in words(*typed)) == (team == "Goats")


def test_a_barred_team_cannot_claim_him(ask, bans, words):
    bans(QUIMBY)
    (move,) = ask("claim", "Gulls", "Quimby")["moves"]
    assert (move["verdict"], barred(move)) == ("not legal", [("broken", None)])
    assert "barred the Gulls from getting Fergus Quimby" in words("claim", "Gulls", "Quimby")
    (other,) = ask("claim", "Herons", "Quimby")["moves"]
    assert other["verdict"] in ("legal", "likely legal") and barred(other) == []


def test_a_claim_with_an_unknown_contract_is_still_not_legal_for_the_barred_team(ask, bans, league):
    row = next(row for row in (league.folder / "on_waivers.csv").open() if "9104" in row)
    folder = league("on_waivers.csv", row, "")
    bans(QUIMBY)
    verdicts = [ask("claim", team, "Quimby", "--data", folder)["moves"][0]["verdict"] for team in ("Gulls", "Herons")]
    assert verdicts == ["not legal", "can't tell"]


def test_a_ban_stops_a_two_way_deal_too(words, ask, bans):
    bans({"player_id": "9102", "name": "Corwin Applegate"})
    (move,) = ask("sign", "Goats", "Applegate", "two-way", 1)["moves"]
    assert (move["verdict"], barred(move)) == ("not legal", [("broken", None)])
    assert "stops a two-way deal is our reading of the CBA" in words("sign", "Goats", "Applegate", "two-way", 1)
    (move,) = ask("sign", "Gulls", "Applegate", "two-way", 1)["moves"]
    assert (move["verdict"], barred(move)) == ("legal", [])


def test_a_claim_no_longer_says_that_league_bans_are_not_counted(words):
    assert "barred" not in words("claim", "Gulls", "Quimby")


@pytest.mark.parametrize(
    ("day", "verdict"), [("2026-12-26", "not legal"), ("2027-01-20", "not legal"), ("2027-01-21", "legal")]
)
def test_a_ban_with_a_last_day_stops_the_day_after(ask, bans, day, verdict):
    bans({"last_day": "2027-01-20"})
    (move,) = ask("trade", *SWAP, "--on", day)["moves"]
    assert move["verdict"] == verdict
    if verdict == "not legal":
        assert (move["first_day"]["day"], move["first_day"]["verdict"]) == ("2027-01-21", "legal")


def test_a_ban_with_a_last_day_says_which(words, bans):
    bans({"last_day": "2027-01-20"})
    said = words("trade", *SWAP)
    assert "The ban's last day is January 20, 2027 (rule L18)" in said
    assert "The first day this trade could happen is January 21, 2027" in said


def test_a_signing_can_wait_for_a_ban_to_end(ask, bans):
    bans(QUIMBY | {"last_day": "2027-01-04"})
    (move,) = ask("sign", "Gulls", "Quimby", "minimum", "1", "--on", "2026-12-30")["moves"]
    assert move["verdict"] == "not legal" and move["first_day"]["day"] == "2027-01-05"
    assert move["first_day"]["verdict"] in ("legal", "likely legal")


def test_a_ban_does_not_reach_back_before_it_was_announced(ask, bans):
    bans({"announced": "2026-12-27"})
    assert ask("trade", *SWAP)["moves"][0]["verdict"] == "legal"
    assert ask("trade", *SWAP, "--on", "2026-12-27")["moves"][0]["verdict"] == "not legal"


@pytest.mark.parametrize(
    ("typed", "change"),
    [(("trade", *SWAP), {}), (("sign", "Gulls", "Quimby", "minimum", "1", "--on", "2026-12-28"), QUIMBY)],
)
def test_the_words_say_who_when_and_where(words, bans, typed, change):
    bans(change)
    who = "Goats from getting Jasper Fairweather" if not change else "Gulls from getting Fergus Quimby"
    said = words(*typed)
    assert f"NOT LEGAL: the league barred the {who}, in penalties it announced on December 19, 2026. " in said
    assert f"The ban has no end date (rule L18). {LINK}" in said
    assert "first day" not in said.lower()


# An offer sheet to a restricted free agent whose old team is barred from getting him (S14). That matching counts is our
# reading: it keeps him on a new contract with his old team.

DOVETAIL = {"player_id": "9101", "name": "Crispin Dovetail", "team": "HCG", "words": "The Gulls may not re-sign him."}
SHEET = "Herons", "Dovetail", 4_000_000, 2


@pytest.fixture
def sheet_words(words, league):
    return lambda *more: words("sign", *SHEET, *more, "--data", league.folder)


def test_a_barred_old_team_cannot_match_an_offer_sheet_it_could_pay(sign, bans, sheet_words):
    before = sign(*SHEET, edits=[RESTRICTED])
    assert before["match"]["can"] == "yes" and before["match"]["waives_first"]
    bans(DOVETAIL)
    move = sign(*SHEET)
    match = move["match"]
    assert (match["can"], match["ban"]["rule"], match["ban"]["first_day"]) == ("no", "L18", None)
    assert (match["way"], match["lock_if_off"], match["way_if_off"], match["waives_first"]) == (None, None, None, False)
    assert "L18" in move["rules"]
    said = sheet_words()
    assert (
        "He is a restricted free agent, so this is an offer sheet (rule S14). The Harbor City Gulls can't match it, "
        "because the league barred them from getting him, in penalties it announced on December 19, 2026. The ban has "
        "no end date (rule L18)."
    ) in said
    assert f'The league\'s words: "The Gulls may not re-sign him." {LINK}' in said
    assert "That a ban covers matching is our reading, not confirmed (rule L18)." in said
    assert not [text for text in ("no legal way", "They could", "waive a player", "can keep him") if text in said]


def test_a_ban_on_the_old_team_changes_nothing_else_about_the_offer_sheet(sign, bans):
    def without_match(move):
        return {key: part for key, part in move.items() if key not in ("match", "rules")}

    before = sign(*SHEET, edits=[RESTRICTED])
    bans(DOVETAIL)
    assert without_match(sign(*SHEET)) == without_match(before)
    assert before["verdict"] == "legal"


def test_an_old_team_with_no_ban_or_one_on_another_player_can_still_match(sign, bans, sheet_words):
    before, said = sign(*SHEET, edits=[RESTRICTED]), sheet_words()
    bans(DOVETAIL | {"team": "RDG"}, QUIMBY)
    assert (sign(*SHEET), sheet_words()) == (before, said)
    assert before["match"]["ban"] is None


def test_a_barred_old_team_that_could_not_pay_either_is_told_about_the_ban(sign, bans):
    offer = "Herons", "Dovetail", 7_923_343, 2
    assert sign(*offer, edits=[RESTRICTED, ROOM_FOR_16M])["match"]["can"] == "no"
    bans(DOVETAIL)
    assert sign(*offer)["match"]["ban"]["rule"] == "L18"


@pytest.mark.parametrize(
    ("last_day", "can", "too_late_for"),
    [
        ("2026-12-25", "yes", None),  # over before the offer sheet
        ("2026-12-26", "yes", []),
        ("2026-12-27", "yes", ["before noon"]),
        ("2026-12-28", "no", ["before noon", "from noon"]),
    ],
)
def test_a_ban_stops_the_match_only_if_it_lasts_through_the_last_day_to_match(sign, bans, last_day, can, too_late_for):
    """Signed on December 26: they have until the 27th if they get it before noon, or else the 28th (XI 5(g))."""
    bans(DOVETAIL | {"last_day": last_day})
    match = sign(*SHEET, edits=[RESTRICTED])["match"]
    assert match["can"] == can
    assert (match["ban"] and match["ban"]["too_late_for"]) == too_late_for


@pytest.mark.parametrize(("last_day", "can"), [("2026-07-06", "yes"), ("2026-07-07", "no")])
def test_in_the_july_freeze_the_last_day_to_match_is_july_7(sign, bans, sheet_words, last_day, can):
    bans(DOVETAIL | {"announced": "2026-07-01", "last_day": last_day})
    assert sign(*SHEET, edits=IN_THE_FREEZE)["match"]["can"] == can
    assert ("They can't match it before July 7, 2026" in sheet_words()) == (can == "yes")


def test_the_words_say_from_which_day_a_barred_old_team_could_match(sign, bans, sheet_words):
    sign(*SHEET, edits=[RESTRICTED])
    bans(DOVETAIL | {"last_day": "2026-12-26"})
    said = sheet_words()
    assert (
        "The Harbor City Gulls can keep him by matching it, until 11:59 p.m. ET on December 27, 2026 if they get it "
        "before noon ET, or December 28, 2026 if later (rule S14)."
    ) in said
    assert (
        "They can't match it before December 27, 2026, because the league barred them from getting him, in penalties "
        "it announced on December 19, 2026. The ban's last day is December 26, 2026 (rule L18)."
    ) in said
    assert "our reading, not confirmed (rule L18)" in said
    assert "The league's words:" in said and "They could match it with its non-Bird rights" in said


def test_a_ban_can_leave_time_to_match_only_a_sheet_that_comes_after_noon(sign, bans, sheet_words):
    sign(*SHEET, edits=[RESTRICTED])
    bans(DOVETAIL | {"last_day": "2026-12-27"})
    said = sheet_words()
    assert (
        "can keep him by matching it, but only if they get it from noon ET on. Then they have until 11:59 p.m. ET on "
        "December 28, 2026 (rule S14)."
    ) in said
    assert "They can't match it before December 28, 2026" in said


def test_a_ban_that_ends_too_late_says_when_they_had_to_match_by(sign, bans, sheet_words):
    sign(*SHEET, edits=[RESTRICTED])
    bans(DOVETAIL | {"last_day": "2026-12-28"})
    said = sheet_words()
    assert "The ban's last day is December 28, 2026 (rule L18). That is too late, because" in said
    assert "they have until December 28, 2026 at most to match" in said


def test_a_barred_old_team_still_cannot_sign_him_itself(sign, bans):
    bans(DOVETAIL)
    move = sign("Gulls", "Dovetail", 4_000_000, 2, edits=[RESTRICTED])
    assert (move["verdict"], barred(move)) == ("not legal", [("broken", None)])


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"url": ""}, "url has to be the link"),
        ({"url": "nba.com"}, "url has to be the link"),
        ({"team": "XXX"}, "there is no team 'XXX'"),
        ({"team": ["RDG"]}, "there is no team"),
        ({"player_id": "Fairweather"}, "isn't an NBA id"),
        ({"player_id": 9006}, "isn't an NBA id"),
        ({"player_id": "9005"}, "player_id 9005 is Cormac Thistlewood, not Jasper Fairweather"),
        ({"player_id": "90060"}, "player_id 90060 isn't in players.csv"),
        ({"announced": "December 19"}, "announced has to be a day"),
        ({"last_day": ""}, "last_day has to be a day"),
        ({"last_day": "2026-12-18"}, "last_day is before"),
        ({"words": " "}, "words is missing"),
        ({"note": "more"}, "it needs exactly these"),
    ],
)
def test_a_wrong_list_stops_everything(words, bans, change, problem):
    bans(change)
    assert problem in words("sheet", "Gulls", code=1)


def test_the_same_ban_twice_or_no_list_stops_everything(words, bans):
    bans({}, {})
    assert "same player and team twice" in words("sheet", "Gulls", code=1)
    (facts.RULES / "bans.json").unlink()
    assert "rules/bans.json can't be read" in words("sheet", "Gulls", code=1)


def test_the_real_list_names_the_bucks_and_trent():
    bans = json.loads((facts.RULES / "bans.json").read_text())["bans"]
    listed = [(ban["player_id"], ban["team"], ban["announced"], ban["last_day"]) for ban in bans]
    assert ("1629018", "MIL", "2026-12-19", None) in listed
