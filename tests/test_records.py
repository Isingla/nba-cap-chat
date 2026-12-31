"""Records of moves are added to a starting point. The made-up ones in made-up-records/ go with the made-up league."""

import json
from pathlib import Path

import pytest
from conftest import LEAGUE

from nba_cap.data import BadData
from nba_cap.records import build, read

RECORDS = Path(__file__).resolve().parent.parent / "made-up-records"
LINKS = ["https://log.example/moves", "https://news.example/story"]


@pytest.fixture
def start():
    return {path.name: path.read_text(encoding="utf-8") for path in LEAGUE.iterdir()}


@pytest.fixture
def sheet(ask, tmp_path):
    """A team's cap sheet from league files that were just built, through the real command line."""

    def show(files, team):
        for name, text in files.items():
            (tmp_path / name).write_text(text, encoding="utf-8")
        return ask("sheet", team, "--data", tmp_path)["cap_sheets"][0]

    return show


def fact(file, **changes):
    return {"file": file, "state": "confirmed", "sources": LINKS, "checked": "2026-12-30"} | changes


def day(*facts, **changes):
    return json.dumps({"moves": [{"what": "A move", "official": LINKS[:1], "facts": list(facts)} | changes]})


def problems(start, records):
    with pytest.raises(BadData) as error:
        build(start, records)
    return "\n".join(error.value.problems)


TO_HERONS = fact(
    "salaries.csv", change={"player_id": "9057", "season": "2026-27"}, **{"from": {"team": "RDG"}}, to={"team": "PNH"}
)


def test_with_no_records_nothing_changes(start):
    assert build(start, {}) == start


def test_a_waived_player_leaves_dead_money_and_the_day_moves_on(start, sheet):
    files = build(start, {"2026-12-27": read(RECORDS)["2026-12-27"]})
    herons = sheet(files, "Herons")
    assert [(p["name"], p["cap_hit"]) for p in herons["dead_money"]] == [("Jocelin Brambleton", 1_200_000)]
    assert herons["team_salary"]["amount"] == 159_711_579  # 160,961,000 - 2,449,421 + 1,200,000
    assert "Lucian Dunmore" in [p["name"] for p in herons["two_way"]]
    assert json.loads(files["league.json"])["as_of"] == "2026-12-27"


def test_a_trade_changes_teams_exceptions_hard_caps_and_a_pick(start, sheet):
    files = build(start, read(RECORDS))
    gulls, goats = sheet(files, "Gulls"), sheet(files, "Goats")
    assert "Cormac Quillfeather" in [p["name"] for p in gulls["players"]]
    assert "Cormac Quillfeather" not in [p["name"] for p in goats["players"]]
    assert gulls["team_salary"]["amount"] == 200_837_738  # 198,000,000 + 2,837,738
    assert goats["team_salary"]["amount"] == 218_848_263  # 221,686,001 - 2,837,738
    assert "HCG,2026-27,trade,available,3662262," in files["exceptions.csv"]  # 6,500,000 - 2,837,738
    assert "RDG,2026-27,trade,available,2837738," in files["exceptions.csv"]
    assert "HCG,2026-27,first apron,T3," in files["hard_caps.csv"]
    assert "HCG,2027,2,RDG," in files["picks.csv"]


def test_a_hold_can_start_and_pay_can_change(start, sheet):
    goats = {"team": "RDG", "season": "2026-27"}
    hold = goats | {"player_id": "9074", "hold": "minimum", "pay": 2_000_000, "years": 3, "offer": 0}
    records = {
        "2026-12-28": day(
            fact("holds.csv", remove=goats | {"hold": "none"}),
            fact("holds.csv", add=hold | {"declined_rookie_option": "", "rights": "early bird"}),
            fact(
                "salaries.csv",
                change={"player_id": "9054"},
                **{"from": {"cap_hit": 9_000_000}},
                to={"cap_hit": 9_500_000},
            ),
        )
    }
    files = build(start, records)
    shown = sheet(files, "Goats")
    assert shown["tax_salary"]["amount"] == 222_186_001  # 221,686,001 + 500,000
    assert shown["team_salary"]["amount"] == 224_635_422  # and his hold, the $2,449,421 minimum (rule M5)
    assert "RDG,2026-27,9074,minimum,2000000,3,0,," in files["holds.csv"]
    assert "RDG,2026-27,,none" not in files["holds.csv"]


def test_taking_out_a_day_gives_back_the_files_from_before_it(start):
    records = read(RECORDS)
    before = build(start, {"2026-12-27": records["2026-12-27"]})
    assert build(start, records) != before
    del records["2026-12-29"]
    assert build(start, records) == before
    del records["2026-12-27"]
    assert build(start, records) == start


def test_a_day_in_the_middle_can_be_taken_out_too(start):
    records = read(RECORDS)
    del records["2026-12-27"]
    files = build(start, records)
    assert "PNH,2026-27,9072,active" in files["salaries.csv"] and "HCG,2026-27,9057,active" in files["salaries.csv"]


def test_a_day_with_no_moves_only_moves_the_date(start):
    files = build(start, {"2026-12-30": '{"moves": []}'})
    assert files.pop("league.json") == start.pop("league.json").replace("2026-12-26", "2026-12-30")
    assert files == start


def test_a_new_amount_replaces_its_links_and_any_other_change_adds_to_them(start):
    old, new = {"status": "active", "cap_hit": 2_449_421}, {"status": "waived", "cap_hit": 1_200_000}
    waived = fact("salaries.csv", change={"player_id": "9072"}, **{"from": old}, to=new)
    files = build(start, {"2026-12-28": day(waived, TO_HERONS)})
    assert f"PNH,2026-27,9072,waived,1200000,0,0,,yes,,,{' '.join(LINKS)}\n" in files["salaries.csv"]
    assert f"PNH,2026-27,9057,active,2837738,0,0,,yes,,,{' '.join(LINKS)} made up\n" in files["salaries.csv"]


def test_an_unknown_player_or_team_stops_the_build(start):
    nobody = TO_HERONS | {"change": {"player_id": "1"}}
    said = problems(start, {"2026-12-28": day(TO_HERONS, nobody)})
    assert said == "2026-12-28.json move 1 fact 2: player_id 1 isn't in players.csv"
    nowhere = TO_HERONS | {"to": {"team": "XYZ"}}
    assert "move 1 fact 1: team XYZ isn't in teams.csv" in problems(start, {"2026-12-28": day(nowhere)})
    pick = fact("picks.csv", change={"team": "HCG", "year": 2027, "round": 2}, **{"from": {"owner": "HCG"}})
    pick["to"] = {"owner": "XYZ"}
    assert "owner XYZ isn't in teams.csv" in problems(start, {"2026-12-28": day(pick)})


def test_a_player_left_on_two_teams_stops_the_build(start):
    row = {"team": "PNH", "season": "2026-27", "player_id": "9057", "status": "active", "cap_hit": 2_837_738}
    again = fact(
        "salaries.csv",
        add=row
        | {"unlikely_bonus": 0, "min_top_up": 0, "option": "", "guaranteed": "yes", "checking": "", "just_changed": ""},
    )
    said = problems(start, {"2026-12-28": day(again)})
    assert said == "2026-12-28.json move 1: leaves Cormac Quillfeather on two teams in 2026-27, PNH and RDG"


def test_moving_only_part_of_a_contract_stops_the_build(start):
    one_season = TO_HERONS | {"change": {"player_id": "9048", "season": "2026-27"}}
    said = problems(start, {"2026-12-27": '{"moves": []}', "2026-12-28": day(one_season)})
    assert "After 2026-12-28.json: " in said and "9048 is with RDG in 2027-28 but PNH in 2026-27" in said


def test_a_broken_starting_point_is_not_blamed_on_a_record(start):
    start["salaries.csv"] = start["salaries.csv"].replace("RDG,2026-27,9056", "RDG,2026-27,1")
    assert problems(start, read(RECORDS)).startswith("The starting point: salaries.csv line")


@pytest.mark.parametrize(
    ("changes", "says"),
    [
        ({"file": "wages.csv"}, "file is 'wages.csv'"),
        ({"file": "games.csv"}, "games.csv isn't changed by moves"),
        ({"state": "sure"}, "state is 'sure'"),
        ({"sources": []}, "sources has to be a list of links"),
        ({"sources": ["made up"]}, "sources has to be a list of links"),
        ({"sources": LINKS[:1]}, "confirmed needs links to two different sites"),
        ({"sources": ["https://news.example/a", "https://www.news.example/b"]}, "two different sites"),
        ({"checked": "today"}, "checked is 'today'"),
        ({"checked": "2026-12-27"}, "checked is before the move"),
        ({"to": {"team": "RDG"}}, "from and to are the same for team"),
        ({"from": {"team": "HCG"}}, "from doesn't match salaries.csv, which has team RDG"),
        ({"from": {"cap_hit": 1}}, "from and to need the same columns"),
        ({"file": ["salaries.csv"]}, "file is ['salaries.csv']"),
        ({"sources": ["https://[news", LINKS[0]]}, "sources has to be a list of links"),
        ({"sources": ["https://a.news.example/a", "https://news.example/b"]}, "two different sites"),
        ({"to": {"club": "PNH"}}, "salaries.csv has no column club"),
        ({"to": {"source": "x"}}, "source is filled in from sources"),
        ({"to": {"cap_hit": 1.5}}, "cap_hit has to be text or a whole number"),
        ({"to": {}}, "to has to be a set of columns and values"),
        ({"to": None}, "to has to be a set of columns and values"),
        ({"change": {"player_id": "9057", "season": "2025-26"}}, "no row in salaries.csv fits"),
        ({"change": {"team": "RDG"}}, "20 rows in salaries.csv fit team RDG. It has to be exactly one"),
        ({"remove": {"player_id": "9057"}}, "needs one of add, change or remove"),
        ({"sorces": []}, "doesn't know sorces"),
    ],
)
def test_a_fact_that_is_written_wrong_stops_the_build(start, changes, says):
    said = problems(start, {"2026-12-28": day(TO_HERONS | changes)})
    assert said.startswith("2026-12-28.json move 1 fact 1: ") and says in said


def test_a_move_that_rests_on_a_day_taken_out_stops_the_build(start):
    def spent(old, new):
        row = {"team": "HCG", "detail": "Made by trading Dexter Coalbrook"}
        return day(fact("exceptions.csv", change=row, **{"from": {"amount": old}}, to={"amount": new}))

    records = {"2026-12-27": spent(6_500_000, 4_000_000), "2026-12-28": spent(4_000_000, 1_000_000)}
    assert ",available,1000000," in build(start, records)["exceptions.csv"]
    del records["2026-12-27"]
    assert "from doesn't match exceptions.csv, which has amount 6500000" in problems(start, records)


def test_the_same_move_twice_stops_the_build(start):
    records = read(RECORDS)
    records["2026-12-30"] = records["2026-12-29"].replace('"2026-12-29"', '"2026-12-30"').replace("Trade 3", "Trade 4")
    said = problems(start, records)
    assert "2026-12-30.json move 1 fact 1: from doesn't match" in said
    exception = next(f for f in json.loads(records["2026-12-29"])["moves"][0]["facts"] if "add" in f)
    said = problems(start, {"2026-12-29": day(exception, exception)})
    assert "fact 2: exceptions.csv already has that row" in said


def test_an_exception_being_checked_has_to_say_why(start):
    row = {"team": "HCG", "exception": "bi-annual"}
    used = fact("exceptions.csv", change=row, **{"from": {"amount": 5_477_000}}, to={"amount": 2_000_000})
    said = problems(start, {"2026-12-28": day(used | {"state": "being checked", "sources": LINKS[:1]})})
    assert "is being checked, so unclear has to say why" in said


PAY = fact("salaries.csv", change={"player_id": "9054"}, **{"from": {"cap_hit": 9_000_000}}, to={"cap_hit": 9_500_000})


def test_pay_being_checked_has_to_say_where_it_comes_from(start, sheet):
    checked = PAY | {"state": "being checked", "sources": LINKS[:1]}
    assert "is being checked, so checking has to say where" in problems(start, {"2026-12-28": day(checked)})
    checked |= {"from": PAY["from"] | {"checking": ""}, "to": PAY["to"] | {"checking": "Capsheets"}}
    files = build(start, {"2026-12-28": day(checked)})
    assert [p["source"] for p in sheet(files, "Goats")["being_checked"]] == ["Capsheets"]
    settled = {"from": {"cap_hit": 9_500_000}, "to": {"cap_hit": 9_600_000}}
    records = {"2026-12-28": day(checked), "2026-12-29": day(PAY | settled)}
    assert "is confirmed, so checking has to be empty" in problems(start, records)


def test_one_site_and_a_rule_confirm_a_fact(start):
    one = PAY | {"sources": LINKS[:1]}
    assert ",9500000," in build(start, {"2026-12-28": day(one | {"rule": "S17"})})["salaries.csv"]
    assert "rule Z9 isn't on the list" in problems(start, {"2026-12-28": day(one | {"rule": "Z9"})})
    assert "rule ['S17'] isn't on the list" in problems(start, {"2026-12-28": day(one | {"rule": ["S17"]})})


def test_a_line_of_the_log_is_only_in_the_records_once(start):
    records = {"2026-12-28": day(PAY, log=["Waive 9"]), "2026-12-29": day(log=["Waive 9"])}
    assert "2026-12-29.json move 1: Waive 9 is already in 2026-12-28.json move 1" in problems(start, records)
    assert "log has to be a list" in problems(start, {"2026-12-28": day(log="Waive 9")})


def test_a_new_row_needs_every_column(start):
    said = problems(start, {"2026-12-28": day(fact("players.csv", add={"player_id": "9075"}))})
    assert "add needs name too. Leave it empty if it isn't known" in said


@pytest.mark.parametrize(
    ("name", "text", "says"),
    [
        ("2026-12-28", "{", "2026-12-28.json: can't be read"),
        ("2026-12-28", '{"moves": [], "moves": []}', "moves is there twice"),
        ("2026-12-28", "[]", "2026-12-28.json: has to be"),
        ("2026-12-28", '{"moves": [1]}', "2026-12-28.json move 1: has to be"),
        ("2026-12-28", day(what=""), "move 1: what is empty"),
        ("2026-12-28", day(official=[]), "move 1: official has to be a list of links"),
        ("2026-12-28", day(facts=[1]), "move 1 fact 1: has to be"),
        ("28 Dec", '{"moves": []}', "28 Dec.json: the name has to be a day"),
        ("20261228", '{"moves": []}', "20261228.json: the name has to be a day"),
        ("2026-12-25", '{"moves": []}', "2026-12-25.json: is before the starting point, 2026-12-26"),
    ],
)
def test_a_day_that_is_written_wrong_stops_the_build(start, name, text, says):
    assert says in problems(start, {name: text})


def test_every_wrong_fact_is_listed_at_once(start):
    said = problems(start, {"2026-12-28": day(TO_HERONS | {"state": ""}, TO_HERONS | {"checked": ""})})
    assert "fact 1: state" in said and "fact 2: checked" in said


def test_reading_a_folder_takes_every_file_or_stops(tmp_path):
    with pytest.raises(BadData, match="there is no folder"):
        read(tmp_path / "nowhere")
    (tmp_path / "2026-12-28.json").write_text('{"moves": []}')
    assert read(tmp_path) == {"2026-12-28": '{"moves": []}'}
    (tmp_path / "2026-12-29.jsn").write_text('{"moves": []}')
    with pytest.raises(BadData, match="2026-12-29.jsn"):
        read(tmp_path)


def test_something_else_about_his_contract_can_be_checked_while_his_pay_is_confirmed(start):
    terms = {"change": {"player_id": "9073"}, "from": {"guaranteed": "yes"}, "to": {"guaranteed": "no"}}
    fact = {"file": "salaries.csv", "state": "being checked", "sources": LINKS[:1], "checked": "2026-12-30"} | terms
    files = build(start, {"2026-12-28": day(fact)})
    assert ",9073,active,2449421,0,0,,no,," in files["salaries.csv"]


def test_cash_in_a_trade_goes_in_and_says_when_one_source_has_it(start):
    paid = {"date": "2026-12-28", "from_team": "HCG", "to_team": "PNH", "amount": 500000, "checking": "news story"}
    fact = {"file": "cash.csv", "add": paid, "state": "being checked", "sources": LINKS[:1], "checked": "2026-12-30"}
    files = build(start, {"2026-12-28": day(fact)})
    assert "2026-12-28,HCG,PNH,500000,news story," in files["cash.csv"]
    said = problems(start, {"2026-12-28": day(fact | {"add": paid | {"checking": ""}})})
    assert "is being checked, so checking has to say where" in said
    said = problems(start, {"2026-12-28": day(fact | {"state": "confirmed", "sources": LINKS})})
    assert "is confirmed, so checking has to be empty" in said
    assert "to_team XYZ isn't in teams.csv" in problems(
        start, {"2026-12-28": day(fact | {"add": paid | {"to_team": "XYZ"}})}
    )


def test_draft_rights_a_team_gives_up_leave_the_list(start, sheet):
    gone = fact("draft_rights.csv", remove={"player_id": "9302"})
    gulls = sheet(build(start, {"2026-12-28": day(gone)}), "Gulls")
    assert [one["name"] for one in gulls["draft_rights"]] == ["Percival Lindqvist"]


def test_draft_rights_being_checked_have_to_say_whose_word_it_is(start):
    away = {"team": "PNH", "since": "2026-12-28", "traded_away_by": "HCG:2026-12-28:rights"}
    was = {"team": "HCG", "since": "2025-06-26", "traded_away_by": "none"}
    sent = fact("draft_rights.csv", change={"player_id": "9305"}, **{"from": was}, to=away)
    assert (
        "9305,PNH,2025,50,2026-12-28,,,HCG:2026-12-28:rights,"
        in build(start, {"2026-12-28": day(sent)})["draft_rights.csv"]
    )
    said = problems(start, {"2026-12-28": day(sent | {"state": "being checked", "sources": LINKS[:1]})})
    assert "is being checked, so going_by has to say whose word it is" in said
