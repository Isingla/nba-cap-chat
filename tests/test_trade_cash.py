"""How much cash a team can send and get in a season (rule L11), and the least that counts on its own (rule X12).

The limit for 2026-27 is $8,495,000 each way (cbaguide and Hoops Rumors). The CBA (VII 8(a)) counts the two apart. In
every trade here the Gulls' Fairweather and the Goats' Whitlock change places, which is legal without the cash.
"""

import pytest
from test_trade import check, open_rules, team

GULLS, GOATS = "HCG", "RDG"
SWAP = ("Gulls", "9006, {}", "Goats", "9053")


@pytest.fixture
def trade(ask, league):
    """Check a trade after these payments, each one like "2026-08-15,HCG,PNH,7495000,"."""

    def run(*sides, paid=(), on=None, code=0):
        rows = "".join(f"{one},{SOURCE}\n" for one in paid)
        (league.folder / "cash.csv").write_text(f"date,from_team,to_team,amount,checking,source\n{rows}")
        caps = league.folder / "hard_caps.csv"  # a team that sent cash can't be free of a hard cap (rule M4)
        for payer in {one.split(",")[1] for one in paid}:
            caps.write_text(caps.read_text().replace(f"{payer},2026-27,none,,,", LOCK.format(payer)))
        answer = ask("trade", *sides, *(["--on", on] if on else []), "--data", league.folder, code=code)
        return answer["moves"][0] if answer["moves"] else answer["questions"]

    return run


LOCK = "{},2026-27,second apron,M4,Sent cash in a trade,2026-08-15"
SOURCE = "https://www.hoopsrumors.com/made-up"
SENT, GOT = "2026-08-15,HCG,PNH,7495000,", "2026-08-15,PNH,RDG,7495000,"


def sends(amount):
    return [part.format(amount) for part in SWAP]


def cash(move, id_):
    (found,) = [c for c in team(move, id_)["checks"] if c["about"] == "cash"]
    return found


@pytest.mark.parametrize(
    ("paid", "breaks", "said"),
    [
        (SENT, GULLS, "the Gulls can send $1,000,000 more in cash this season, and this trade sends $1,000,001"),
        (GOT, GOATS, "the Goats can get $1,000,000 more in cash this season, and this trade gives them $1,000,001"),
    ],
)
def test_one_dollar_over_either_limit_is_not_legal(trade, paid, breaks, said):
    move = trade(*sends("$1,000,000"), paid=[paid])
    assert move["verdict"] == "legal"
    assert (cash(move, breaks)["result"], cash(move, breaks)["left_after"]) == ("pass", 0)
    move = trade(*sends("$1,000,001"), paid=[paid])
    found = cash(move, breaks)
    assert (move["verdict"], found["result"], found["what"], found["over_by"]) == ("not legal", "broken", said, 1)
    assert "L11" in move["rules"]


def test_cash_a_team_gets_never_frees_up_room_to_send(trade):
    move = trade(*sends("$1,000,001"), paid=[SENT, "2026-09-01,LKF,HCG,5000000,"])
    assert (move["verdict"], cash(move, GULLS)["result"]) == ("not legal", "broken")
    move = trade(*sends("$1,000,000"), paid=[SENT, "2026-09-01,RDG,LKF,8495000,"])
    assert (move["verdict"], cash(move, GOATS)["left_after"]) == ("legal", 7_495_000)


def test_every_payment_in_the_season_and_in_the_trade_is_added_up(trade):
    paid = ["2026-08-15,HCG,PNH,4000000,", "2026-09-15,HCG,LKF,3495000,"]
    sides = ("Gulls", "9006 to Goats, {} to Goats, $500,000 to Herons", "Goats", "9053 to Gulls, 2029 second to Herons")
    sides = (*sides, "Herons", "2028 second to Goats")
    for amount, result in (("$500,000", "pass"), ("$500,001", "broken")):
        assert cash(trade(*[side.format(amount) for side in sides], paid=paid), GULLS)["result"] == result


def test_the_count_restarts_on_july_1(trade):
    move = trade(*sends("$8,495,000"), paid=["2026-06-30,HCG,PNH,7000000,"])
    assert move["verdict"] == "legal"
    move = trade(*sends("$8,495,000"), paid=["2026-07-01,HCG,PNH,1,"])
    assert move["verdict"] == "not legal"


def test_a_trade_in_another_season_gets_no_answer(trade):
    (question,) = trade(*sends("$1,000,000"), on="2027-07-06", code=1)
    assert "A new season starts after that" in question["problem"]


@pytest.mark.parametrize(
    ("amount", "verdict"),
    [
        ("$499,999", "legal"),  # leaves $500,001
        ("$500,000", "likely legal"),
        ("$1,000,000", "likely legal"),
        ("$1,000,001", "likely not legal"),
        ("$1,500,000", "likely not legal"),
        ("$1,500,001", "not legal"),
    ],
)
def test_near_the_limit_an_amount_from_one_source_makes_it_likely(trade, amount, verdict):
    paid = ["2026-08-15,HCG,PNH,6895000,", "2026-09-15,HCG,LKF,600000,news story"]
    move = trade(*sends(amount), paid=paid)
    assert move["verdict"] == verdict
    rests_on = team(move, GULLS)["rests_on"]
    assert len(rests_on) == ("likely" in verdict)
    if rests_on:
        assert (rests_on[0]["rule"], rests_on[0]["figure"]["amount"]) == ("L11", 600_000)
        said = "whether the $600,000 in cash the Gulls sent the Foxes on September 15, 2026 is right"
        assert rests_on[0]["what"] == said and rests_on[0]["figure"]["links"] == [SOURCE]


def test_a_small_amount_from_one_source_cannot_be_off_by_more_than_itself(trade):
    small = ["2026-08-15,HCG,PNH,100000,news story"]
    assert trade(*sends("$8,495,000"), paid=small)["verdict"] == "likely not legal"
    move = trade(*sends("$8,495,001"), paid=small)
    assert cash(move, GULLS)["result"] == "broken"


def test_one_source_on_cash_it_sent_says_nothing_about_cash_it_gets(trade):
    move = trade("Gulls", "9006", "Goats", "9053, $1,000,000", paid=["2026-08-15,HCG,PNH,7495000,news story"])
    assert (move["verdict"], team(move, GULLS)["rests_on"]) == ("legal", [])


def test_cash_without_an_amount_says_how_much_is_left(trade):
    move = trade(*sends("cash"), paid=[SENT])
    assert (move["verdict"], cash(move, GULLS)["left"], cash(move, GOATS)["left"]) == (
        "can't tell",
        1_000_000,
        8_495_000,
    )
    said = [team(move, id_)["unclear"][0]["what"] for id_ in (GULLS, GOATS)]
    assert said == [
        "how much cash it sends in this trade. It can send $1,000,000 more this season",
        "how much cash it gets in this trade. It can get $8,495,000 more this season",
    ]


def test_cash_without_an_amount_is_not_legal_when_nothing_is_left(trade):
    move = trade(*sends("cash"), paid=["2026-08-15,HCG,PNH,8495000,"])
    assert (move["verdict"], cash(move, GULLS)["result"]) == ("not legal", "broken")


def test_an_earlier_payment_nobody_has_the_amount_of_is_named(trade):
    paid = [SENT, "2026-09-15,HCG,LKF,,"]
    move = trade(*sends("$1,000,000"), paid=paid)
    assert move["verdict"] == "can't tell"
    assert team(move, GULLS)["unclear"][0]["what"] == "how much cash the Gulls sent the Foxes on September 15, 2026"
    assert trade(*sends("$1,000,001"), paid=paid)["verdict"] == "not legal"


# The least that counts (rule X12)


@pytest.mark.parametrize(
    ("amount", "verdict", "rules"),
    [
        ("$110,000", "legal", set()),
        ("$60,000, $50,000", "legal", set()),
        ("$109,999", "not legal", {"X12"}),
        ("cash", "can't tell", {"L11", "X12"}),
    ],
)
def test_cash_as_all_that_one_of_two_teams_sends(trade, amount, verdict, rules):
    move = trade("Herons", amount, "Goats", "2028 second")
    found = {c["rule"] for c in team(move, "PNH")["checks"] if c["about"] == "send and get"}
    assert (move["verdict"], found | open_rules(move, "PNH")) == (verdict, rules)


@pytest.mark.parametrize("amount", ["$1", "$85,300"])
def test_any_amount_is_fine_next_to_a_player(trade, amount):
    """The Rockets sent the Hawks $85,300 in 2025-26 (Hoops Rumors), and that was all their cash that season."""
    move = trade(*sends(amount))
    (found,) = [c for c in team(move, GULLS)["checks"] if c["about"] == "send and get"]
    assert (move["verdict"], "it isn't confirmed that cash under $110,000" in found["note"]) == ("legal", True)


# What isn't covered


@pytest.mark.parametrize(
    "typed",
    [
        "2029 first top-4 protected, then $1,000,000",
        "2029 first top-4 protected, otherwise cash",
        "2029 first or $1,000,000",
        "$1,000,000 if the 2029 first stays",
        "$1,000,000, then 2029 first",
        "$1,000,000, or 2029 first",
        "cash, otherwise a 2029 first",
        "2029 first, or $1,000,000",
        "2029 first top-4 protected, $1,000,000 as a backup",
    ],
)
def test_cash_as_a_backup_for_a_pick_cannot_be_typed_yet(trade, typed):
    (question,) = trade("Foxes", f"9033, {typed}", "Gulls", "9006", code=1)
    assert "cash that only goes if a pick doesn't. That can't be typed yet" in question["problem"]


def test_a_signing_bonus_in_a_sign_and_trade_is_said_not_to_be_covered(trade):
    def named(move):
        return [part["rule"] for part in move["not_counted_yet"] if "signing bonus" in part["what"]]

    assert named(trade(*sends("$1,000,000"))) == named(trade(*sends("cash"))) == ["L11"]
    assert named(trade("Gulls", "9006", "Goats", "9053")) == []


def test_the_cash_limit_in_words(words, league):
    path = league.folder / "cash.csv"
    path.write_text(f"date,from_team,to_team,amount,checking,source\n2026-08-15,HCG,PNH,7495000,news story,{SOURCE}\n")
    said = words("trade", *sends("$1,500,000"), "--data", league.folder)
    assert "LIKELY NOT LEGAL: the Gulls can send $1,000,000 more in cash this season, and this trade" in said
    assert "sends $1,500,000 (rule L11)." in said
    assert f"We have $7,495,000, from news story ({SOURCE})." in said
    assert "After this it can get $6,995,000 more in cash this season (rule L11)." in said
    said = words("trade", *sends("cash"), "--data", league.folder)
    assert (
        "We don't know how much cash it sends in this trade. It can send $1,000,000 more this season (rule L11)."
        in said
    )
    said = words("trade", "Herons", "$50,000", "Goats", "2028 second", "--data", league.folder)
    assert "NOT LEGAL: it sends only $50,000 in cash, when it takes $110,000 to count." in said


def test_the_limits_come_from_the_season(trade, monkeypatch):
    from nba_cap import trade as engine

    figures = engine.figures("2026-27") | {"cash_limit": 2_000_000, "send_or_get_cash": 200_000}
    monkeypatch.setattr(engine, "figures", lambda season: figures)
    assert [trade(*sends(amount))["verdict"] for amount in ("$2,000,000", "$2,000,001")] == ["legal", "not legal"]
    assert check(trade("Herons", "$199,999", "Goats", "2028 second"), "PNH", "send and get")["result"] == "broken"
