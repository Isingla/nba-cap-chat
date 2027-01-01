"""The separate check on what a move changes besides the contract (#206): picks, draft rights, holds, the days a player
can be traded, and rookie extensions. And on the moves that a person added because the log doesn't have them.

The same made-up sites as in test_separate_check.py. The job's side is the real job. Where the log says too little, a
person finishes the job's data, and here the test does that: right, or with one mistake in it.
"""

import json

import pytest
from test_separate_check import (
    LIST,
    LOG,
    MOVES,
    NOW,
    SALTMARSH,
    SWAP,
    WAIVED,
    WHITLOCK,
    WINTERBOURNE,
    at,
    both,
    line,
    log,
    rumors,
    serious,
    sheet,
    start,
    status,
    team_news,
    text_of,
    trade_list,
    world,
)

from nba_cap.separate_check import picks, run, trades, waits

__all__ = ["both", "start", "world"]  # fixtures
TO_GULLS = line("Trade 5", "0", "", "HCG", "Gulls received draft consideration from Goats.", giver="RDG")
TO_GOATS = line("Trade 5", "0", "", "RDG", "Goats received draft consideration from Gulls.", giver="HCG")
MADE = "made up,"


def traded(world, gulls="", goats="", *, day="December 28", rows=(TO_GULLS,)):
    """The swap of the two players, with picks or rights in it as well. Both the job and the check have run."""
    world.pages[LOG] = log(WAIVED, *SWAP, *rows)
    gets = {"Gulls": f"Abner Whitlock{gulls}", "Goats": f"Jasper Fairweather{goats}"}
    world.pages[LIST] = trade_list((day, gets))
    world.job()
    world.check()


def settle(world, pick, owner="", could="", terms="", once=""):
    """A person writes down who has a pick, after the job left it open."""
    path = world.practice / "picks.csv"
    rows = path.read_text().splitlines()
    kept = [row for row in rows if not row.startswith(pick)]
    assert len(kept) == len(rows) - 1
    path.write_text("\n".join([*kept, f"{pick},{owner},{could},{terms},no,,{MADE}{once}"]) + "\n")


def put_back(world, *but):
    """A person finds that no other pick was in the trade."""
    path, before = world.practice / "picks.csv", world.start["picks.csv"].splitlines()
    old = {tuple(row.split(",")[:3]): row for row in before}
    rows = path.read_text().splitlines()
    path.write_text("\n".join(r if r.startswith(but) else old[tuple(r.split(",")[:3])] for r in rows) + "\n")


def change(world, name, old, new):
    path = world.practice / name
    text = path.read_text()
    assert text.count(old) == 1, text
    path.write_text(text.replace(old, new))


# Picks


def test_a_pick_goes_to_the_team_the_list_says(world):
    traded(world, ", the Goats' 2027 second-round pick")
    found = world.compare()
    assert status(found, "pick", "RDG", "2027", "2") == "being checked" and found["serious"] == []
    settle(world, "RDG,2027,2", owner="HCG")
    put_back(world, "RDG,2027,2")
    found = world.compare()
    assert status(found, "pick", "RDG", "2027", "2") == "same" and found["serious"] == []


@pytest.mark.parametrize("owner", ["LKF", "RDG"])
def test_a_pick_with_the_wrong_team_is_found(world, owner):
    traded(world, ", the Goats' 2027 second-round pick")
    put_back(world)
    settle(world, "RDG,2027,2", owner=owner)
    assert serious(world.compare()) == [(["pick", "RDG", "2027"], "different")]


def test_another_pick_that_a_person_moved_is_found(world):
    """The list names the Goats' pick for 2027, and a person wrote down the one for 2028 as well."""
    traded(world, ", the Goats' 2027 second-round pick")
    put_back(world)
    settle(world, "RDG,2027,2", owner="HCG")
    settle(world, "RDG,2028,2", owner="HCG")
    assert serious(world.compare()) == [(["pick", "RDG", "2028"], "only the job has it")]


PROTECTED = ", the Goats' 2027 first-round pick (top-10 protected)"


def test_the_protection_has_to_be_right_too(world):
    traded(world, PROTECTED)
    put_back(world)
    settle(world, "RDG,2027,1", could="HCG RDG", terms="Gulls get it at 11-30. Goats keep it at 1-10", once="none")
    assert status(world.compare(), "pick", "RDG", "2027", "1") == "same"
    change(
        world, "picks.csv", "Gulls get it at 11-30. Goats keep it at 1-10", "Gulls get it at 9-30. Goats keep it at 1-8"
    )
    assert status(world.compare(), "pick", "RDG", "2027", "1") == "for a person"
    settle(world, "RDG,2027,1", owner="HCG")
    assert serious(world.compare()) == [(["pick", "RDG", "2027"], "different")]


@pytest.mark.parametrize(("once", "wrong"), [("RDG:1-10", []), ("RDG:1-20", ["pick"]), ("none", ["pick"])])
def test_what_a_team_keeps_of_another_teams_pick(world, once, wrong):
    """The Goats have the Gulls' first for 2027. once_owned has what they keep of it, and can only be read one way."""
    traded(world, ", the Gulls' 2027 first-round pick (top-10 protected)")
    put_back(world)
    settle(world, "HCG,2027,1", could="HCG RDG", terms="Gulls get it at 11-30", once=once)
    assert [row["about"][0] for row in world.compare()["serious"]] == wrong


def test_a_swap_opens_both_picks(world):
    traded(world, ", and the right to swap their 2027 second-round pick for the Goats' 2027 second-round pick")
    put_back(world)
    for pick in ("RDG,2027,2", "HCG,2027,2"):
        settle(world, pick, could="HCG RDG", terms="Gulls get the better one", once="none")
    found = world.compare()
    assert found["serious"] == [] and status(found, "pick", "HCG", "2027", "2") == "same"
    settle(world, "HCG,2027,2", owner="LKF")
    assert serious(world.compare()) == [(["pick", "HCG", "2027"], "different")]


@pytest.mark.parametrize(
    ("gulls", "day", "why"),
    [
        (", a future second-round pick", "December 28", "a future second-round pick"),
        (", the Goats' 2027 second-round pick", "TBD", "official"),
        (", the Miners' 2027 second-round pick", "December 28", "by our count nobody"),
        ("", "December 28", "names no pick"),
        (", the Goats' 2027 second-round pick", "November 3", "isn't on"),
    ],
)
def test_a_pick_that_the_list_does_not_settle_is_not_checked(world, gulls, day, why):
    """Then every pick the Goats could send can have moved, and no other can."""
    traded(world, gulls, day=day)
    put_back(world)
    settle(world, "RDG,2028,2", owner="HCG")
    found = world.compare()
    (row,) = [row for row in found["facts"] if row["about"][:2] == ["picks", "Trade 5"]]
    assert row["status"] == "not checked" and why in row["note"] and found["serious"] == []
    assert status(found, "pick", "RDG", "2028", "2") == "for a person"
    settle(world, "HCM,2027,2", owner="LKF")
    assert serious(world.compare()) == [(["pick", "HCM", "2027"], "only the job has it")]


@pytest.mark.parametrize("gone", [LIST, MOVES])
def test_without_the_list_no_pick_is_checked(world, gone):
    world.pages[gone] = rumors()  # the page of moves without the link, or a page with no trades
    world.pages[LOG] = log(WAIVED, *SWAP, TO_GULLS)
    world.job()
    answers = json.loads((world.check() / run.ANSWERS).read_text())
    assert any("list of trades" in one for one in answers["not_read"])
    assert status(world.compare(), "picks", "Trade 5", "RDG", "HCG") == "not checked"


def test_a_pick_nobody_traded_does_not_change(both):
    settle(both, "PNH,2027,2", owner="LKF")
    assert serious(both.compare()) == [(["pick", "PNH", "2027"], "only the job has it")]


def test_a_pick_the_league_took_away_is_for_a_person(both):
    settle(both, "PNH,2027,2", owner="none")
    found = both.compare()
    assert status(found, "pick", "PNH", "2027", "2") == "for a person" and found["serious"] == []


def test_a_trade_that_only_the_list_has(world):
    """Draft rights for cash: the log never shows such a trade, so a person has to look."""
    other = ("December 27", {"Foxes": "the draft rights to Caspian Thornquist", "Herons": "cash ($110,000)"})
    world.pages[LIST] = trade_list(("December 28", {"Gulls": "Abner Whitlock", "Goats": "Jasper Fairweather"}), other)
    world.job()
    world.check()
    found = world.compare()
    assert status(found, "listed trade", "Listed 2026-12-27 1") == "for a person"
    assert status(found, "draft rights", "9301") == "being checked" and found["serious"] == []
    change(world, "draft_rights.csv", "9301,PNH,2024,40,2026-06-24,,,RDG:2026-06-24:rights",
           "9301,LKF,2024,40,2026-12-27,,,RDG:2026-06-24:rights PNH:2026-12-27:rights")  # fmt: skip
    found = world.compare()
    assert status(found, "draft rights", "9301") == status(found, "traded away by", "9301") == "same"


# The words of the list

TEAMS = {"Gulls": "HCG", "Goats": "RDG", "Foxes": "LKF", "Trail Blazers": "PNH"}


@pytest.mark.parametrize(
    ("words", "teams", "giver", "keeps"),
    [
        ("the Goats' 2029 first-round pick (top-four protected)", ["RDG"], None, [1, 4]),
        ("the Goats' 2029 first-round pick (lottery protected; from Foxes)", ["RDG"], "LKF", [1, 14]),
        ("the Goats' own 2029 second-round pick (31-50 protected)", ["RDG"], None, [31, 50]),
        ("either the Goats' or Foxes' 2029 first-round pick (whichever is most favorable)", ["RDG", "LKF"], None, None),
        ("the Trail Blazers' 2029 first-round pick", ["PNH"], None, None),
        ("their own 2029 first-round pick", ["HCG"], None, None),
    ],
)
def test_what_the_words_about_a_pick_mean(words, teams, giver, keeps):
    found = trades.what_moved(f"Someone Else, {words}, and cash ($1.1MM; from Goats)", "HCG", TEAMS, {"someone else"})
    (pick,) = found["picks"]
    assert (pick["teams"], pick["giver"], pick["keeps"], pick["year"]) == (teams, giver, keeps, "2029")
    assert found["unclear"] == found["swaps"] == found["rights"] == []


@pytest.mark.parametrize(
    "words",
    [
        "a 2029 first-round pick",
        "two future second-round picks",
        "the Goats' 2029 first-round pick (protection unknown)",
        "the Wolves' 2029 first-round pick",
        "the No. 47 pick in the 2026 draft",
        "a 2030 first-round pick swap",
    ],
)
def test_words_nobody_can_be_sure_of_are_unclear(words):
    found = trades.what_moved(f"Someone and {words}", "HCG", TEAMS)
    assert found["unclear"]


def test_the_best_of_several_picks_can_be_any_of_them():
    """The Goats own both and give the better one, so each of the two can still be theirs."""
    ours = {("RDG", "2029", "1"): frozenset({"RDG"}), ("LKF", "2029", "1"): frozenset({"RDG"})}
    mine = picks.Picks(ours, could={pick: set(teams) for pick, teams in ours.items()})
    pick = {"teams": ["RDG", "LKF"], "year": "2029", "round": "1", "giver": None, "keeps": None}
    assert mine.give(pick, ["RDG"], "HCG") == ""
    assert [fact["value"] for fact in mine.facts.values()] == [["HCG", "RDG"]] * 2


# Draft rights and holds

RIGHTS = ", the draft rights to Florian Wexcombe"
HIS = "9304,LKF,2025,20,2025-06-25,yes,,none"


@pytest.fixture
def first_rounder(world, start):
    """The Goats hold a first-round pick's rights and his hold, and send both to the Gulls."""
    start["draft_rights.csv"] = start["draft_rights.csv"].replace(HIS, "9304,RDG,2025,20,2025-06-25,no,,none")
    hold = "RDG,2026-27,9304,first-round pick,3000000,,,,,made up"
    start["holds.csv"] = start["holds.csv"].replace("RDG,2026-27,,none,,,,,,made up", hold)
    traded(world, RIGHTS)
    change(world, "draft_rights.csv", "9304,RDG,2025,20,2025-06-25,no,,none",
           "9304,HCG,2025,20,2026-12-28,no,,RDG:2026-12-28:rights")  # fmt: skip
    change(world, "holds.csv", hold, hold.replace("RDG", "HCG"))
    change(world, "holds.csv", "HCG,2026-27,,none,,,,,,made up", "RDG,2026-27,,none,,,,,,made up")
    put_back(world)
    return world


def test_a_first_rounders_hold_goes_along_with_his_rights(first_rounder):
    found = first_rounder.compare()
    assert found["serious"] == []
    for what in ("hold", "draft rights", "traded away by"):
        assert status(found, what, "9304") == "same"


@pytest.mark.parametrize(
    ("name", "old", "new", "what"),
    [
        ("holds.csv", "HCG,2026-27,9304", "PNH,2026-27,9304", "hold"),
        ("holds.csv", ",3000000,", ",300000,", "hold"),
        ("draft_rights.csv", "9304,HCG", "9304,LKF", "draft rights"),
        ("draft_rights.csv", "RDG:2026-12-28:rights", "LKF:2026-12-28:rights", "traded away by"),
    ],
)
def test_a_wrong_hold_or_rights_with_the_wrong_team_are_found(first_rounder, name, old, new, what):
    change(first_rounder, name, old, new)
    assert serious(first_rounder.compare()) == [([what, "9304"], "different")]


@pytest.fixture
def held(world, start):
    """The Foxes hold free agent 9101, who signs with the Miners."""
    hold = "LKF,2026-27,9101,minimum,,8,0,,,made up"
    start["holds.csv"] = start["holds.csv"].replace("LKF,2026-27,,none,,,,,,made up", hold)
    signed = line(
        "Signing 9",
        "9101",
        "someone",
        "HCM",
        "Miners signed guard Someone to a Rest-of-Season Contract.",
        day="2026-12-29",
    )
    world.pages[LOG] = log(WAIVED, *SWAP, signed)
    world.job()
    world.check()
    return world, hold


def test_a_hold_ends_when_he_signs(held):
    world, hold = held
    found = world.compare()
    assert found["serious"] == [] and status(found, "hold", "9101") == "same"
    with (world.practice / "holds.csv").open("a") as file:
        file.write(hold + "\n")
    assert serious(world.compare()) == [(["hold", "9101"], "different")]


def test_a_hold_without_a_move(both):
    """The Gulls can't get one from nowhere."""
    change(both, "holds.csv", "HCG,2026-27,,none,,,,,,", "HCG,2026-27,9102,minimum,,1,0,,,")
    assert serious(both.compare()) == [(["hold", "9102"], "only the job has it")]


# Days


def test_when_he_can_be_traded_after_a_signing(held):
    """December 29 and three months (T11), and his new team can combine him with others then."""
    world, _ = held
    found = world.compare()
    assert status(found, "trade date", "9101") == "same"
    change(world, "trade_facts.csv", "2027-03-29", "2027-03-28")
    assert serious(world.compare()) == [(["trade date", "9101"], "different")]


@pytest.mark.parametrize(
    ("what", "old", "new"),
    [("combine date", "2027-02-28", "2027-02-10"), ("traded away by", "RDG:2026-12-28", "HCG:2026-12-28")],
)
def test_a_wrong_day_or_team_after_a_trade_is_found(both, what, old, new):
    """Whitlock came on December 28, after the 16th, so it's two months (T13). He can't go back to the Goats (L13)."""
    path = both.practice / "trade_facts.csv"
    rows = path.read_text().splitlines()
    (row,) = [one for one in rows if one.startswith(f"{WHITLOCK},")]
    assert old in row
    path.write_text("\n".join(one.replace(old, new) if one == row else one for one in rows) + "\n")
    assert serious(both.compare()) == [([what, WHITLOCK], "different")]


@pytest.mark.parametrize(
    ("name", "old", "new", "about"),
    [
        ("trade_facts.csv", "9009,no,0,0,no,2027-01-15", "9009,no,0,0,no,2027-01-10", ["trade date", "9009"]),
        ("trade_facts.csv", "9009,no,0,0,no,", "9009,no,0,0,yes,", ["rookie extension", "9009"]),
        ("draft_rights.csv", "2016-06-23,,,none", "2016-06-23,,,LKF:2026-12-10:rights", ["traded away by", "9302"]),
        ("free_agents.csv", "9102,1,1357763,none,,,,none", "9102,1,1357763,none,,,,LKF:2026-12-10:waived",
         ["traded away by", "9102"]),
    ],
)  # fmt: skip
def test_a_change_for_someone_who_did_not_move_is_found(both, name, old, new, about):
    change(both, name, old, new)
    assert serious(both.compare()) == [(about, "only the job has it")]


@pytest.mark.parametrize(
    ("day", "until"),
    [
        ("2026-12-02", "2027-01-05"),  # day 30 is Friday, January 1, so he waits through Monday the 4th
        ("2026-12-07", "2027-01-07"),
        ("2026-12-19", "2027-01-20"),  # day 30 is Monday, January 18, the King holiday
        ("2026-09-10", "2026-11-19"),  # before opening night, which is then day 1
    ],
)
def test_the_wait_after_a_claim(day, until):
    assert waits.claimed(day, "2026-10-20") == until


def test_the_day_he_can_be_combined():
    opens, deadline = "2026-10-20", "2027-02-11"
    assert waits.combined("2026-12-16", opens, deadline) == "2027-02-10"  # not February 16
    assert waits.combined("2026-12-17", opens, deadline) == "2027-02-17"
    assert waits.combined("2026-12-31", opens, deadline) == "2027-03-01"  # there is no February 31


def test_who_traded_him_away_once_he_is_waived():
    """The Goats sent him to the team that waived him, so they are free to sign him. For the Foxes that isn't clear."""
    assert waits.let_go("LKF:2026-07-10 RDG:2026-11-08", {"RDG"}) == "LKF:2026-07-10:waived"
    assert waits.let_go("RDG:2026-11-08", {"RDG"}) == waits.let_go("none", set()) == "none"


def test_a_waiver_after_a_trade_frees_the_team_that_sent_him(world):
    gone = line("Waive 9", WHITLOCK, "abner-whitlock", "HCG", day="2026-12-30")
    world.pages[LOG] = log(WAIVED, *SWAP, gone)
    world.job()
    world.check()
    found = world.compare()
    assert found["serious"] == [] and status(found, "traded away by", WHITLOCK) == "same"
    path = world.practice / "free_agents.csv"
    (row,) = [one for one in path.read_text().splitlines() if one.startswith(f"{WHITLOCK},")]
    change(world, "free_agents.csv", row, row.replace(",none,https", ",RDG:2026-12-28:waived,https"))
    assert serious(world.compare()) == [(["traded away by", WHITLOCK], "different")]


# An extension of a rookie deal


@pytest.fixture
def extended(world, start):
    """Foxes guard 9039 has an extension that starts next season. He goes to the Goats for 9054."""
    world.pages[LOG] = log(
        WAIVED,
        line("Trade 6", "9039", "someone", "RDG", "Goats received him.", giver="LKF"),
        line("Trade 6", "9054", "someone-else", "LKF", "Foxes received him.", giver="RDG"),
    )
    world.pages[LIST] = trade_list()
    world.pages[at("LKF")], world.pages[at("RDG")] = sheet("LKF"), sheet("RDG")
    world.job()
    world.check()
    return world


def test_an_extension_goes_along_in_a_trade(extended):
    found = extended.compare()
    assert found["serious"] == [] and status(found, "rookie extension", "9039") == "same"


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("rookie_extensions.csv", "24482759", "24482750"),
        ("rookie_extensions.csv", "9039,2027-28", "9054,2027-28"),
        ("trade_facts.csv", "9039,no,0,0,yes", "9039,no,0,0,no"),
    ],
)
def test_an_extension_that_is_lost_or_changed_is_found(extended, name, old, new):
    change(extended, name, old, new)
    assert (["rookie extension", "9039"], "different") in serious(extended.compare())


# Moves that a person added


def added(kind, team, player, words, day="2026-12-29"):
    return f"{day},{kind},{team},{player},Someone,{words},https://www.nba.com/{team.lower()}/news/x"


def test_what_the_old_team_owes_after_a_claim_that_a_person_added(world):
    """A claim takes the whole deal along, so the Herons owe nothing."""
    world.pages[at("LKF")] = sheet("LKF")
    world.job(added("claim", "LKF", SALTMARSH, "Foxes claimed him."))
    world.check()
    found = world.compare()
    assert found["serious"] == [] and status(found, "owed", "PNH", SALTMARSH, "2026-27") == "for a person"
    with (world.practice / "salaries.csv").open("a") as file:
        file.write(f"PNH,2026-27,{SALTMARSH},waived,1458254,0,0,,yes,,,made up\n")
    assert serious(world.compare()) == [(["owed", "PNH", SALTMARSH], "different")]


def test_dead_money_when_he_signs_elsewhere_after_a_waiver_that_a_person_added(world):
    """Winterbourne: waived by the Herons on December 29, by a person's word. The log has him with the Miners."""
    signed = line(
        "Signing 9",
        WINTERBOURNE,
        "someone",
        "HCM",
        "Miners signed guard Someone to a Rest-of-Season Contract.",
        day="2027-01-01",
    )
    world.pages[LOG] = log(WAIVED, *SWAP, signed)
    world.pages[at("PNH")] = sheet("PNH", out=(SALTMARSH, WINTERBOURNE), dead=[("Emeric Winterbourne", 3_612_737)])
    world.job(added("waive", "PNH", WINTERBOURNE, "Herons waived him."))
    world.check()
    found = world.compare()
    assert found["serious"] == []
    assert status(found, "owed", "PNH", WINTERBOURNE, "2026-27") in ("for a person", "being checked")
    path = world.practice / "salaries.csv"
    (row,) = [one for one in path.read_text().splitlines() if one.startswith("PNH,2026-27,9070,waived")]
    change(world, "salaries.csv", row, "PNH,2026-27,9070,waived,1000000,0,0,,yes,,,made up")
    assert serious(world.compare()) == [(["owed", "PNH", WINTERBOURNE], "different")]


def test_a_trade_exception_used_by_a_claim_that_a_person_added(world):
    """Winterbourne costs $3,612,737, and the Gulls have a trade exception of $6,500,000. So $2,887,263 is left (T1)."""
    news = ("Gulls Claim Emeric Winterbourne", "https://www.nba.com/hcg/news/one", "2026-12-29")
    world.pages["https://www.nba.com/hcg/news"] = team_news(news)
    world.pages[news[1]] = text_of("The Gulls have claimed Emeric Winterbourne off waivers.")
    world.pages[LOG] = log(WAIVED, line("Waive 8", WINTERBOURNE, "emeric-winterbourne", "PNH"))
    left = ("2/5/27", "TPE (Dexter Coalbrook)", 2_887_263)
    world.pages[at("HCG")] = sheet("HCG", into=(WINTERBOURNE,), exceptions=[left])
    world.job(added("claim", "HCG", WINTERBOURNE, "Gulls claimed him."))
    world.check()
    about = ("trade exception", "HCG", "Made by trading Dexter Coalbrook", "2027-02-05")
    assert world.compare()["serious"] == [] and status(world.compare(), *about) == "being checked"
    path = world.practice / "exceptions.csv"
    (row,) = [one for one in path.read_text().splitlines() if "Dexter Coalbrook" in one]
    sure = "HCG,2026-27,trade,available,2887263,2027-02-05,first apron,Made by trading Dexter Coalbrook,,made up,"
    change(world, "exceptions.csv", row, sure)
    found = world.compare()
    assert found["serious"] == [] and status(found, *about) == "for a person"
    change(world, "exceptions.csv", ",2887263,", ",2000000,")
    assert serious(world.compare()) == [(list(about[:3]), "different")]


def test_a_move_a_person_added_needs_the_saved_sources(world):
    """Without them nobody could say what it changes."""
    world.job(added("claim", "LKF", SALTMARSH, "Foxes claimed him."))
    world.check()
    (run.newest(world.mine) / run.SOURCES).unlink()
    with pytest.raises(FileNotFoundError):
        world.compare()


# Firsts that are settled together


def test_an_old_row_about_a_first_that_was_traded_has_to_go(world):
    """The Foxes' first for 2028 is open, and linked with the Gulls'. The Gulls send their share to the Goats."""
    first = ", the Gulls' 2028 first-round pick"
    traded(world, goats=first, rows=(TO_GOATS,))
    about = ("linked firsts", "HCG-2028 LKF-2028")
    assert status(world.compare(), *about) == "same"
    (row,) = [one for one in world.start["linked_firsts.csv"].splitlines() if one.startswith("HCG-2028")]
    with (world.practice / "linked_firsts.csv").open("a") as file:
        file.write(row + "\n")
    assert serious(world.compare()) == [(list(about), "different")]
    change(world, "linked_firsts.csv", row, row.replace("HCG LKF|LKF HCG", "RDG LKF|LKF RDG"))
    assert status(world.compare(), *about) == "not checked"


# What the reviews found


@pytest.mark.parametrize(
    "terms",
    [
        "Gulls get it at 1-10. Goats keep it at 11-30",
        "Gulls get it at 11-20. Goats keep it at 1-10 and 21-30",
        "At 11-30 it goes to the Goats. At 1-10 it goes to the Gulls",
        "Goats pick: at 1-10 it goes to the Gulls and at 11-30 to the Goats",
        "Goats keep it at 1-10. Foxes get it at 11-30",
        "Goats keep it at 1-10. Otherwise the Foxes get it",
        "Foxes get it at 1-20",
        "nonsense",
    ],
)
def test_protection_the_wrong_way_round_is_not_the_same(world, terms):
    traded(world, PROTECTED)
    put_back(world)
    settle(world, "RDG,2027,1", could="HCG RDG", terms=terms, once="none")
    assert status(world.compare(), "pick", "RDG", "2027", "1") == "for a person"


def test_places_in_the_second_round_start_at_31(world):
    """The Gulls own the Miners' second for 2028 and send it "top-55 protected"."""
    traded(world, goats=", the Miners' 2028 second-round pick (top-55 protected)", rows=(TO_GOATS,))
    put_back(world)
    settle(world, "HCM,2028,2", could="HCG RDG", terms="Goats get it at 56-60", once="HCG:31-55")
    found = world.compare()
    assert found["serious"] == [] and status(found, "pick", "HCM", "2028", "2") == "same"


def test_protection_on_a_pick_in_a_swap_counts(world):
    swap = ", the right to swap their 2027 second-round pick for the Goats' 2027 second-round pick (31-40 protected)"
    traded(world, swap)
    put_back(world)
    for pick in ("RDG,2027,2", "HCG,2027,2"):
        settle(world, pick, could="HCG RDG", terms="Gulls get the better one", once="none")
    assert status(world.compare(), "pick", "RDG", "2027", "2") == "for a person"


def test_how_picks_go_together_is_not_checked(world):
    traded(world, ", the right to swap their 2027 second-round pick for the Goats' 2027 second-round pick")
    put_back(world)
    settle(world, "RDG,2027,2", could="HCG RDG", terms="nonsense", once="none")
    assert status(world.compare(), "pick terms", "RDG", "2027", "2") == "not checked"


@pytest.mark.parametrize(
    "words",
    [
        "the Goats' 2029 first-round pick, which is top-10 protected",
        "the Goats' 2029 first-round pick if it lands 11-30",
        "the draft rights to Bertrand Ashcombe and Percival Lindqvist",
        "a player to be named later",
    ],
)
def test_no_word_is_left_out_without_saying_so(words):
    assert trades.what_moved(f"Someone Else, {words}, and cash", "HCG", TEAMS, {"someone else"})["unclear"]


def test_what_the_job_asks_a_person_is_not_wrong_yet(world):
    """It never moves draft rights, and never opens the pick that the other team put in a swap."""
    swap = "the right to swap their 2027 second-round pick for the Goats' 2027 second-round pick"
    traded(world, f", {swap}, and the draft rights to Bertrand Ashcombe")
    found = world.compare()
    assert found["serious"] == []
    for about in (("draft rights", "9303"), ("traded away by", "9303"), ("pick", "HCG", "2027", "2")):
        assert status(found, *about) == "being checked"


def test_a_trade_only_the_list_has_leaves_old_rows_about_firsts_alone(world):
    other = ("December 30", {"Goats": "the Gulls' 2028 first-round pick", "Gulls": "cash ($110,000)"})
    world.pages[LIST] = trade_list(other, ("December 28", {"Gulls": "Abner Whitlock", "Goats": "Jasper Fairweather"}))
    world.job()
    world.check()
    found = world.compare()
    assert found["serious"] == [] and status(found, "pick", "HCG", "2028", "1") == "for a person"


def test_a_trade_only_the_list_has_counts_before_the_first_one_in_the_log(world):
    world.pages[LOG] = log(WAIVED)
    other = ("December 27", {"Foxes": "the draft rights to Caspian Thornquist", "Herons": "cash ($110,000)"})
    later = ("January 20", {"Foxes": "the draft rights to Bertrand Ashcombe", "Goats": "cash ($110,000)"})
    world.pages[LIST] = trade_list(later, other, other)
    world.job()
    world.check()
    change(world, "draft_rights.csv", "9301,PNH,2024,40,2026-06-24,,,RDG:2026-06-24:rights",
           "9301,LKF,2024,40,2026-12-27,,,RDG:2026-06-24:rights PNH:2026-12-27:rights")  # fmt: skip
    found = world.compare()
    assert found["serious"] == [] and status(found, "draft rights", "9301") == "same"
    assert sum(row["about"][0] == "listed trade" for row in found["facts"]) == 1


def test_no_list_before_the_first_trade_is_fine(world):
    world.pages[LOG], world.pages[MOVES] = log(WAIVED), rumors()
    assert json.loads((world.check() / run.ANSWERS).read_text())["not_read"] == []


def test_a_ten_day_deal_without_a_schedule_may_not_be_over(world):
    """Nobody reads the schedule for a deal that only a person added."""
    world.job(added("signing", "HCM", "9101", "Miners signed guard Someone to a 10-Day Contract."))
    job = {name: (world.practice / name).read_text() for name in ("trade_facts.csv", "salaries.csv", "free_agents.csv")}
    world.now = NOW.replace(day=12)
    world.check()
    found = world.against()
    assert job["trade_facts.csv"].count("\n9101,") == 1
    assert found["serious"] == [] and status(found, "trade date", "9101") == "not checked"


def test_two_deals_in_a_week_are_two_moves(world):
    """A person added a 10-day deal, and the log has the one he signed after it."""
    after = line("Signing 9", "9101", "someone", "HCM", "Miners signed guard Someone to a Rest-of-Season Contract.",
                 day="2026-12-31")  # fmt: skip
    world.pages[LOG] = log(WAIVED, *SWAP, after)
    world.job(added("signing", "HCM", "9101", "Miners signed guard Someone to a 10-Day Contract.", "2026-12-28"))
    world.check()
    facts = {tuple(row["about"]): row for row in world.compare()["facts"]}
    assert facts[("trade date", "9101")]["check"] == "2027-03-31"


def test_the_day_a_two_way_player_can_be_combined_stays_as_it_is(world):
    rows = [line("Trade 6", "9062", "someone", "LKF", "Foxes received him.", giver="RDG"),
            line("Trade 6", "9039", "someone-else", "RDG", "Goats received him.", giver="LKF")]  # fmt: skip
    world.pages[LOG] = log(WAIVED, *rows)
    world.pages[at("LKF")], world.pages[at("RDG")] = sheet("LKF"), sheet("RDG")
    world.job()
    world.check()
    assert not [one for one in world.compare()["serious"] if one["about"][1] == "9062"]
    path = world.practice / "trade_facts.csv"
    (row,) = [one for one in path.read_text().splitlines() if one.startswith("9062,")]
    cells = row.split(",")
    cells[7] = "2027-06-01"
    change(world, "trade_facts.csv", row, ",".join(cells))
    assert (["combine date", "9062"], "only the job has it") in serious(world.compare())


def test_a_new_extension_that_is_traded_is_still_not_checked(world):
    signed = line("Signing 8", "9054", "someone", "RDG", "Goats re-signed guard Someone to a Rookie Scale Extension.")
    sent = line("Trade 6", "9054", "someone", "LKF", "Foxes received him.", day="2026-12-30", giver="RDG")
    world.pages[LOG] = log(WAIVED, signed, sent)
    world.check()
    answers = json.loads((run.newest(world.mine) / run.ANSWERS).read_text())
    (fact,) = [one for one in answers["facts"] if one["about"] == ["rookie extension", "9054"]]
    assert "#187" in fact["not_checked"] and fact["starts"] == "2027-28"


def test_columns_nobody_compares_are_counted(both):
    before = both.compare()["rest"]
    change(both, "picks.csv", "PNH,2027,2,PNH,,,no,", "PNH,2027,2,PNH,,,yes,")
    change(both, "draft_rights.csv", "9302,HCG,2016,45", "9302,HCG,2016,46")
    after = both.compare()["rest"]
    assert (after["picks.csv"], after["draft_rights.csv"]) == (2, 2) and "picks.csv" not in before


def test_words_about_what_comes_instead_do_not_hide_the_places(world):
    traded(world, PROTECTED)
    put_back(world)
    terms = "Goats keep it at 1-10. Gulls get it at 11-30. If the Goats keep it the Gulls get the Miners' 2029 second"
    settle(world, "RDG,2027,1", could="HCG RDG", terms=terms, once="none")
    assert status(world.compare(), "pick", "RDG", "2027", "1") == "same"


def start_with(start, pick, **cells):
    """Change a pick in the starting point, which is also what the job started with."""
    top, *table = [row.split(",") for row in start["picks.csv"].splitlines()]
    for row in table:
        if ",".join(row[:3]) == pick:
            for column, value in cells.items():
                row[top.index(column)] = value
    start["picks.csv"] = "\n".join(map(",".join, [top, *table])) + "\n"
    linked = start["linked_firsts.csv"].splitlines()  # those rows came from the terms it had
    start["linked_firsts.csv"] = "\n".join(row for row in linked if "-".join(pick.split(",")[:2]) not in row) + "\n"


def test_old_terms_on_a_pick_that_moved_are_for_a_person(world, start):
    terms = "Goats get it at 6-30. Miners keep it at 1-5"
    start_with(start, "HCM,2027,1", owner="", could_go_to="HCM RDG", terms=terms, once_owned="none")
    traded(world, ", the Miners' 2027 first-round pick (from Goats)")
    put_back(world)
    settle(world, "HCM,2027,1", could="HCG HCM", terms=terms, once="none")
    found = world.compare()
    assert status(found, "pick", "HCM", "2027", "1") == "same"
    assert status(found, "pick terms", "HCM", "2027", "1") == "for a person"


@pytest.mark.parametrize("words", ["", " (top-five protected)"])
def test_a_first_that_a_protected_first_turns_into_moves_along(world, start, words):
    """The Goats get the Miners' first for 2027 at 6-30, and for 2028 if that one stays home."""
    for year in ("2027", "2028"):
        start_with(start, f"HCM,{year},1", owner="", could_go_to="HCM RDG", terms="some terms", once_owned="none")
    traded(world, f", the Miners' 2027 first-round pick{words}")
    put_back(world)
    for year in ("2027", "2028"):
        settle(world, f"HCM,{year},1", could="HCG HCM", terms="Gulls get it at 6-30", once="none")
    found = world.compare()
    assert found["serious"] == [] and status(found, "pick", "HCM", "2028", "1") == "for a person"
    settle(world, "HCM,2028,1", could="HCM LKF", terms="Foxes get it at 6-30", once="none")
    assert (["pick", "HCM", "2028"], "only the job has it") in serious(world.compare())


@pytest.mark.parametrize("what", ["cash ($110,000)", "the draft rights to Caspian Thornquist (from Goats)"])
def test_a_team_that_only_got_cash_or_rights_is_not_in_the_log(world, what):
    traded(world, ", the Goats' 2027 second-round pick")
    gets = {"Gulls": "Abner Whitlock, the Goats' 2027 second-round pick", "Goats": "Jasper Fairweather"}
    world.pages[LIST] = trade_list(("December 28", gets | {"Foxes": what}))
    world.check()
    put_back(world)
    settle(world, "RDG,2027,2", owner="HCG")
    found = world.compare()
    assert status(found, "pick", "RDG", "2027", "2") == "same"
    assert not [row for row in found["facts"] if row["about"][0] == "listed trade"]
    settle(world, "RDG,2027,2", owner="HCM")
    assert serious(world.compare()) == [(["pick", "RDG", "2027"], "different")]


def test_a_change_about_someone_waived_on_the_starting_day_is_shown(world):
    """He was already gone at the start, so the job leaves that waiver to a person."""
    world.pages[LOG] = log(WAIVED, *SWAP, line("Waive 8", "9102", "someone", "HCM", day="2026-12-26"))
    world.job()
    world.check()
    assert not [one for one in world.compare()["serious"] if one["about"][1] == "9102"]
    change(world, "free_agents.csv", "9102,1,1357763,none,,,,none", "9102,1,1357763,none,,,,LKF:2026-12-10:waived")
    assert status(world.compare(), "traded away by", "9102") == "for a person"


def test_places_that_a_second_cannot_land_at_are_not_read():
    words = "the Goats' 2029 second-round pick (top-four protected)"
    assert trades.what_moved(words, "HCG", TEAMS)["unclear"]


@pytest.mark.parametrize("words", ["top-10 protected in 2027", "protections unknown"])
def test_protection_that_cannot_be_read_leaves_the_pick_to_a_person(world, words):
    traded(world, f", the Goats' 2027 first-round pick ({words})")
    put_back(world)
    about = ("pick", "RDG", "2027", "1")
    settle(world, "RDG,2027,1", could="HCG RDG", terms="Goats keep it at 1-10. Gulls get it at 11-30", once="none")
    found = world.compare()
    assert found["serious"] == [] and status(found, *about) == "for a person"
    settle(world, "RDG,2027,1", owner="HCG")
    assert status(world.compare(), *about) == "for a person"
    settle(world, "RDG,2027,1", could="LKF RDG", terms="Goats keep it at 1-10. Foxes get it at 11-30", once="none")
    assert (["pick", "RDG", "2027"], "different") in serious(world.compare())


def test_a_later_first_that_moved_for_good_is_not_what_a_protected_one_turns_into(world):
    traded(world, PROTECTED)
    put_back(world)
    settle(world, "RDG,2027,1", could="HCG RDG", terms="Goats keep it at 1-10. Gulls get it at 11-30", once="none")
    settle(world, "RDG,2028,1", owner="HCG")
    assert (["pick", "RDG", "2028"], "only the job has it") in serious(world.compare())


def test_a_second_of_another_team_can_come_instead(world, start):
    """The Goats get the Miners' first at 6-30, or else the Foxes' second. The list says nothing about either."""
    start_with(start, "HCM,2027,1", owner="", could_go_to="HCM RDG", terms="some terms", once_owned="none")
    start_with(start, "LKF,2028,2", owner="", could_go_to="LKF RDG", terms="some terms", once_owned="none")
    traded(world, ", the Miners' 2027 first-round pick")
    put_back(world)
    settle(world, "HCM,2027,1", could="HCG HCM", terms="Gulls get it at 6-30", once="none")
    settle(world, "LKF,2028,2", could="HCG LKF", terms="Gulls get it if the Miners keep theirs", once="none")
    found = world.compare()
    assert found["serious"] == [] and status(found, "pick", "LKF", "2028", "2") == "for a person"


@pytest.mark.parametrize("words", ["", " (top-10 protected)"])
@pytest.mark.parametrize("instead", ["HCG,2028,1", "LKF,2028,2"])
def test_a_protected_pick_and_what_comes_instead_can_go_back_home(world, start, words, instead):
    """The Goats have the Gulls' first at 11-30, or else another pick. They send it back, and both are settled."""
    start_with(start, "HCG,2027,1", owner="", could_go_to="HCG RDG", terms="some terms", once_owned="none")
    start_with(start, instead, owner="", could_go_to="HCG RDG", terms="some terms", once_owned="none")
    traded(world, f", the Gulls' 2027 first-round pick{words}")
    put_back(world)
    settle(world, "HCG,2027,1", owner="HCG")
    settle(world, instead, owner="HCG")
    found = world.compare()
    assert found["serious"] == [] and status(found, "pick", *instead.split(",")) == "for a person"
