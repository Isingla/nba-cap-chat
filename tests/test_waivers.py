"""Waiving a player and claiming one, asked through the command line.

Expected answers are worked out by hand from the CBA, Articles VII 2(e), 4(c), 6, 7(d) and 8(h), and by-laws 5.03
to 5.06.

Quimby was waived by the Foxes on December 26 and is on waivers until December 28. He makes $4,200,000 on a guaranteed
deal that ends this season. The season has 174 days, October 20 to April 11.
Gulls: $201,091,658 against the aprons, locked under the first one ($209,015,000), 15 players, bi-annual $5,477,000,
trade exceptions $6,500,000 (first apron) and $1,200,000. Goats: $221,686,001, no lock, 13 players, trade exception
$2,000,000. Herons: $160,961,000, no lock, $4,000,000 under the cap, 11 players, $3,000,000 of the full mid-level and
$1,000,001 of the bi-annual.
"""

import pytest

FIRST, SECOND = "first_apron", "second_apron"
QUIMBY = "LKF,2026-27,9104,active,4200000,0,0,,yes,,no,0"
GOATS_TPE = "RDG,2026-27,trade,available,2000000,2027-01-20,first apron"
HERONS_FULL = "PNH,2026-27,full mid-level,available,3000000"
NO_MID_LEVEL = (
    "exceptions.csv",
    "RDG,2026-27,taxpayer mid-level,available,6064000,2027-04-11",
    "RDG,2026-27,taxpayer mid-level,used up,0,2027-04-11",
)
OVER_THE_CAP = ("salaries.csv", "PNH,2026-27,9063,active,45000000", "PNH,2026-27,9063,active,55000000")
NOT_GUARANTEED = ("9053,active,13000000,0,0,,yes", "9053,active,13000000,0,0,,no")
LAST_TRADE = "9064,LKF,PNH,2026-02-03,,,made up\n"


@pytest.fixture
def move(ask, league):
    """Waive or claim someone in the made-up league after some changes to it."""

    def run(kind, *typed, edits=(), code=0):
        for edit in edits:
            league(*edit)
        answer = ask(kind, *typed, "--data", league.folder, code=code)
        return answer["moves"][0] if answer["moves"] else answer["questions"]

    return run


def quimby(pay=4_200_000, unlikely=0, minimum="no", likely="0", later=()):
    """His contract, with the same pay in each later season."""
    rows = [f"LKF,2026-27,9104,active,{pay},{unlikely},0,,yes,,{minimum},{likely}"]
    rows += [f"LKF,{season},9104,active,{pay},,,,yes,,," for season in later]
    return ("on_waivers.csv", QUIMBY, ",made up\n".join(rows))


def goats_at(apron):
    return ("salaries.csv", "RDG,2026-27,9048,active,55000000", f"RDG,2026-27,9048,active,{apron - 166_686_001}")


def goats_tpe(amount, lock="first apron"):
    return ("exceptions.csv", GOATS_TPE, f"RDG,2026-27,trade,available,{amount},2027-01-20,{lock}")


def herons_tpe(amount):
    """In place of their full mid-level."""
    return (
        "exceptions.csv",
        HERONS_FULL + ",2027-04-11,,",
        f"PNH,2026-27,trade,available,{amount},2027-04-11,none,Made up",
    )


def traded_away(*rows):
    return ("last_trades.csv", LAST_TRADE, LAST_TRADE + "".join(f"9104,{row},made up\n" for row in rows))


def result(move):
    return move["verdict"], move["way"] and move["way"]["rule"]


def reasons(move, rule):
    return [{why["why"]: why["by"] for why in way["why_not"]} for way in move["tried"] if way["rule"] == rule]


def broken(move):
    return {(c["rule"], c.get("why")) for c in move["checks"] if c["result"] == "broken"}


# Waiving


def test_waiving_a_guaranteed_player_leaves_his_pay_and_opens_a_spot(move, words):
    """He makes $13,000,000, all guaranteed. December 26 is day 68, plus 2 on waivers, so he has earned 70 of 174."""
    said = move("waive", "Goats", "9053")
    assert (said["verdict"], said["after"]["players"]) == ("legal", 12)
    (now,) = [part for part in said["dead_money"] if part["season"] == "2026-27"]
    assert (now["least"], now["best"], now["most"]) == (5_229_885, 13_000_000, 13_000_000)
    assert said["claim_until"] == "2026-12-28"
    text = words("waive", "Goats", "9053")
    assert "spread" in text and "rule L9" in text and "rule S17" in text


def test_a_player_whose_pay_is_not_guaranteed_leaves_only_his_days(move):
    said = move("waive", "Goats", "9053", edits=[("salaries.csv", *NOT_GUARANTEED)])
    assert said["dead_money"][0]["best"] == said["dead_money"][0]["most"] == 5_229_885
    assert said["frees"] == 7_770_115
    assert move("waive", "Goats", "9053", "--on", "2027-01-08")["dead_money"][0]["best"] == 13_000_000


def test_his_days_run_from_the_day_he_signed(move):
    """Free to be traded February 10, so he signed November 10: 49 of 153 days. February 28 can mean three days."""
    edits = [
        ("salaries.csv", "9009,active,5000000,0,0,,yes", "9009,active,5000000,0,0,,no"),
        ("trade_facts.csv", "2027-01-15,T11", "2027-02-10,T11"),
    ]
    assert move("waive", "Gulls", "9009", edits=edits)["dead_money"][0]["best"] == 1_601_307
    (part,) = move("waive", "Gulls", "9009", edits=[("trade_facts.csv", "2027-02-10", "2027-02-28")])["dead_money"]
    assert (part["least"], part["best"], part["most"]) == (1_090_226, None, 1_148_148)


def test_a_two_way_player_leaves_nothing(move):
    said = move("waive", "Foxes", "9047")
    assert (said["verdict"], said["dead_money"], said["after"]["two_way"]) == ("legal", [], 0)


def test_only_a_player_on_the_team_can_be_waived(move):
    for name in ("9006", "Quimby"):
        (question,) = move("waive", "Goats", name, code=1)
        assert question["about"] == "player" and "not on the Goats" in question["problem"]


def test_the_cap_sheet_afterwards_has_his_dead_money(ask):
    (sheet,) = ask("waive", "Goats", "9053")["cap_sheets"]
    assert "9053" in {p["player"] for p in sheet["dead_money"]}
    assert "9053" not in {p["player"] for p in sheet["players"]}


# Claiming, to the dollar


def test_a_claim_counts_the_whole_salary_and_uses_one_exception(move):
    said = move("claim", "Gulls", "Quimby")
    assert result(said) == ("legal", "T3")  # it brings no new lock, and is the first way in the list
    assert said["counts"] == {"salary": 4_200_000, "unlikely_bonuses": 0}
    assert said["way"]["left"] == 2_300_000
    assert said["lock"] is None  # it was locked there already
    assert [c["rule"] for c in said["conditions"]] == ["T15"]  # 15 players already


@pytest.mark.parametrize(
    ("pay", "edits", "verdict", "rule"),
    [
        (4_000_000, [], "legal", "S1"),  # exactly the Herons' room
        (4_250_000, [], "likely legal", "S1"),  # only with the extra $250,000
        (4_250_001, [], "not legal", None),
        (3_000_000, [OVER_THE_CAP], "legal", "S4"),
        (3_000_001, [OVER_THE_CAP], "not legal", None),
    ],
)
def test_room_and_mid_level_to_the_dollar(move, pay, edits, verdict, rule):
    assert result(move("claim", "Herons", "Quimby", edits=[quimby(pay), *edits])) == (verdict, rule)


def test_a_claim_with_the_full_mid_level_locks_the_team_under_the_first_apron(move):
    said = move("claim", "Herons", "Quimby", edits=[quimby(3_000_000), OVER_THE_CAP])
    assert (said["lock"]["line"], said["lock"]["rule"]) == (FIRST, "S4")


def test_unlikely_bonuses_have_to_fit_a_mid_level_too(move):
    said = move("claim", "Herons", "Quimby", edits=[quimby(2_900_000, unlikely=100_001, likely="0"), OVER_THE_CAP])
    assert reasons(said, "S4") == [{"too much": 1}]


@pytest.mark.parametrize(("later", "verdict"), [(1, "legal"), (3, "legal"), (4, "not legal")])
def test_the_full_mid_level_takes_up_to_four_seasons(move, later, verdict):
    seasons = ("2027-28", "2028-29", "2029-30", "2030-31")[:later]
    assert (
        move("claim", "Herons", "Quimby", edits=[quimby(2_500_000, later=seasons), OVER_THE_CAP])["verdict"] == verdict
    )


def test_the_taxpayer_mid_level_cannot_claim_anyone(move):
    said = move("claim", "Goats", "Quimby")
    assert result(said) == ("not legal", None)
    assert "S5" not in {way["rule"] for way in said["tried"]}


def test_a_minimum_deal_needs_no_room(move):
    assert result(move("claim", "Goats", "Quimby", edits=[quimby(2_449_421, minimum="yes")])) == ("legal", "S8")
    said = move("claim", "Goats", "Quimby", edits=[("on_waivers.csv", "yes,,yes,0", "yes,,,0")])
    assert (said["verdict"], {d["rule"] for d in said["unclear"]}) == ("can't tell", {"S8"})


# A trade exception, and its lock


def test_a_team_over_the_first_apron_cannot_use_an_old_trade_exception(move):
    said = move("claim", "Goats", "Quimby", edits=[goats_tpe(4_200_000)])
    assert result(said) == ("not legal", None)
    assert reasons(said, "T3") == [{"over the line": 221_686_001 + 4_200_000 - 209_015_000}]


def test_an_old_trade_exception_locks_a_team_under_the_first_apron(move):
    said = move("claim", "Goats", "Quimby", edits=[goats_tpe(4_200_000), goats_at(204_815_000)])
    assert result(said) == ("legal", "T3")
    assert (said["lock"]["line"], said["lock"]["rule"]) == (FIRST, "T3")


def test_a_dollar_more_and_it_ends_over_the_first_apron(move):
    said = move("claim", "Goats", "Quimby", edits=[goats_tpe(4_200_000), goats_at(204_815_001)])
    assert reasons(said, "T3") == [{"over the line": 1}]


def test_one_from_a_sign_and_trade_locks_under_the_second_apron(move):
    said = move("claim", "Goats", "Quimby", edits=[goats_tpe(4_200_000, "second apron"), goats_at(217_486_000)])
    assert (result(said), said["lock"]["line"]) == (("legal", "T3"), SECOND)
    assert (
        move("claim", "Goats", "Quimby", edits=[("salaries.csv", "9048,active,50799999", "9048,active,50800000")])[
            "verdict"
        ]
        == "not legal"
    )


def test_the_extra_250_000_makes_it_likely_and_only_under_the_first_apron(move):
    said = move("claim", "Goats", "Quimby", edits=[goats_tpe(3_950_000, "none"), goats_at(204_815_000), NO_MID_LEVEL])
    assert (result(said), said["rests_on"][0]["rule"]) == (("likely legal", "T3"), "S16")
    said = move(
        "claim",
        "Goats",
        "Quimby",
        edits=[("salaries.csv", "RDG,2026-27,9048,active,38128999", "RDG,2026-27,9048,active,38129000")],
    )
    assert reasons(said, "T3") == [{"too much": 250_000}]


# The buyout rule (S13)


BIG_DEAL = (quimby(20_000_000), ("free_agents.csv", "2026-12-28,4200000", "2026-12-28,20000000"))
GOATS_FIT_HIM = goats_tpe(20_000_000, "none")


@pytest.fixture
def our_calls(change_leans):
    """Switch our calls on claims on or off, or turn them the other way."""

    def run(agreed="2026-12-31", leans="legal"):
        def change(lean):
            if lean["id"] in ("S13-waiver-claim", "S16-unlikely-bonuses"):
                lean |= {"agreed": agreed, "leans": leans}
                lean["second_check"]["leans"] = leans

        change_leans(change)

    return run


def test_the_buyout_rule_is_our_own_call_on_a_claim(move, words, league, our_calls):
    """Hartsock-size pay: $20,000,000 is above the full mid-level, and the Goats end over the first apron."""
    our_calls()
    said = move("claim", "Goats", "Quimby", edits=[*BIG_DEAL, GOATS_FIT_HIM])
    assert (result(said), [call["id"] for call in said["leans"]]) == (("we say legal", "T3"), ["S13-waiver-claim"])
    text = words("claim", "Goats", "Quimby", "--data", league.folder)
    assert "Our own call, not confirmed" in text and "Against: No source says outright" in text


def test_without_our_call_the_buyout_rule_leaves_a_claim_open(move, our_calls):
    our_calls(agreed=None)
    said = move("claim", "Goats", "Quimby", edits=[*BIG_DEAL, GOATS_FIT_HIM])
    assert (said["verdict"], said["leans"]) == ("can't tell", [])
    assert "S13-waiver-claim" in [doubt["question"] for doubt in said["unclear"]]


def test_the_other_call_would_stop_a_team_over_the_first_apron(move, our_calls):
    our_calls(leans="not legal")
    said = move("claim", "Goats", "Quimby", edits=[*BIG_DEAL, GOATS_FIT_HIM])
    assert (said["verdict"], [call["leans"] for call in said["leans"]]) == ("we say not legal", ["not legal"])


def test_a_team_under_the_first_apron_does_not_need_our_call(move, our_calls):
    our_calls()
    said = move("claim", "Herons", "Quimby", edits=[*BIG_DEAL, OVER_THE_CAP, herons_tpe(20_000_000)])
    assert (result(said), said["leans"]) == (("legal", "T3"), [])
    assert [note["note"] for note in said["notes"] if note["rule"] == "S13"] == ["may lock"]


# Who can be claimed


def test_a_player_who_cleared_waivers_can_only_be_signed(move):
    for typed in (("Goats", "Hartsock"), ("Gulls", "Quimby", "--on", "2026-12-29"), ("Gulls", "Dovetail")):
        said = move("claim", *typed)
        assert (said["verdict"], {rule for rule, _ in broken(said)}) == ("not legal", {"S16"})


def test_the_team_that_waived_him_cannot_claim_him(move):
    assert broken(move("claim", "Foxes", "Quimby")) == {("S16", "own waiver")}
    assert broken(move("claim", "Goats", "9053")) == {("S16", "own player")}


def test_a_player_under_contract_is_checked_as_if_he_were_waived(move, words):
    said = move("claim", "Gulls", "9043")  # $2,666,737 for the Foxes
    assert (said["verdict"], said["if_waived"], said["from_team"]["id"]) == ("legal", True, "LKF")
    assert "if the Lakeport Foxes waive him" in words("claim", "Gulls", "9043")


def test_without_his_contract_we_cannot_tell(move):
    said = move("claim", "Gulls", "Quimby", edits=[("on_waivers.csv", QUIMBY + ",made up\n", "")])
    assert (said["verdict"], {d["rule"] for d in said["unclear"]}) == ("can't tell", {"S16"})
    said = move("claim", "Gulls", "Pemberley", edits=[("free_agents.csv", "9105,,3000000,none", "9105,,3000000,")])
    assert (said["verdict"], {d["rule"] for d in said["unclear"]}) == ("can't tell", {"S16"})


# Who comes first, and the wait


def test_it_says_who_comes_first_when_several_teams_claim_him(move, words):
    said = move("claim", "Gulls", "Quimby")
    assert said["who_first"] == {"rule": "S16", "standings": "this season", "worse": [], "same": [], "unknown": []}
    assert "worst record" in words("claim", "Gulls", "Quimby")


def test_until_the_end_of_november_last_season_decides(move, league):
    edits = [
        ("league.json", "2026-12-26", "2026-11-30"),
        ("free_agents.csv", "2026-12-22,2026-12-24,20000000", "none,,"),
        ("free_agents.csv", "2026-12-26,2026-12-28", "2026-11-30,2026-12-02"),
        ("hard_caps.csv", "2026-12-15", "2026-11-15"),
    ]
    said = move("claim", "Gulls", "Quimby", edits=edits)  # 50 wins. Goats 47, Herons 24. The Foxes waived him
    assert said["who_first"]["standings"] == "last season"
    assert [team["id"] for team in said["who_first"]["worse"]] == ["PNH", "RDG"]


def test_a_claimed_player_cannot_be_traded_for_thirty_days(move):
    """He is theirs on December 28. Day 30 is January 27, a Wednesday, so January 28 (rule T16)."""
    assert move("claim", "Gulls", "Quimby")["tradeable_from"] == "2027-01-28"


# Getting a player back (L13)


@pytest.mark.parametrize("kind", ["claim", "sign"])
@pytest.mark.parametrize(
    ("rows", "first"),
    [
        (["PNH,LKF,2026-07-10,2026-12-26,2026-27"], "2027-07-01"),  # his deal ends before the year is over
        (["PNH,LKF,2026-01-15,2026-12-26,2027-28"], "2027-01-15"),
        (["PNH,LKF,2025-12-30,2026-12-26,2026-27"], "2026-12-30"),
        (["PNH,LKF,2025-12-26,2026-12-26,2026-27"], None),  # a year on, to the day
        (["PNH,LKF,2026-01-15,2026-02-01,2025-26"], None),  # that deal ended in June
        (["PNH,HCG,2026-01-15,,"], None),  # a later team waived him
        (["PNH,HCG,2026-01-15,,", "HCG,LKF,2026-02-01,2026-12-26,2026-27"], None),
    ],
)
def test_a_team_cannot_get_back_a_player_it_traded_to_the_team_that_waived_him(move, kind, rows, first):
    typed = ("Herons", "Quimby") if kind == "claim" else ("Herons", "Quimby", "minimum", 1, "--on", "2026-12-28")
    said = move(kind, *typed, edits=[quimby(4_000_000), traded_away(*rows)])
    assert broken(said) == ({("L13", "traded him away")} if first else set())
    assert said["verdict"] == ("not legal" if first else "legal")
    if first:
        assert [c["first_day"] for c in said["checks"] if c["rule"] == "L13"] == [first]


def test_without_the_end_of_that_deal_only_the_middle_is_unclear(move):
    edits = [quimby(4_000_000), traded_away("PNH,LKF,2026-01-15,2026-02-01,")]
    said = move("claim", "Herons", "Quimby", edits=edits)
    assert (said["verdict"], {d["rule"] for d in said["unclear"]}) == ("can't tell", {"L13"})


def test_the_ban_counts_when_his_team_would_waive_him(move):
    """The Foxes traded Greywater to the Herons on February 3, 2026, and his deal ends this season."""
    said = move("claim", "Foxes", "9064")
    assert ("L13", "traded him away") in broken(said)


def test_the_cap_sheet_after_a_claim(ask):
    (sheet,) = ask("claim", "Gulls", "Quimby")["cap_sheets"]
    assert sheet["apron_salary"]["amount"] == 205_291_658
    assert 2_300_000 in {e["amount"] for e in sheet["exceptions"]["list"]}


def test_every_rule_it_names_has_a_kind_and_a_link(ask):
    for typed in (("waive", "Goats", "9053"), ("claim", "Gulls", "Quimby"), ("claim", "Goats", "Quimby")):
        answer = ask(*typed)
        assert answer["rules"] and set(answer["moves"][0]["rules"]) <= set(answer["rules"])
        assert all(rule["kind"] and rule["link"].startswith("https://") for rule in answer["rules"].values())


HELD_BY_GULLS = tuple(
    ("salaries.csv", f"HCG,{season},9016,waived", f"HCG,{season},9104,waived") for season in ("2026-27", "2027-28")
)


def test_a_team_that_still_owes_him_may_have_spread_his_pay_and_then_cannot_have_him(move):
    """A team that spread what it owes a player, or bought him out, can't sign or claim him for at least a year (CBA
    VII 7(d)(5) and 7(d)(6)(iii)(B)). The data doesn't say which it did, only that it owes him next season too."""
    for kind, *more in (("claim",), ("sign", "minimum", "1", "--on", "2026-12-29")):
        answer = move(kind, "Gulls", "Quimby", *more, edits=HELD_BY_GULLS if kind == "claim" else ())
        assert answer["verdict"] == "can't tell"
        assert [doubt["rule"] for doubt in answer["unclear"]] == ["L9"]


def test_money_owed_only_this_season_is_a_note(move):
    was, later = HELD_BY_GULLS
    answer = move("claim", "Gulls", "Quimby", edits=[was, (later[0], later[1] + ",4000000,,,,,,made up\n", "")])
    assert answer["verdict"] == "legal"
    assert "L9" in [part["rule"] for part in answer["not_counted_yet"]]


# What the reviews of this code found


HERONS_LOCK = (
    "hard_caps.csv",
    "PNH,2026-27,none,,,,made up",
    "PNH,2026-27,first apron,S4,Signed someone,2026-07-08,made up",
)
NO_HERONS_EXCEPTIONS = (
    ("exceptions.csv", "PNH,2026-27,full mid-level,available,3000000,2027-04-11,,,,made up\n", ""),
    ("exceptions.csv", "PNH,2026-27,bi-annual,available,1000001,2027-04-11,,,,made up\n", ""),
)


def test_a_trade_exception_of_a_disputed_size_is_named(move):
    """The Gulls' other one is $1,200,000, and two reports differ. Take the $6,500,000 one away and only it is left."""
    gone = ("exceptions.csv", "HCG,2026-27,trade,available,6500000", "HCG,2026-27,trade,available,1")
    said = move("claim", "Gulls", "Quimby", edits=[quimby(5_600_000), gone])
    assert (said["verdict"], [part["rule"] for part in said["rests_on"]]) == ("likely not legal", ["T3"])


def test_unlikely_bonuses_that_fit_are_not_counted_twice(move):
    """$2,900,000 and $60,000 is $2,960,000 at most, whether or not the bonus turns out likely."""
    said = move("claim", "Herons", "Quimby", edits=[quimby(2_900_000, unlikely=60_000), OVER_THE_CAP])
    assert result(said) == ("legal", "S4")


def test_an_unknown_total_does_not_take_the_extra_250_000_away(move):
    """Nobody knows the Herons' holds, so nobody knows if $4,100,000 into $4,000,000 of room is allowed."""
    said = move(
        "claim", "Herons", "Quimby", edits=[quimby(4_100_000), ("holds.csv", "PNH,2026-27,,none,,,,,,made up\n", "")]
    )
    assert said["verdict"] == "can't tell"


def test_a_team_whose_exceptions_nobody_listed_might_have_a_big_one(move):
    said = move("claim", "Herons", "Quimby", edits=[quimby(20_000_000), OVER_THE_CAP, *NO_HERONS_EXCEPTIONS])
    assert said["verdict"] == "can't tell" and "T3" in [doubt["rule"] for doubt in said["unclear"]]


@pytest.mark.parametrize(
    ("switch", "verdict"),
    [({}, "we say legal"), ({"agreed": None}, "can't tell"), ({"leans": "not legal"}, "we say not legal")],
)
def test_leaving_unlikely_bonuses_out_is_our_own_call(move, our_calls, switch, verdict):
    """Larkspur makes $36,000,000 and $2,000,000 in bonuses that the Herons' last season doesn't make likely."""
    our_calls(**switch)
    said = move("claim", "Herons", "9002", edits=[OVER_THE_CAP, herons_tpe(36_000_000)])
    assert said["verdict"] == verdict
    assert [call["id"] for call in said["leans"]] == ["S16-unlikely-bonuses"] * ("we say" in verdict)


def test_a_claim_that_needs_both_of_our_calls_stays_open(move, our_calls):
    """Larkspur again. The Goats end over the first apron, so the buyout rule comes in too."""
    our_calls()
    said = move("claim", "Goats", "9002", edits=[goats_tpe(36_000_000, "none")])
    assert (said["verdict"], len(said["leans"])) == ("can't tell", 2)


def test_it_does_not_give_up_exceptions_it_can_keep(move):
    """Both cost no new lock, but cap room would cost the Herons $4,000,001 of exceptions."""
    said = move("claim", "Herons", "Quimby", edits=[quimby(3_000_000), HERONS_LOCK])
    assert said["way"]["rule"] == "S4"


def test_the_contract_he_had_says_he_was_let_go_from_a_big_deal(move, our_calls):
    our_calls()
    edits = [
        quimby(20_000_000),
        ("free_agents.csv", "2026-12-28,4200000", "2026-12-28,"),
        goats_tpe(20_000_000, "none"),
    ]
    said = move("claim", "Goats", "Quimby", edits=edits)
    assert (result(said), [call["rule"] for call in said["leans"]]) == (("we say legal", "T3"), ["S13"])


def test_his_own_deal_can_say_an_earlier_day_for_full_pay(move):
    edit = ("salaries.csv", NOT_GUARANTEED[0], NOT_GUARANTEED[1] + " ,".strip(" ,") + "")
    edit = (edit[0], edit[1] + ",", NOT_GUARANTEED[1][:-2] + '"no, until 2026-12-30",')
    (note,) = [n for n in move("waive", "Goats", "9053", edits=[edit])["notes"] if n["note"] == "pay gets guaranteed"]
    assert note["day"] == "2026-12-29"


def test_a_whole_name_on_another_team_is_not_part_of_a_name_here(ask, league):
    league("players.csv", "Jasper Fairweather", "Marcus Williams")
    names = {row.split(",")[0]: row.split(",")[1] for row in (league.folder / "players.csv").read_text().splitlines()}
    league("players.csv", names["9053"], "Marcus Williamson")
    answer = ask("waive", "Goats", "Marcus Williams", "--data", league.folder, code=1)
    assert "is not on the Goats" in answer["questions"][0]["problem"]


def test_the_bi_annual_locks_too(move):
    edits = [OVER_THE_CAP, quimby(1_000_001), ("exceptions.csv", HERONS_FULL, "PNH,2026-27,full mid-level,used up,0")]
    said = move("claim", "Herons", "Quimby", edits=edits)
    assert (result(said), said["lock"]["line"]) == (("legal", "S7"), FIRST)


def test_a_two_way_player_needs_only_a_two_way_spot(move):
    edit = ("on_waivers.csv", QUIMBY, "LKF,2026-27,9104,two-way,,0,0,,,,no,0")
    said = move(
        "claim", "Goats", "Quimby", edits=[edit, ("free_agents.csv", "2026-12-28,4200000", "2026-12-28,two-way")]
    )
    assert (said["verdict"], said["way"], said["after"]["players"]) == ("legal", None, 13)


def test_it_says_that_league_bans_are_not_checked(move):
    assert "league has barred" in str(move("claim", "Gulls", "Quimby")["not_counted_yet"])


# Amounts that aren't confirmed


def rests_on(said):
    return [part["what"] for part in said["rests_on"]]


def test_a_claim_near_an_apron_names_the_pay_it_rests_on(move, words, league):
    """The Herons are locked at the first apron, so any one of them being paid more could stop it."""
    sure = move("claim", "Herons", "Quimby", edits=[quimby(3_000_000), HERONS_LOCK])
    assert (sure["verdict"], rests_on(sure)) == ("legal", [])
    row = next(
        line
        for line in (league.folder / "salaries.csv").read_text().splitlines()
        if line.startswith("PNH,2026-27,") and ",active," in line
    )
    cells = row.split(",")
    cells[9] = "BALLDONTLIE"
    said = move("claim", "Herons", "Quimby", edits=[("salaries.csv", row, ",".join(cells))])
    assert said["verdict"] == "likely legal" and any(what.endswith("salary is right") for what in rests_on(said))
    assert "We have $" in words("claim", "Herons", "Quimby", "--data", league.folder)


def test_his_own_pay_can_be_what_a_claim_rests_on(move):
    """$4,200,000 fits the Gulls' $6,500,000 trade exception, but more might not."""
    unsure = ("on_waivers.csv", QUIMBY, QUIMBY.replace(",yes,,no", ",yes,BALLDONTLIE,no"))
    said = move("claim", "Gulls", "Quimby", edits=[unsure])
    assert (said["verdict"], rests_on(said)) == ("likely legal", ["whether Fergus Quimby's salary is right"])
