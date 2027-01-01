"""The answer shapes (answer-shapes/README.md). Every other test's answer has to fit them too: see fits_shape in
conftest.py. Here are the answers that no other test gives, and what happens when a field changes."""

import copy
import json
import shutil

import pytest
from conftest import DAY_AFTER, SHAPES
from test_next_season import NO_LOCK

from nba_cap.form import TOPICS
from nba_cap.shapes import FOLDER, OPTIONAL, Shapes

SWAP = ("trade", "Gulls", "9006", "Goats", "9053")
WAIVED = "9016,waived,4000000,0,0"
RESTRICTED = ("holds.csv", "RDG,2026-27,,none,,,,,", "RDG,2026-27,9101,full bird,9000000,8,5000000,,")


def checks(answer, id_, about):
    teams = {team["team"]["id"]: team for team in answer["moves"][0]["teams"]}
    return [check for check in teams[id_]["checks"] if check["about"] == about]


def sheet(answer, id_):
    return next(sheet for sheet in answer["cap_sheets"] if sheet["team"]["id"] == id_)


@pytest.fixture
def ask_after(ask, league):
    def run(*typed, edits=()):
        for edit in edits:
            league(*edit)
        return ask(*typed, "--data", league.folder)

    return run


# Answers with something empty that no other test has


def test_a_waived_player_whose_pay_nobody_knows(ask_after):
    edits = [
        ("salaries.csv", f"HCG,{season},{WAIVED}", f"HCG,{season},9016,waived,,,") for season in ("2026-27", "2027-28")
    ]
    (owed,) = sheet(ask_after(*SWAP, edits=edits), "HCG")["dead_money"]
    assert (owed["cap_hit"], owed["unlikely_bonus"], owed["min_top_up"]) == (None, None, None)


@pytest.mark.parametrize(
    ("team", "row", "kind"),
    [("HCG", "9104,rookie deal,9000000,4,0", "rookie deal"), ("RDG", "9102,two-way,,,0", "two-way")],
)
def test_a_hold_of_each_kind(ask_after, team, row, kind):
    edit = ("holds.csv", f"{team},2026-27,,none,,,", f"{team},2026-27,{row}")
    (hold,) = sheet(ask_after(*SWAP, edits=[edit]), team)["holds"]["list"]
    assert hold["kind"] == kind


def test_an_option_that_was_picked_up_for_this_season(ask_after):
    edit = ("salaries.csv", "9006,active,12000000,0,0,,", '9006,active,12000000,0,0,"team option, picked up",')
    players = sheet(ask_after(*SWAP, edits=[edit]), "RDG")["players"]  # where he is after the trade
    assert [player["option"] for player in players if player["option"]] == ["team option, picked up"]


def test_a_season_without_a_cap_has_no_tax_bill(ask_after):
    row = "RDG,2026-27,9061,waived,1500000,0,0,,,,,made up\n"
    edits = [
        ("league.json", '"2026-12-26"', '"2027-12-26"'),
        ("salaries.csv", row, row + "PNH,2027-28,9063,active,45000000,0,0,,yes,,,made up\n"),
    ]
    answer = ask_after("trade", "Gulls", "9001", "Goats", "9048", edits=edits)
    assert (answer["moves"][0]["verdict"], sheet(answer, "HCG")["tax_bill"]) == ("can't tell", None)


def test_cash_from_a_team_that_may_be_locked(ask_after):
    row = "HCG,2026-27,first apron,S4,Used the full mid-level to sign a free agent,2026-07-06,made up\n"
    answer = ask_after("trade", "Gulls", "9006, $1,000,000", "Goats", "9053", edits=[("hard_caps.csv", row, "")])
    assert answer["moves"][0]["teams"][0]["cash_lock"]["new"] is None


def test_a_bonus_that_counts_differently_for_a_player_whose_pay_nobody_knows(ask_after):
    edit = ("salaries.csv", "HCG,2026-27,9002,active,36000000", "HCG,2026-27,9002,active,")
    answer = ask_after("trade", "Gulls", "9002", "Miners", "9019", edits=[edit])
    (counts,) = answer["moves"][0]["teams"][1]["counts"]
    assert (counts["on_old_team"], counts["on_new_team"], len(counts["bonuses"])) == (None, None, 1)


def test_a_trade_exception_from_a_player_whose_pay_nobody_knows(ask_after):
    edit = ("salaries.csv", "9006,active,12000000", "9006,active,")
    answer = ask_after("trade", "Gulls", "9006", "Herons", "2028 second", edits=[edit])
    (matching,) = checks(answer, "HCG", "salary matching")
    assert [new["amount"] for new in matching["new_exceptions"]] == [None]


def test_an_injured_player_exception_nobody_can_name_the_player_of(ask_after):
    edit = ("exceptions.csv", "The league has not answered,,made up,9021", "The league has not answered,,made up,")
    answer = ask_after("trade", "Miners", "9024", "Herons", "2028 second", edits=[edit])
    (matching,) = checks(answer, "HCM", "salary matching")
    assert [one["status"] for one in matching["injured"]["unknown"]] == ["asked for"]


def test_next_seasons_line_when_pay_is_missing(ask_after):
    lock = "RDG,2027-28,first apron,T1,Made up,2027-04-12,made up\n"
    edits = [
        ("league.json", '"2026-12-26"', f'"{DAY_AFTER}"'),
        ("hard_caps.csv", NO_LOCK, NO_LOCK + lock),
        ("salaries.csv", "RDG,2027-28,9048,active,57750000", "RDG,2027-28,9048,active,"),
    ]
    (check,) = checks(ask_after(*SWAP, "--on", DAY_AFTER, edits=edits), "RDG", "next season")
    assert [doubt["what"] for doubt in check["unclear"]] == ["Rufus Ravenscroft's 2027-28 salary"]


def test_another_way_to_match_can_give_up_exceptions(ask_after):
    edit = ("salaries.csv", "9053,active,13000000", "9053,active,9000000")
    answer = ask_after("trade", "Herons", "9068", "Goats", "9053", "--all-ways", edits=[edit])
    (matching,) = checks(answer, "PNH", "salary matching")
    assert {"exception": "bi-annual", "amount": 1_000_001}.items() <= matching["other_ways"][0]["gives_up"][-1].items()


@pytest.mark.parametrize(
    ("player", "salary", "seasons", "empty"),
    [("9017", "minimum", 5, "maybe_top_up"), ("9105", 1_560_433, 3, "at_minimum")],
)
def test_an_offer_that_depends_on_years_we_dont_know(ask, player, salary, seasons, empty):
    """It's too long for any number of years, but what it counts for isn't the same for each of them."""
    (move,) = ask("sign", "Gulls", player, salary, seasons)["moves"]
    assert (move["verdict"], move["deal"][empty]) == ("not legal", None)


def test_a_signings_lock_that_may_be_avoided(ask_after):
    edits = [
        ("free_agents.csv", "9101,8,9000000,", "9101,8,,"),
        (
            "exceptions.csv",
            "RDG,2026-27,taxpayer mid-level,available,6064000",
            "RDG,2026-27,full mid-level,available,15044000",
        ),
        ("salaries.csv", "9048,active,55000000", "9048,active,20000000"),
        ("holds.csv", "RDG,2026-27,,none,,,,,", "RDG,2026-27,9101,non-bird,,8,0,,"),
    ]
    (move,) = ask_after("sign", "Goats", "Dovetail", 9_000_000, 2, edits=edits)["moves"]
    assert (move["lock"]["rule"], move["lock"]["may_be_avoided_by"]) == ("S4", ["S3"])


def test_the_most_it_can_offer_when_a_dollar_more_is_our_own_call(ask_after):
    edits = [RESTRICTED, ("league.json", '"2026-12-26"', '"2027-02-15"')]
    (move,) = ask_after("sign", "Gulls", "Dovetail", "most", 2, edits=edits)["moves"]
    assert [call["rule"] for call in move["most_offer"]["above"]["leans"]] == ["S12"]


# A field that changes


def test_the_files_are_right():
    assert SHAPES.mistakes() == []


@pytest.mark.parametrize(
    "typed",
    [
        SWAP,
        ("sign", "Herons", "Dovetail", "4000000", "2"),
        ("sign", "Gulls", "Dovetail"),
        ("trade", "Gulls", "Jon", "Goats", "nobody at all"),
    ],
)
def test_a_field_that_is_gone_renamed_or_another_kind_is_found(ask, typed):
    """Each field that the shapes name and say is always there, one at a time, once for each place in the files."""
    answer = ask(*typed, code=1 if "Jon" in typed else 0)
    places, tried = {}, 0
    SHAPES.problems(answer, lambda where, value: places.setdefault(where, value))
    for where, holder in places.items():
        shape = SHAPES.at(where)
        if not isinstance(holder, dict):
            continue
        for name in shape.get("required", ()):
            holder[f"{name}_now"] = was = holder.pop(name)
            assert SHAPES.problems(answer), f"{name} is gone from {where}, or has another name"
            del holder[f"{name}_now"]
            holder[name] = "another kind" if isinstance(was, dict) else {"another": "kind"}
            assert SHAPES.problems(answer), f"{name} is another kind at {where}"
            holder[name] = was
            tried += 1
        if "additionalProperties" in shape:
            continue  # its names aren't fields, such as the rules by their numbers
        holder["brand_new"] = 1
        assert SHAPES.problems(answer) == [], f"a new field at {where}"
        del holder["brand_new"]
    assert tried > 20 and SHAPES.problems(answer) == []


def test_each_thing_we_do_not_do(ask, tmp_path):
    """The form takes three questions at a time."""
    for first in range(0, len(TOPICS), 3):
        topics = TOPICS[first : first + 3]
        path = tmp_path / "form.json"
        questions = [{"kind": "not_done", "topic": topic} for topic in topics]
        path.write_text(json.dumps({"questions": questions, "left_out": False}))
        assert [one["topic"] for one in ask("form", path)["answers"]] == list(topics)


def test_a_form_is_checked_down_to_the_moves_in_it(ask):
    answer = ask(*SWAP)
    one = {"kind": "moves", "result": "answered", "topic": None, "questions": [], "answer": answer, "assumed": []}
    form = {"data": answer["data"], "answers": [one], "left_out": False}
    assert SHAPES.problems(form) == []
    answer["moves"][0]["verdict"] = None
    assert SHAPES.problems(form) == ["answers[0].answer: moves[0].verdict is None, which isn't string"]
    del one["topic"]
    assert SHAPES.problems(form) == ["answers[0].topic is missing"]


def test_what_is_wrong_is_said_in_plain_words(ask):
    answer = ask(*SWAP)
    move = answer["moves"][0]
    for change, says in [
        ({"verdict": "fine"}, "moves[0].verdict is 'fine', which isn't on the list"),
        ({"day": "January 1"}, "moves[0].day is 'January 1', which isn't written the right way"),
        ({"kind": "swap"}, "moves[0]: no shape is for the kind 'swap'"),
        ({"rules": "T1"}, "moves[0].rules is 'T1', which isn't array"),
    ]:
        assert SHAPES.problems(answer | {"moves": [move | change]}) == [says]
    changed = copy.deepcopy(answer)
    changed["moves"][0]["teams"][0]["checks"][0]["about"] = "luck"
    assert SHAPES.problems(changed) == ["moves[0].teams[0].checks[0] is {'about': 'luck'}, and no shape is for that"]


# The files


@pytest.fixture
def folder(tmp_path):
    return shutil.copytree(FOLDER, tmp_path / "shapes")


def test_a_new_kind_of_answer_is_one_new_file(ask, folder):
    """Nothing else changes, here or in the other files."""
    answer = ask("waive", "Gulls", "9006")
    assert SHAPES.problems(answer) == ["moves[0]: no shape is for the kind 'waive'"]
    days = {"$ref": "shared.json#/$defs/day"}
    new = {"type": "object", "required": ["kind", "day"], "properties": {"kind": {"const": "waive"}, "day": days}}
    (folder / "waiver.json").write_text(json.dumps(new))
    assert Shapes(folder).problems(answer) == [] == Shapes(folder).mistakes()
    del answer["moves"][0]["day"]
    assert Shapes(folder).problems(answer) == ["moves[0].day is missing"]


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"type": "strng"}, "signing.json#/$defs/note has no type 'strng'"),
        ({"pattern": "^a"}, "signing.json#/$defs/note needs the type 'string'"),
        ({"minimum": 3}, "signing.json#/$defs/note uses 'minimum', which the check can't read"),
        ({"type": "object", "required": ["luck"]}, "signing.json#/$defs/note needs 'luck' and doesn't say what it is"),
        ({"$ref": "#/$defs/luck"}, "signing.json#/$defs/note is about #/$defs/luck, which isn't there"),
        (
            {"type": "object", "properties": {"luck": {}}},
            f"signing.json#/$defs/note/properties/luck isn't always there, so say when: {OPTIONAL} ...",
        ),
    ],
)
def test_a_mistake_in_a_file_is_named(folder, change, says):
    path = folder / "signing.json"
    signing = json.loads(path.read_text())
    signing["$defs"]["note"] |= change
    path.write_text(json.dumps(signing))
    assert Shapes(folder).mistakes() == [says]


def test_a_part_nothing_uses_is_named(folder):
    shared = json.loads((folder / "shared.json").read_text())
    shared["$defs"]["luck"] = {"type": "string"}
    (folder / "shared.json").write_text(json.dumps(shared))
    assert Shapes(folder).mistakes() == ["shared.json#/$defs/luck isn't used"]
