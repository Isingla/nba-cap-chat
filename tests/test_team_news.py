"""Announcements the NBA's log doesn't have, through the daily job on made-up team pages. Nothing here goes online.

The sentences are written the way real teams wrote theirs in 2026, with made-up names.
"""

import csv
import io
import json

import pytest
from test_collect import ANNOUNCED, EVERYONE, IDS, LOG, NOW, SITES, job, listed, log, move, on, saved, where  # noqa: F401

from nba_cap import collect, team_news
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


SIGNED, WAIVED = ["signing", "PNH", "9074"], ["waive", "PNH", "9073"]
TWO_WAY = "The Pinewood Herons have signed guard Dexter Coalbrook to a two-way contract"


@pytest.mark.parametrize(
    ("text", "moves"),
    [
        (f"{TWO_WAY} and Montague Saltmarsh has been waived.", [SIGNED, WAIVED]),
        (f"{TWO_WAY}, while guard Montague Saltmarsh was waived.", [SIGNED, WAIVED]),
        (f"{TWO_WAY} and that Montague Saltmarsh was waived.", [SIGNED, WAIVED]),
        ("The Herons announced today that guard Montague Saltmarsh has been waived.", [WAIVED]),
        (f"{TWO_WAY} to replace Montague Saltmarsh.", [SIGNED]),
        (f"{TWO_WAY}. Montague Saltmarsh has been waived by the Goats.", [SIGNED]),
        ("The Herons have waived Montague Saltmarsh to make room for Dexter Coalbrook.", [WAIVED]),
        ("The Herons have waived Montague Saltmarsh and will sign Dexter Coalbrook.", [WAIVED]),
        ("PINEWOOD, May 12, 2027 – The Pinewood Herons have waived guard Montague Saltmarsh.", [WAIVED]),
        ("The Herons have waived Montague Saltmarsh, who was drafted in 2024 and signed in October.", [WAIVED]),
        ("The Herons announced the signing of guard Dexter Coalbrook to a two-way contract.", [SIGNED]),
        ("The Herons were awarded guard Dexter Coalbrook on a waiver claim.", [["claim", "PNH", "9074"]]),
        ("The Herons claimed Dexter Coalbrook off waivers from the Milton Gulls.", [["claim", "PNH", "9074"]]),
    ],
)
def test_only_the_players_the_team_moved_get_a_line(news, text, moves):
    assert [line(one)[1:4] for one in news("Herons Sign or Waive", text)] == moves


@pytest.mark.parametrize(
    "text",
    [
        "The Windy Pinewood Herons have signed guard Dexter Coalbrook to a contract.",  # a G League team
        "The Herons signed guard Dexter Coalbrook in October.",
        "The Herons waived guard Montague Saltmarsh earlier this season.",
        "The Herons have waived guard Montague Saltmarsh, sources say.",
        "The Herons announced that Dexter Coalbrook will sign a two-way contract.",
    ],
)
def test_another_team_or_an_old_move_gives_nothing(news, text):
    assert news("Herons Sign or Waive", text) == []


def test_initials_and_saints_do_not_end_a_sentence(news):
    news.job.start["players.csv"] += "9998,A.J. Fenwick\n"
    text = "The Herons have signed guard A.J. Fenwick, a senior at St. Olave's, to a two-way contract."
    (found,) = news("Herons Sign Fenwick", text)
    assert line(found)[3] == "9998" and "to a Two-Way Contract." in line(found)[5]


def test_the_day_the_team_gives_comes_before_the_day_of_the_story(news):
    (found,) = news("Herons Waive Saltmarsh", "The Herons waived guard Montague Saltmarsh on December 26.")
    assert line(found)[0] == "2026-12-26"


def test_an_injury_report_can_have_a_move_in_it(news):
    assert len(news("Injury Report: Herons Waive Saltmarsh")) == 1


def test_a_link_the_file_would_refuse_gives_no_line(news):
    told = post("Herons Sign Coalbrook", "herons-reach-agreement-with-coalbrook")
    sites = {PAGE: page(told), told["permalink"]: words(TWO_WAY + ".")}
    (found,) = news(sites=sites)
    assert "reads like a reported deal" in found and "add this line" not in found


def test_a_story_without_a_day_of_change_is_still_read(news):
    told = post("Herons Waive Montague Saltmarsh") | {"modified": None}
    assert len(news(sites={PAGE: page(told)})) == 1


def test_a_page_that_was_down_for_a_day_does_not_have_its_stories_read_again(news):
    news()
    news.job(on(31), more=news.job.more | {PAGE: NotRead("it's down")})
    news.job(on(1), more=news.job.more)
    assert news.job.asked.count(f"{PAGE}/move") == 1


def test_a_second_ten_day_deal_waits_for_its_own_second_day(news):
    text = "The Herons have signed guard Dexter Coalbrook to a 10-day contract."
    news("Herons Sign Coalbrook", text, at="2026-12-20T17:00:00Z")
    both = page(post("Herons Sign Coalbrook", "second", "2026-12-30T17:00:00Z"))
    job = news.job  # noqa: F811
    report = job(on(31), more=job.more | {PAGE: both, f"{PAGE}/second": words(text)})
    assert report["announcements"] == []


def test_what_he_did_before_is_not_the_kind_of_deal(news):
    who = "who was waived by the Goats and signed with the Milton Gulls"
    (found,) = news("Herons Sign Coalbrook", f"The Herons have signed Dexter Coalbrook, {who}, to a two-way contract.")
    assert "to a Two-Way Contract." in line(found)[5]


def test_a_rumor_that_says_when_it_was_official_counts(news):
    text = "Montague Saltmarsh's exit wasn't final until Sunday, the Herons stated in a press release."
    assert len(news(sites={MOVES: rumors(rumor("Herons Waive Saltmarsh", text)), PAGE: page(GAME)})) == 1


@pytest.mark.parametrize(
    "text",
    [
        "The Herons have not officially announced it, but Montague Saltmarsh was let go, a source says.",
        "Montague Saltmarsh was let go. The Herons are expected to announce it on Monday.",
    ],
)
def test_a_rumor_the_team_has_yet_to_announce_gives_nothing(news, text):
    sites = {MOVES: rumors(rumor("Herons Waive Saltmarsh", text)), PAGE: page(GAME)}
    assert news(sites=sites) == []


def test_a_hoops_rumors_move_the_log_has_is_not_reported(news):
    """It can move a story up days after the move."""
    story = rumor("Herons Waive Saltmarsh", "Montague Saltmarsh was let go, the Herons announced.")
    waived = move(7, "2026-12-24", 9073, "montague-saltmarsh")
    assert news(sites={MOVES: rumors(story), PAGE: page(GAME), LOG: log(waived)}) == []


def test_a_team_can_use_its_nickname():
    assert team_news.called("Philadelphia", "76ers") == ("76ers", "Philadelphia", "Sixers")


# The log can have a waiver a day later than the team announced it

LATE = move(7, "2026-12-29", 9073, "montague-saltmarsh")


def waiver(job, day="2026-12-28"):  # noqa: F811
    """His waiver in the practice copy: the day it counts from, the first day it can end, and our note on that."""
    (path,) = [path for path in (job.practice / "moves").glob("*.json") if "Waive 7" in path.read_text()]
    assert path.stem == day
    (made,) = json.loads(path.read_text())["moves"]
    (fact,) = [fact for fact in made["facts"] if fact["file"] == "free_agents.csv" and "add" in fact]
    return fact["add"]["waived"], fact["add"]["free_from"], fact.get("note", "")


@pytest.mark.parametrize("at", ["2026-12-28T18:00:00Z", "2026-12-28T23:10:00Z", "2026-12-29T02:00:00Z"])
def test_a_waiver_counts_from_the_day_the_team_announced_it(news, at):
    """He can be free on December 30 or 31. Three days from the log's December 29 would be January 1."""
    news(sites={LOG: log(LATE)}, at=at, days=[30], ends=None)
    waived, free, note = waiver(news.job)
    assert (waived, free) == ("2026-12-28", "2026-12-30") and note.endswith("his waivers end on 2026-12-31")
    told = saved(news.job, "report.json")["to_check"]
    assert any("The log has this waiver on 2026-12-29, and it was announced on 2026-12-28" in one for one in told)


def test_it_still_does_once_the_story_is_gone(news):
    news(sites={LOG: log(LATE)}, days=[30], ends=None)
    for day in (31, 2, 3):
        report = news.job(on(day), more=news.job.more | {PAGE: page(GAME)}, ends=None)
        assert report["failed"] == []
    waived, free, note = waiver(news.job)
    assert (waived, free) == ("2026-12-28", "2026-12-30") and "2027-01-01" not in note
    assert ",yes" in next(row for row in (news.job.practice / "free_agents.csv").open() if row.startswith("9073,"))


def test_a_person_can_settle_it_by_the_day_of_the_announcement(news):
    news(sites={LOG: log(LATE)}, days=[30], ends=None)
    row = f"team,player_id,waived,ends,link\nPNH,9073,2026-12-28,2026-12-31,{PAGE}/move\n"
    news.job(on(31), more=news.job.more, ends=row)
    assert waiver(news.job)[:2] == ("2026-12-28", "2026-12-31")


def test_a_story_that_is_read_a_day_late_still_moves_it(news):
    news(sites={LOG: log(LATE), PAGE: NotRead("it's down")}, days=[30], ends=None)
    assert waiver(news.job, "2026-12-29")[:2] == ("2026-12-29", "2026-12-31")
    news(days=[31], ends=None)
    assert waiver(news.job, "2026-12-29")[:2] == ("2026-12-28", "2026-12-30")


def test_the_log_catching_up_with_a_move_a_person_added_does_not_keep_it_open(news):
    row = f"{HEAD}2026-12-28,waive,PNH,9073,Montague Saltmarsh,Pinewood Herons waived him.,{PAGE}/move\n"
    news(announced=row, days=[29], ends=None)
    for day in (30, 2):
        news.job(on(day), more=news.job.more | {LOG: log(LATE), PAGE: page(GAME)}, announced=row, ends=None)
    waived, free, note = waiver(news.job)
    assert (waived, free) == ("2026-12-28", "2026-12-30") and "2027-01-01" not in note
    assert ",yes" in next(row for row in (news.job.practice / "free_agents.csv").open() if row.startswith("9073,"))


@pytest.mark.parametrize(
    ("change", "day"),
    [
        ({}, "2026-12-28"),
        ({"team": "RDG"}, ""),
        ({"kind": "claim"}, ""),
        ({"day": "2026-12-28"}, ""),
        ({"day": "2027-01-02"}, ""),  # too long after it to be the same waiver
    ],
)
def test_which_announcement_moves_a_waiver(change, day):
    one = {"id": "Waive 7", "day": "2026-12-29", "kind": "waive", "team": "PNH", "player_id": "9073", "text": "x."}
    told = {"kind": "waive", "player": "9073", "day": ""}
    story = {"team": "PNH", "published": "2026-12-29T01:00:00+00:00", "moves": [told]}
    assert team_news.waived_on(one | change, [one | change], [], [story])[0] == day
    same_day = story | {"published": "2026-12-29T18:00:00+00:00"}
    assert team_news.waived_on(one, [one], [], [story, same_day]) == ("2026-12-28", False)
    signed = one | {"id": "Signing 1", "kind": "signing", "day": "2026-12-28"}
    later = one | {"day": "2026-12-30"}
    between = signed | {"day": "2026-12-29"}
    assert team_news.waived_on(later, [later, between], [], [story])[0] == ""
    again = one | {"id": "Waive 6", "day": "2026-12-28"}
    assert team_news.waived_on(one, [one, again], [], [story])[0] == ""  # it's about that one
    assert team_news.waived_on(one, [one, signed], [], [story])[0] == "2026-12-28"  # signed and waived on one day


def test_a_day_that_was_counted_from_the_log_goes_once_the_announcement_is_read(news):
    """By the log's December 29 a third day would be January 1, which no longer fits."""
    row = "team,player_id,waived,ends,link\nPNH,9073,2026-12-29,2027-01-01,https://x.example/a\n"
    news(sites={LOG: log(LATE), PAGE: NotRead("it's down")}, days=[30], ends=row)
    assert waiver(news.job, "2026-12-29")[1] == "2027-01-01"
    news(days=[31], ends=row)
    waived, free, note = waiver(news.job, "2026-12-29")
    assert (waived, free) == ("2026-12-28", "2026-12-30") and note.endswith("his waivers end on 2026-12-31")
    told = saved(news.job, "report.json")["to_check"]
    assert any("has the log's day, so it isn't used. Change it to 2026-12-28" in one for one in told)


def test_with_another_late_move_of_his_it_goes_to_a_person(news):
    """He was signed and waived on one evening, and the log has both a day late."""
    signed = move(9, "2026-12-29", 9073, "montague-saltmarsh", "Signing")
    news(sites={LOG: log(LATE, signed)}, days=[30], ends=None)
    (one,) = [one for one in saved(news.job)["log"]["lines"] if one["id"] == "Waive 7"]
    assert one["announced"] == "2026-12-28" and "waived" not in one


def test_stories_from_both_days_leave_it_to_a_person(news):
    """The second can repeat the first, or the first can be about someone else. The job goes by the log and says so."""
    both = page(post("Herons Waive Montague Saltmarsh"), post("Waived Yesterday", "again", at="2026-12-29T18:00:00Z"))
    more = {LOG: log(LATE), f"{PAGE}/move": words(WAIVES), f"{PAGE}/again": words(WAIVES.replace("Dec. 28", "Dec. 29"))}
    news.job(on(30), more=news.job.more | more | {PAGE: both}, ends=None)
    assert waiver(news.job, "2026-12-29")[:2] == ("2026-12-29", "2026-12-31")
    told = saved(news.job, "report.json")["to_check"]
    assert any("it was announced on 2026-12-28" in one and "a day too late" in one for one in told)
