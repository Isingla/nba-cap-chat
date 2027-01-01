"""How sure an answer is: "likely" when it rests on a fact that isn't confirmed, and "we say" when it rests on our own
call on an unclear rule."""

from dataclasses import replace
from datetime import date

import pytest
from test_signing_own import hold

from nba_cap import facts, leans
from nba_cap.data import UNLESS_CLAIMED, load
from nba_cap.unconfirmed import off_by

M = 1_000_000
CAP = facts.figures("2026-27")["cap"]
GULLS, HERONS, GOATS = "HCG", "PNH", "RDG"
ANY = "our estimate"  # pay from this source could be any amount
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
    goats = one_side(205 * M, [20 * M], [gets], checking=[not_confirmed], source=ANY)
    assert one_side.move["verdict"] == verdict
    (fact,) = goats["rests_on"]
    paid = {9048: 20 * M, 9063: gets, 9049: 185 * M}[not_confirmed]
    assert (fact["rule"], fact["figure"]) == ("M2", {"amount": paid, "source": ANY, "links": [], "off_by": None})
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
    goats = one_side(205 * M, [20 * M], [24_015_000], checking=[9048, 9063], source=ANY)
    assert len(names(goats)) == 2


def test_two_facts_that_only_matter_together_are_both_named(one_side):
    """He counts for his salary, sent or received, so neither of these alone could break a $20M gap to the line."""
    goats = one_side(230 * M, [20 * M], [15 * M], checking=[9048, 9063], source=ANY)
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
    one_side(200 * M, [20 * M], [20 * M], checking=[9063], source=ANY, lock=FIRST_LOCK)
    folder = league("trade_facts.csv", "9063,no,0,0,no", "9063,no,0,10,no")
    (move,) = ask("trade", *one_side.sides, "--data", folder)["moves"]
    assert move["verdict"] == "likely legal"
    assert any("Leopold Marchbanks's salary" in what for what in names(team(move, GOATS)))


def test_an_unconfirmed_salary_for_a_later_season_counts_for_his_trade_bonus(one_side, ask, league):
    """His bonus is a percent of both seasons' pay, so more pay next season takes the Goats over their line."""
    one_side(200 * M, [20 * M], [20 * M], lock=FIRST_LOCK)
    league("trade_facts.csv", "9063,no,0,0,no", "9063,no,0,10,no")
    with (league.folder / "salaries.csv").open("a") as file:
        file.write(f"PNH,2027-28,9063,active,{20 * M},,,,yes,Capsheets,,made up\n")
    (move,) = ask("trade", *one_side.sides, "--data", league.folder)["moves"]
    assert (move["verdict"], names(team(move, GOATS))) == (
        "likely legal",
        ["whether Leopold Marchbanks's 2027-28 salary is right"],
    )


def test_a_match_never_rests_on_a_disputed_exception_without_saying_so(one_side, league, ask):
    """He fits in it, but the bigger rule works too, and only his pay could change that. So that is the way to show."""
    one_side(200 * M, [20 * M], [24 * M], checking=[9063], source=ANY)
    with (league.folder / "exceptions.csv").open("a") as file:
        file.write("RDG,2026-27,trade,available,24000000,2027-02-05,none,Made by a trade,Reports differ,made up,\n")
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
            file.write(f"RDG,2027-28,9048,active,{12 * M},,,,{guaranteed},{later},,made up\n")
            file.write(f"PNH,2027-28,9063,active,{12 * M},,,,yes,,,made up\n")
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


# How far off pay can be when one source prints it: 10% of it, or $500,000 if that's more


def just_over(*, sends, gets, checking=(9048,), source="Capsheets", one_side=None):
    """Over the second apron the Goats can take back what they send, and not a dollar more."""
    return one_side(230 * M, [sends], [gets], checking=checking, source=source)


@pytest.mark.parametrize("source", ["Capsheets", "BALLDONTLIE"])
@pytest.mark.parametrize(
    ("sends", "gets", "verdict"),
    [
        (20 * M, 18_000_000, "legal"),
        (20 * M, 18_000_001, "likely legal"),
        (20 * M, 22_000_000, "likely not legal"),
        (20 * M, 22_000_001, "not legal"),
        (3 * M, 2_500_000, "legal"),
        (3 * M, 2_500_001, "likely legal"),
        (3 * M, 3_500_000, "likely not legal"),
        (3 * M, 3_500_001, "not legal"),
    ],
)
def test_a_salary_can_be_off_by_10_percent_or_500000(one_side, source, sends, gets, verdict):
    goats = just_over(sends=sends, gets=gets, source=source, one_side=one_side)
    assert (one_side.move["verdict"], bool(goats["rests_on"])) == (verdict, "likely" in verdict)


@pytest.mark.parametrize(("gets", "verdict"), [(18 * M, "legal"), (22_000_001, "not legal")])
def test_a_plain_answer_still_names_the_salary_it_was_tried_with(one_side, words, league, gets, verdict):
    goats = just_over(sends=20 * M, gets=gets, one_side=one_side)
    (tried,) = goats["also_unconfirmed"]
    figure = {"amount": 20 * M, "source": "Capsheets", "links": [], "off_by": 2 * M}
    assert (one_side.move["verdict"], tried) == (verdict, {"rule": "M2", "what": "Rufus Ravenscroft's salary"} | tried)
    assert tried["figure"] == figure
    herons = team(one_side.move, HERONS)
    assert [one["what"] for one in herons["also_unconfirmed"]] == ["Rufus Ravenscroft's salary"]
    said = words("trade", *one_side.sides, "--data", league.folder)
    assert "salary, $20,000,000 from Capsheets, isn't confirmed, but it would have to be off by more than " in said
    assert "off by more than $2,000,000 to change the verdict (rule M2)." in said


def test_a_salary_the_answer_rests_on_is_not_also_said_to_change_nothing(one_side):
    goats = just_over(sends=20 * M, gets=18_000_001, one_side=one_side)
    assert (len(goats["rests_on"]), goats["also_unconfirmed"]) == (1, [])
    assert goats["rests_on"][0]["figure"]["off_by"] == 2 * M


def test_cant_tell_does_not_say_what_a_salary_would_have_to_be(one_side, ask, league):
    just_over(sends=20 * M, gets=18 * M, one_side=one_side)
    folder = league("trade_facts.csv", "9048,no,0,0,no,none,,none,no", "9048,no,0,0,no,none,,none,")
    (move,) = ask("trade", *one_side.sides, "--data", folder)["moves"]
    assert (move["verdict"], team(move, GOATS)["also_unconfirmed"]) == ("can't tell", [])


@pytest.mark.parametrize(("gets", "verdict"), [(16_363_636, "legal"), (16_363_638, "likely legal")])
def test_two_unconfirmed_salaries_are_tried_at_their_worst_together(one_side, gets, verdict):
    """$18M is the least he counts for, and 110% of this the most the other one does. Neither alone is close."""
    goats = just_over(sends=20 * M, gets=gets, checking=(9048, 9063), one_side=one_side)
    assert (one_side.move["verdict"], len(names(goats))) == (verdict, 2 * ("likely" in verdict))
    assert len(goats["also_unconfirmed"]) == 2 * (verdict == "legal")


def test_our_own_estimate_could_be_any_amount(one_side):
    goats = just_over(sends=20 * M, gets=1 * M, source="our estimate", one_side=one_side)
    assert (one_side.move["verdict"], goats["rests_on"][0]["figure"]["off_by"]) == ("likely legal", None)


@pytest.mark.parametrize("site", ["Capsheets", "BALLDONTLIE", "news story"])
@pytest.mark.parametrize(
    ("cells", "verdict"),
    [
        (",made up", "legal"),
        ("new deal,made up", "likely legal"),
        ("trade bonus,made up", "likely legal"),
    ],
)
def test_pay_nobody_confirmed_since_a_new_deal_or_a_trade_bonus_could_be_any_amount(
    one_side, ask, league, site, cells, verdict
):
    just_over(sends=20 * M, gets=1 * M, source=site, one_side=one_side)
    folder = league("salaries.csv", f"yes,{site},,made up", f"yes,{site},{cells}")
    (move,) = ask("trade", *one_side.sides, "--data", folder)["moves"]
    assert move["verdict"] == verdict


@pytest.mark.parametrize(("site", "rests"), [("ESPN", 1), ("news story", 0)])
def test_pay_only_espn_prints_could_be_any_amount(one_side, site, rests):
    assert len(just_over(sends=20 * M, gets=1 * M, source=site, one_side=one_side)["rests_on"]) == rests


@pytest.mark.parametrize(("gets", "rests"), [(3 * M, 0), (9 * M, 1)])
def test_a_minimum_nobody_reported_can_be_any_amount_more_but_never_less(one_side, gets, rests):
    goats = just_over(sends=3 * M, gets=gets, source="minimum", one_side=one_side)
    assert len(goats["rests_on"]) == rests


def test_the_same_pay_asked_about_next_season_could_be_any_amount(league):
    """The range was tested on the season the data is from, not on later ones, whatever day someone asks about."""
    made_up = load(league.folder)
    now = replace(next(s for s in made_up.salaries if s.player == "9048"), checking="Capsheets", cap_hit=20 * M)
    assert off_by(made_up, now) == 2 * M
    assert off_by(replace(made_up, day=date(2027, 7, 6)), replace(now, season="2027-28")) is None


@pytest.fixture
def with_one_more(one_side, ask, league):
    """The same trade once $5,000,000 of what the Goats' best paid player earns is for someone else, and unconfirmed."""

    def run(before, sends, gets, status="active", **more):
        one_side(before, [sends], [gets], **more)
        path, paid = league.folder / "salaries.csv", before - sends
        old = f"RDG,2026-27,9049,active,{paid},0,0,,yes,,,made up\n"
        new = f"RDG,2026-27,9049,active,{paid - 5 * M},0,0,,yes,,,made up\n"
        assert old in path.read_text()
        new += f"RDG,2026-27,9200,{status},{5 * M},0,0,,yes,Capsheets,,made up\n"
        path.write_text(path.read_text().replace(old, new))
        with (league.folder / "players.csv").open("a") as file:
            file.write("9200,Extra Player\n")
        (move,) = ask("trade", *one_side.sides, "--data", league.folder)["moves"]
        return move

    return run


@pytest.mark.parametrize(("over", "verdict"), [(0, "legal"), (1, "likely legal")])
@pytest.mark.parametrize(("status", "kind"), [("waived", "dead money"), ("active", "salary")])
def test_someone_who_stays_can_only_be_a_little_off_too(with_one_more, over, verdict, status, kind):
    """The Goats are locked under the second apron, and end up $500,000 under it by our number."""
    move = with_one_more(221_186_000 + over, 20 * M, 20 * M, status, lock=SECOND_LOCK, players=13)
    goats = team(move, GOATS)
    said = goats["rests_on"] or goats["also_unconfirmed"]
    assert (move["verdict"], f"Extra Player's {kind}" in said[0]["what"]) == (verdict, True)


@pytest.mark.parametrize(
    ("gets", "verdict"),
    [
        (29_750_000, "legal"),
        (29_750_001, "likely legal"),
        (30_750_000, "likely not legal"),
        (30_750_001, "not legal"),
    ],
)
def test_the_room_that_is_sure_can_be_used(with_one_more, gets, verdict):
    """$10M of cap room, $20M more once he leaves, and the $250,000. The $5M player can be $500,000 off."""
    move = with_one_more(CAP - 10 * M, 20 * M, gets, players=13)
    assert move["verdict"] == verdict
    if verdict == "legal":
        (piece,) = check(team(move, GOATS), "salary matching")["pieces"]
        assert (piece["rule"], piece["most_it_can_take"]) == ("T6", 30_250_000)  # by our number


def test_room_that_may_not_be_there_does_not_make_a_trade_unsure_that_works_without_it(with_one_more):
    """They have $300,000 of room, or none if he is paid $500,000 more. $20M for $20M works either way."""
    assert with_one_more(CAP - 300_000, 20 * M, 20 * M, players=13)["verdict"] == "legal"


@pytest.mark.parametrize(("offer", "verdict"), [(9_500_000, "legal"), (9_500_001, "likely legal")])
def test_a_signing_can_use_the_room_that_is_sure(with_one_more, sign, offer, verdict):
    with_one_more(CAP - 10 * M, 1 * M, 1 * M, players=13)
    move = sign("Goats", "Dovetail", str(offer), "1")
    assert (move["verdict"], move["way"]["rule"], move["way"]["most"]) == (verdict, "S1", 10 * M)
    assert len(move["rests_on"]) == 1 - len(move["also_unconfirmed"]) == ("likely" in verdict)


@pytest.mark.parametrize(("over", "verdict"), [(0, "legal"), (1, "likely legal")])
def test_a_signing_under_a_hard_cap_allows_for_the_range_too(with_one_more, sign, words, league, over, verdict):
    """Dovetail's minimum for one season, and $500,000 more, is all that fits under the first apron."""
    with_one_more(150 * M, 1 * M, 1 * M, players=13, lock=FIRST_LOCK)
    deal = sign("Goats", "Dovetail", "minimum", "1")["deal"]
    now = 209_015_000 - 500_000 - deal["counts"] - deal["top_up"] + over
    league("salaries.csv", f"RDG,2026-27,9049,active,{144 * M},", f"RDG,2026-27,9049,active,{now - 6 * M},")
    assert sign("Goats", "Dovetail", "minimum", "1")["verdict"] == verdict
    said = words("sign", "Goats", "Dovetail", "minimum", "1", "--data", league.folder)
    assert ("have to be off by more than $500,000 to change the verdict (rule M2)" in said) == (verdict == "legal")


def test_a_lock_that_only_comes_if_pay_is_off_is_not_stated_as_one(one_side, words, league):
    """$20M for $20M brings no lock. If he is paid less, they need the bigger matching rule, which does."""
    goats = one_side(200 * M, [20 * M], [20 * M], checking=[9048])
    assert (one_side.move["verdict"], goats["locks"]) == ("legal", None)
    assert goats["lock_if_off"] == {"line": "first_apron", "rule": "T1"}
    said = words("trade", *one_side.sides, "--data", league.folder)
    assert "This trade locks" not in said and "a little off, it could lock the team under the first apron" in said


@pytest.mark.parametrize(("over", "verdict"), [(0, "legal"), (1, "likely legal")])
def test_a_trade_bonus_moves_with_the_pay_it_is_a_percent_of(one_side, ask, league, over, verdict):
    """At most $50,600,000. That is over his $49,488,300 maximum by itself, so then the trade bonus adds nothing."""
    before = 209_015_000 - 50_600_000 + 55 * M + over
    one_side(before, [55 * M], [46 * M], checking=[9063], lock=FIRST_LOCK)
    folder = league("trade_facts.csv", "9063,no,0,0,no,none,,", "9063,no,0,15,no,none,,")
    path = folder / "trade_facts.csv"
    head, *rows = path.read_text().splitlines()
    columns = head.split(",")
    new = []
    for row in rows:
        cells = row.split(",")
        if cells[0] == "9063":
            cells[columns.index("max_percent")], cells[columns.index("pay_last_season")] = "30", str(40 * M)
        new.append(",".join(cells))
    path.write_text("\n".join([head, *new]) + "\n")
    (move,) = ask("trade", *one_side.sides, "--data", folder)["moves"]
    assert move["verdict"] == verdict


@pytest.mark.parametrize(("paid", "up_to"), [(17_062_000, None), (17_064_000, 1_330)])
def test_how_much_bonus_he_has_to_give_up_can_still_rest_on_his_pay(trade, words, league, paid, up_to):
    """The Gulls have room for $19,923,342. Paid 10% more, he counts for that with 107/174 of a 10% trade bonus."""
    pay = ("salaries.csv", "9053,active,13000000,0,0,,yes,,", f"9053,active,{paid},0,0,,yes,Capsheets,")
    move = trade("Gulls", "9006", "Goats", "9053", edits=[pay, ("trade_facts.csv", "9053,no,0,0", "9053,no,0,10")])
    gulls = move["teams"][0]
    assert (move["verdict"], gulls["rests_on"], move["conditions"]) == ("legal", [], [])
    assert [fact["figure"]["off_by"] for fact in gulls["also_unconfirmed"]] == [paid // 10]
    if not up_to:
        assert gulls["gives_up_if_off"] is None
        return
    assert [one["amount"] for one in gulls["gives_up_if_off"]["at_most"]] == [up_to]
    said = words("trade", "Gulls", "9006", "Goats", "9053", "--data", league.folder)
    assert f"could give up as much as ${up_to:,} of a trade bonus" in said


@pytest.mark.parametrize(("gets", "verdict"), [(11 * M, "likely not legal"), (11_000_001, "not legal")])
def test_the_range_holds_after_the_season_too(after_season, gets, verdict):
    """He counts for this season's $10M, the lower of the two, and that can be $1M more."""
    assert after_season(gets, "yes", checking=[9048])["verdict"] == verdict


@pytest.mark.parametrize(("paid", "verdict"), [(4_376_529, "likely not legal"), (4_376_530, "not legal")])
def test_only_pay_near_the_minimum_can_turn_out_to_be_one(one_side, ask, league, paid, verdict):
    one_side(215 * M, [1 * M], [paid], checking=[9063], players=13)
    folder = league("trade_facts.csv", "9063,no,", "9063,yes,")
    (move,) = ask("trade", "Goats", "2029 second", "Herons", "9063", "--data", folder)["moves"]
    assert move["verdict"] == verdict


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


@pytest.mark.parametrize(
    ("over", "way", "instead", "lock"), [(-1, "S4", "S5", None), (0, "S4", "S5", None), (1, "S5", "S4", "first_apron")]
)
def test_a_signing_is_legal_if_one_mid_level_works_under_the_apron_and_the_other_over_it(
    sign, words, league, over, way, instead, lock
):
    """The full mid-level only works at the first apron or under it, and the taxpayer one only over it."""
    edits = [goats_at(209_015_000 - 3 * M + over)]
    move = sign("Goats", "Dovetail", "3000000", "1", edits=edits)
    assert (move["verdict"], move["rests_on"], move["way"]["rule"]) == ("legal", [], way)
    assert move["way_if_off"]["rule"] == instead
    assert (move["lock_if_off"] and move["lock_if_off"]["line"]) == lock
    said = words("sign", "Goats", "Dovetail", "3000000", "1", "--data", league.folder)
    assert "If pay that isn't confirmed is a little off, it may take another way: with its" in said


def test_cap_room_that_could_need_a_hold_given_up_says_so(one_side, sign, words, league):
    """$10,000,000 of room by our number, and $500,000 less if that salary is off. The hold is $2,449,421."""
    one_side(CAP - 10 * M - 2_449_421, [1 * M], [1 * M], checking=[9048])
    edits = [hold("RDG", "non-bird", player="9074", pay=2 * M)]
    move = sign("Goats", "Dovetail", 9_700_000, "1", edits=edits)
    assert (move["verdict"], move["way"]["rule"], move["way"]["renounces"]) == ("legal", "S1", [])
    assert [p["name"] for p in move["way_if_off"]["renounces"]] == ["Dexter Coalbrook"]
    said = words("sign", "Goats", "Dovetail", 9_700_000, "1", "--data", league.folder)
    assert "it may take another way: with cap room (rule S1). First it has to give up its rights to" in said


def test_matching_an_offer_sheet_names_a_lock_that_pay_could_bring(one_side, sign, words, league):
    """The Goats have $9,600,000 of cap room by our number. If they have less, they need their full mid-level, because
    the room mid-level is $9,366,000."""
    one_side(
        CAP - 9_600_000, [1 * M], [1 * M], checking=[9048], exception="full mid-level,available,15044000,2027-04-11"
    )
    edits = [hold("RDG", "non-bird", pay=1 * M, offer=1_200_000)]
    match = sign("Herons", "Dovetail", 9_500_000, 2, edits=edits)["match"]
    assert (match["can"], match["rests_on"], match["way"]["rule"], match["way"]["new_lock"]) == ("yes", [], "S1", False)
    assert match["lock_if_off"] == {"line": "first_apron", "rule": "S4"} and match["way_if_off"]["rule"] == "S4"
    said = words("sign", "Herons", "Dovetail", 9_500_000, 2, "--data", league.folder)
    assert "a little off, it could lock the team under the first apron (rule S4)" in said


def test_a_salary_one_team_rests_on_is_not_said_to_be_harmless_by_the_other(one_side):
    """Over the second apron the Goats can't take back more than they send. The Herons don't mind either way."""
    one_side(230 * M, [20 * M], [18_000_001], checking=[9048])
    assert one_side.move["verdict"] == "likely legal"
    assert [len(t["rests_on"]) for t in one_side.move["teams"]].count(1) == 1
    assert [t["also_unconfirmed"] for t in one_side.move["teams"]] == [[], []]


def test_dead_money_for_a_player_who_comes_back_can_be_off_too(one_side, ask, league):
    """The Goats end up on the second apron, and still owe the player they get for an older deal."""
    one_side(222 * M - 5 * M, [20 * M], [20 * M], lock=SECOND_LOCK, players=13)
    with (league.folder / "salaries.csv").open("a") as file:
        file.write(f"RDG,2026-27,9063,waived,{5 * M},0,0,,yes,{ANY},,made up\n")
    (move,) = ask("trade", *one_side.sides, "--data", league.folder)["moves"]
    assert move["verdict"].startswith("likely")
    assert ["dead money" in fact["what"] for fact in team(move, GOATS)["rests_on"]] == [True]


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
    one_side(CAP - 20 * M, [1 * M], [1 * M], checking=[9049], source=ANY)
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
        f"HCM,2026-27,{9018 + i},active,{pay},0,0,,yes,,,made up\n" for i, pay in enumerate([20_250_000] * 4 + [M])
    ]
    more = [f"PNH,2026-27,{9200 + i},active,0,0,0,,yes,,,made up\n" for i in range(8)]
    path.write_text("".join([row for row in path.open() if not row.startswith("HCM")] + miners + more))
    with (league.folder / "players.csv").open("a") as file:
        file.write("".join(f"{9200 + i},Extra Player{i}\n" for i in range(8)))
    path = league.folder / "trade_facts.csv"
    known = [f"{id_},no,0,0,no,none,,none,no,none,none,,,,,,made up\n" for id_ in range(9018, 9028)]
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

PAIRS = ("Gulls", "9006 to Goats, {} to Herons", "Goats", "9053 to Gulls, 9055 to Herons{}", "Herons")
MAY_NOT_GO = "2027 second top-40 protected"


def linked(trade, thing=MAY_NOT_GO, more="", herons="9070 to Goats", edits=()):
    sides = [side.format(thing if i == 1 else more) for i, side in enumerate(PAIRS)]
    return trade(*sides, herons, edits=edits)


def test_a_broken_rule_comes_before_everything(trade):
    move = linked(trade, more=", 2034 second to Gulls", herons="nothing")
    results = {c["result"] for t in move["teams"] for c in t["checks"]}
    assert {"broken", "likely broken", "unclear"} <= results and move["verdict"] == "not legal"


def test_a_likely_broken_rule_comes_before_our_own_call(trade):
    move = linked(trade, herons="nothing")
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
    on_claims = {"S13-waiver-claim", "S16-unlikely-bonuses"}  # tests/test_waivers.py switches these on and off
    on_signings = {"S3-step-down-while-restricted", "S12-full-amount-for-an-offer-sheet"}  # tests/test_signing_own.py
    on_cash = {"M4-promised-cash", "T19-promised-cash"}  # tests/test_trade_promised_cash.py
    on_picks = {"P6-first-back-and-cash"}  # tests/test_trade_picks.py
    assert set(facts.questions()) == asked | on_claims | on_signings | on_cash | on_picks and all(
        map(leans.lean, asked)
    )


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
    said = words("trade", *sides, "9070 to Goats", "--data", league(*wait(9053)))
    assert "The dates allow it from January 15, 2027, but we say it still wouldn't be legal then." in said


@pytest.mark.parametrize("checking", [[], [9048]])
def test_a_trade_that_is_likely_not_legal_has_a_first_day_too(one_side, ask, words, league, checking):
    """Two $10M players for one of $20M, but one of them can't be combined until January 15."""
    one_side(215 * M, [10 * M, 10 * M], [20 * M], checking=checking, source=ANY, no_combining=[9048])
    folder = league("trade_facts.csv", "9048,no,0,0,no,none,,2027-02-20", "9048,no,0,0,no,none,,2027-01-15")
    (move,) = ask("trade", *one_side.sides, "--data", folder)["moves"]
    then = "likely legal" if checking else "legal"
    assert (move["verdict"], move["first_day"]["day"]) == (
        "likely not legal" if checking else "not legal",
        "2027-01-15",
    )
    assert move["first_day"]["verdict"] in (then, "legal")
    assert "January 15, 2027" in words("trade", *one_side.sides, "--data", folder)


# What a team owes a player who hasn't cleared waivers: $0 if another team claims him (rule S16)

CLAIMED = "dead money is right, and not $0 because another team claimed him"
LINE = 221_686_000  # the second apron, which the Goats can't go over


@pytest.mark.parametrize(
    ("before", "verdict"),
    [
        (LINE, "legal"),  # a claim can only lower it, so this isn't in doubt
        (LINE + 1, "likely not legal"),
        (LINE + 6_000_000, "likely not legal"),  # without the $6,000,000 they are exactly on the line
        (LINE + 6_000_001, "not legal"),
    ],
)
def test_a_trade_tries_what_a_claim_would_do_to_dead_money(one_side, ask, league, before, verdict):
    """The usual range would be $600,000."""
    one_side(before - 6 * M, [20 * M], [20 * M], lock=SECOND_LOCK)
    with (league.folder / "salaries.csv").open("a") as file:
        file.write(f"RDG,2026-27,9061,waived,6000000,0,0,,{UNLESS_CLAIMED},Capsheets,,made up\n")
    (move,) = ask("trade", *one_side.sides, "--data", league.folder)["moves"]
    assert move["verdict"] == verdict
    named = [(fact["what"].endswith(CLAIMED), fact["figure"]["amount"]) for fact in team(move, GOATS)["rests_on"]]
    assert named == [(True, 6 * M)] * verdict.startswith("likely")


@pytest.mark.parametrize(
    ("more", "verdict"),
    [(2_446_342, "legal"), (2_446_343, "likely not legal"), (6_446_342, "likely not legal"), (6_446_343, "not legal")],
)
def test_a_signing_tries_it_too(ask, league, more, verdict):
    """With this deal the Gulls are $2,446,342 under the first apron, $4,000,000 of it for Pennyfeather, and they can't
    go over it."""
    row = "HCG,2026-27,9016,waived,4000000,0,0,,"
    league("salaries.csv", row + ",,", f"{row}{UNLESS_CLAIMED},Capsheets,")
    league("salaries.csv", "HCG,2026-27,9001,active,48000000", f"HCG,2026-27,9001,active,{48 * M + more}")
    (move,) = ask("sign", "Gulls", "Dovetail", "5,477,000", 2, "--data", league.folder)["moves"]
    assert move["verdict"] == verdict
    assert [fact["what"].endswith(CLAIMED) for fact in move["rests_on"]] == [True] * verdict.startswith("likely")
