"""Announcements the NBA's log doesn't have, through the daily job on made-up team pages. Nothing here goes online.

The sentences are written the way real teams wrote theirs in 2026, with made-up names.
"""

import csv
import io
import json

import pytest
from test_collect import ANNOUNCED, EVERYONE, IDS, LOG, NOW, SITES, job, listed, log, move, on, saved, where  # noqa: F401

from nba_cap import collect
from nba_cap.collect import TEAMS
from nba_cap.web import NotRead

PAGE = "https://www.nba.com/herons/news"
MOVES = "https://www.hoopsrumors.com/transactions"
HEAD = "day,kind,team,player_id,name,text,link\n"
WAIVES = (
    "PINEWOOD (Dec. 28, 2026) – The Pinewood Herons have waived guard Montague Saltmarsh, General "
    "Manager Joe Bloggs announced today."
)
KEPT = {"published": "2026-12-28T23:10:00Z", "changed": "2026-12-28T23:10:00Z"}


def data(props):
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps({"props": {"pageProps": props}})}</script>'


def post(title, link="move", at="2026-12-28T23:10:00Z", changed=None, kind="article"):
    about = {"type": kind, "title": title, "permalink": f"{PAGE}/{link}", "date": at, "modified": changed or at}
    return about


def page(*posts):
    """The posts can be anywhere in a page's data."""
    return data({"layout": {"links": []}, "pageObject": {"parts": [{"items": list(posts)}]}})


def words(*paragraphs):
    return data({"pageObject": {"contentStructured": [{"type": "paragraph", "text": one} for one in paragraphs]}})


def rumor(title, text, day="2026-12-28"):
    about = {"url": "https://www.hoopsrumors.com/2026/12/a.html", "headline": title}
    script = json.dumps(about | {"datePublished": f"{day}T10:00:00-06:00"})
    body = f'<div class="entry-content"><p>{text}</p></div>'
    return f'<article><script class="lazy-schema-payload">{script}</script>{body}</article>'


def rumors(*stories):
    quiet = rumor("Herons Notes: Three Things", "Nothing happened.")
    return f'<h1 class="entry-title">Transactions</h1>{"".join(stories) or quiet}'


GAME = post("Herons 101, Gulls 99: Three things we saw", "game")


@pytest.fixture
def news(job, monkeypatch):  # noqa: F811
    """Run the job on December 29 and 30 with one story on the Herons' page, and give back the second day's report."""
    monkeypatch.setitem(IDS, "PNH", IDS["PNH"]._replace(news="herons/news"))
    job.more = {MOVES: rumors(), EVERYONE: listed(*where()), LOG: log()}

    def run(title="Herons Waive Montague Saltmarsh", *paragraphs, days=(29, 30), at=KEPT["published"], **more):
        pages = {PAGE: page(post(title, at=at), GAME), f"{PAGE}/move": words(*(paragraphs or [WAIVES]))}
        announced = more.pop("announced", None)
        job.more |= pages | more.pop("sites", {})
        for day in days:
            report = job(on(day), more=job.more, announced=announced, **more)
        return report["announcements"]

    run.job = job
    return run


def line(text):
    return next(csv.reader(io.StringIO(text.split("announced.csv: ", 1)[1])))


def test_an_announcement_the_log_does_not_have_gives_a_line_that_works(news):
    assert news(days=[29]) == []  # the log can be a day late
    (found,) = news(days=[30])
    assert "The Herons announced on 2026-12-28 that they waived Montague Saltmarsh" in found
    text = "Pinewood Herons waived guard Montague Saltmarsh."
    assert line(found) == ["2026-12-28", "waive", "PNH", "9073", "Montague Saltmarsh", text, f"{PAGE}/move"]
    assert news.job.practice.joinpath("salaries.csv").read_text().count("9073,waived") == 0  # it only reports

    report = news.job(on(31), more=news.job.more, announced=HEAD + found.split("announced.csv: ")[1] + "\n")
    assert [one["what"] for one in report["changed"]] == ["The Herons waived Montague Saltmarsh"]
    assert report["announcements"] == [] and report["failed"] == []


def test_it_reaches_the_owner_once(news):
    news()
    found = news.job(on(31), more=news.job.more)
    assert found["announcements"] and not any("Saltmarsh" in one for _, lines in found["news"] for one in lines)


def test_a_move_the_log_or_the_file_has_is_not_reported(news):
    waived = move(7, "2026-12-27", 9073, "montague-saltmarsh")
    assert news(sites={LOG: log(waived)}) == []


def test_a_move_a_person_added_is_not_reported(news):
    row = "2026-12-28,waive,PNH,9073,Montague Saltmarsh,Pinewood Herons waived guard Montague Saltmarsh.,"
    assert news(announced=f"{HEAD}{row}{PAGE}/move\n") == []


def test_an_announcement_with_two_moves_gives_both(news):
    found = news(
        "HERONS SIGN COALBROOK TO TWO-WAY CONTRACT",
        "The Pinewood Herons announced Monday they have signed guard Dexter Coalbrook (KOHL-brook) to a two-way "
        "contract. "
        "Per team policy, financial terms were not disclosed. In a corresponding move, the Herons have waived guard "
        "Montague Saltmarsh.",
        "Coalbrook, 6-foot-2, spent last season with the Goats, who waived forward Abner Whitlock in March.",
    )
    assert [line(one)[1:4] for one in found] == [["signing", "PNH", "9074"], ["waive", "PNH", "9073"]]
    assert line(found[0])[5] == "Pinewood Herons signed guard Dexter Coalbrook to a Two-Way Contract."


@pytest.mark.parametrize(
    ("title", "text"),
    [
        ("Reports: Herons waive Montague Saltmarsh", WAIVES),
        ("Herons agree to waive Montague Saltmarsh", WAIVES),
        ("Herons plan to waive Montague Saltmarsh", WAIVES),
        ("Herons Waive Saltmarsh", "The Herons have waived guard Montague Saltmarsh, according to a report."),
        ("Herons Waive Saltmarsh", "The Herons plan to have waived guard Montague Saltmarsh by Friday."),
        ("Roster Update", "Montague Saltmarsh (left knee) is out. The Herons have ruled him out for two weeks."),
        ("Herons trade baskets with Gulls in win", "The Herons beat the Gulls. Montague Saltmarsh scored 20 points."),
        ("Mailbag: Is a trade coming?", "In 2024 the Herons waived guard Montague Saltmarsh and it worked."),
        (
            "Herons Sign Mallory to Contract Extension",
            "The Herons announced today that they have signed President of Basketball Operations to a multi-year "
            "contract extension.",
        ),
        ("Herons Sign Coach", "The Pinewood Herons have signed head coach Montague Saltmarsh to a contract."),
        ("Herons Sign Partnership", "The Pinewood Herons have signed a multi-year partnership with Acme Widgets."),
        ("Herons Sign Old Friend", "The Herons signed guard Montague Saltmarsh on March 14, and he has played well."),
    ],
)
def test_what_is_not_the_teams_own_move_gives_nothing(news, title, text):
    assert news(title, text) == []


@pytest.mark.parametrize(
    ("text", "kind", "theirs"),
    [
        (
            "MILTON – The Pinewood Herons have requested waivers on guard Montague Saltmarsh.",
            "waive",
            "waived guard Montague Saltmarsh.",
        ),
        (
            "The Pinewood Herons have claimed guard Dexter Coalbrook off waivers from the Gulls.",
            "claim",
            "claimed guard Dexter Coalbrook off waivers.",
        ),
        (
            "The Herons announced today that the team has signed guard Dexter Coalbrook to a second 10-day contract.",
            "signing",
            "signed guard Dexter Coalbrook to a 10-Day Contract.",
        ),
        (
            "The Herons today signed guard Dexter Coalbrook for the remainder of the season.",
            "signing",
            "signed guard Dexter Coalbrook to a Rest-of-Season Contract.",
        ),
        (
            "The Herons announced today that they have converted the two-way contract of guard Montague Saltmarsh to a "
            "standard NBA contract.",
            "conversion",
            "converted the contract of guard Montague Saltmarsh to an NBA Contract.",
        ),
    ],
)
def test_each_kind_of_move_is_written_like_the_log(news, text, kind, theirs):
    (found,) = news("Herons Sign, Waive or Claim", text)
    assert line(found)[1] == kind and line(found)[5] == f"Pinewood Herons {theirs}"


def test_a_signing_without_a_kind_of_deal_says_so(news):
    """During the season the log has called every such deal since 2023 a rest-of-season one, also for several years."""
    (found,) = news("Herons Sign Coalbrook", "The Herons have signed guard Dexter Coalbrook to a multi-year contract.")
    assert "doesn't say what kind of deal" in found and "to a Rest-of-Season Contract." in line(found)[5]


def test_the_day_is_the_one_in_new_york(news):
    (found,) = news(at="2026-12-29T02:00:00Z")
    assert line(found)[0] == "2026-12-28"


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("The Herons have signed guard Zebulon Nobody to a two-way contract.", "fits no player we have"),
        ("The Herons have waived guard Dexter Coalbrook.", "isn't on that team"),
    ],
)
def test_a_player_who_is_not_certain_is_a_question(news, text, why):
    (found,) = news("Herons Sign or Waive", text)
    assert why in found and "Who is he?" in found and "add this line" not in found


def test_two_players_with_one_name_are_a_question(news):
    news.job.start["players.csv"] += "9999,Montague Saltmarsh\n"
    (found,) = news()
    assert "fits 2 players (9073, 9999)" in found and "add this line" not in found


@pytest.mark.parametrize(
    ("text", "says"),
    [
        ("The Herons have acquired forward Abner Whitlock from the Goats in exchange for a pick.", "made a trade"),
        ("The Herons have signed guard Montague Saltmarsh to a contract extension.", "extended the contract of"),
    ],
)
def test_a_trade_or_an_extension_has_only_its_link(news, text, says):
    (found,) = news("Herons Make a Trade", text)
    assert says in found and f"{PAGE}/move" in found and "needs a record by hand" in found and "add this" not in found


def test_a_trade_the_log_has_is_not_reported(news):
    trade = move(3, "2026-12-28", 9053, "abner-whitlock", "Trade") | {"Additional_Sort": 4.0}
    text = "The Herons have acquired forward Abner Whitlock from the Goats in exchange for a pick."
    down = NotRead("it's down")
    goats = "https://www.capsheets.com/ridgemont-goats-cap-sheet-2026-2027-season/"
    theirs = "https://api.balldontlie.io/v1/contracts/teams?team_id=14&season=2026&per_page=100"
    about = "https://www.hoopsrumors.com/players/abner-whitlock"
    sites = {LOG: log(trade), goats: down, theirs: down, about: down}
    assert news("Herons Complete Trade", text, sites=sites) == []


@pytest.mark.parametrize(
    ("answer", "why"),
    [
        (NotRead("it answered 404"), "it answered 404"),
        (NotRead("it sent us to https://www.nba.com/herons/latest"), "it sent us to"),
        ("<html></html>", "doesn't have the data"),
        (page(), "it has no stories"),
        (page(post("A video", kind="video")), "it has no stories"),
    ],
)
def test_a_page_that_cannot_be_read_is_named_and_the_rest_still_runs(news, answer, why):
    waived = move(7, "2026-12-28", 9073, "montague-saltmarsh")
    job = news.job  # noqa: F811
    report = job(more=job.more | {PAGE: answer, LOG: log(waived)}, everyone=SITES[EVERYONE])
    assert ["The Herons' news page wasn't used" in one and why in one for one in report["not_read"]] == [True]
    assert [one["what"] for one in report["changed"]] == ["The Herons waived Montague Saltmarsh"]


def test_a_page_that_lost_most_of_its_stories_is_named(news):
    many = page(*(post(f"Game {n}", f"game-{n}") for n in range(10)))
    news(days=[29], sites={})
    job = news.job  # noqa: F811
    job(on(30), more=job.more | {PAGE: many})
    report = job(on(31), more=job.more | {PAGE: page(GAME)})
    assert "it has 1 rows and had 10 last time" in report["not_read"][0]


def test_a_story_that_cannot_be_read_is_named_and_read_again(news):
    news(days=[29], sites={f"{PAGE}/move": NotRead("it answered 503")})
    assert "Herons Waive Montague Saltmarsh" in saved(news.job)["not_read"][0]
    assert news(days=[30]) == [] and len(news(days=[31])) == 1


def test_a_story_is_read_once_unless_it_changed(news):
    news()
    assert news.job.asked.count(f"{PAGE}/move") == 1 and f"{PAGE}/game" not in news.job.asked
    again = post("Herons Waive Montague Saltmarsh", changed="2026-12-30T20:00:00Z")
    news.job(on(31), more=news.job.more | {PAGE: page(again, GAME)})
    assert news.job.asked.count(f"{PAGE}/move") == 2


def test_only_what_is_used_is_saved_and_the_day_can_be_run_again(news):
    found = news()
    evidence = saved(news.job)
    (story,) = evidence["team_news"]["stories"]
    assert story["said"] == ["PINEWOOD – " + WAIVES.split(" – ")[1]]
    assert [one["title"] for one in saved(news.job, "team-news.json")["PNH"]] == [
        "Herons Waive Montague Saltmarsh",
        "Herons 101, Gulls 99: Three things we saw",
    ]
    again = collect.daily.run("2026-12-30", evidence, news.job.start, {})
    assert again.report["announcements"] == found


def test_a_story_only_hoops_rumors_has_gives_no_line(news):
    story = rumor(
        "Herons Waive Saltmarsh", "Guard Montague Saltmarsh was let go, the Herons announced in a press release."
    )
    job = news.job  # noqa: F811
    job.more |= {MOVES: rumors(story), PAGE: page(GAME)}
    job(on(29), more=job.more)
    (found,) = job(on(30), more=job.more)["announcements"]
    assert "Hoops Rumors says the team announced it" in found and "add this line" not in found
    assert "https://www.hoopsrumors.com/2026/12/a.html" in found


@pytest.mark.parametrize(
    ("title", "text"),
    [
        ("Herons To Waive Saltmarsh", "Guard Montague Saltmarsh will be let go, the Herons announced."),
        ("Herons Waive Saltmarsh", "Guard Montague Saltmarsh was let go, a source tells a reporter."),
    ],
)
def test_a_rumor_the_team_has_not_confirmed_gives_nothing(news, title, text):
    job = news.job  # noqa: F811
    job.more |= {MOVES: rumors(rumor(title, text)), PAGE: page(GAME)}
    job(on(29), more=job.more)
    assert job(on(30), more=job.more)["announcements"] == []


def test_the_teams_own_story_comes_before_hoops_rumors(news):
    story = rumor("Herons Waive Saltmarsh", "Guard Montague Saltmarsh was let go, the Herons announced.")
    (found,) = news(sites={MOVES: rumors(story)})
    assert "add this line" in found


def test_a_player_on_another_roster_has_his_announcement(news):
    gone = {EVERYONE: listed(*where("9073"))}
    news(sites=gone)
    report = json.loads(sorted(news.job.practice.glob("saved-days/*/*/report.json"))[-1].read_text())
    assert f'His team announced: "Herons Waive Montague Saltmarsh" {PAGE}/move' in report["rosters"][0]


def test_every_team_has_a_news_page():
    assert len({ids.news for ids in TEAMS.values()}) == 30 and all(ids.news for ids in TEAMS.values())


@pytest.mark.parametrize(
    "link",
    [
        "https://www.nba.com/news/reports-herons-waive-montague-saltmarsh",
        "https://www.nba.com/news/herons-waive-montague-saltmarsh",
        "https://www.nba.com/herons/news/report-herons-to-waive-saltmarsh",
        "https://www.nba.com/herons/news/herons-agree-to-waive-saltmarsh",
    ],
)
def test_a_link_to_a_reported_deal_is_not_accepted(job, link):  # noqa: F811
    report = job(announced=ANNOUNCED.replace("https://www.nba.com/herons/news/saltmarsh", link))
    assert "reported deals" in report["failed"][0] and job.asked == []
