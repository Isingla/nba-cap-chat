"""A protected pick with a fallback, the pick that goes if it stays (rules P1 to P5), asked through the command line.

The answers were worked out by hand from the by-laws (7.03) and the CBA (Article VII 2(f)). Someone who hadn't seen them
worked out the same eight cases for the Stepien rule and the seven-draft limit, and agreed.

Here the Foxes, the Gulls and the Miners have all their own picks, and the Goats' 2028 first is frozen.
"""

import pytest
from test_trade import check, team

TEAMS = {"Gulls": "HCG", "Miners": "HCM", "Foxes": "LKF", "Goats": "RDG", "Herons": "PNH"}
BEST = "Gulls get the better of the Gulls and Foxes picks,no,,made up,none"
OWNED = {
    f"HCG,2028,1,,HCG LKF,{BEST}": "HCG,2028,1,HCG,,,no,,made up,",
    f"LKF,2028,1,,HCG LKF,{BEST}": "LKF,2028,1,LKF,,,no,,made up,",
    "HCM,2027,1,,HCM LKF,Foxes get it at 6-30. Miners keep it at 1-5,no,,made up,none": "HCM,2027,1,HCM,,,no,,made up,",
}
FALLBACK = "2028 first top-10 protected, then 2029 first"


@pytest.fixture
def league(league):
    for old, new in OWNED.items():
        league("picks.csv", old, new)
    league(
        "linked_firsts.csv", "HCG-2028 LKF-2028,HCG LKF|LKF HCG,,1-29 2-30|2-30 1-29\nHCM-2027,HCM|LKF,,1-5|6-30\n", ""
    )
    path = league.folder / "picks.csv"
    rows = [f"{t},{y},{r},{t},,,no,,made up,\n" for t in TEAMS.values() for y in range(2029, 2034) for r in (1, 2)]
    path.write_text(path.read_text() + "".join(rows))
    return league


def holds(pick, owner="LKF"):
    """An edit that gives another team's pick to the Foxes."""
    return ("picks.csv", f"{pick},{pick[:3]},", f"{pick},{owner},")


def pick_checks(move, name, rule):
    return [c for c in team(move, TEAMS[name])["checks"] if c["about"] == "draft pick" and c["rule"] == rule]


def results(move, name, rule):
    return [c["result"] for c in pick_checks(move, name, rule)]


@pytest.mark.parametrize(
    ("sends", "has", "verdict", "what"),
    [
        (FALLBACK, None, "legal", None),
        (f"{FALLBACK}, 2031 first", None, "legal", None),
        (f"{FALLBACK}, 2030 first", None, "not legal", "2029 and 2030"),
        (f"{FALLBACK}, 2027 first", None, "not legal", "2027 and 2028"),
        (f"{FALLBACK}, 2030 first", "HCM,2028,1", "not legal", "2029 and 2030"),
        (f"{FALLBACK}, 2030 first", "HCM,2029,1", "legal", None),
        ("2033 first top-10 protected, then 2034 first", None, "not legal", "2034 pick is too far away"),
        ("2033 first top-10 protected, then 2033 second", None, "legal", None),
    ],
)
def test_a_fallback_is_judged_by_every_way_it_could_turn_out(trade, sends, has, verdict, what):
    move = trade("Foxes", f"Vanterpool, {sends}", "Gulls", "Cormac Thistlewood", edits=[holds(has)] if has else [])
    assert move["verdict"] == verdict
    said = [c["what"] for c in team(move, "LKF")["checks"] if c["about"] == "draft pick" and c["what"]]
    assert len(said) == bool(what) and all(what in one for one in said)


@pytest.mark.parametrize(
    ("sends", "rule", "result", "what"),
    [
        ("2027 first top-4 protected, then 2028 first", "P3", "broken", "2028 first is frozen"),
        ("2029 first top-4 protected, then 2030 first from the Gulls", "P5", "broken", "it goes to the Gulls"),
        ("2032 second top-40 protected, then 2034 second", "P2", "broken", "2034 pick is too far away"),
        # The league's words name newly traded picks. That a pick that comes later is one too is our reading
        ("2027 first top-4 protected, then 2029 first top-14 protected", "P4", "likely broken", "top-14"),
        ("2029 first top-14 protected, then 2030 first", "P4", "broken", "top-14"),
        ("2029 first top-4 protected, then 2030 first top-11 protected", "P4", "pass", None),
    ],
)
def test_every_step_is_checked(trade, sends, rule, result, what):
    move = trade("Goats", f"9053, {sends}", "Gulls", "9006")
    (bad,) = [c for c in pick_checks(move, "Goats", rule) if c["result"] == result][-1:]
    assert what is None or what in bad["what"]
    if what:
        assert move["verdict"] == {"broken": "not legal", "likely broken": "likely not legal"}[result]


def test_a_pick_held_only_on_terms_as_a_later_step_gives_cant_tell(trade):
    """No source says if that counts as adding protection. The Foxes get the Miners' 2029 first only at 11-30."""
    terms = [
        ("picks.csv", "HCM,2029,1,HCM,,", "HCM,2029,1,,HCM LKF,Foxes get it at 11-30"),
        ("linked_firsts.csv", "PNH-2028,", "HCM-2029,HCM|LKF,,1-10|11-30\nPNH-2028,"),
    ]
    sends = "Vanterpool, 2028 first top-4 protected, then 2029 first from the Miners"
    move = trade("Foxes", sends, "Gulls", "Cormac Thistlewood", edits=terms)
    assert (move["verdict"], results(move, "Foxes", "P5")) == ("can't tell", ["pass", "unclear"])


def test_a_second_nobody_has_settled_does_not_blur_the_stepien_rule(trade):
    """Which of two teams gets the Foxes' 2030 second doesn't change who has their firsts."""
    terms = [("picks.csv", "LKF,2030,2,LKF,,", "LKF,2030,2,,HCM LKF,Miners get it at 45-60")]
    sends = "Vanterpool, 2029 first top-4 protected, then 2030 second"
    move = trade("Foxes", sends, "Gulls", "Cormac Thistlewood", edits=terms)
    assert (move["verdict"], results(move, "Foxes", "P1")) == ("legal", ["pass"])


def test_a_fallback_that_is_too_far_away_still_counts_for_the_stepien_rule(trade):
    move = trade("Foxes", "2033 first top-10 protected, then 2034 first, 2032 first", "Gulls", "9006")
    assert (results(move, "Foxes", "P1"), results(move, "Foxes", "P2")) == (["broken"], ["pass", "broken", "pass"])


def test_a_first_cannot_be_sold_as_a_later_step_either(trade):
    move = trade("Foxes", "2029 second top-45 protected, then 2030 first", "Herons", "cash")
    assert results(move, "Foxes", "P6") == ["broken"]


# What people type

SAME = "2029 first, top-4 protected, then 2030 first, top-4 protected, then 2030 second"


@pytest.mark.parametrize(
    ("typed", "name"),
    [
        ("2029 first top-4 protected, then 2030 first top-4 protected, then 2030 second", SAME),
        ("2029 first top-4 protected then 2030 first top-4 protected then 2030 second", SAME),
        ("2029 first (top 4 protected), then a 2030 first (top 4 protected), otherwise a 2030 second", SAME),
        ("2029 first top-4 protected, rolls over to 2030 first top-4 protected, then becomes a 2030 second", SAME),
        ("2029 first to the Herons top-4 protected, then 2030 first top-4 protected, then 2030 second", SAME),
        ("2029 first top-4 protected, then 2030 first top-4 protected, then 2030 second to the Herons", SAME),
        ("2029 first top-4 protected, then nothing", "2029 first, top-4 protected"),
        ("2029 first top-4 protected, then 2030 first top-3 protected, then nothing is owed", None),
        (
            "2029 first top-4 protected, then 2030 and 2031 seconds",
            "2029 first, top-4 protected, then 2030 second and 2031 second",
        ),
        ("2029 first top-4 protected, or nothing", "2029 first, top-4 protected"),
        (
            "2029 first top-4 protected, then 2030, 2031 and 2032 seconds",
            "2029 first, top-4 protected, then 2030 second, 2031 second and 2032 second",
        ),
        (
            "2029 first top-4 protected, then 2030 second, and 2031 second",
            "2029 first, top-4 protected, then 2030 second and 2031 second",
        ),
        (
            "2029 first top-4 protected, then 2030 second and 2031 second",
            "2029 first, top-4 protected, then 2030 second and 2031 second",
        ),
        ("2029 second top-45 protected, then 2030 second", "2029 second, top-45 protected, then 2030 second"),
        (
            "2029 first top-4 protected, then 2030 second from the Miners",
            "2029 first, top-4 protected, then 2030 second from the Miners",
        ),
    ],
)
def test_the_ways_to_write_what_comes_after(trade, typed, name):
    move = trade("Foxes", f"{typed}, 2033 second", "Herons", "9063", edits=[holds("HCM,2030,2")])
    assert [a["name"] for a in team(move, "LKF")["sends_assets"]] == [
        name or "2029 first, top-4 protected, then 2030 first, top-3 protected",
        "2033 second",
    ]


@pytest.mark.parametrize(
    ("typed", "problem"),
    [
        ("2029 first, then 2030 first", "has no protection, so it always goes"),
        ("2029 first, then nothing", "has no protection, so it always goes"),
        ("2029 first top-4 protected, then 2030 first, then 2031 first", "has no protection, so it always goes"),
        ("2029 first top-4 protected, then 2028 first", "would already be gone"),
        ("2029 first top-4 protected, then 2029 first", "same pick in it twice"),
        ("2029 first top-4 protected, then the moon", "has to be one pick"),
        ("2029 first top-4 protected, then", "has to be one pick"),
        ("2029 first top-4 protected, then 2030 first swap", "has a swap and a pick that comes after"),
        ("2029 first top-4 protected, then 2030 first top-4 protected and 2031 second", "several picks in one step"),
        ("2029 first top-4 protected, then 2030 second and 2031 second, then 2032 second", "several picks in one step"),
        ("2029 first top-4 protected, then a first two years after the first one is sent", "can't be typed yet"),
        ("2029 first two years after the 2027 first is sent", "can't be typed yet"),
        ("2029 first once the 2027 first is sent", "can't be typed yet"),
        ("2029 first that the Foxes can defer to 2030", "by choice"),
        ("2029 first top-4 protected, option to delay to 2030", "by choice"),
        ("2029 first top-4 protected, the Foxes can choose to send it in 2030", "by choice"),
        ("2029 first top-4 protected, then 2030 first to the Gulls", "isn't the other team"),
    ],
)
def test_what_comes_after_that_we_cannot_read_is_asked_about(ask, league, typed, problem):
    (question,) = ask("trade", "Foxes", typed, "Herons", "9063", "--data", league.folder, code=1)["questions"]
    assert problem in question["problem"] and question["about"] == "pick"


def test_the_same_pick_cannot_be_a_fallback_and_on_its_own(ask, league):
    sides = ("Foxes", f"{FALLBACK}, 2029 first", "Herons", "9063", "--data", league.folder)
    assert [q["problem"] for q in ask("trade", *sides, code=1)["questions"]] == ["has the same pick in it twice"]


def test_a_choice_of_picks_with_fallbacks_can_be_typed_as_it_is(ask, league):
    """The Foxes don't have their own 2030 first, and hold two others."""
    for edit in (("picks.csv", "LKF,2030,1,LKF", "LKF,2030,1,HCG"), holds("HCM,2030,1"), holds("PNH,2030,1")):
        league(*edit)
    typed = "2029 first top-4 protected, then 2030 first top-5 protected, then 2031 second"
    sides = lambda sent: ("Foxes", sent, "Herons", "9063", "--data", league.folder)  # noqa: E731
    (question,) = ask("trade", *sides(typed), code=1)["questions"]
    assert len(question["options"]) == 2
    (move,) = ask("trade", *sides(question["options"][0]["id"]))["moves"]
    (sent,) = team(move, "LKF")["sends_assets"]
    assert sent["name"] == (
        "2029 first, top-4 protected, then 2030 first from the Miners, top-5 protected, then 2031 second"
    )


# The answer


def test_every_fallback_in_words(words, league):
    typed = "Vanterpool, 2029 first top-4 protected, then 2030 first top-3 protected, then 2030 second and 2031 second"
    said = words("trade", "Foxes", typed, "Gulls", "Cormac Thistlewood", "--data", league.folder)
    for line in [
        "2029 first, top-4 protected, then 2030 first, top-3 protected, then 2030 second and 2031 second",
        "The 2029 first stays if it lands 1-4. Then the 2030 first goes instead, unless it stays too.",
        "The 2030 first stays if it lands 1-3. Then the 2030 second and the 2031 second go instead.",
        "This doesn't cover a team choosing to put a pick off to a later year.",
    ]:
        assert line in said


def sheets_after(ask, league, *sides):
    answer = ask("trade", *sides, "--data", league.folder)
    assert answer["moves"][0]["verdict"] == "legal"
    return {sheet["team"]["id"]: sheet["picks"] for sheet in answer["cap_sheets"]}


def placed(sheets, pick):
    """Which part of each team's list a pick is in, and its terms."""
    found = {
        id_: (part, p["terms"])
        for id_, parts in sheets.items()
        for part in ("owns", "owes", "depends", "unclear")
        for p in parts[part]
        if (p["from"]["id"], p["year"], p["round"]) == pick
    }
    return {id_: part for id_, (part, _) in found.items()}, {terms for _, terms in found.values()}


def test_after_the_trade_each_pick_says_who_can_get_it_and_when(ask, league):
    typed = "Vanterpool, 2029 first top-4 protected, then 2030 first top-3 protected, then 2030 second, 2032 second"
    sheets = sheets_after(ask, league, "Foxes", typed, "Gulls", "Cormac Thistlewood")
    either = {"LKF": "depends", "HCG": "depends"}
    ours = "the 2029 first from the Foxes lands 1-4"
    assert placed(sheets, ("LKF", 2029, 1)) == (
        either,
        {"The Gulls get it, unless this one lands 1-4. Otherwise the Foxes keep it."},
    )
    assert placed(sheets, ("LKF", 2030, 1)) == (
        either,
        {f"The Gulls get it only if {ours}, unless this one lands 1-3. Otherwise the Foxes keep it."},
    )
    assert placed(sheets, ("LKF", 2030, 2)) == (
        either,
        {f"The Gulls get it only if {ours} and the 2030 first from the Foxes lands 1-3. Otherwise the Foxes keep it."},
    )
    assert placed(sheets, ("LKF", 2032, 2))[0] == {"LKF": "owes", "HCG": "owns"}
    assert placed(sheets, ("LKF", 2031, 1))[0] == {"LKF": "owns"}


# Real trades, with made-up teams. The terms are from Hoops Rumors. checks/real_fallbacks.py compares with our list.


@pytest.mark.parametrize(
    ("typed", "picks"),
    [
        # Heat to Hornets, January 2024. It was top-14, which the league has banned since. 11 stands in for it
        ("2027 first top-11 protected, then 2028 first", [(2027, 1), (2028, 1)]),
        # Warriors to Wizards, July 2023
        ("2030 first top-20 protected, then 2030 second", [(2030, 1), (2030, 2)]),
        # Nuggets to Thunder, June 2022
        (
            "2027 first top-5 protected, then 2028 first top-5 protected, then 2029 first top-5 protected, "
            "then 2029 second",
            [(2027, 1), (2028, 1), (2029, 1), (2029, 2)],
        ),
    ],
)
def test_the_fallbacks_of_real_trades(ask, league, typed, picks):
    sheets = sheets_after(ask, league, "Foxes", f"Vanterpool, {typed}", "Gulls", "Cormac Thistlewood")
    on_terms = {(p["year"], p["round"]) for p in sheets["LKF"]["depends"] if p["from"]["id"] == "LKF"}
    assert (
        on_terms
        == set(picks)
        == {(p["year"], p["round"]) for p in sheets["HCG"]["depends"] if p["from"]["id"] == "LKF"}
    )


def test_a_lottery_protected_pick_with_a_fallback_is_not_allowed_any_more(trade):
    move = trade("Foxes", "Vanterpool, 2027 first lottery protected, then 2028 first", "Gulls", "Cormac Thistlewood")
    assert (move["verdict"], results(move, "Foxes", "P4")) == ("not legal", ["broken"])


# Rule T19: a pick that is sure to arrive counts as dealing with the other team, whichever one it is


@pytest.mark.parametrize(
    ("typed", "result"),
    [
        ("2027 second top-40 protected, then 2028 second", "pass"),
        ("2027 second top-40 protected, then 2028 second top-40 protected", "we say broken"),
        ("2027 second top-40 protected, then nothing", "we say broken"),
    ],
)
def test_a_fallback_that_always_ends_in_a_pick_counts_as_dealing_with_the_other_team(trade, typed, result):
    move = trade(
        "Gulls",
        f"9006 to Goats, {typed} to Herons",
        "Goats",
        "9053 to Gulls, 9055 to Herons",
        "Herons",
        "9070 to Goats",
    )
    assert check(move, "HCG", "touch")["result"] == result


def test_a_first_that_older_terms_may_send_elsewhere_gives_cant_tell_about_what_comes_after(trade):
    """The Miners get the Foxes' 2028 first at 11-30. Do the Gulls then get the 2029 first? No source says."""
    terms = [
        ("picks.csv", "LKF,2028,1,LKF,,", "LKF,2028,1,,HCM LKF,Miners get it at 11-30"),
        ("linked_firsts.csv", "PNH-2028,", "LKF-2028,HCM|LKF,,11-30|1-10\nPNH-2028,"),
    ]
    move = trade("Foxes", f"Vanterpool, {FALLBACK}", "Gulls", "Cormac Thistlewood", edits=terms)
    assert (move["verdict"], results(move, "Foxes", "P1")) == ("can't tell", ["unclear"])
    (doubt,) = [d["what"] for d in team(move, "LKF")["unclear"] if d["rule"] == "P1"]
    assert "2028 and 2029" in doubt and "older terms" in doubt


def test_whichever_of_two_firsts_a_team_gets_can_come_first(ask, league):
    """The Gulls always get one of two 2028 firsts. If it stays, they still have it, so nothing is unclear."""
    league("picks.csv", "HCG,2028,1,HCG,,", "HCG,2028,1,,HCG LKF,Gulls get the better of the two")
    league("picks.csv", "LKF,2028,1,LKF,,", "LKF,2028,1,,HCG LKF,Gulls get the better of the two")
    league("linked_firsts.csv", "PNH-2028,", "HCG-2028 LKF-2028,HCG LKF|LKF HCG,,1-29 2-30|2-30 1-29\nPNH-2028,")
    sides = ("Gulls", "2028 first top-4 protected, then 2030 first", "Herons", "2033 second")
    (move,) = ask("trade", *sides, "--data", league.folder)["moves"]
    assert results(move, "Gulls", "P1") == ["broken"]  # the Goats have their 2027 first
    league("picks.csv", "HCG,2027,1,RDG", "HCG,2027,1,HCG")
    (move,) = ask("trade", *sides, "--data", league.folder)["moves"]
    assert results(move, "Gulls", "P1") == ["pass"]


def test_who_gets_it_can_be_said_before_what_it_turns_into(ask, league):
    for typed in (
        "2029 first top-4 protected to the Gulls, if not 2030 second",
        "2029 first top-4 protected to the Gulls becomes a 2030 second",
    ):
        sides = ("Foxes", typed, "Gulls", "2033 second to Herons", "Herons", "2033 second to Foxes")
        (move,) = ask("trade", *sides, "--data", league.folder)["moves"]
        (sent,) = team(move, "LKF")["sends_assets"]
        assert (sent["name"], sent["to_team"]["id"]) == ("2029 first, top-4 protected, then 2030 second", "HCG")


@pytest.mark.parametrize(
    ("typed", "edits"),
    [
        # The Foxes have a first in 2028 either way, so the Stepien rule alone would call this fine
        (
            "2028 first from the Foxes top-10 protected, then 2030 second",
            [
                ("picks.csv", "LKF,2028,1,LKF,,", "LKF,2028,1,,HCM LKF,Miners get it at 11-30"),
                ("linked_firsts.csv", "PNH-2028,", "LKF-2028,HCM|LKF,,11-30|1-10\nPNH-2028,"),
                holds("HCM,2028,1"),
            ],
        ),
        (
            "2031 second top-40 protected, then 2032 second",
            [("picks.csv", "LKF,2031,2,LKF,,", "LKF,2031,2,,HCM LKF,Miners get it at 45-60")],
        ),
    ],
)
def test_older_terms_on_the_first_pick_are_said_even_when_no_other_rule_minds(trade, typed, edits):
    move = trade("Foxes", f"Vanterpool, {typed}", "Gulls", "Cormac Thistlewood", edits=edits)
    assert move["verdict"] == "can't tell"
    assert any("older terms" in d["what"] for d in team(move, "LKF")["unclear"] if d["rule"] == "P5")


def test_older_terms_stay_in_what_the_cap_sheet_says(ask, league):
    league("picks.csv", "LKF,2031,2,LKF,,", "LKF,2031,2,,HCM LKF,Miners get it at 45-60.")
    sides = ("Foxes", "Vanterpool, 2029 first top-4 protected, then 2031 second", "Gulls", "Cormac Thistlewood")
    answer = ask("trade", *sides, "--data", league.folder)
    sheets = {sheet["team"]["id"]: sheet["picks"] for sheet in answer["cap_sheets"]}
    (terms,) = placed(sheets, ("LKF", 2031, 2))[1]
    assert terms == (
        "Miners get it at 45-60. The Gulls get it only if the 2029 first from the Foxes lands 1-4. "
        "That counts only if it would have gone to the Foxes."
    )


def test_every_way_it_can_turn_out_is_listed_once(trade):
    typed = "2029 first top-4 protected, then 2030 first top-3 protected, then 2030 second and 2031 second"
    (sent,) = team(trade("Foxes", typed, "Herons", "9063"), "LKF")["sends_assets"]
    assert sent["ways"] == [["2029 first"], ["2030 first"], ["2030 second", "2031 second"]]
    (sent,) = team(trade("Foxes", "2029 first top-4 protected", "Herons", "9063"), "LKF")["sends_assets"]
    assert sent["ways"] == [["2029 first"], []]


def test_two_firsts_from_one_year_are_told_apart(words, league):
    league(*holds("HCM,2029,1"))
    sides = ("Foxes", "own 2029 first top-4 protected, then 2029 first from the Miners", "Herons", "9063")
    said = words("trade", *sides, "--data", league.folder)
    assert "The 2029 first stays if it lands 1-4. Then the 2029 first from the Miners goes instead." in said


def test_a_pick_after_a_comma_is_said_to_go_either_way(words, league):
    sides = ("Foxes", "2029 first top-4 protected, then 2030 second, 2031 second", "Herons", "9063")
    said = words("trade", *sides, "--data", league.folder)
    assert "The 2031 second isn't part of that, so it goes either way." in said
