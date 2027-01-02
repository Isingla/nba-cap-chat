"""The check on real moves (checks/real_season.py), tried on made-up answers."""

import importlib.util
import sys
from pathlib import Path

import pytest

CHECKS = Path(__file__).resolve().parent.parent / "checks"


@pytest.fixture(scope="module")
def season():
    sys.path.insert(0, str(CHECKS))
    spec = importlib.util.spec_from_file_location("real_season", CHECKS / "real_season.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    yield module
    sys.path.remove(str(CHECKS))


def one(name, verdict, kind="trade", why=(("M3", "an open offer"),), filled=None):
    return {"id": name, "day": "2026-07-06", "kind": kind, "verdict": verdict, "why": [*why]} | {
        "typed": [],
        "filled": filled and {"verdict": filled},
    }


@pytest.fixture
def wrong(season):
    def run(*got, most=2):
        return season.problems([*got], most, {"Trade 1"}, {"Trade 2": "a reason"})

    return run


KNOWN = one("Trade 1", "can't tell", filled="legal"), one("Trade 2", "can't tell")


@pytest.mark.parametrize("verdict", ["not legal", "likely not legal", "we say not legal", "not tried"])
def test_a_real_move_we_call_not_legal_is_a_miss(wrong, verdict):
    (said,) = wrong(one("Trade 9", verdict))
    assert said.startswith(f"Trade 9, 2026-07-06, trade: {verdict}")


@pytest.mark.parametrize("verdict", ["legal", "likely legal", "we say legal"])
def test_the_others_are_fine(wrong, verdict):
    assert wrong(one("Trade 9", verdict), *KNOWN) == []


def test_a_new_one_cant_hide_behind_an_old_one_that_got_solved(wrong):
    (said,) = wrong(KNOWN[0], one("Trade 9", "can't tell"))
    assert "Trade 9" in said and "isn't on the list" in said


def test_one_more_than_the_limit_fails(wrong):
    assert "the limit is 1" in wrong(*KNOWN, most=1)[0]


def test_it_has_to_say_why(wrong):
    assert "doesn't say why" in wrong(one("Trade 2", "can't tell", why=()))[0]


@pytest.mark.parametrize("filled", [None, "can't tell", "not legal"])
def test_one_that_lacks_more_than_julys_facts_isnt_one_of_those(wrong, filled):
    assert any("only lacks what nobody saved" in said for said in wrong(one("Trade 1", "can't tell", filled=filled)))


def test_a_kind_we_dont_check_yet_is_counted_apart(wrong, season):
    later = one("Signing 5", "can't tell", kind="rookie scale contract")
    assert wrong(later) == [] and "1 more are of a kind we don't check yet" in season.summary([later])


def test_nothing_to_try_is_a_problem(wrong):
    assert "no real move" in wrong()[0]


def test_our_own_calls_are_counted_apart(season):
    said = season.summary([one("Trade 9", "we say legal"), KNOWN[1]])
    assert "2 real trades: 1 we say legal, 1 can't tell, and 1 where it's our own call" in said


def test_the_limit_is_as_many_as_are_named(season):
    assert season.MOST_CANT_TELL == len(season.named()) + len(season.OTHERS)


def test_what_a_person_would_type(season):
    pick = {"kind": "pick", "from": "HCG", "to": "RDG", "picks": "HCG-2029-1", "what": "first protected 1-4"}
    header = "team,year,round,owner,could_go_to\n"
    before = {"picks.csv": header + "HCG,2029,1,HCG,\n"}
    lines = [pick, {"kind": "player", "from": "RDG", "to": "HCG", "nba_id": "9053"}]
    assert season.trade_typed(lines, before) == ["trade", "HCG", "HCG 2029 first protected 1-4", "RDG", "9053"]
    before = {"picks.csv": header + "HCG,2029,1,,HCG RDG\n"}
    assert season.typed_pick(pick, before) == ["HCG 2029 first"]  # those terms were on it already
    with pytest.raises(ValueError, match="had none of"):
        season.typed_pick(pick | {"from": "LKF"}, before)


@pytest.mark.parametrize(
    "name, what, kind",
    [
        ("Trade 2026022", "In a trade, the Gulls sent", "trade"),
        ("Signing 1", "The Gulls signed Crispin Dovetail to a two-way deal", "two-way"),
        ("Signing 2", "The Gulls signed Crispin Dovetail to a 10-day deal", "10-day"),
        ("Signing 3", "The Gulls extended Crispin Dovetail", "extension"),
        ("Signing 4", "The Gulls signed Crispin Dovetail to a veteran extension", "extension"),
        ("Signing 5", "The Gulls signed Crispin Dovetail", "signing"),
        ("ContractConverted 6", "The Gulls moved Crispin Dovetail from a two-way deal to a regular one", "signing"),
        ("ContractConverted 7", "The Gulls signed Crispin Dovetail to a two-way deal", "two-way"),
    ],
)
def test_the_kind_of_a_new_move_comes_from_its_record(season, name, what, kind):
    assert season.kind_of(name, what) == kind


@pytest.fixture
def files(league):
    return {path.name: path.read_text() for path in league.folder.iterdir()}


def signs(season, files, team="RDG", amount="1506253", minimum="yes"):
    """The made-up league after Dovetail signs."""
    salaries, facts = season.rows(files["salaries.csv"]), season.rows(files["trade_facts.csv"])
    deal = {"team": team, "season": "2026-27", "player_id": "9101", "status": "active", "cap_hit": amount}
    salaries.append(dict.fromkeys(salaries[0], "") | deal)
    facts.append(dict.fromkeys(facts[0], "") | {"player_id": "9101", "minimum_deal": minimum})
    return files | {
        "salaries.csv": season.text_of(salaries, list(salaries[0])),
        "trade_facts.csv": season.text_of(facts, list(facts[0])),
    }


def test_a_new_minimum_deal_is_typed_as_one_because_it_pays_only_the_days_left(season, files):
    after = signs(season, files)
    line = season.signed(files, after, "2026-12-26")
    assert season.sign_typed(line, files, after) == ["sign", "RDG", "9101", "minimum", "1"]
    move = {"id": "Signing 1", "day": "2026-12-28", "kind": "signing", "line": line, "before": files, "after": after}
    got = season.answer(move)
    assert got["verdict"] == "legal", got["why"]


def test_one_who_signs_again_with_his_own_team_is_found(season, files):
    after = signs(season, files)
    again = files | {"salaries.csv": after["salaries.csv"].replace("1506253", "1000000")}
    assert season.signed(after, again, "2027-01-20")["nba_id"] == "9101"


def test_a_signing_that_its_record_doesnt_show_is_named_not_dropped(season, files):
    assert season.signed(files, files, "2026-12-26") is None
    got = season.answer({"id": "Signing 1", "day": "2026-12-26", "kind": "signing", "line": None, "before": files})
    assert got["verdict"] == "can't tell" and "isn't on the list" in season.problems([got])[0]


@pytest.mark.parametrize("owner", ["", "HCM"])
def test_a_pick_that_got_terms_is_cant_tell_with_its_name(season, files, owner):
    """Its terms aren't in the record in words a person could type. One that only moved is."""
    picks = season.rows(files["picks.csv"])
    (pick,) = [p for p in picks if (p["team"], p["year"], p["round"]) == ("RDG", "2028", "2")]
    assert pick["owner"] == "RDG"
    pick |= {"owner": owner} | ({} if owner else {"could_go_to": "HCM RDG", "terms": "top-4 protected"})
    after = files | {"picks.csv": season.text_of(picks, list(picks[0]))}
    lines = season.traded(files, after)
    assert [line["kind"] for line in lines] == ["pick" if owner else "unclear"]
    move = {"id": "Trade 1", "day": "2026-12-28", "kind": "trade", "lines": lines, "before": files, "after": after}
    got = season.answer(move)
    assert owner or (got["verdict"] == "can't tell" and "RDG 2028 2" in got["why"][0][1])
