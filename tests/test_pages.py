"""Each source's page reader on a made-up page laid out the same way. A page that changed is an error, not wrong pay."""

import json

import pytest

from nba_cap.pages import Changed, cap_sheet, contracts, deal_terms, later_pay, log_lines, stories

TEAMS = {"1610619901": "PNH", "1610619902": "LKF"}


def move(kind="Waive", number=7, **more):
    return {
        "Transaction_Type": kind,
        "TRANSACTION_DATE": "2026-12-28T00:00:00",
        "TRANSACTION_DESCRIPTION": "Pinewood Herons waived guard Montague Saltmarsh.",
        "TEAM_ID": 1610619901.0,
        "TEAM_SLUG": "herons",
        "PLAYER_ID": 9073.0,
        "PLAYER_SLUG": "montague-saltmarsh",
        "Additional_Sort": 0.0,
        "GroupSort": f"{kind} {number}",
    } | more


def log(*rows):
    return json.dumps({"NBA_Player_Movement": {"columns": [], "rows": list(rows)}})


def test_the_log_gives_a_line_for_each_move_this_season():
    old = move(number=1, TRANSACTION_DATE="2026-06-30T00:00:00")
    read = log_lines(log(move(), move("AwardOnWaivers", 6), old), TEAMS, "2026-07-01")
    assert read.size == 3
    assert [line["kind"] for line in read.lines] == ["waive", "claim"]
    assert read.lines[0] == {
        "id": "Waive 7",
        "day": "2026-12-28",
        "kind": "waive",
        "team": "PNH",
        "player_id": "9073",
        "text": "Pinewood Herons waived guard Montague Saltmarsh.",
        "slug": "montague-saltmarsh",
    }


def test_a_pick_in_a_trade_has_no_player():
    pick = move("Trade", PLAYER_ID=0.0, PLAYER_SLUG="", Additional_Sort=1610619902.0)
    (line,) = log_lines(log(pick), TEAMS, "2026-07-01").lines
    assert (line["player_id"], line["team"], line["from"]) == ("0", "PNH", "LKF")


@pytest.mark.parametrize(
    "text",
    [
        "<html>Access Denied</html>",
        "{}",
        log(),
        log(move("Suspension")),
        log(move(TEAM_ID=5.0)),
        log(move(PLAYER_ID=None)),
        log(move(PLAYER_ID=9073.5)),
        log(move(PLAYER_ID=float("nan"))),
        log(move(PLAYER_ID=float("inf"))),
        log(move("Trade")),  # nobody sent him
        log(move(PLAYER_ID=0.0)),  # only a pick or cash in a trade has no player
        log(move(TRANSACTION_DATE="12/28/2026")),
        log({key: value for key, value in move().items() if key != "GroupSort"}),
    ],
)
def test_a_log_that_changed_is_an_error(text):
    with pytest.raises(Changed):
        log_lines(text, TEAMS, "2026-07-01")


# A cap sheet page. Two layouts are in use: the label over two columns, or an empty cell before it.
PLAYERS = [("1", "Orson Winterbourne", " $ 3,612,737 "), ("2", "Júlio Brambleton Jr.", " $ 2,449,421 "), ("3", "", "")]
WIDE, SPLIT = '<td colspan="2">{}</td><td> {} </td>', "<td></td><td>{}</td><td> {} </td>"


EXCEPTIONS = [("4/11/27", "Bi-Annual", "$ 5,477,000"), ("12/16/27", "TPE (Dexter Coalbrook)", "$ 6,500,000")]
APRONS = ("First Apron (Hard Capped)", "Second Apron")


PICKS = ("Year", "First-Round Picks", "Trade-eligibility")


def cells(row):
    return "".join(f"<td>{cell}</td>" for cell in row)


def page(
    players=PLAYERS,
    dead=(("Montague Saltmarsh", "$ 1,458,254"),),
    label=WIDE,
    title="2026/2027",
    exceptions=EXCEPTIONS,
    aprons=APRONS,
    **totals,
):
    totals = {"count": "2/15", "payroll": "$ 6,062,158", "owed": "$ 1,458,254", "all": "$ 7,520,412"} | totals
    rows = [label.format(f"Pinewood Herons ({totals['count']} + 1/3)", "Salary")]
    rows += [cells(player) for player in players]
    rows += [label.format("Total Payroll", totals["payroll"])]
    rows += [SPLIT.format(*one) for one in dead]
    rows += [label.format("Dead Money", totals["owed"]), label.format("Total Salaries", totals["all"])]
    rows += [label.format("Luxury Tax Room", "$ (469,322)"), SPLIT.format("Basil Birdsong", "$ 2,449,421")]
    rows += [label.format(name, "$ (1,469,322)") for name in aprons]
    # The list of exceptions can start in one table and go on in the next.
    rows += [cells(row) for row in (("Expiration", "Exceptions", "Value"), *exceptions[:1])]
    rest = (*exceptions[1:], ("Player", "Waivable Salary", "Protection"))
    more = "".join(f"<tr>{cells(row)}</tr>" for row in rest)
    table = "".join(f"<tr>{row}</tr>" for row in rows)
    return (
        f"<html><head><title>Pinewood Herons Cap Sheet - {title} Season - Caps</title></head>"
        "<body><script>1 < 2</script>"
        f'<table class="sgs-table">{table}</table><table class="sgs-table">{more}</table></body>'
    )


def read_sheet(text):
    return cap_sheet(text, "Pinewood Herons", "2026-27")


@pytest.mark.parametrize("label", [WIDE, SPLIT])
def test_a_cap_sheet_gives_players_dead_money_and_the_total(label):
    sheet = read_sheet(page(label=label))
    assert sheet.rows == [
        ("Orson Winterbourne", "salary", 3_612_737),
        ("Júlio Brambleton Jr.", "salary", 2_449_421),
        ("Montague Saltmarsh", "dead money", 1_458_254),
    ]
    assert sheet.total == 7_520_412


def test_a_cap_sheet_gives_exceptions_and_the_hard_cap():
    sheet = read_sheet(page())
    assert sheet.exceptions == [
        ("Bi-Annual", "2027-04-11", 5_477_000),
        ("TPE (Dexter Coalbrook)", "2027-12-16", 6_500_000),
    ]
    assert sheet.locked == "first apron"
    assert read_sheet(page(aprons=("First Apron", "Second Apron (Hard Capped)"))).locked == "second apron"
    none = read_sheet(page(aprons=("First Apron", "Second Apron"), exceptions=[]))
    assert (none.locked, none.exceptions) == ("none", [])
    # One team's page has the list of players before the exceptions, so another heading comes after them.
    moved = page().replace("<td>Player</td><td>Waivable Salary</td><td>Protection</td>", f"{cells(PICKS)}")
    assert read_sheet(moved).exceptions == sheet.exceptions


def test_the_number_of_players_in_the_heading_can_be_wrong():
    assert read_sheet(page(count="3/15")).size == 3  # it is typed by hand, and two real pages had it wrong


def test_a_team_without_dead_money():
    sheet = read_sheet(page(dead=(), owed="$ -", all="$ 6,062,158"))
    assert [what for _, what, _ in sheet.rows] == ["salary", "salary"]


@pytest.mark.parametrize(
    "text",
    [
        "<html><script>setTimeout(function(){ window.location.reload(); }, 5000)</script></html>",
        page().replace("sgs-table", "new-table"),
        page().replace("Pinewood Herons (", "Lakeport Foxes ("),
        page(title="2027/2028"),
        page().replace("Expiration", "Ends"),
        page(exceptions=[("soon", "Bi-Annual", "$ 5,477,000")]),
        page(exceptions=[("4/11/27", "Bi-Annual", "a lot")]),
        page(aprons=("First Apron",)),
        page().replace("Total Payroll", "Payroll"),
        page().replace("Dead Money", "Waived"),
        page().replace("Total Salaries", "Total"),
        page().replace("$ 3,612,737", "3.6M"),
        page().replace("$ 3,612,737", "$ 3,612,730"),  # the parts no longer add up to the total
        page(dead=()),
        page(players=(), dead=(), payroll="$ -", owed="$ -", all="$ -"),
        page().replace("Pinewood Herons (2/15 + 1/3)", "Pinewood Herons"),
        page().replace("<td>Orson Winterbourne</td>", "<td>Orson Winterbourne</td><td>25</td>"),
    ],
)
def test_a_cap_sheet_that_changed_is_an_error(text):
    with pytest.raises(Changed):
        read_sheet(text)


def contract(**more):
    return {
        "player_id": 501,
        "season": 2026,
        "cap_hit": 3612737,
        "player": {"id": 501, "first_name": "Orson", "last_name": "Winterbourne"},
        "team": {"abbreviation": "PNH"},
    } | more


def listed(*rows, **more):
    return json.dumps({"data": list(rows)} | more)


def test_a_contract_list_leaves_out_players_without_pay():
    read = contracts(listed(contract(), contract(player_id=502, cap_hit=None)), "PNH", "2026-27")
    assert read.rows == [("501", "Orson Winterbourne", 3_612_737)] and read.size == 2


@pytest.mark.parametrize(
    "text",
    [
        "Unauthorized",
        listed(),
        listed(contract(season=2027)),
        listed(contract(team={"abbreviation": "LKF"})),
        listed(contract(cap_hit="3612737")),
        listed(contract(cap_hit=-5)),
        listed(contract(player_id=None)),
        listed(contract(player={"first_name": "Orson"})),
        listed(contract(), meta={"next_cursor": 25}),  # there is a second page we didn't read
    ],
)
def test_a_contract_list_that_changed_is_an_error(text):
    with pytest.raises(Changed):
        contracts(text, "PNH", "2026-27")


def story(**more):
    about = {
        "@type": "NewsArticle",
        "headline": "Herons Waive Saltmarsh",
        "datePublished": "2026-12-28T23:59:49-06:00",
        "url": "https://news.example/2026/12/saltmarsh.html",
    } | more
    return (
        f'<article class="post-5 post"><script type="application/json" class="lazy-schema-payload">{json.dumps(about)}'
        '</script><h2>Herons Waive Saltmarsh</h2><div class="entry-content">'
        "<p>The <b>Herons</b><script>var a = 1</script> waived him &amp; owe "
        '<a href="#">$1,458,254</a>.</p><div>They may add</div><p>a guard.</p></div>'
        '<div class="entry-footer">36 comments</div></article>'
    )


def news(*articles, name="Montague Saltmarsh"):
    return f'<html><h1 class="entry-title">{name}</h1>{"".join(articles)}<aside>Other news</aside></html>'


def test_a_news_page_gives_each_story_with_its_text():
    read = stories(news(story()), "news.example")
    assert read.name == "Montague Saltmarsh"
    assert read.stories == [
        {
            "link": "https://news.example/2026/12/saltmarsh.html",
            "title": "Herons Waive Saltmarsh",
            "published": "2026-12-28T23:59:49-06:00",
            "text": "The Herons waived him & owe $1,458,254.\nThey may add\na guard.",
        }
    ]


@pytest.mark.parametrize(
    "text",
    [
        "<html>Try again later</html>",
        news(),
        news(story(), name=""),
        news(story().replace("entry-content", "body")),
        news(story().replace("lazy-schema-payload", "other")),
        news(story(datePublished="yesterday")),
        news(story(datePublished="2026-12-28T10:00:00")),  # no time zone, so the day isn't certain
        news(story(url="https://elsewhere.example/a")),
        news(story(headline=None)),
    ],
)
def test_a_news_page_that_changed_is_an_error(text):
    with pytest.raises(Changed):
        stories(text, "news.example")


# BALLDONTLIE's pages about one player


def his_pay(*seasons, team="PNH"):
    rows = [{"season": year, "cap_hit": pay, "team": {"abbreviation": team}} for year, pay in seasons]
    return json.dumps({"data": rows})


def test_later_pay_leaves_out_this_season_and_other_teams():
    text = his_pay((2028, 5), (2027, 4), (2026, 3), (2029, None))
    assert later_pay(text, "PNH", "2026-27") == [("2027-28", 4), ("2028-29", 5)]
    assert later_pay(text, "HCG", "2026-27") == []
    with pytest.raises(Changed):
        later_pay(his_pay((2027, "4")), "PNH", "2026-27")


def his_deal(*notes, kind="rest-of-season", used="Minimum", starts=2026, team="PNH"):
    deal = {"contract_type": kind, "start_year": starts, "signed_using": used, "contract_notes": list(notes) or None}
    return deal | {"team": {"abbreviation": team}}


def terms(*deals, extension=False):
    return deal_terms(json.dumps({"data": list(deals)}), "PNH", "2026-27", extension)


@pytest.mark.parametrize(
    ("note", "said"),
    [
        ("2026-27: Non-guaranteed, fully guaranteed 1/10/27", [("2026-27", "guaranteed", "no, until 2027-01-10")]),
        ("Non-guaranteed, fully guaranteed 1/10/27", [("2026-27", "guaranteed", "no, until 2027-01-10")]),
        (
            "2027-28: Club Option/non-guaranteed (deadline 6/29/27), fully guaranteed 1/10/28",
            [("2027-28", "option", "team option"), ("2027-28", "guaranteed", "no, until 2028-01-10")],
        ),
        ("2027-28: Player Option (deadline 6/29/27)", [("2027-28", "option", "player option")]),
        ("2027-28: Player Option (deadline 6/29/27, declined 12/24/26 as part of extension)", []),
        ("2027-28: Mutual Option", [("2027-28", "option", "mutual option")]),
        (
            "2026-27: $500,000 guaranteed, fully guaranteed 1/10/27",
            [("2026-27", "guaranteed", "partly, $500,000, until 2027-01-10")],
        ),
        ("2026-27: $500,000 guaranteed, $900,000 guaranteed Opening Night, fully guaranteed 1/10/27", []),
        ("Trade Bonus: 15%", []),
        ("2026-27: ULTBE: $250,000", []),
    ],
)
def test_a_note_about_a_deal(note, said):
    assert terms(his_deal(note, used=None)) == said


def test_only_the_deal_he_just_signed_is_read():
    old, two_way = his_deal(used="Bird Rights", starts=2023), his_deal(kind="two-way", used=None)
    more = his_deal(kind="Veteran Extension", used="Bird Rights", starts=2027)
    assert terms(his_deal(used="Bi-Annual"), old, two_way, more) == [("2026-27", "exception", "bi-annual")]
    assert terms(his_deal(), more, extension=True) == []  # an extension uses no exception
    assert terms(his_deal(), his_deal()) == terms(his_deal(team="HCG")) == terms(his_deal(used="Hardship")) == []
