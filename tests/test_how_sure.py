"""How sure an answer is: "likely" when it rests on a fact that isn't confirmed, and "we say" when it rests on our own
call on an unclear rule."""

import json
import shutil

import pytest

from nba_cap import facts, leans

M = 1_000_000
CAP = facts.figures("2026-27")["cap"]
GULLS, HERONS, GOATS = "HCG", "PNH", "RDG"
FIRST_LOCK, SECOND_LOCK = (f"{line} apron,M4,An earlier move,2026-07-10" for line in ("first", "second"))


def team(move, id_):
    return next(t for t in move["teams"] if t["team"]["id"] == id_)


def check(part, about):
    return next(c for c in part["checks"] if c["about"] == about)


def names(part):
    return [fact["what"] for fact in part["rests_on"]]


# Facts that aren't confirmed


@pytest.mark.parametrize(("gets", "verdict"), [(24_015_000, "likely legal"), (24_015_001, "likely not legal")])
@pytest.mark.parametrize("not_confirmed", [9048, 9063, 9049])  # who it sends, who it gets, and who stays
def test_an_unconfirmed_salary_that_could_change_the_answer_makes_it_likely(one_side, gets, verdict, not_confirmed):
    """The Goats end up exactly on the first apron, or a dollar over it, which rules out the bigger matching rule."""
    goats = one_side(205 * M, [20 * M], [gets], checking=[not_confirmed])
    assert one_side.move["verdict"] == verdict
    (fact,) = goats["rests_on"]
    paid = {9048: 20 * M, 9063: gets, 9049: 185 * M}[not_confirmed]
    assert (fact["rule"], fact["figure"]) == ("M2", {"amount": paid, "source": "Capsheets", "links": []})
    assert fact["what"].endswith("'s salary is right")


@pytest.mark.parametrize(("before", "verdict"), [(221_686_000, "likely legal"), (221_686_001, "likely not legal")])
def test_an_unconfirmed_salary_counts_for_a_hard_cap_too(one_side, before, verdict):
    goats = one_side(before, [20 * M], [20 * M], lock=SECOND_LOCK, checking=[9049])
    assert (one_side.move["verdict"], len(goats["rests_on"])) == (verdict, 1)
    assert check(goats, "hard cap")["rests_on"] == goats["rests_on"]


def test_an_unconfirmed_salary_that_cannot_change_the_answer_is_left_out(one_side):
    goats = one_side(215 * M, [20 * M], [20 * M], checking=[9050])  # more pay for him locks and blocks nothing
    assert (one_side.move["verdict"], goats["rests_on"]) == ("legal", [])


def test_a_broken_rule_that_does_not_depend_on_the_fact_still_gives_not_legal(one_side, ask, league):
    one_side(205 * M, [20 * M], [24_015_001], checking=[9063])
    folder = league("trade_facts.csv", "9048,no,0,0,no,none,,", "9048,no,0,0,no,2027-01-15,T11,")
    (move,) = ask("trade", *one_side.sides, "--data", folder)["moves"]
    assert (move["verdict"], move["first_day"]["verdict"]) == ("not legal", "likely not legal")


def test_a_fact_with_no_figure_still_gives_cant_tell_and_names_it(trade):
    move = trade("Gulls", "9006", "Goats", "9053", edits=[("salaries.csv", "9053,active,13000000", "9053,active,")])
    assert move["verdict"] == "can't tell"
    assert "Abner Whitlock's salary" in [d["what"] for d in team(move, GULLS)["unclear"]]


def test_every_unconfirmed_fact_that_matters_is_named(one_side):
    goats = one_side(205 * M, [20 * M], [24_015_000], checking=[9048, 9063])
    assert len(names(goats)) == 2


def test_two_facts_that_only_matter_together_are_both_named(one_side):
    """He counts for his salary, sent or received, so neither of these alone could break a $20M gap to the line."""
    goats = one_side(230 * M, [20 * M], [15 * M], checking=[9048, 9063])
    assert len(names(goats)) == 2


SPENT = "HCG,2026-27,trade,available,6500000,2027-02-05,first apron,Made by trading Dexter Coalbrook"
DISPUTED = SPENT + ',"One report says $400,000 more"'


@pytest.mark.parametrize(("paid", "verdict"), [(6_750_000, "likely legal"), (6_750_001, "likely not legal")])
def test_an_exception_whose_size_is_disputed_goes_by_our_figure(trade, paid, verdict):
    """$6,500,000 and $250,000. Their other exceptions are smaller."""
    edits = [
        ("exceptions.csv", SPENT + ",", DISPUTED),
        ("salaries.csv", "9055,active,4000000", f"9055,active,{paid}"),
        ("salaries.csv", "9012,active,2449421", "9012,active,100000"),
    ]
    move = trade("Gulls", "9012", "Goats", "9055", edits=edits)
    (fact,) = [f for f in team(move, GULLS)["rests_on"] if "Coalbrook" in f["what"]]
    assert (move["verdict"], fact["rule"], fact["figure"]["amount"]) == (verdict, "T3", 6_500_000)


def test_a_likely_answer_says_the_fact_the_number_and_its_source_in_words(one_side, words, league):
    one_side(205 * M, [20 * M], [24_015_001], checking=[9063])
    said = words("trade", *one_side.sides, "--data", league.folder)
    assert "LIKELY NOT LEGAL, checked as of December 26, 2026" in said
    assert "LIKELY NOT LEGAL: the salaries don't match." in said
    fact = "This rests on a fact that isn't confirmed: whether Leopold Marchbanks's salary is right (rule M2)."
    assert f"{fact} We have $24,015,001, from Capsheets." in said


def test_an_unconfirmed_salary_can_decide_if_a_team_starts_over_the_cap(one_side):
    """By our number they start $1M under the cap, so using the room this trade opens isn't in doubt."""
    goats = one_side(CAP - 1 * M, [20 * M], [21 * M], checking=[9048], lock=TAXPAYER)
    assert (one_side.move["verdict"], len(goats["rests_on"])) == ("likely legal", 1)


def test_an_unconfirmed_salary_can_decide_how_big_a_trade_bonus_is(one_side, ask, league):
    one_side(200 * M, [20 * M], [20 * M], checking=[9063], lock=FIRST_LOCK)
    folder = league("trade_facts.csv", "9063,no,0,0,no", "9063,no,0,10,no")
    (move,) = ask("trade", *one_side.sides, "--data", folder)["moves"]
    assert move["verdict"] == "likely legal"
    assert any("Leopold Marchbanks's salary" in what for what in names(team(move, GOATS)))


def test_an_unconfirmed_salary_for_a_later_season_counts_for_his_trade_bonus(one_side, ask, league):
    """His bonus is a percent of both seasons' pay, so more pay next season takes the Goats over their line."""
    one_side(200 * M, [20 * M], [20 * M], lock=FIRST_LOCK)
    league("trade_facts.csv", "9063,no,0,0,no", "9063,no,0,10,no")
    with (league.folder / "salaries.csv").open("a") as file:
        file.write(f"PNH,2027-28,9063,active,{20 * M},,,,yes,Capsheets,made up\n")
    (move,) = ask("trade", *one_side.sides, "--data", league.folder)["moves"]
    assert (move["verdict"], names(team(move, GOATS))) == (
        "likely legal",
        ["whether Leopold Marchbanks's 2027-28 salary is right"],
    )


def test_a_match_never_rests_on_a_disputed_exception_without_saying_so(one_side, league, ask):
    """He fits in it, but the bigger rule works too, and only his pay could change that. So that is the way to show."""
    one_side(200 * M, [20 * M], [24 * M], checking=[9063])
    with (league.folder / "exceptions.csv").open("a") as file:
        file.write("RDG,2026-27,trade,available,24000000,2027-02-05,none,Made by a trade,Reports differ,made up\n")
    (move,) = ask("trade", *one_side.sides, "--data", league.folder)["moves"]
    goats = team(move, GOATS)
    assert (move["verdict"], check(goats, "salary matching")["way"]) == ("likely legal", ["T1"])
    assert (goats["locks"]["line"], len(names(goats))) == ("first_apron", 1)


def test_more_cap_room_than_we_think_cannot_break_a_trade(one_side):
    """If a player who stays is paid less, the Goats have room and can't match. The room itself is enough then."""
    goats = one_side(CAP + 1 * M, [40 * M], [5 * M], checking=[9049])
    assert (one_side.move["verdict"], goats["rests_on"]) == ("legal", [])


def test_a_salary_just_over_the_minimum_that_is_not_confirmed_makes_it_likely(one_side, ask, league):
    """On a minimum deal he needs no matching. By our number he is paid a dollar too much for that."""
    one_side(215 * M, [1 * M], [3_876_530], checking=[9063], players=13)
    folder = league("trade_facts.csv", "9063,no,", "9063,yes,")
    (move,) = ask("trade", "Goats", "2029 second", "Herons", "9063", "--data", folder)["moves"]
    assert (move["verdict"], len(names(team(move, GOATS)))) == ("likely not legal", 1)


@pytest.fixture
def after_season(one_side, ask, league):
    """$10M this season and $12M next, for a player paid gets. Nobody is in the playoffs."""

    def run(gets, guaranteed, checking=(), later=""):
        one_side(215 * M, [10 * M], [gets], checking=checking)
        with (league.folder / "salaries.csv").open("a") as file:
            file.write(f"RDG,2027-28,9048,active,{12 * M},,,,{guaranteed},{later},made up\n")
            file.write(f"PNH,2027-28,9063,active,{12 * M},,,,yes,,made up\n")
        nobody_in = "".join(f"{id_},2026-27,missed,,,,made up\n" for id_ in ("HCG", "HCM", "LKF", "RDG", "PNH"))
        head = "team,season,status,out_on,checked_on,roster,source\n"
        (league.folder / "postseason.csv").write_text(head + nobody_in)
        (move,) = ask("trade", *one_side.sides, "--on", "2027-04-20", "--data", league.folder)["moves"]
        return move

    return run


@pytest.mark.parametrize("guaranteed", ["yes", ""])
def test_an_unconfirmed_salary_counts_after_the_season_too(after_season, guaranteed):
    """He counts for the lower one, so more pay this season could make it match."""
    move = after_season(11 * M, guaranteed, checking=[9048])
    assert move["verdict"] == "likely not legal"
    assert [what for what in names(team(move, GOATS)) if what.endswith("salary is right")]


@pytest.mark.parametrize(
    ("guaranteed", "verdict"), [("no", "not legal"), ('"partly, $5,000,000"', "not legal"), ("yes", "likely legal")]
)
def test_next_seasons_pay_only_matters_if_it_is_guaranteed(after_season, guaranteed, verdict):
    """He counts for the guaranteed part, which is a set amount, or for all of it."""
    assert after_season(10 * M, guaranteed, later="Capsheets")["verdict"] == verdict


# Signings


def goats_at(apron, checking="Capsheets"):
    old = "RDG,2026-27,9048,active,55000000,0,0,,yes,,"
    return ("salaries.csv", old, f"RDG,2026-27,9048,active,{apron - 166_686_001},0,0,,yes,{checking},")


@pytest.mark.parametrize(("over", "verdict"), [(0, "likely legal"), (1, "likely not legal")])
def test_a_signing_rests_on_an_unconfirmed_salary_too(sign, words, league, over, verdict):
    """The most the Goats can add before they are over the line they are locked under is a minimum deal."""
    locked = ("hard_caps.csv", "RDG,2026-27,none,,,", f"RDG,2026-27,{FIRST_LOCK}")
    deal = sign("Goats", "Dovetail", "minimum", "1", edits=[locked])["deal"]
    league(*goats_at(209_015_000 - deal["counts"] - deal["top_up"] + over))
    move = sign("Goats", "Dovetail", "minimum", "1")
    assert (move["verdict"], [fact["figure"]["source"] for fact in move["rests_on"]]) == (verdict, ["Capsheets"])
    said = words("sign", "Goats", "Dovetail", "minimum", "1", "--data", league.folder)
    assert verdict.upper() in said and "This rests on a fact that isn't confirmed" in said


def test_a_signing_that_works_whatever_he_is_paid_stays_legal(sign):
    move = sign("Goats", "Dovetail", "minimum", "1", edits=[goats_at(215 * M)])
    assert (move["verdict"], move["rests_on"]) == ("legal", [])


FULL = 15_044_000


@pytest.mark.parametrize(
    ("apron", "kind", "left", "salary", "verdict"),
    [
        (162 * M, "full mid-level", FULL, 8 * M, "likely legal"),  # had it used any, it couldn't use the room one
        (210 * M, "full mid-level", 3 * M, 5 * M, "likely not legal"),  # with more left, it's a taxpayer one too
        (190 * M, "taxpayer mid-level", 2 * M, 10 * M, "likely not legal"),  # with all of it left, it's a full one too
        (190 * M, "full mid-level", 0, 4_500_000, "likely not legal"),
        (190 * M, "full mid-level", 3 * M, FULL + 1, "not legal"),  # more than it can ever hold
    ],
)
def test_a_signing_rests_on_an_exception_whose_size_is_disputed(one_side, sign, apron, kind, left, salary, verdict):
    row = f"{kind},{'available' if left else 'used up'},{left},2027-04-11"
    one_side(apron, [1 * M], [1 * M], exception=row)
    edit = ("exceptions.csv", f"RDG,2026-27,{row},,,,", f'RDG,2026-27,{row},,,"Reports differ",')
    move = sign("Goats", "Dovetail", str(salary), "1", edits=[edit])
    assert move["verdict"] == verdict
    named = [(f"how much is left of the Goats' {kind} exception", left)] if "likely" in verdict else []
    assert [(fact["what"], fact["figure"]["amount"]) for fact in move["rests_on"]] == named


def test_a_signing_that_only_has_to_wait_does_not_say_the_team_cannot_pay(one_side, sign, words, league):
    """The Goats have about $20M of cap room, going by our number for a player they have."""
    one_side(CAP - 20 * M, [1 * M], [1 * M], checking=[9049])
    move = sign("Goats", "Quimby", str(5 * M), "1")
    assert (move["verdict"], move["way"]["rule"], move["first_day"]["verdict"]) == ("not legal", "S1", "likely legal")
    assert "no way to pay" not in words("sign", "Goats", "Quimby", str(5 * M), "1", "--data", league.folder)
    assert sign("Goats", "Dovetail", str(5 * M), "6")["fix"]["seasons"] == 4


def test_an_offer_over_an_exception_of_unknown_size_says_the_most_it_can_be(one_side, words, league):
    one_side(190 * M, [1 * M], [1 * M], exception="full mid-level,available,,2027-04-11")
    said = words("sign", "Goats", "Dovetail", str(FULL + 1), "1", "--data", league.folder)
    assert "it can never be more than $15,044,000, so this is $1 too much" in said and "missing, so" not in said


# Our own calls on unclear rules


ROOM_EXCEPTION = "room mid-level,available,9366000,2027-04-11"
TAXPAYER = "second apron,S5,Used the taxpayer mid-level,2026-07-10"


@pytest.fixture
def needs(one_side):
    """Trades that can only work if an unclear rule goes the team's way. Each says how to change it a little."""

    def two_groups(gets=(20_250_000, 20_250_000), **more):
        """Two groups each get $250,000 on top, and one group only gets it once."""
        return one_side(200 * M, [10 * M] * 4, list(gets), lock=TAXPAYER, **more)

    def room_it_opens(**more):
        return one_side(170 * M, [15 * M] * 2, [25 * M], no_combining=[9048, 9049], **more)

    def room_and_mid_level(**more):
        return one_side(155 * M, [1 * M, 1 * M], [12 * M, 9 * M], exception=ROOM_EXCEPTION, **more)

    def two_calls(**more):
        ways = {"no_combining": [9048, 9049], "exception": ROOM_EXCEPTION}
        return one_side(170 * M, [15 * M] * 2, [25 * M, 9 * M], **ways, **more)

    return {f.__name__: f for f in (two_groups, room_it_opens, room_and_mid_level, two_calls)}


QUESTIONS = {
    "two_groups": "T5-two-groups",
    "room_it_opens": "T6-room-it-opens",
    "room_and_mid_level": "T6-room-and-mid-level",
}


@pytest.mark.parametrize(("case", "question"), QUESTIONS.items())
def test_our_own_call_shows_what_is_for_and_against_it(needs, case, question, one_side, words, league):
    needs[case]()
    move = one_side.move
    (call,) = move["leans"]
    assert (move["verdict"], call["id"], call["leans"]) == ("we say legal", question, "legal")
    assert call["for"] and call["against"] and call["would_settle"] and call["rule"] in move["rules"]
    said = words("trade", *one_side.sides, "--data", league.folder)
    assert "WE SAY LEGAL, checked as of" in said
    for line in ("Our own call, not confirmed:", "  For: ", "  Against: ", "  What would settle it: "):
        assert line in said, line


def test_the_weakest_call_says_it_is_only_our_reading(needs, one_side, words, league):
    needs["room_and_mid_level"]()
    said = words("trade", *one_side.sides, "--data", league.folder)
    assert "Against: That is only our own reading. No site says it" in said


@pytest.fixture
def change_leans(monkeypatch, tmp_path):
    """Change our own calls in a copy of the rules list."""

    def run(change):
        copy = tmp_path / "rules"
        shutil.copytree(facts.RULES, copy)
        listed = json.loads((copy / "rules.json").read_text())
        for rule in listed["rules"]:
            for lean in rule.get("leans", []):
                change(lean)
        (copy / "rules.json").write_text(json.dumps(listed))
        monkeypatch.setattr(facts, "RULES", copy)
        forget()

    def forget():
        facts._rules.cache_clear()
        facts.questions.cache_clear()

    yield run
    monkeypatch.undo()
    forget()


@pytest.mark.parametrize("case", QUESTIONS)
@pytest.mark.parametrize(
    "change",
    [lambda lean: lean.update(agreed=None), lambda lean: lean["second_check"].update(leans=None)],
    ids=["not agreed", "the second check didn't lean"],
)
def test_without_an_agreed_call_the_rule_stays_cant_tell(needs, one_side, change_leans, case, change):
    change_leans(change)
    goats = needs[case]()
    assert (one_side.move["verdict"], one_side.move["leans"]) == ("can't tell", [])
    assert QUESTIONS[case] in [doubt["question"] for doubt in goats["unclear"]]


@pytest.mark.parametrize("case", ["room_it_opens", "room_and_mid_level"])
def test_the_code_reads_which_way_we_lean_from_the_rules_list(needs, one_side, change_leans, case):
    def turn(lean):
        lean["leans"] = lean["second_check"]["leans"] = "not legal"

    change_leans(turn)
    goats = needs[case]()
    assert (one_side.move["verdict"], check(goats, "salary matching")["result"]) == (
        "we say not legal",
        "we say broken",
    )


def test_a_surer_way_to_match_is_used_first(needs, one_side):
    needs["two_groups"](gets=(20_250_000, 20 * M))  # one group of four covers it
    assert (one_side.move["verdict"], one_side.move["leans"]) == ("legal", [])


def test_a_call_one_team_needs_does_not_change_how_another_matches(one_side, ask, league):
    """The Goats need two groups, because they can't use the bigger rule. The Herons can, and it locks them less."""
    fours = "9048 to Miners, 9049 to Miners, 9050 to Miners, 9051 to Miners, 9052 to Herons"
    sides = ("Goats", fours, "Herons", "9063 to Miners, 9064 to Miners, 9065 to Miners, 9066 to Miners, 9067 to Goats")
    sides += ("Miners", "9018 to Goats, 9019 to Goats, 9020 to Herons, 9021 to Herons")
    pays = [10 * M] * 4 + [5 * M]
    one_side(205 * M, pays, pays, others=155 * M)
    path = league.folder / "salaries.csv"
    miners = [
        f"HCM,2026-27,{9018 + i},active,{pay},0,0,,yes,,made up\n" for i, pay in enumerate([20_250_000] * 4 + [M])
    ]
    more = [f"PNH,2026-27,{9200 + i},active,0,0,0,,yes,,made up\n" for i in range(8)]
    path.write_text("".join([row for row in path.open() if not row.startswith("HCM")] + miners + more))
    with (league.folder / "players.csv").open("a") as file:
        file.write("".join(f"{9200 + i},Extra Player{i}\n" for i in range(8)))
    path = league.folder / "trade_facts.csv"
    known = [f"{id_},no,0,0,no,none,,none,no,none,none,,,made up\n" for id_ in range(9018, 9028)]
    path.write_text("".join([row for row in path.open() if not "9018" <= row[:4] <= "9027"] + known))

    def herons(lock):
        folder = league("hard_caps.csv", *lock)
        (move,) = ask("trade", *sides, "--data", folder)["moves"]
        part = team(move, HERONS)
        return move["verdict"], check(part, "salary matching")["way"], part["locks"]["line"]

    free, barred = "RDG,2026-27,none,,,", f"RDG,2026-27,{TAXPAYER}"
    verdict, *without = herons((free, free))
    assert verdict == "legal" and without[1] == "first_apron"
    assert herons((free, barred)) == ("we say legal", *without)


# How the rules combine, in the order they are looked at

PAIRS = ("Gulls", "9006 to Goats, {} to Herons", "Goats", "9053 to Gulls, 9055 to Herons{}", "Herons", "9070 to Goats")
MAY_NOT_GO = "2027 second top-40 protected"


def linked(trade, thing=MAY_NOT_GO, more="", edits=()):
    sides = [side.format(thing if i == 1 else more) for i, side in enumerate(PAIRS)]
    return trade(*sides, edits=edits)


def test_a_broken_rule_comes_before_everything(trade):
    move = linked(trade, more=", 2031 first top-14 protected to Gulls, 2034 second to Gulls")
    results = {c["result"] for t in move["teams"] for c in t["checks"]}
    assert {"broken", "likely broken", "unclear"} <= results and move["verdict"] == "not legal"


def test_a_likely_broken_rule_comes_before_our_own_call(trade):
    move = linked(trade, more=", 2031 first top-14 protected to Gulls")
    results = {c["result"] for t in move["teams"] for c in t["checks"]}
    assert {"likely broken", "unclear"} <= results and move["verdict"] == "likely not legal"


def test_our_own_call_against_it_comes_before_cant_tell(trade):
    veto = [("trade_facts.csv", "9053,no,0,0,no,none,,none,no", "9053,no,0,0,no,none,,none,")]
    move = linked(trade, edits=veto)
    assert team(move, GOATS)["unclear"] and move["verdict"] == "we say not legal"
    assert [call["id"] for call in move["leans"]] == ["T19-pick-that-might-not-go"]


@pytest.mark.parametrize("too", ["rights to Some Guy", "cash"])
def test_something_unknown_beside_a_pick_that_might_not_go_is_cant_tell(trade, too):
    move = linked(trade, f"{MAY_NOT_GO} to Herons, {too}")
    assert (move["verdict"], move["leans"]) == ("can't tell", [])


@pytest.mark.parametrize("change", ["nothing", "unconfirmed", "unknown"])
def test_otherwise_the_weakest_answer_wins(needs, one_side, league, ask, change):
    goats = needs["two_groups"](checking=[9048] if change == "unconfirmed" else [])
    if change == "unknown":
        folder = league("trade_facts.csv", "9048,no,0,0,no,none,,none,no", "9048,no,0,0,no,none,,none,")
        (move,) = ask("trade", *one_side.sides, "--data", folder)["moves"]
        assert move["verdict"] == "can't tell"
        return
    assert one_side.move["verdict"] == "we say legal"
    assert bool(goats["rests_on"]) == (change == "unconfirmed")


def test_two_of_our_own_calls_in_one_trade_give_cant_tell(needs, one_side, words, league):
    needs["two_calls"]()
    assert one_side.move["verdict"] == "can't tell"
    assert {call["id"] for call in one_side.move["leans"]} == {"T6-room-it-opens", "T6-room-and-mid-level"}
    said = words("trade", *one_side.sides, "--data", league.folder)
    assert "This needs more than one of our own calls on unclear rules." in said


def test_every_call_in_the_list_is_one_the_code_asks_about():
    asked = {"T19-pick-that-might-not-go", *QUESTIONS.values()}
    assert set(facts.questions()) == asked and all(map(leans.lean, asked))


# The first day it could happen


def wait(id_):
    return ("trade_facts.csv", f"{id_},no,0,0,no,none,,", f"{id_},no,0,0,no,2027-01-15,T11,")


@pytest.mark.parametrize(
    ("gets", "checking", "said"),
    [
        (24_015_000, [], "The first day this trade could happen is January 15, 2027."),
        (24_015_000, [9063], "The first day this trade could happen is likely January 15, 2027."),
        (24_015_001, [9063], "The dates allow it from January 15, 2027, but it still likely wouldn't be legal then."),
        (24_015_001, [], "The dates allow it from January 15, 2027, but it still wouldn't be legal then."),
    ],
)
def test_the_first_day_says_how_sure_it_is(one_side, league, words, gets, checking, said):
    one_side(205 * M, [20 * M], [gets], checking=checking)
    assert said in words("trade", *one_side.sides, "--data", league(*wait(9048)))


def test_the_first_day_can_rest_on_our_own_call(needs, one_side, league, words, trade):
    needs["two_groups"]()
    said = words("trade", *one_side.sides, "--data", league(*wait(9048)))
    assert "The first day this trade could happen is, by our own call on an unclear rule, January 15, 2027." in said


def test_the_first_day_can_be_one_we_say_is_not_legal(league, words):
    sides = [side.format(MAY_NOT_GO if i == 1 else "") for i, side in enumerate(PAIRS)]
    said = words("trade", *sides, "--data", league(*wait(9053)))
    assert "The dates allow it from January 15, 2027, but we say it still wouldn't be legal then." in said


@pytest.mark.parametrize("checking", [[], [9048]])
def test_a_trade_that_is_likely_not_legal_has_a_first_day_too(one_side, ask, words, league, checking):
    """Two $10M players for one of $20M, but one of them can't be combined until January 15."""
    one_side(215 * M, [10 * M, 10 * M], [20 * M], checking=checking, no_combining=[9048])
    folder = league("trade_facts.csv", "9048,no,0,0,no,none,,2027-02-20", "9048,no,0,0,no,none,,2027-01-15")
    (move,) = ask("trade", *one_side.sides, "--data", folder)["moves"]
    then = "likely legal" if checking else "legal"
    assert (move["verdict"], move["first_day"]["day"]) == (
        "likely not legal" if checking else "not legal",
        "2027-01-15",
    )
    assert move["first_day"]["verdict"] in (then, "legal")
    assert "January 15, 2027" in words("trade", *one_side.sides, "--data", folder)
