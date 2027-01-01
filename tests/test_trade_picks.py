"""Picks, swaps, draft rights and cash in a trade (rules P1 to P6 and M4), asked through the command line.

The answers were worked out by hand from the league by-laws (7.03), the CBA (Article VII 2(e), 2(f) and 8(a)) and the
league's note on the new lottery. Someone who hadn't seen the code or its answers worked out the same cases, and agreed.

In the made-up league the Gulls gave the Goats their 2027 first, and always get one of the Gulls and Foxes 2028 firsts.
The Miners keep their 2027 first only at 1-5. Nobody knows who gets the Herons' 2028 first.
"""

import pytest
from test_trade import SECOND, check, open_rules, team

PLAYERS = {"Gulls": "9006", "Goats": "9053", "Foxes": "9033", "Herons": "9063", "Miners": "9021"}
TEAMS = {"Gulls": "HCG", "Miners": "HCM", "Foxes": "LKF", "Goats": "RDG", "Herons": "PNH"}
SECOND_APRON = 221_686_000


@pytest.fixture
def trade(ask, league):
    """Check a trade on a day. Every team has its own picks from 2029 to 2033, unless a test changes that."""
    path = league.folder / "picks.csv"
    rows = [f"{t},{y},{r},{t},,,no,,made up,\n" for t in TEAMS.values() for y in range(2029, 2034) for r in (1, 2)]
    path.write_text(path.read_text() + "".join(rows))

    def run(*sides, on=None, edits=()):
        for edit in edits:
            league(*edit)
        (move,) = ask("trade", *sides, *(["--on", on] if on else []), "--data", league.folder)["moves"]
        return move

    return run


def pick_rules(move, name, result="broken"):
    return {
        c["rule"] for c in team(move, TEAMS[name])["checks"] if c["about"] == "draft pick" and c["result"] == result
    }


def doubts(move, name):
    return [d["what"] for d in team(move, TEAMS[name])["unclear"]]


# One illegal trade for each rule


@pytest.mark.parametrize(
    ("rule", "sides", "on", "what"),
    [
        ("P1", ("Foxes", "9033, 2029 first, 2030 first", "Gulls", "9006"), None, "2029 and 2030"),
        ("P2", ("Foxes", "9033, 2034 second", "Gulls", "9006"), None, "The last draft a team can trade now is 2033"),
        ("P3", ("Goats", "9053, 2028 first", "Gulls", "9006"), None, "Goats' 2028 first is frozen"),
        ("P4", ("Foxes", "9033, 2029 first lottery protected", "Gulls", "9006"), None, "top-14 protection"),
        ("P5", ("Gulls", "9006, own 2027 first", "Foxes", "9033"), None, "it goes to the Goats"),
        ("P6", ("Foxes", "2029 first", "Herons", "$5,000,000"), "2027-01-20", "only gets cash"),
    ],
)
def test_an_illegal_trade_for_each_rule(trade, rule, sides, on, what):
    move = trade(*sides, on=on)
    assert move["verdict"] == "not legal" and rule in move["rules"]
    assert pick_rules(move, sides[0]) == {rule}
    (said,) = [c["what"] for c in team(move, TEAMS[sides[0]])["checks"] if c["about"] == "draft pick" and c["what"]]
    assert what in said


# P1, the Stepien rule


@pytest.mark.parametrize(
    ("giver", "sends", "taker", "gets", "result"),
    [
        ("Gulls", "2028 first", "Goats", "", "broken"),  # its 2027 first is gone
        ("Goats", "2027 first from the Gulls", "Gulls", "", "pass"),  # another team's first counts, and it has its own
        ("Foxes", "own 2027 first", "Gulls", "", "pass"),  # it always gets one of two in 2028
        ("Herons", "2027 first", "Gulls", "", "broken"),  # nobody ever says it gets its own 2028 first
        ("Herons", "2027 first top-4 protected", "Gulls", "", "broken"),  # it could still go
        ("Herons", "2027 first", "Goats", "2027 first from the Gulls", "pass"),
        ("Herons", "2027 first", "Goats", "2027 first from the Gulls top-4 protected", "broken"),
        ("Miners", "2029 first", "Gulls", "", "pass"),
        ("Miners", "2028 first", "Gulls", "", "unclear"),  # it may lose its 2027 first, but may get the Herons' 2028
        ("Foxes", "2029 first, 2031 first", "Gulls", "", "pass"),
        ("Foxes", "2032 first, 2033 first", "Gulls", "", "broken"),
        ("Foxes", "2029 second, 2030 second", "Gulls", "", None),  # only firsts count
        ("Foxes", "2029 first swap, 2030 first", "Gulls", "", "pass"),  # a swap always leaves it one
    ],
)
def test_no_first_two_years_in_a_row(trade, giver, sends, taker, gets, result):
    back = ", ".join(filter(None, [PLAYERS[taker], gets]))
    move = trade(giver, f"{PLAYERS[giver]}, {sends}", taker, back)
    assert [c["result"] for c in team(move, TEAMS[giver])["checks"] if c.get("rule") == "P1"] == (
        [result] if result else []
    )


def test_a_gap_that_was_already_there_is_not_held_against_the_trade(trade):
    gone = [("picks.csv", f"LKF,{year},1,LKF", f"LKF,{year},1,none") for year in (2030, 2031)]
    move = trade("Foxes", "9033, 2033 first", "Gulls", "9006", edits=gone)
    assert pick_rules(move, "Foxes") == set()
    move = trade("Foxes", "9033, 2029 first", "Gulls", "9006")
    assert pick_rules(move, "Foxes") == {"P1"}  # 2029 and 2030 is a gap this trade makes


def test_a_pick_it_gets_in_one_of_two_years_is_not_enough(trade):
    """It owes its 2029 first, or its 2030 first if that one stays. It can't send its 2031 first, since 2030 may go."""
    linked = [
        ("picks.csv", "LKF,2029,1,LKF,,", "LKF,2029,1,,HCG LKF,Gulls get it at 9-30"),
        ("picks.csv", "LKF,2030,1,LKF,,", "LKF,2030,1,,HCG LKF,Gulls get it if they don't get the 2029 first"),
        ("linked_firsts.csv", "HCM-2027,", "LKF-2029 LKF-2030,HCG LKF|LKF HCG,,9-30 1-30|1-8 1-30\nHCM-2027,"),
    ]
    move = trade("Foxes", "9033, 2031 first", "Gulls", "9006", edits=linked)
    assert pick_rules(move, "Foxes") == {"P1"}
    assert pick_rules(trade("Foxes", "9033, 2032 first", "Gulls", "9006"), "Foxes") == set()


def test_not_knowing_how_picks_are_linked_is_said(trade):
    unlinked = [("linked_firsts.csv", "HCG-2028 LKF-2028,HCG LKF|LKF HCG,,1-29 2-30|2-30 1-29\n", "")]
    move = trade("Foxes", "Vanterpool, own 2027 first", "Gulls", "Cormac Thistlewood", edits=unlinked)
    assert (move["verdict"], open_rules(move, "LKF")) == ("can't tell", {"P1"})
    assert "how the picks it could still get are linked" in doubts(move, "Foxes")[0]


# P2 to P4


def test_the_next_year_of_picks_opens_when_the_draft_is_over(trade):
    """Nobody has set the day of the 2027 draft. Trades reopen for players whose deals run on."""
    move = trade("Foxes", "2033 second", "Gulls", "2032 second", on="2027-06-14")
    assert pick_rules(move, "Foxes") == pick_rules(move, "Foxes", "unclear") == set()
    move = trade("Foxes", "2034 second", "Gulls", "2032 second", on="2027-06-14")
    assert pick_rules(move, "Foxes") == {"P2"}
    move = trade("Foxes", "2034 second", "Gulls", "2032 second", on="2027-06-29")
    assert pick_rules(move, "Foxes", "unclear") == {"P2"}
    move = trade("Foxes", "2027 first", "Gulls", "2032 second", on="2027-06-29")
    assert "P5" in pick_rules(move, "Foxes", "unclear")


@pytest.mark.parametrize("terms", ["", " top-4 protected", " swap"])
def test_a_frozen_pick_cannot_be_sent_protected_or_swapped_either(trade, terms):
    move = trade("Goats", f"9053, 2028 first{terms}", "Herons", "9063")
    assert "P3" in pick_rules(move, "Goats")


def test_nobody_can_get_the_right_to_swap_for_a_frozen_pick_either(trade):
    move = trade("Gulls", "9006, 2028 first swap", "Goats", "9053")
    assert pick_rules(move, "Gulls") == {"P3"}


@pytest.mark.parametrize(
    ("protection", "year", "result"),
    [
        *[(f"top-{n} protected", 2029, "broken") for n in (12, 13, 14, 15)],
        *[(f"top-{n} protected", 2029, "pass") for n in (1, 11, 16, 20)],
        ("lottery protected", 2029, "broken"),
        # The league names no years, and its lottery ends in 2029
        *[(f"top-{n} protected", 2030, "unclear") for n in (12, 13, 14, 15)],
        *[(f"top-{n} protected", 2030, "pass") for n in (11, 16)],
        ("lottery protected", 2031, "unclear"),
        ("protected 5-14", 2030, "unclear"),
        ("top-14 protected swap", 2030, "unclear"),
        ("protected 5-14", 2029, "unclear"),
        ("5-10 protected", 2029, "pass"),
        ("5-30 protected", 2029, "unclear"),
        ("top-14 protected swap", 2029, "unclear"),
    ],
)
def test_the_ban_on_some_protection(trade, protection, year, result):
    move = trade("Foxes", f"9033, {year} first {protection}", "Gulls", "9006")
    assert [c["result"] for c in team(move, "LKF")["checks"] if c.get("rule") == "P4"] == [result]


@pytest.mark.parametrize(
    ("pick", "results"),
    [
        ("2028 first top-4 protected, then 2029 first top-14 protected", ["pass", "likely broken"]),
        ("2029 first top-4 protected, then 2030 first top-14 protected", ["pass", "unclear"]),
        ("2029 first top-14 protected, then 2030 first top-14 protected", ["broken", "unclear"]),
    ],
)
def test_the_ban_goes_by_the_year_of_each_pick_it_can_turn_into(trade, pick, results):
    move = trade("Foxes", f"9033, {pick}", "Gulls", "9006")
    assert [c["result"] for c in team(move, "LKF")["checks"] if c.get("rule") == "P4"] == results


def test_a_pick_after_2029_says_why_it_cannot_tell(words):
    said = words("trade", "Foxes", "9033, 2030 first lottery protected", "Gulls", "9006")
    assert (
        "The league banned top-12 to top-15 protection on newly traded picks, but hasn't clearly said if that lasts "
        "past the 2029 draft"
    ) in said


def test_likely_not_legal_says_what_it_rests_on(trade):
    move = trade(
        "Gulls", "9006 to Goats, 9012 to Herons", "Goats", "9053 to Gulls, 9055 to Herons", "Herons", "nothing"
    )
    assert move["verdict"] == "likely not legal"
    assert [doubt["what"] for doubt in team(move, "PNH")["rests_on"]] == [
        'We found it in no official text, and cbaguide says "send and/or receive", which could mean one is enough'
    ]


def test_a_broken_rule_beats_a_likely_one(trade):
    move = trade("Foxes", "9040, 2027 first from the Miners top-10 protected, 2034 second", "Gulls", "")
    assert move["verdict"] == "not legal"


def test_the_ban_does_not_touch_seconds(trade):
    move = trade("Foxes", "Vanterpool, 2029 second top-45 protected", "Gulls", "Cormac Thistlewood")
    assert move["verdict"] == "legal"


# P5 and who has each pick after the trade


@pytest.mark.parametrize(
    ("sends", "result", "what"),
    [
        ("9040, 2027 second", "broken", "the league took it away"),
        ("9040, 2029 first from the Gulls", "broken", "it goes to the Gulls"),
        ("9040, 2027 first from the Miners", "pass", None),  # it passes on what it may get
        ("9040, 2027 first from the Miners top-10 protected", "likely broken", "it can't add protection"),
        ("9040, 2028 first from the Foxes top-4 protected", "pass", None),  # its own, so it owned it outright
    ],
)
def test_a_team_can_only_send_what_it_has(trade, sends, result, what):
    move = trade("Foxes", sends, "Goats", "9053")
    (found,) = [c for c in team(move, "LKF")["checks"] if c.get("rule") == "P5"]
    assert found["result"] == result
    assert what is None or what in (found["what"] or found["unclear"][0]["what"])


def test_a_swap_of_a_pick_it_does_not_have_names_the_pick(trade):
    move = trade("Gulls", "own 2027 first swap", "Foxes", "2029 second")
    what = [c["what"] for c in team(move, "HCG")["checks"] if c.get("rule") == "P5" and c["what"]]
    assert what == ["it doesn't have the 2027 first: it goes to the Goats"]


def test_a_pick_nobody_is_sure_about_gives_cant_tell_with_the_reason(trade):
    move = trade("Miners", "2028 first from the Herons", "Gulls", "2029 second")
    assert (move["verdict"], pick_rules(move, "Miners", "unclear") >= {"P5"}) == ("can't tell", True)
    assert any("One report says the Miners get it" in what for what in doubts(move, "Miners"))


def test_the_same_pick_cannot_be_promised_twice(ask, league):
    answer = ask("trade", "Foxes", "2027 first, LKF 2027 first", "Gulls", "9006", code=1)
    assert [q["problem"] for q in answer["questions"]] == ["has the same pick in it twice"]


def test_after_the_trade_every_pick_is_on_one_team_or_says_who_can_get_it(trade, ask, league):
    """Both sides' cap sheets come after the trade, with the picks moved and the terms on them."""
    foxes = "Vanterpool, 2029 first, 2028 second, 2031 second top-40 protected, 2027 first from the Miners"
    sides = ("Foxes", foxes, "Gulls", "Cormac Thistlewood, 2030 second swap")
    answer = ask("trade", *sides, "--data", league.folder)
    assert answer["moves"][0]["verdict"] == "legal"
    foxes, gulls = (next(s for s in answer["cap_sheets"] if s["team"]["id"] == t) for t in ("LKF", "HCG"))

    def listed(sheet, part):
        return {(p["from"]["id"], p["year"], p["round"]) for p in sheet["picks"][part]}

    moved = {("LKF", 2029, 1), ("LKF", 2028, 2)}
    assert moved <= listed(gulls, "owns") and moved <= listed(foxes, "owes")
    on_terms = {("LKF", 2031, 2), ("LKF", 2030, 2), ("HCG", 2030, 2)}
    assert on_terms <= listed(gulls, "depends") and on_terms <= listed(foxes, "depends")
    assert ("HCM", 2027, 1) in listed(gulls, "depends") and ("HCM", 2027, 1) not in listed(foxes, "depends")
    (protected,) = [p for p in foxes["picks"]["depends"] if p["year"] == 2031]
    assert protected["terms"] == "The Gulls get it unless it lands 31-40. Then the Foxes keep it."


def test_a_trade_that_is_not_legal_moves_no_pick(trade, ask, league):
    sheets = ask("trade", "Goats", "9053, 2028 first", "Gulls", "9006", "--data", league.folder)["cap_sheets"]
    (goats,) = [s for s in sheets if s["team"]["id"] == "RDG"]
    assert ("RDG", 2028) in {(p["from"]["id"], p["year"]) for p in goats["picks"]["owns"]}


# P6, cash and draft rights


@pytest.mark.parametrize(
    ("sends", "gets", "result"),
    [
        ("2029 first", "cash", "broken"),
        ("2029 first", "cash, 2030 second", "unclear"),
        ("2029 first", "cash, 2030 first", "unclear"),  # the amount is open too, so our own call can't settle it
        ("2029 first", "cash, 9063", "pass"),  # as the Raptors did for Kawhi Leonard in 2018
        ("2029 first swap", "cash", "unclear"),
        ("2029 second", "cash", None),
        ("2029 first", "2030 second", None),
    ],
)
def test_a_first_cannot_be_sold(trade, sends, gets, result):
    move = trade("Foxes", sends, "Herons", gets)
    assert [c["result"] for c in team(move, "LKF")["checks"] if c.get("rule") == "P6"] == ([result] if result else [])


@pytest.mark.parametrize(
    ("sends", "gets", "result"),
    [
        ("2029 first", "$1,000,000, 2030 first swap", "pass"),  # as the Thunder did in the 2023 Harden trade
        ("2029 first", "$1,000,000, 2030 first", "pass"),
        ("2029 first top-4 protected", "$1,000,000, 2030 first", "pass"),
        ("2029 first, 2031 first", "$1,000,000, 2030 first", "unclear"),
        ("2029 first, 2031 first", "$1,000,000, 2030 first, 2032 first swap", "pass"),
        ("2029 first", "$1,000,000, 2030 second", "unclear"),
        ("2029 first", "$1,000,000, 2030 second swap", "unclear"),
        ("2029 first", "$1,000,000, 2030 first top-20 protected", "unclear"),  # it may only get the cash
        ("2029 first", "$1,000,000, 2030 first top-20 protected then 2031 second", "unclear"),
        ("2029 first", "$1,000,000, 2030 first top-20 protected then 2031 first", "pass"),
        ("2029 first", "2030 first top-20 protected then 2031 first and $1,000,000", "unclear"),  # only promised
    ],
)
def test_a_first_can_go_for_another_first_and_cash_by_our_reading(trade, sends, gets, result):
    move = trade("Foxes", sends, "Herons", gets)
    (found,) = [c for c in team(move, "LKF")["checks"] if c.get("rule") == "P6"]
    assert (found["result"], found["leans"]) == (result, ["P6-first-back-and-cash"] if result == "pass" else [])


def test_the_whole_trade_is_then_we_say_legal_and_shows_both_sides(trade):
    move = trade("Foxes", "2029 first", "Herons", "$1,000,000, 2030 first swap")
    (call,) = move["leans"]
    assert (move["verdict"], call["id"]) == ("we say legal", "P6-first-back-and-cash")
    assert call["for"] and call["against"]


def test_a_swap_of_a_first_the_team_may_not_have_is_not_enough(trade):
    older = [("picks.csv", "PNH,2030,1,PNH,,,", "PNH,2030,1,,HCG PNH,The Gulls get it if it lands 2-30,")]
    move = trade("Foxes", "2029 first", "Herons", "$1,000,000, 2030 first swap", edits=older)
    assert [c["result"] for c in team(move, "LKF")["checks"] if c.get("rule") == "P6"] == ["unclear"]


@pytest.mark.parametrize(("payer", "result"), [("Goats", "pass"), ("Herons", "unclear")])
def test_the_team_that_pays_has_to_give_a_first_back(trade, payer, result):
    """In the 2023 Harden trade one team got the Thunder's first, and another gave them a swap and cash. A team that
    pays for a first and gives none is another case, even if a third team gives one."""
    pays = {name: ", $1,100,000 to Foxes" * (name == payer) for name in ("Goats", "Herons")}
    goats, herons = f"2030 first swap to Foxes, 9053 to Herons{pays['Goats']}", f"9067 to Goats{pays['Herons']}"
    move = trade("Foxes", "2029 first to Herons", "Goats", goats, "Herons", herons)
    assert [c["result"] for c in team(move, "LKF")["checks"] if c.get("rule") == "P6"] == [result]


def test_without_our_call_a_first_for_a_first_and_cash_is_a_question(trade, change_leans):
    change_leans(lambda lean: lean.update(agreed=None) if lean["id"] == "P6-first-back-and-cash" else None)
    move = trade("Foxes", "2029 first", "Herons", "$1,000,000, 2030 first swap")
    assert (move["verdict"], open_rules(move, "LKF")) == ("can't tell", {"P6"})


def goats_at(apron):
    """The Goats' apron salary is $221,686,001. 9053 makes $13,000,000 and 9006 $12,000,000 the other way."""
    return [("salaries.csv", "9053,active,13000000", f"9053,active,{13_000_000 + apron - 221_686_001}")]


@pytest.mark.parametrize(("over", "result"), [(0, "pass"), (1, "broken")])
def test_sending_cash_keeps_a_team_under_the_second_apron(trade, over, result):
    move = trade("Goats", "$1 million", "Herons", "2029 second", edits=goats_at(SECOND_APRON + over))
    found = check(move, "RDG", "hard cap")
    assert (found["result"], found["over_by"], found["line"]) == (result, over or None, "second_apron")
    assert move["verdict"] == ("not legal" if over else "legal")


def test_sending_cash_locks_only_the_team_that_sends_it(trade):
    move = trade("Herons", "Fennimore, $1,000,000", "Goats", "Abner Whitlock")
    assert team(move, "PNH")["cash_lock"] == {
        "line": "second_apron", "rule": "M4", "new": True, "by_promise": False, "next_season": False,
    }  # fmt: skip
    assert team(move, "RDG")["cash_lock"] is None
    assert open_rules(move) == set() and move["verdict"] == "legal"


def test_cash_after_the_season_says_it_also_counts_next_season(trade):
    move = trade("Herons", "cash", "Foxes", "2029 second", on="2027-05-20")
    assert check(move, "PNH", "next season")["line"] == team(move, "PNH")["next_season"]["line"] == SECOND


def test_draft_rights_give_cant_tell(trade):
    move = trade("Foxes", "draft rights to Ivo Santangelo", "Gulls", "2029 second")
    assert (move["verdict"], open_rules(move, "LKF")) == ("can't tell", {"P5"})
    (rights,) = team(move, "HCG")["gets_assets"]
    assert (rights["name"], rights["kind"]) == ("the draft rights to Ivo Santangelo", "draft rights")


# What people type


@pytest.mark.parametrize(
    ("typed", "name"),
    [
        ("2029 first", "2029 first"),
        ("2029 1st round pick", "2029 first"),
        ("their own 2029 first-round pick", "2029 first"),
        ("2027 first from the Miners", "2027 first from the Miners"),
        ("Miners' 2027 first", "2027 first from the Miners"),
        ("HCM 2027 first", "2027 first from the Miners"),
        ("2028 first", "2028 first, whichever of the Foxes or Gulls picks it gets"),
        ("2029 first (top 4 protected)", "2029 first, top-4 protected"),
        ("2029 first protected 5 to 10", "2029 first, 5-10 protected"),
        ("unprotected 2029 first", "2029 first"),
        ("2029 pick swap first", "the right to swap 2029 firsts"),
        ("right to swap 2029 firsts", "the right to swap 2029 firsts"),
        ("2029 first to the Herons", "2029 first"),
        ("2029 first swap with the Herons", "the right to swap 2029 firsts"),
        ("2027 first to the Herons from the Miners", "2027 first from the Miners"),
        ("rights to 2029 first", "2029 first"),
        ("$1.5 million", "$1,500,000 in cash"),
        ("$500k cash", "$500,000 in cash"),
        ("$1,000,000", "$1,000,000 in cash"),
        ("cash considerations", "cash"),
    ],
)
def test_the_ways_to_write_a_pick_or_cash(trade, typed, name):
    assert [a["name"] for a in team(trade("Foxes", typed, "Herons", "9063"), "LKF")["sends_assets"]] == [name]


@pytest.mark.parametrize(
    ("typed", "problem"),
    [
        ("first", "has to be one pick"),
        ("2029 pick", "has to be one pick"),
        ("2029 or 2030 first", "has to be one pick"),
        ("2026 first", "is from a draft that is over"),
        ("2029 first top-40 protected", "can't be right"),
        ("2029 second top-20 protected", "can't be right"),
        ("2029 first top-4 protected then 2030", "has to be one pick"),
        ("2029 first top-4 protected rolls over", "isn't something we can read"),
        ("2029 first from the Harbor City", "fits more than one team"),
        ("2029 first to the Gulls", "isn't the other team"),
        ("2029 first from the Moon", "isn't something we can read"),
        ("$0", "isn't an amount"),
        ("lots of cash", "isn't an amount"),
    ],
)
def test_a_pick_or_cash_we_cannot_read_is_asked_about(ask, words, typed, problem):
    (question,) = ask("trade", "Foxes", typed, "Herons", "9063", code=1)["questions"]
    assert problem in question["problem"] and question["about"] == "pick"
    assert problem in words("trade", "Foxes", typed, "Herons", "9063", code=1)


def test_a_year_with_two_picks_and_not_its_own_asks_which(ask, words, league):
    league("picks.csv", "RDG,2027,1,RDG", "RDG,2027,1,HCM")
    league("picks.csv", "PNH,2027,1,PNH", "PNH,2027,1,RDG")
    sides = ("Goats", "2027 first", "Herons", "9063", "--data", league.folder)
    (question,) = ask("trade", *sides, code=1)["questions"]
    assert [o["id"] for o in question["options"]] == ["HCG 2027 first", "PNH 2027 first"]
    for option in question["options"]:
        ask("trade", "Goats", option["id"], "Herons", "9063", "--data", league.folder)
    assert "2027 first from the Harbor City Gulls (HCG 2027 first)" in words("trade", *sides, code=1)


def test_the_choices_keep_the_protection_and_the_swap(ask, league):
    league("picks.csv", "RDG,2027,1,RDG", "RDG,2027,1,HCM")
    league("picks.csv", "PNH,2027,1,PNH", "PNH,2027,1,RDG")
    sides = lambda typed: ("Goats", typed, "Herons", "9063", "--data", league.folder)  # noqa: E731
    (question,) = ask("trade", *sides("2027 first top-4 protected swap"), code=1)["questions"]
    (move,) = ask("trade", *sides(question["options"][1]["id"]))["moves"]
    (sent,) = team(move, "RDG")["sends_assets"]
    assert (sent["from"][0]["id"], sent["kind"], sent["protected"]) == ("PNH", "swap", [1, 4])


def test_two_teams_whose_picks_are_linked_can_swap_them(trade):
    """One of them always has the better, so whoever gets the right to swap has one of the two either way."""
    move = trade("Gulls", "2028 first swap", "Foxes", "2028 second")
    assert (move["verdict"], pick_rules(move, "Gulls")) == ("legal", set())


def test_a_swap_says_which_pick_it_is_for(trade, words, league):
    move = trade("Herons", "2027 first swap", "Goats", "2029 second")
    assert [t["id"] for t in team(move, "PNH")["sends_assets"][0]["swaps_for"]] == ["RDG"]
    said = words("trade", "Herons", "2027 first swap", "Goats", "2029 second", "--data", league.folder)
    assert "The swap is for the 2027 first from the Ridgemont Goats." in said


# Words


def test_picks_and_cash_in_words(words):
    said = words("trade", "Gulls", "9006, 2028 second, $1,000,000", "Goats", "9053, HCG 2027 first top-4 protected")
    for line in [
        "Sends Jasper Fairweather $12,000,000, 2028 second, $1,000,000 in cash",
        "Gets Abner Whitlock $13,000,000, 2027 first from the Gulls, top-4 protected",
        "Sending cash locks a team under the second apron for the rest of the season. It is already locked",
        "After this it can send $7,495,000 more in cash this season (rule L11).",
        "The 2027 first stays if it lands 1-4. Then nothing else is owed.",
    ]:
        assert line in said
    said = words("trade", "Goats", "9053, 2028 first", "Gulls", "9006")
    assert "NOT LEGAL: the Goats' 2028 first is frozen, so it can't be traded (rule P3)." in said
    assert "P3 Frozen picks (draft pick, not fully confirmed) https://" in said
