"""The daily job from start to finish on made-up sites: what it reads, what it saves, and what it changes.

Montague Saltmarsh was waived on December 28 and is owed $1,458,254, worked out by hand in test_daily.py.
"""

import json
import re
from datetime import UTC, datetime, timedelta

import pytest
from conftest import LEAGUE

from nba_cap import collect, team_news
from nba_cap.collect import TEAMS, Ids, today, undo, update
from nba_cap.data import BadData, load
from nba_cap.links import COLUMNS
from nba_cap.web import Moved, NotFound, NotRead

NOW = datetime(2026, 12, 29, 13, 0, tzinfo=UTC)
IDS = {
    "HCG": Ids("1", "11"),
    "HCM": Ids("2", "12"),
    "LKF": Ids("3", "13"),
    "RDG": Ids("4", "14"),
    "PNH": Ids("5", "15"),
}
LOG = "https://stats.nba.com/js/data/playermovement/NBA_Player_Movement.json"
SHEET = "https://www.capsheets.com/pinewood-herons-cap-sheet-2026-2027-season/"
LIST = "https://api.balldontlie.io/v1/contracts/teams?team_id=15&season=2026&per_page=100"
EVERYONE = "https://api.balldontlie.io/v1/players/active?per_page=100"
NEWS = "https://www.hoopsrumors.com/players/montague-saltmarsh"
OWED = 1_458_254
NO_LINKS = ",".join(COLUMNS) + "\n"
BY_HAND = "Capsheets,Emerick Winterborne,9070,by hand\n"


def move(number, day, player, slug, kind="Waive", team=5):
    return {
        "Transaction_Type": kind,
        "TRANSACTION_DATE": f"{day}T00:00:00",
        "TRANSACTION_DESCRIPTION": f"A {kind} of {slug}.",
        "TEAM_ID": float(team),
        "PLAYER_ID": float(player),
        "PLAYER_SLUG": slug,
        "GroupSort": f"{kind} {number}",
    }


WAIVED = move(7, "2026-12-28", 9073, "montague-saltmarsh")
OLDER = [move(1, "2026-09-08", 9073, "montague-saltmarsh", "Signing"), move(2, "2024-01-05", 9001, "abner-applewhite")]


def log(*rows):
    return json.dumps({"NBA_Player_Movement": {"rows": [*rows, *OLDER]}})


def herons(gone="9073", exceptions=(), **changed):
    """The Herons' cap sheet page. The dead money is Saltmarsh's. gone is who isn't on it any more."""
    league = load(LEAGUE)
    pay = {
        league.players[s.player].name: s.cap_hit
        for s in league.salaries
        if s.team == "PNH" and s.season == "2026-27" and s.status == "active" and s.player not in gone.split()
    }
    pay |= {name.replace("_", " "): amount for name, amount in changed.items()}
    rows = [(str(n), name, amount) for n, (name, amount) in enumerate(pay.items(), 1)]
    players = sum(pay.values())
    rows += [("Total Payroll", players), ("Montague Saltmarsh", OWED), ("Dead Money", OWED)]
    rows += [("Total Salaries", players + OWED)]
    rows += [("First Apron", 0), ("Second Apron", 0), ("Expiration", "Exceptions", "Value")]
    rows += [("4/11/27", "Bi-Annual", 1_000_001), *exceptions, ("Player", "Waivable Salary", "Protection")]
    cells = "".join(
        "<tr>" + "".join(f"<td>{f'$ {c:,}' if isinstance(c, int) else c}</td>" for c in row) + "</tr>" for row in rows
    )
    head = "<tr><td>Pinewood Herons (10/15 + 0/3)</td><td>Salary</td></tr>"
    return f'<title>Herons 2026/2027 Season</title><table class="sgs-table">{head}{cells}</table>'


def contract(id_, first, last, pay):
    about = {"player": {"first_name": first, "last_name": last}, "team": {"abbreviation": "PNH"}}
    return {"player_id": id_, "season": 2026, "cap_hit": pay} | about


def news(day, link="https://www.hoopsrumors.com/2026/12/saltmarsh.html", text="He is owed $1,458,254."):
    about = json.dumps({"url": link, "headline": "Waived", "datePublished": f"{day}T10:00:00-06:00"})
    script = f'<script class="lazy-schema-payload">{about}</script>'
    return f'<article>{script}<div class="entry-content"><p>{text}</p></div></article>'


def where(*gone, **moved):
    """BALLDONTLIE's list of every player. gone aren't on it, and moved are on another team than in our data."""
    league = load(LEAGUE)
    teams = {s.player: s.team for s in league.salaries if s.season == "2026-27" and s.status != "waived"}
    teams |= {id_.removeprefix("_"): team for id_, team in moved.items()}
    return [
        {"id": int(id_) + 50_000, "first_name": first, "last_name": last, "team": {"abbreviation": team}}
        for id_, team in teams.items()
        if id_ not in gone
        for first, _, last in [league.players[id_].name.partition(" ")]
    ]


def listed(*rows, after=None):
    return json.dumps({"data": rows, "meta": {"next_cursor": after} if after else {}})


# What the message adds while another team can still claim him (rule S16)
WAITS = ". We're waiting for him to clear waivers. If a team claims him, his old team owes $0"
CLEARED = '<h1 class="entry-title">Montague Saltmarsh</h1>'
CLEARED += news("2026-12-31", text="Montague Saltmarsh cleared waivers on Wednesday.")
SITES = {
    EVERYONE: listed(*where("9073")),  # he was just waived
    LOG: log(WAIVED),
    SHEET: herons(),
    LIST: json.dumps({"data": [contract(501, "Emeric", "Winterbourne", 3_612_737)]}),
    NEWS: f'<h1 class="entry-title">Montague Saltmarsh</h1>{news("2026-12-28")}{news("2026-10-01")}',
}


RESULTS = "https://api.balldontlie.io/v1/games?seasons[]=2026&start_date=2026-10-20&end_date=2026-12-{}&per_page=100"
IN_TIME = "team,player_id,waived,ends,link\nPNH,9073,2026-12-28,2026-12-30,https://www.nba.com/pnh/news/x\n"
STANDINGS = "https://api.balldontlie.io/v1/standings?season=2026"
CODES = ("HCG", "HCM", "LKF", "PNH", "RDG")


def game(number, day, home, away, score, stage=None, state="final", put_off=False):
    """A game on BALLDONTLIE's list. score is the home team's first."""
    points, theirs = map(int, score.split("-"))
    teams = {"home_team": {"abbreviation": home}, "visitor_team": {"abbreviation": away}}
    about = {"id": number, "date": day, "season": 2026, "status_state": state, "postponed": put_off}
    return (
        about
        | teams
        | {"postseason": False, "ist_stage": stage, "home_team_score": points, "visitor_team_score": theirs}
    )


def table(**records):
    """BALLDONTLIE's standings. A team that isn't named hasn't played."""
    rows = {code: records.get(code, (0, 0)) for code in CODES}
    rows = [{"team": {"abbreviation": c}, "season": 2026, "wins": w, "losses": x} for c, (w, x) in rows.items()]
    return json.dumps({"data": rows})


@pytest.fixture
def job(tmp_path):
    """Run the job on the made-up sites. job.asked is every page it read, and job.practice is its folder. The season's
    results are read in every run, and they are in job.results_asked."""
    start = {path.name: path.read_text(encoding="utf-8") for path in LEAGUE.iterdir()}
    row = "PNH,2026-27,9073,active,2449421,0,0,,"
    start["salaries.csv"] = start["salaries.csv"].replace(row + "yes", row + "no")

    def run(now=NOW, links=NO_LINKS, real=None, more=(), announced=None, rights_trades=(), ends=IN_TIME, **sites):
        links_to = {"log": LOG, "sheet": SHEET, "list": LIST, "news": NEWS, "everyone": EVERYONE}
        pages = SITES | dict(more) | {links_to[name]: text for name, text in sites.items()}

        def read(url):
            of_results = url.startswith("https://api.balldontlie.io/v1/games?seasons[]=2026&start") or url == STANDINGS
            (run.results_asked if of_results else run.asked).append(url)
            if of_results and url not in pages:
                return table() if url == STANDINGS else listed()
            if isinstance(pages[url], Exception):
                raise pages[url]
            return pages[url]

        years = {"9073": 9, "9001": 2}
        return update(run.practice, now, start, real or {}, links, years, read, IDS, announced, rights_trades, ends)

    run.asked, run.practice, run.start, run.results_asked = [], tmp_path / "practice", start, []
    run.start["games.csv"] = "day,home,away,winner,source\n"
    return run


def saved(job, name="evidence.json"):
    path = sorted(job.practice.glob(f"saved-days/*/*/{name}"))[-1]
    text = path.read_text(encoding="utf-8")
    return json.loads(text) if name.endswith(".json") else text


def all_saved(job):
    """Each run's evidence, in the order the job takes them."""
    return [json.loads(path.read_text()) for path in sorted(job.practice.glob("saved-days/*/*/evidence.json"))]


def pay(job, player="9073"):
    rows = (job.practice / "salaries.csv").read_text().splitlines()
    return [row.split(",")[3:5] for row in rows if row.split(",")[2] == player]


def test_a_waived_player_comes_through_from_the_pages(job):
    report = job()
    assert [one["what"] for one in report["changed"]] == ["The Herons waived Montague Saltmarsh"]
    assert report["changed"][0]["pay"][0]["state"] == "being checked"  # he can still be claimed
    assert pay(job) == [["waived", str(OWED)]]
    assert ["L9" in one for one in report["to_check"]] == [True]  # was he bought out or stretched?
    assert not any(report[part] for part in report if part not in ("day", "changed", "news", "to_check", "open"))
    assert job.asked == [LOG, SHEET, LIST, NEWS, EVERYONE]  # and no page about anyone else
    assert load(job.practice).day.isoformat() == "2026-12-28"  # the practice copy works like the real data


def test_what_each_source_said_is_saved(job):
    job()
    assert saved(job, "capsheets-PNH.html") == SITES[SHEET]
    assert saved(job, "balldontlie-PNH.json") == json.loads(SITES[LIST])
    assert saved(job, "hoopsrumors-9073.html") == SITES[NEWS]
    assert saved(job, "nba-log.json") == [WAIVED, OLDER[0]]  # this season's moves
    evidence = saved(job)
    assert evidence["read_at"] == "2026-12-29T13:00:00+00:00" and evidence["experience"] == {"9073": 9}
    (story,) = evidence["stories"]  # the one from October is about something else
    assert story["text"] == "He is owed $1,458,254." and story["claims"] == []
    dead = [row for row in evidence["pages"][0]["rows"] if row["what"] == "dead money"]
    assert dead == [{"player_id": "9073", "team": "PNH", "season": "2026-27", "what": "dead money", "amount": OWED}]
    links = (job.practice / "player_links.csv").read_text()
    assert "BALLDONTLIE,501,9070,name\n" in links and "Capsheets,Montague Saltmarsh,9073,name\n" in links


def test_a_second_run_that_day_changes_nothing_and_keeps_the_first(job):
    job()
    before = {path.name: path.read_text() for path in job.practice.iterdir() if path.is_file()}
    report = job(NOW.replace(hour=22))
    assert not any(report[part] for part in report if part not in ("day", "open"))
    assert {path.name: path.read_text() for path in job.practice.iterdir() if path.is_file()} == before
    assert len(list(job.practice.glob("saved-days/2026-12-29/*/evidence.json"))) == 2
    assert job.asked[5:] == [LOG, SHEET, LIST, NEWS]  # only what can say more about the move that is open


def test_the_real_records_only_fill_a_new_practice_copy(job):
    note = {"what": "A move", "log": ["Waive 7"], "official": ["https://log.example/a"], "facts": []}
    report = job(real={"2026-12-28": json.dumps({"moves": [note]})})
    assert report["changed"] == [] and job.asked == [LOG, EVERYONE]
    assert [path.name for path in (job.practice / "moves").iterdir()] == ["2026-12-28.json"]


@pytest.mark.parametrize("answer", [NotRead("it answered 503"), "<html>Access Denied</html>", json.dumps({})])
def test_nothing_changes_without_the_log(job, answer):
    report = job(log=answer)
    assert "The NBA's log wasn't used" in report["not_read"][0] and report["failed"]
    assert pay(job) == [["active", "2449421"]] and job.asked == [LOG]
    assert not list((job.practice / "moves").iterdir())


@pytest.mark.parametrize(
    "answer",
    [
        NotRead("it answered 503"),
        "",
        "<script>window.location.reload()</script>",
        herons().replace("$ 45,000", "$ 46,000"),
    ],
)
def test_a_page_that_is_down_or_changed_supplies_nothing(job, answer):
    report = job(sheet=answer)
    assert ["Capsheets' page for the Pinewood Herons wasn't used" in one for one in report["not_read"]] == [True]
    fact = report["changed"][0]["pay"][0]  # the log still says he was waived, so our own figure shows
    assert (fact["now"], fact["state"], fact["source"]) == (OWED, "being checked", "our estimate")


def test_a_source_much_smaller_than_the_day_before_is_not_used(job):
    more = [move(number, "2026-10-01", 9001, "abner-applewhite", "Signing") for number in range(100, 200)]
    job(log=log(*more))
    report = job(NOW.replace(day=30))  # the log lost 100 of 102 moves
    assert "it has 3 rows and had 102 last time" in report["not_read"][0] and report["changed"] == []
    report = job(NOW.replace(day=31))  # the small one isn't what the next day is compared with
    assert "had 102 last time" in report["not_read"][0]


def test_a_teams_page_is_compared_with_the_same_season_only(job):
    job()
    assert {"nba-log.json": 3, "2026-27 capsheets-PNH.html": 11}.items() <= saved(job)["sizes"].items()


def test_a_team_page_that_lost_most_of_its_players_is_not_used(job):
    job()
    path = next(job.practice.glob("saved-days/*/*/evidence.json"))
    path.write_text(path.read_text().replace('capsheets-PNH.html": 11', 'capsheets-PNH.html": 23'))
    again = log(WAIVED, move(8, "2026-12-29", 9073, "montague-saltmarsh", "Signing"))
    report = job(NOW.replace(hour=20), log=again)
    assert "it has 11 rows and had 23 last time" in report["not_read"][0]


def test_a_name_that_fits_no_player_is_reported(job):
    odd = herons().replace("Emeric Winterbourne", "Emerick Winterborne")
    report = job(sheet=odd)
    assert "Capsheets has Emerick Winterborne on PNH, and that fits no player" in report["unmatched"][0]
    assert not any(row["player_id"] == "9070" for row in saved(job)["pages"][0]["rows"])


def test_a_link_by_hand_is_used(job):
    odd = herons().replace("Emeric Winterbourne", "Emerick Winterborne")
    report = job(sheet=odd, links=NO_LINKS + BY_HAND)
    assert report["unmatched"] == []
    assert any(row["player_id"] == "9070" for row in saved(job)["pages"][0]["rows"])


def test_a_link_made_by_hand_later_reaches_a_copy_that_is_already_there(job):
    odd = herons().replace("Emeric Winterbourne", "Emerick Winterborne")
    job(sheet=odd)
    again = log(WAIVED, move(8, "2026-12-29", 9073, "montague-saltmarsh", "Signing"))
    report = job(NOW.replace(hour=20), sheet=odd, log=again, links=NO_LINKS + BY_HAND)
    assert report["unmatched"] == [] and saved(job)["pages"]


def test_a_run_that_stops_while_the_copy_is_filled_can_start_again(job, monkeypatch):
    note = {"what": "A move", "official": ["https://log.example/a"], "facts": []}
    real = {f"2026-12-{day}": json.dumps({"moves": [note | {"log": [f"Trade {day}"]}]}) for day in (27, 28)}
    write = collect._write

    def stop(path, text):
        if path.name == "2026-12-28.json":
            raise OSError("the disk is full")
        write(path, text)

    monkeypatch.setattr(collect, "_write", stop)
    with pytest.raises(OSError):
        job(real=real)
    monkeypatch.undo()
    (job.practice / ".moves" / "2026-12-26.json").write_text(real["2026-12-27"])  # from the run that stopped
    job(NOW.replace(hour=20), real=real)
    assert not (job.practice / "moves" / "2026-12-26.json").exists()
    assert (job.practice / "moves" / "2026-12-27.json").read_text() == real["2026-12-27"]
    assert "Trade 28" in (job.practice / "moves" / "2026-12-28.json").read_text()


def test_the_latest_run_is_the_last_one_in_new_york(job):
    many = [move(number, "2026-10-01", 9001, "abner-applewhite", "Signing") for number in range(100, 200)]
    job(NOW.replace(hour=22))
    job(NOW.replace(day=30, hour=2), log=log(*many))  # 9 PM on December 29
    assert [one["sizes"]["nba-log.json"] for one in all_saved(job)] == [3, 102]


def test_a_payroll_that_differs_is_a_warning(job):
    report = job(sheet=herons(Emeric_Winterbourne=3_712_737))
    assert "$100,000 more than ours: it has Emeric Winterbourne at $3,712,737" in report["payrolls"][0]


def test_a_news_page_about_someone_else_is_not_used(job):
    report = job(news=SITES[NEWS].replace("Montague Saltmarsh", "Basil Birdsong"))
    assert "it's about Basil Birdsong" in report["not_read"][0] and saved(job)["stories"] == []


def test_broken_data_reads_nothing(job):
    job.start["league.json"] = job.start["league.json"].replace('"format": 21', '"format": 1')
    assert job()["failed"] and job.asked == [] and not job.practice.exists()


def test_the_day_is_the_leagues():
    assert today(datetime(2026, 12, 31, 3, 0, tzinfo=UTC)) == "2026-12-30"


def test_every_team_has_two_ids_of_its_own():
    assert len(TEAMS) == 30
    assert {ids[1] for ids in TEAMS.values()} == {str(number) for number in range(1, 31)}
    assert {ids[0] for ids in TEAMS.values()} == {str(1610612737 + number) for number in range(30)}


def test_a_new_deals_later_seasons_and_terms_are_read(job):
    """Dexter Coalbrook signs for two seasons. $2,126,621 is 105 / 174 of $3,524,115, the minimum for nine years."""
    signing = move(9, "2026-12-28", 9074, "dexter-coalbrook", "Signing")
    signing["TRANSACTION_DESCRIPTION"] = "Pinewood Herons signed guard Dexter Coalbrook to a Rest-of-Season Contract."
    site, team = "https://api.balldontlie.io/v1/contracts/players", {"team": {"abbreviation": "PNH"}}
    years, deal = f"{site}?player_id=502&per_page=100", f"{site}/aggregate?player_id=502"
    about = {"contract_type": "rest-of-season", "start_year": 2026, "signed_using": "Minimum"}
    more = {
        years: json.dumps({"data": [{"season": 2027, "cap_hit": 3_700_000} | team]}),
        deal: json.dumps({"data": [about | team | {"contract_notes": ["2027-28: Club Option (deadline 6/29/27)"]}]}),
        "https://www.hoopsrumors.com/players/dexter-coalbrook": NotRead("it answered 503"),
    }
    report = job(
        log=log(signing),
        sheet=herons(Dexter_Coalbrook=2_126_621),
        list=json.dumps({"data": [contract(502, "Dexter", "Coalbrook", 2_126_621)]}),
        more=more,
    )
    assert [one["what"] for one in report["changed"]] == [
        "The Herons signed Dexter Coalbrook for the rest of the season"
    ]
    rows = [row for row in (job.practice / "salaries.csv").read_text().splitlines() if ",9074," in row]
    assert [row.rsplit(",", 1)[0] for row in rows] == [
        "PNH,2026-27,9074,active,2126621,0,0,,not reported,Capsheets,new deal",  # nobody says how many years he has
        "PNH,2027-28,9074,active,3700000,,,team option,not reported,BALLDONTLIE,new deal",
    ]
    assert job.asked[3:5] == [years, deal]


def test_nothing_more_is_read_for_a_two_way_deal(job):
    signing = move(9, "2026-12-28", 9074, "dexter-coalbrook", "Signing")
    signing["TRANSACTION_DESCRIPTION"] = "Pinewood Herons signed guard Dexter Coalbrook to a Two-Way Contract."
    more = {"https://www.hoopsrumors.com/players/dexter-coalbrook": NotRead("it answered 503")}
    report = job(log=log(signing), more=more)
    assert len(report["changed"]) == 1 and len(job.asked) == 5


def test_a_trade_reads_the_pages_of_both_teams(job):
    """The Herons sent Winterbourne to the Miners. What they have left for him is on their own page, not the Miners'."""
    sent = move(9, "2026-12-28", 9070, "emeric-winterbourne", "Trade", team=2) | {"Additional_Sort": 5.0}
    left = ("12/28/27", "TPE (Emeric Winterbourne)", 3_612_737)
    miners = SHEET.replace("pinewood-herons", "harbor-city-miners"), LIST.replace("team_id=15", "team_id=12")
    page = NEWS.replace("montague-saltmarsh", "emeric-winterbourne")
    more = {url: NotRead("it's down") for url in (*miners, page)}
    report = job(log=log(sent), sheet=herons("9073 9070", [left]), more=more)
    assert set(job.asked) == {LOG, SHEET, LIST, EVERYONE, *more}
    assert report["changed"][0]["teams"] in (["PNH", "HCM"], ["HCM", "PNH"])
    evidence = saved(job)
    assert (evidence["log"]["lines"][0]["from"], evidence["pages"][0]["locked"]) == ("PNH", "none")
    about = {"player_id": "9070", "team": "PNH", "season": "2026-27"}
    assert about | {"what": "trade exception", "amount": 3_612_737} in evidence["pages"][0]["rows"]
    assert "PNH,2026-27,trade,available,3612737,2027-12-28" in (job.practice / "exceptions.csv").read_text()


ODD = 1_500_000


def said(report):
    return dict(report["news"])


def owed(amount):
    """The Herons' page with another amount for Saltmarsh. The page's own total has to add up too."""
    page = herons()
    total = sum(int(cell.replace(",", "")) for cell in re.findall(r"\$ ([\d,]+)</td></tr><tr><td>Montague", page))
    page = page.replace(f"$ {OWED:,}", f"$ {amount:,}")
    return page.replace(f"$ {total + OWED:,}", f"$ {total + amount:,}")


def test_an_open_amount_is_read_again_and_settled(job):
    first = job(sheet=owed(ODD))
    assert pay(job) == [["waived", str(ODD)]]
    assert said(first)["What changed"] == [
        "The Herons waived Montague Saltmarsh. 2026-27 pay $1,500,000, still being checked, from Capsheets" + WAITS
    ]
    job.asked.clear()
    report = job(NOW.replace(day=30))  # Capsheets has the amount the rules give by now, but he can still be claimed
    assert job.asked == [LOG, SHEET, LIST, NEWS] and pay(job) == [["waived", str(OWED)]]
    assert said(report)["What changed"][0].endswith("$1,458,254, still being checked, from Capsheets" + WAITS)
    report = job(NOW.replace(day=31), news=CLEARED)
    assert said(report) == {
        "What changed": [
            "Now confirmed: The Herons waived Montague Saltmarsh. 2026-27 pay $1,458,254, confirmed. He cleared waivers"
        ]
    }
    job.asked.clear()
    assert job(NOW.replace(day=31, hour=20))["news"] == [] and job.asked == [LOG]


def test_a_page_that_is_down_never_makes_an_open_amount_worse(job):
    job(sheet=owed(ODD))
    report = job(NOW.replace(day=30), sheet=NotRead("it answered 503"))
    assert pay(job) == [["waived", str(ODD)]] and saved(job)["again"] == []
    assert list(said(report)) == ["What went wrong"]


def test_a_disagreement_reaches_the_owner_on_the_third_day_and_only_once(job):
    news = [job(NOW + timedelta(days=days), sheet=owed(ODD))["news"] for days in range(6)]
    assert [[title for title, _ in one] for one in news[:3]] == [["What changed", "Needs you"], [], []]
    assert news[4:] == [[], []] and "L9" in news[0][1][1][0]  # that is asked once too
    ((title, (asked,)),) = news[3]
    assert title == "Needs you" and asked.startswith("Still being checked after 3 days: The Herons waived Montague")
    assert "$1,500,000 from Capsheets" in asked


def test_a_missed_day_does_not_lose_the_question(job):
    job(sheet=owed(ODD))
    assert "Needs you" in said(job(NOW + timedelta(days=5), sheet=owed(ODD)))


def test_what_needs_a_person_is_said_once_and_a_failure_every_day(job):
    stranger = log(move(8, "2026-12-28", 1, "nobody-we-know"))
    more = {"https://www.hoopsrumors.com/players/nobody-we-know": NotRead("it answered 404")}
    sites = {"log": stranger, "more": more, "everyone": listed(*where())}
    assert "Needs you" in said(job(**sites))
    again = job(NOW.replace(day=30), **sites)
    assert again["needs_owner"] and again["news"] == []
    for day in (30, 31):
        assert "What went wrong" in said(job(NOW.replace(day=day, hour=20), log=NotRead("it's down")))


def test_a_day_is_undone_in_one_step_and_stays_out(job):
    signing = move(9, "2026-12-27", 9074, "dexter-coalbrook", "Signing")
    signing["TRANSACTION_DESCRIPTION"] = "Pinewood Herons signed guard Dexter Coalbrook to a Two-Way Contract."
    both = log(WAIVED, signing)
    more = {"https://www.hoopsrumors.com/players/dexter-coalbrook": NotRead("it answered 503")}
    job(log=both, more=more)
    kept = (job.practice / "moves" / "2026-12-27.json").read_text()
    assert undo(job.practice, "2026-12-28", "2026-12-29", job.start) == ["The Herons waived Montague Saltmarsh"]
    assert pay(job) == [["active", "2449421"]] and pay(job, "9074") == [["two-way", ""]]
    assert [path.name for path in (job.practice / "moves").iterdir()] == ["2026-12-27.json"]
    assert (job.practice / "moves" / "2026-12-27.json").read_text() == kept
    job.asked.clear()
    report = job(NOW.replace(day=30), log=both, more=more)
    assert report["changed"] == [] and pay(job) == [["active", "2449421"]] and SHEET not in job.asked
    assert "It was undone on 2026-12-29" in said(report)["Needs you"][0]


def test_a_day_that_later_ones_rest_on_is_not_undone(job):
    back = move(9, "2026-12-29", 9073, "montague-saltmarsh", "Signing")
    back["TRANSACTION_DESCRIPTION"] = "Pinewood Herons signed guard Montague Saltmarsh to a Two-Way Contract."
    job(log=log(WAIVED, back))
    before = {path: path.read_text() for path in job.practice.rglob("*") if path.is_file()}
    for day in ("2026-12-28", "2026-12-25"):
        with pytest.raises(BadData):
            undo(job.practice, day, "2026-12-30", job.start)
    assert {path: path.read_text() for path in job.practice.rglob("*") if path.is_file()} == before


def test_a_new_player_whose_move_did_not_go_in_leaves_no_link(job):
    camp = move(9, "2026-12-28", 9099, "orson-quill", "Signing")
    camp["TRANSACTION_DESCRIPTION"] = "Pinewood Herons signed guard Orson Quill to an Exhibit 10 Contract."
    more = {"https://www.hoopsrumors.com/players/orson-quill": NotRead("it answered 503")}
    report = job(log=log(camp), sheet=herons(Orson_Quill=1_000_000), more=more)
    assert report["needs_owner"] and ",9099," not in (job.practice / "player_links.csv").read_text()


def test_undoing_a_new_players_signing_takes_his_link_out(job):
    signing = move(9, "2026-12-28", 9099, "orson-quill", "Signing")
    signing["TRANSACTION_DESCRIPTION"] = "Pinewood Herons signed guard Orson Quill to a 10-Day Contract."
    more = {"https://www.hoopsrumors.com/players/orson-quill": NotRead("it answered 503"), GAMES: NotRead("it's down")}
    job(log=log(signing), sheet=herons(Orson_Quill=140_771), more=more)
    assert ",9099," in (job.practice / "player_links.csv").read_text()
    undo(job.practice, "2026-12-28", "2026-12-29", job.start)
    assert ",9099," not in (job.practice / "player_links.csv").read_text()


def test_a_payroll_that_differs_gets_three_days_and_is_said_once(job):
    """The page's total moves by a dollar amount each day, and it's still the same question. Saltmarsh stays open, so
    the page is read every day."""
    news = []
    for days in range(5):
        page = owed(ODD).replace("$ 3,612,737", f"$ {3_712_737 + 1000 * days:,}")
        total = re.search(r"Total Payroll</td><td>\$ ([\d,]+)", page)[1]
        whole = int(total.replace(",", ""))
        more = 100_000 + 1000 * days
        page = page.replace(f"$ {total}", f"$ {whole + more:,}").replace(
            f"$ {whole + ODD:,}", f"$ {whole + more + ODD:,}"
        )
        news.append(said(job(NOW + timedelta(days=days), sheet=page)).get("Needs you", []))
    assert [len(one) for one in news] == [1, 0, 0, 2, 0]
    assert "$103,000 more than ours" in news[3][1]


def test_guarantees_are_one_line_and_can_be_undone(job):
    row = "PNH,2026-27,9070,active,3612737,0,0,,"
    assert row + "yes" in job.start["salaries.csv"]
    job.start["salaries.csv"] = job.start["salaries.csv"].replace(row + "yes", row + "no")
    quiet, day = {"log": log(), "everyone": listed(*where())}, NOW.replace(year=2027, month=1, day=10)
    (line,) = said(job(day, **quiet))["What changed"]
    assert line.startswith("Pay for 2026-27 is now guaranteed for ")
    assert "Emeric Winterbourne" in line and "Montague Saltmarsh" in line
    undo(job.practice, "2027-01-10", "2027-01-11", job.start)
    assert job(day.replace(day=11), **quiet)["changed"] == []
    assert (job.practice / "salaries.csv").read_text() == job.start["salaries.csv"]


# A name that ends in Jr., Sr., II, III, IV or V. Abner Applewhite Jr. is on the Miners. Abner Applewhite is a Gull.

PLAYER = "https://www.hoopsrumors.com/players/"
WITH, WITHOUT = PLAYER + "abner-applewhite-jr", PLAYER + "abner-applewhite"
JUNIOR = move(8, "2026-12-28", 9026, "abner-applewhite-jr", team=2)
NOT_THERE = NotFound("it answered 404")
MINERS = {SHEET.replace("pinewood-herons", "harbor-city-miners"), LIST.replace("team_id=15", "team_id=12")}


def player_page(text, name="Abner Applewhite", day="2026-12-31"):
    return f'<h1 class="entry-title">{name}</h1>{news(day, text=text)}'


def waived_junior(job, first=NOT_THERE, second=None, row=JUNIOR):
    more = {url: NotRead("it's down") for url in MINERS} | {WITH: first}
    more |= {WITHOUT: second} if second else {}
    return job(NOW.replace(day=31), log=log(row), more=more)


def about_him(report):
    return [one for one in report["not_read"] if "Hoops Rumors' page for" in one]


def players_asked(job):
    return [url for url in job.asked if url.startswith(PLAYER)]


def claims(job):
    return [claim for story in saved(job)["stories"] for claim in story["claims"]]


def test_a_player_whose_page_leaves_out_his_ending_is_cleared_from_a_story_there(job):
    text = "The Miners waived Abner Applewhite Jr. on Monday. Applewhite cleared waivers on Wednesday."
    report = waived_junior(job, second=player_page(text))
    assert players_asked(job) == [WITH, WITHOUT] and about_him(report) == []
    his = {"player_id": "9026", "team": "HCM", "season": "2026-27"}
    assert claims(job) == [
        his | {"what": "cleared waivers", "says": "2026-12-28"},
        his | {"what": "waivers end", "says": "2026-12-30"},  # the Wednesday two days later
    ]
    (one,) = report["changed"]
    assert one["what"] == "The Miners waived Abner Applewhite Jr." and "waiting for him to clear" not in str(report)
    assert saved(job, "hoopsrumors-9026.html") == player_page(text)


def test_a_page_with_his_ending_is_the_only_one_asked_for(job):
    report = waived_junior(job, player_page("Applewhite cleared waivers.", "Abner Applewhite Jr."))
    assert players_asked(job) == [WITH] and about_him(report) == [] and len(saved(job)["stories"]) == 1


@pytest.mark.parametrize(
    "failure",
    [
        NotRead("it answered 503"),
        NotRead("it can't be reached: timed out"),
        Moved("https://www.hoopsrumors.com/"),
        "<html>Access Denied</html>",
        player_page("He signed.", "Somebody Else"),
    ],
)
def test_any_other_failure_does_not_lead_to_a_second_address(job, failure):
    report = waived_junior(job, failure)
    assert players_asked(job) == [WITH] and len(about_him(report)) == 1


@pytest.mark.parametrize("to", [WITHOUT, WITHOUT + "/"])
def test_a_page_that_moved_to_the_address_without_his_ending_is_read_there(job, to):
    report = waived_junior(job, Moved(to), player_page("The Miners waived Abner Applewhite Jr. on Monday."))
    assert players_asked(job) == [WITH, WITHOUT] and about_him(report) == [] and len(saved(job)["stories"]) == 1


@pytest.mark.parametrize(
    ("page", "why"),
    [
        (
            player_page("The Miners waived Abner Applewhite Sr.", "Abner Applewhite Sr."),
            "it's about Abner Applewhite Sr.",
        ),
        # Another player in our data has exactly this name, so the team alone doesn't show who is meant.
        (player_page("Abner Applewhite scored 30 against the Miners. Applewhite cleared waivers."), "no story on it"),
        (player_page("Abner Applewhite III, whom the Miners waived, cleared waivers."), "no story on it"),
        (player_page("Abner Applewhite Jrue cleared waivers."), "no story on it"),
    ],
)
def test_a_page_about_someone_with_the_same_name_is_not_used(job, page, why):
    report = waived_junior(job, second=page)
    (said_once,) = about_him(report)
    assert why in said_once and saved(job)["stories"] == []


def test_on_a_shared_page_only_the_stories_that_name_him_are_used(job):
    his = "The Miners’ decision on Abner Applewhite Jr.‘s deal is final."
    page = player_page("Abner Applewhite cleared waivers.") + news("2026-12-30", text=his)
    report = waived_junior(job, second=page)
    assert [story["text"] for story in saved(job)["stories"]] == [his] and about_him(report) == []


@pytest.mark.parametrize(
    ("text", "used"),
    [
        ("The Herons waived Orson Quill on Monday. Quill cleared waivers on Wednesday.", True),
        ("Orson Quill joined the Goats as a coach.", False),  # his father, or someone else
        ("Orson Quill Sr. coached the Herons. Quill cleared waivers.", False),
        ("The Herons waived a guard.", False),
    ],
)
def test_a_story_without_his_ending_has_to_name_his_team(job, text, used):
    """Hoops Rumors never writes the ending for some players, such as Jimmy Butler III."""
    row = move(8, "2026-12-28", 9099, "orson-quill-iii")
    more = {PLAYER + "orson-quill-iii": NOT_THERE, PLAYER + "orson-quill": player_page(text, "Orson Quill")}
    report = job(NOW.replace(day=31), log=log(row), more=more)
    assert len(saved(job)["stories"]) == used and len(about_him(report)) == (not used)


@pytest.mark.parametrize(
    "text",
    [
        "The Miners waived Abner Applewhite Jr. In Gulls news, Abner Applewhite cleared waivers on Wednesday.",
        "The Miners waived Abner Applewhite Jr. on Monday. Abner Applewhite III cleared waivers on Wednesday.",
        "The Miners waived Abner Applewhite Jr. The Goats cut Magnus Applewhite. Applewhite cleared waivers.",
        "Abner Applewhite Sr., father of Abner Applewhite Jr., is a coach. Applewhite cleared waivers on Wednesday.",
        "Abner Applewhite, Abner Applewhite Jr.’s father, was waived. Applewhite cleared waivers on Wednesday.",
    ],
)
def test_someone_elses_waivers_do_not_clear_him(job, text):
    report = waived_junior(job, second=player_page(text))
    assert len(saved(job)["stories"]) == 1 and claims(job) == [] and "waiting for him to clear" in str(report)


@pytest.mark.parametrize(
    ("text", "cleared"),
    [
        ("The Herons have waived guard NAME. Saltmarsh cleared waivers on Wednesday.", True),
        ("NAME, who was waived by the Pinewood Herons, is free. Saltmarsh cleared waivers.", True),
        ("The Pinewood Herons on Monday requested waivers on NAME. Saltmarsh cleared waivers.", True),
        ("The Herons waived Bo Smith and NAME. Saltmarsh cleared waivers.", True),
        ("The Hers waived NAME. Saltmarsh cleared waivers.", True),  # a team's short name
        ("The Goats waived NAME after he scored 12 against the Herons. Saltmarsh cleared waivers.", False),
        ("The Herons beat the Goats, who waived NAME. Saltmarsh cleared waivers.", False),
        ("The Herons waived Bo Smith to make room for NAME. Saltmarsh cleared waivers.", False),
        ("The Herons waived Bo Smith and the Goats waived NAME. Saltmarsh cleared waivers.", False),
        ("The Herons waived Bo Smith, the Goats waived NAME. Saltmarsh cleared waivers.", False),
        ("The Herons waived Bo Smith; Ridgemont waived NAME. Saltmarsh cleared waivers.", False),
        ("The Herons waived Bo Smith and signed NAME. Saltmarsh cleared waivers.", False),
        ("NAME replaces Bo Smith, who was waived by the Herons. Saltmarsh cleared waivers.", False),
    ],
)
def test_without_his_ending_the_story_has_to_say_that_his_team_waived_him(job, monkeypatch, text, cleared):
    monkeypatch.setitem(team_news.ALSO, "Herons", "Hers")
    row = move(8, "2026-12-28", 9073, "montague-saltmarsh-iii")
    page = player_page(text.replace("NAME", "Montague Saltmarsh"), "Montague Saltmarsh")
    job(NOW.replace(day=31), log=log(row), news=page, more={NEWS + "-iii": NOT_THERE})
    assert len(saved(job)["stories"]) == 1
    said = [one["what"] for one in claims(job)]
    assert said == (["cleared waivers", "waivers end"] if " on Wednesday" in text else ["cleared waivers"]) * cleared


def test_old_stories_about_him_do_not_make_new_ones_about_someone_else_his(job):
    page = player_page("Abner Applewhite will coach.") + news("2026-10-01", text="The Miners like Abner Applewhite Jr.")
    (said_once,) = about_him(waived_junior(job, second=page))
    assert "no story on it" in said_once and saved(job)["stories"] == []


def test_a_page_with_only_old_stories_about_him_is_his(job):
    page = player_page("The Miners like Abner Applewhite Jr.", day="2026-10-01")
    report = waived_junior(job, second=page)
    assert about_him(report) == [] and saved(job)["stories"] == []


@pytest.mark.parametrize("second", [NOT_THERE, NotRead("it answered 503")])
def test_when_neither_page_can_be_read_it_is_said_once(job, second):
    report = waived_junior(job, second=second)
    assert players_asked(job) == [WITH, WITHOUT]
    (said_once,) = about_him(report)
    assert said_once.startswith(f"Hoops Rumors' page for Abner Applewhite Jr. wasn't used: {second}")
    # The site may call him something else, so a page that isn't there says how to add it
    assert ("to player_links.csv by hand, for player 9026" in said_once) == isinstance(second, NotFound)


# A player Hoops Rumors calls by another first name: a person adds his page to player_links.csv


AB, ABS_PAGE = PLAYER + "ab-applewhite", "Hoops Rumors,ab-applewhite,9026,by hand\n"


def with_a_page_by_hand(job, page, line=ABS_PAGE, hour=8, **more):
    others = {url: NotRead("it's down") for url in MINERS} | {WITH: NOT_THERE, WITHOUT: NOT_THERE, AB: page}
    return job(NOW.replace(day=31, hour=hour), log=log(JUNIOR), links=NO_LINKS + BY_HAND + line, more=others | more)


def test_a_page_added_by_hand_is_the_only_one_asked_for_and_can_clear_him(job):
    """Its stories call him Ab, and the log and our data say Abner Jr."""
    page = player_page("The Miners waived Ab Applewhite on Monday. Applewhite cleared waivers.", "Ab Applewhite")
    report = with_a_page_by_hand(job, page)
    assert players_asked(job) == [AB] and about_him(report) == []
    assert [claim["what"] for claim in claims(job)] == ["cleared waivers"]
    assert all(set(story) == {"title", "link", "published", "text", "claims"} for story in saved(job)["stories"])


@pytest.mark.parametrize("text", ["Abner Applewhite cleared waivers.", "Ab Applewhite has until Wednesday."])
def test_a_story_on_a_page_added_by_hand_about_someone_else_does_not_clear_him(job, text):
    """Another player in our data is called Abner Applewhite, and Abner can't be this page's own name for him."""
    with_a_page_by_hand(job, player_page(f"The Miners waived Ab Applewhite. {text}", "Ab Applewhite"))
    assert claims(job) == [] and len(saved(job)["stories"]) == 1


def test_a_page_added_by_hand_can_leave_out_his_ending_in_its_title(job):
    line = ABS_PAGE.replace("ab-applewhite", "ab-applewhite-jr")
    page = player_page("Ab Applewhite Jr. cleared waivers.", "Ab Applewhite")
    report = with_a_page_by_hand(job, NOT_THERE, line, **{AB + "-jr": page})
    assert about_him(report) == [] and len(claims(job)) == 1


@pytest.mark.parametrize(
    ("page", "why"),
    [
        (player_page("Applewhite cleared waivers.", "Abner Applewhite Sr."), "that is about Abner Applewhite Sr."),
        (player_page("Applewhite cleared waivers.", "Ab Applewhite Sr."), "that is about Ab Applewhite Sr."),
        (NOT_THERE, "it answered 404"),
    ],
)
def test_a_wrong_page_by_hand_is_said_and_no_other_is_tried(job, page, why):
    report = with_a_page_by_hand(job, page)
    (said_once,) = about_him(report)
    assert why in said_once and players_asked(job) == [AB] and saved(job)["stories"] == []


def test_a_name_without_an_ending_asks_for_one_page(job):
    report = job(news=NOT_THERE)
    assert players_asked(job) == [NEWS] and len(about_him(report)) == 1


def test_a_comma_in_the_logs_spelling_is_not_part_of_the_address(job):
    row = JUNIOR | {"PLAYER_SLUG": "abner-applewhite,-jr"}
    waived_junior(job, second=player_page("The Miners waived Abner Applewhite Jr."), row=row)
    assert players_asked(job) == [WITH, WITHOUT] and len(saved(job)["stories"]) == 1


def test_an_ending_only_our_data_has_is_used_too(job):
    row = JUNIOR | {"PLAYER_SLUG": "abner-applewhite"}
    report = waived_junior(job, second=player_page("Abner Applewhite cleared waivers."), row=row)
    assert players_asked(job) == [WITH, WITHOUT] and "no story on it" in about_him(report)[0]


def test_the_roster_comparison_finds_his_story_too(job):
    page = player_page("The Herons claimed Abner Applewhite Jr.", day="2026-12-29")
    sites = QUIET | {"everyone": listed(*where(_9026="PNH")), "more": {WITH: NOT_THERE, WITHOUT: page}}
    job(on(29), **sites)
    (told,) = job(on(30), **sites)["rosters"]
    assert "Abner Applewhite Jr." in told and "Newest story about him" in told


# Every roster, once a week

QUIET = {"log": log()}  # nothing new, so the comparison is all there is to read
WHITLOCK = "https://www.hoopsrumors.com/players/abner-whitlock"


def on(day):
    return NOW.replace(day=day) if day > 25 else NOW.replace(year=2027, month=1, day=day)


def everyone_read(job):
    return sum(url.startswith(EVERYONE) for url in job.asked)


def test_every_roster_is_compared_once_a_week(job):
    reports = [job(on(day), everyone=listed(*where()), **QUIET) for day in (29, 30, 4, 5)]
    assert everyone_read(job) == 2  # December 29 and January 5
    assert not any(report[part] for report in reports for part in report if part != "day")


def test_a_difference_is_looked_at_again_the_next_day_and_then_reported(job):
    page = f'<h1 class="entry-title">Abner Whitlock</h1>{news("2026-12-29")}'
    sites = QUIET | {"everyone": listed(*where(_9053="PNH")), "more": {WHITLOCK: page}}
    assert job(on(29), **sites)["rosters"] == []  # the log can be a day behind
    (told,) = job(on(30), **sites)["rosters"]
    assert told.startswith("BALLDONTLIE has Abner Whitlock on the Herons, and we have him on the ")
    assert told.endswith('Newest story about him: "Waived" https://www.hoopsrumors.com/2026/12/saltmarsh.html')
    job(on(31), **sites)
    assert everyone_read(job) == 2  # it isn't new any more, so the next look is a week later
    assert (job.practice / "salaries.csv").read_text() == job.start["salaries.csv"]  # nothing in our data changed


def test_a_difference_that_is_gone_the_next_day_is_never_reported(job):
    job(on(29), everyone=listed(*where(_9053="PNH")), **QUIET)
    assert job(on(30), everyone=listed(*where()), **QUIET)["rosters"] == []


@pytest.mark.parametrize(
    ("answer", "why"),
    [
        (NotRead("it answered 503"), "it answered 503"),
        (listed(), "it has no players"),
        (listed(*where(), {"id": 1, "first_name": "A", "last_name": "B", "team": None}), "a player has no"),
        (listed(*where(_9053="XXX")), "a new team, XXX"),
        (listed(*[one for one in where() if one["team"]["abbreviation"] != "LKF"]), "it has nobody on LKF"),
    ],
)
def test_a_list_that_is_down_or_changed_is_read_again_the_next_day(job, answer, why):
    report = job(on(29), everyone=answer, **QUIET)
    assert why in report["not_read"][0] and "rosters" not in saved(job)
    job(on(30), everyone=listed(*where()), **QUIET)
    assert "rosters" in saved(job)


def test_the_list_comes_in_parts_and_has_to_be_whole(job):
    first, second = where()[:20], where()[20:]
    two = QUIET | {"everyone": listed(*first, after=77)}
    job(on(29), more={EVERYONE + "&cursor=77": listed(*second)}, **two)
    assert len(saved(job)["rosters"]["rows"]) == len(where())
    report = job(on(5), more={EVERYONE + "&cursor=77": NotRead("it answered 503")}, **two)
    assert "it answered 503" in report["not_read"][0] and "rosters" not in saved(job)


def test_a_list_that_lost_many_players_is_not_used(job):
    job(on(29), everyone=listed(*where()), **QUIET)
    some = [one for n, one in enumerate(where()) if n % 5]
    assert "last time" in job(on(5), everyone=listed(*some), **QUIET)["not_read"][0]


# A move the log missed

ANNOUNCED = (
    "day,kind,team,player_id,name,text,link\n2026-12-28,waive,PNH,9073,Montague Saltmarsh,"
    "Pinewood Herons waived him.,https://www.nba.com/herons/news/saltmarsh\n"
)


def test_an_announced_move_goes_through_with_its_link(job):
    report = job(announced=ANNOUNCED, **QUIET)
    assert [one["what"] for one in report["changed"]] == ["The Herons waived Montague Saltmarsh"]
    assert NEWS in job.asked and SHEET in job.asked  # the same pages as for a line of the log
    (move,) = json.loads((job.practice / "moves" / "2026-12-28.json").read_text())["moves"]
    assert move["official"] == ["https://www.nba.com/herons/news/saltmarsh"]
    assert job(NOW.replace(hour=20), announced=ANNOUNCED, **QUIET)["changed"] == []


def test_trades_of_draft_rights_that_a_person_wrote_down_are_used_and_saved(job):
    signing = move(9, "2026-12-28", 9100, "rupert-ellery", "Signing")
    signing["TRANSACTION_DESCRIPTION"] = "Pinewood Herons signed guard Rupert Ellery to a Two-Way Contract."
    trades = [{"player_id": "9100", "team": "HCG", "traded_to": "PNH", "day": "2026-06-24"}]
    down = {"https://www.hoopsrumors.com/players/rupert-ellery": NotRead("it's down")}
    job(log=log(signing), more=down, rights_trades=trades)
    (row,) = [line for line in (job.practice / "trade_facts.csv").read_text().splitlines() if line.startswith("9100,")]
    assert row.split(",")[10] == "HCG:2026-06-24:rights"
    assert saved(job)["rights_trades"] == trades


def test_the_log_can_catch_up_with_an_announced_move(job):
    job(announced=ANNOUNCED, **QUIET)
    before = pay(job)
    late = log(WAIVED | {"TRANSACTION_DATE": "2026-12-29T00:00:00"})
    report = job(NOW.replace(day=30), announced=ANNOUNCED, log=late)
    assert not any(report[part] for part in report if part not in ("day", "open")) and pay(job) == before
    (move,) = json.loads((job.practice / "moves" / "2026-12-28.json").read_text())["moves"]
    assert move["log"] == ["Announced waive 2026-12-28 PNH 9073", "Waive 7"]


def test_the_log_wins_when_it_has_the_move_too(job):
    report = job(announced=ANNOUNCED)
    assert len(report["changed"]) == 1
    (move,) = json.loads((job.practice / "moves" / "2026-12-28.json").read_text())["moves"]
    assert move["log"] == ["Waive 7"]


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("www.nba.com", "www.hoopsrumors.com", "own announcement on nba.com"),
        ("https://www.nba.com", "https://nba.com.example.org", "own announcement on nba.com"),
        ("waive,", "trade,", "kind is 'trade'"),
        ("2026-12-28", "December 28", "line 2"),
        ("9073", "", "fill in"),
        ("PNH", "XXX", "team XXX isn't in teams.csv"),
        ("2026-12-28", "2027-12-28", "hasn't come yet"),
        ("day,", "date,", "the columns are"),
    ],
)
def test_an_announced_move_that_is_not_filled_in_right_stops_the_run(job, old, new, why):
    report = job(announced=ANNOUNCED.replace(old, new), **QUIET)
    assert why in report["failed"][0] and job.asked == []


def test_an_announced_move_from_before_our_data_goes_to_a_person(job):
    report = job(announced=ANNOUNCED.replace("2026-12-28", "2026-09-15"), **QUIET)
    assert "It's from before our data starts" in report["needs_owner"][0] and report["changed"] == []


def test_two_deals_within_days_of_each_other_are_two_moves(job):
    """A 10-day deal is announced, and three days later the log has a deal for the rest of the season."""
    words = "Pinewood Herons signed guard Corwin Applegate to a {} Contract."
    row = "2026-12-28,signing,PNH,9102,Corwin Applegate,{},https://www.nba.com/herons/news/applegate\n"
    announced = ANNOUNCED.partition("\n")[0] + "\n" + row.format(words.format("10-Day"))
    down = {url: NotRead("it's down") for url in ["https://www.hoopsrumors.com/players/corwin-applegate", GAMES]}
    job(on(29), announced=announced, more=down, everyone=listed(*where()), log=log())
    signed = move(9, "2026-12-31", 9102, "corwin-applegate", "Signing")
    rest = signed | {"TRANSACTION_DESCRIPTION": words.format("Rest-of-Season")}
    report = job(on(31), announced=announced, more=down, everyone=listed(*where()), log=log(rest))
    assert [one["what"] for one in report["changed"]] == [
        "The Herons signed Corwin Applegate for the rest of the season"
    ]


def test_the_log_catches_up_on_a_day_with_another_move_of_his(job):
    signed = move(5, "2026-12-28", 9073, "montague-saltmarsh", "Signing")
    known = {
        "2026-12-28": json.dumps(
            {"moves": [{"what": "A move", "log": ["Signing 5"], "official": ["https://a.example/a"], "facts": []}]}
        )
    }
    job(real=known, announced=ANNOUNCED, log=log(signed))
    report = job(NOW.replace(day=30), announced=ANNOUNCED, log=log(signed, WAIVED))
    # He is on no team in the made-up list, and a signing without a salary leaves his pay open. The log is not why.
    assert not any(report[part] for part in report if part not in ("day", "rosters", "news", "open"))


# The schedule, for the day a 10-day deal ends

COALBROOK = move(9, "2026-12-28", 9074, "dexter-coalbrook", "Signing") | {
    "TRANSACTION_DESCRIPTION": "Pinewood Herons signed guard Dexter Coalbrook to a 10-Day Contract."
}
GAMES = "https://api.balldontlie.io/v1/games?seasons[]=2026&team_ids[]=15&per_page=100"
NIGHTS = ["2026-12-27", "2026-12-29", "2027-01-05", "2027-01-08", "2027-01-10", "2027-04-11"]


def games(*days, put_off=(), **more):
    """The Herons' games. Each starts at 8 PM in New York, which is the next day in universal time."""
    about = {"season": 2026, "home_team": {"abbreviation": "PNH"}, "visitor_team": {"abbreviation": "HCG"}}
    found = []
    for day in days:
        starts = datetime.fromisoformat(f"{day}T01:00:00+00:00") + timedelta(days=1)
        found.append(about | {"date": day, "postponed": day in put_off, "datetime": starts.isoformat()} | more)
    return listed(*found)


def ten_day(job, schedule, now=NOW):
    more = {"https://www.hoopsrumors.com/players/dexter-coalbrook": NotRead("it answered 503"), GAMES: schedule}
    return job(now, log=log(COALBROOK), more=more)


def test_the_schedule_of_a_team_with_a_10_day_deal_is_read_and_saved(job):
    """He signed on December 28, and the third game after that is on January 8, the twelfth day."""
    ten_day(job, games(*NIGHTS))
    assert job.asked.count(GAMES) == 1 and saved(job, "balldontlie-games-PNH.json") == json.loads(games(*NIGHTS))
    (schedule,) = saved(job)["schedules"]
    assert (schedule["team"], schedule["games"], schedule["link"]) == ("PNH", NIGHTS, GAMES)
    assert "It ends on 2027-01-08" in (job.practice / "moves" / "2026-12-28.json").read_text()


def test_the_newest_schedule_counts_while_the_deal_runs(job):
    ten_day(job, games(*NIGHTS))
    put_off = games(*NIGHTS, put_off=["2027-01-08"])  # it has no new day yet
    report = ten_day(job, put_off, NOW.replace(day=30))
    assert "2027-01-08 to 2027-01-10" in report["to_check"][0]


def test_a_deal_that_is_long_over_needs_no_schedule(job):
    job(log=log(COALBROOK | {"TRANSACTION_DATE": "2026-11-20T00:00:00"}))
    assert GAMES not in job.asked


@pytest.mark.parametrize(
    "answer",
    [
        NotRead("it answered 503"),
        "<html>",
        games(),
        games("2026-12-28", home_team={"abbreviation": "RDG"}),
        games("2026-12-28", season=2025),
        games("2026-12-28", datetime="2026-12-30T07:00:00.000Z"),  # its day and its time don't fit
        games("2026-12-28", date="December 28"),
        json.dumps({"data": [{}]}),
    ],
)
def test_a_schedule_that_cannot_be_used_leaves_ten_days_not_confirmed(job, answer):
    report = ten_day(job, answer)
    assert "BALLDONTLIE's schedule of the Pinewood Herons wasn't used" in " ".join(report["not_read"])
    assert "couldn't read their schedule" in " ".join(report["to_check"]) and saved(job)["schedules"] == []
    assert report["changed"][0]["pay"][0]["state"] == "being checked"


def test_a_schedule_that_lost_games_is_not_used(job):
    every = [(datetime(2026, 11, 1) + timedelta(days=n)).date().isoformat() for n in range(80)]
    ten_day(job, games(*every))
    report = ten_day(job, games(*every[:70]), NOW.replace(day=30))
    assert "it has 70 rows and had 80 last time" in " ".join(report["not_read"])


# The season's results, for who comes first on a claim (S16)

THREE = [
    game(1, "2026-12-26", "HCG", "PNH", "101-99"),
    game(2, "2026-12-27", "RDG", "PNH", "90-95"),
    game(3, "2026-12-28", "LKF", "HCM", "88-120"),
]
AFTER_THREE = dict(HCG=(1, 0), PNH=(1, 1), RDG=(0, 1), HCM=(1, 0), LKF=(0, 1))


def results(job, *games, day=29, standings=None, parts=None):
    """One run on a day in December. standings is what the site's own table has."""
    more = {STANDINGS: table(**(standings or AFTER_THREE)), RESULTS.format(day): listed(*games)} | (parts or {})
    report = job(NOW.replace(day=day) + timedelta(seconds=len(job.results_asked)), more=more)
    rows = (job.practice / "games.csv").read_text().splitlines()[1:]
    return [row.rsplit(",", 1)[0] for row in rows], report["not_read"]


SAVED = ["2026-12-26,HCG,PNH,HCG", "2026-12-27,RDG,PNH,PNH", "2026-12-28,LKF,HCM,HCM", "2026-12-28,none,none,none"]


def test_finished_games_are_added_once(job):
    assert results(job, *THREE) == (SAVED, [])
    assert results(job, *THREE) == (SAVED, [])
    more = game(4, "2026-12-29", "HCG", "RDG", "80-81")
    rows, _ = results(job, *THREE, more, day=30, standings=AFTER_THREE | {"HCG": (1, 1), "RDG": (1, 1)})
    assert rows == [*SAVED[:3], "2026-12-29,HCG,RDG,RDG", "2026-12-29,none,none,none"]
    assert [row["day"] for row in saved(job)["results"]["new"]] == ["2026-12-29"]
    assert load(job.practice).results.through.isoformat() == "2026-12-29"


def test_the_cup_final_is_left_out_and_other_cup_games_are_not(job):
    cup = [
        game(4, "2026-12-15", "HCG", "HCM", "99-98", "Championship"),
        game(5, "2026-12-12", "HCG", "RDG", "99-98", "East Semifinal"),
    ]
    rows, wrong = results(job, *THREE, *cup, standings=AFTER_THREE | {"HCG": (2, 0), "RDG": (0, 2)})
    assert (rows, wrong) == (["2026-12-12,HCG,RDG,HCG", *SAVED], [])


def test_a_game_that_is_put_off_or_not_over_is_not_counted(job):
    odd = [
        game(4, "2026-12-27", "HCG", "HCM", "0-0", put_off=True),
        game(5, "2026-12-29", "HCG", "RDG", "50-40", state="in_progress"),
    ]
    assert results(job, *THREE, *odd) == (SAVED, [])


def test_the_results_stop_before_a_game_that_is_still_on(job):
    late = game(4, "2026-12-28", "HCG", "RDG", "50-40", state="in_progress")
    assert results(job, *THREE, late) == ([*SAVED[:2], "2026-12-27,none,none,none"], [])


def test_an_older_game_that_never_finished_is_reported(job):
    late = game(4, "2026-12-27", "HCG", "LKF", "50-40", state="in_progress")
    rows, wrong = results(job, *THREE, late)
    assert rows == [SAVED[0], "2026-12-26,none,none,none"]
    assert wrong == ["BALLDONTLIE still has LKF at HCG on 2026-12-27 as not finished, so our results stop before it"]


def test_a_game_today_counts_in_the_comparison_but_is_not_saved_yet(job):
    today_ = game(4, "2026-12-29", "HCG", "RDG", "80-81")
    assert results(job, *THREE, today_, standings=AFTER_THREE | {"HCG": (1, 1), "RDG": (1, 1)}) == (SAVED, [])


def test_a_corrected_score_replaces_the_old_one(job):
    results(job, *THREE)
    right = game(1, "2026-12-26", "HCG", "PNH", "99-101")
    rows, _ = results(job, right, *THREE[1:], day=29, standings=AFTER_THREE | {"HCG": (0, 1), "PNH": (2, 0)})
    assert rows == ["2026-12-26,HCG,PNH,PNH", *SAVED[1:]]
    assert [row["winner"] for row in saved(job)["results"]["corrected"]] == ["PNH"]


def test_totals_that_differ_from_the_standings_name_the_teams_and_save_nothing(job):
    results(job, *THREE)
    more = game(4, "2026-12-29", "HCG", "RDG", "80-81")
    rows, (wrong,) = results(job, *THREE, more, day=30)
    assert rows == SAVED
    assert wrong == (
        "BALLDONTLIE's results weren't used: HCG are 1-1 by its games and 1-0 in its standings, "
        "RDG are 1-1 by its games and 0-1 in its standings"
    )


def test_the_second_part_of_the_list_is_read_too(job):
    first = RESULTS.format(29)
    parts = {first: listed(*THREE[:2], after=77), f"{first}&cursor=77": listed(THREE[2])}
    assert results(job, parts=parts) == (SAVED, [])


@pytest.mark.parametrize(
    "answer",
    [
        NotRead("it answered 503"),
        "[]",
        listed(game(1, "2026-12-26", "HCG", "PNH", "99-99")),
        listed(game(1, "2026-12-26", "XXX", "PNH", "9-8")),
    ],
)
def test_results_that_cannot_be_read_leave_the_old_ones(job, answer):
    results(job, *THREE)
    rows, wrong = results(job, day=30, parts={RESULTS.format(30): answer})
    assert rows == SAVED and "BALLDONTLIE's list of results wasn't used" in wrong[0]


def test_a_team_with_two_games_on_one_day_is_not_believed(job):
    twice = game(4, "2026-12-28", "HCM", "RDG", "90-80")
    rows, (wrong,) = results(job, *THREE, twice)
    assert rows == [] and "a team has two games on one day" in wrong


@pytest.mark.parametrize("answer", [NotRead("it answered 503"), "[]", json.dumps({"data": []})])
def test_without_the_standings_nothing_is_saved(job, answer):
    rows, (wrong,) = results(job, *THREE, parts={STANDINGS: answer})
    assert rows == [] and "BALLDONTLIE's table of standings wasn't used" in wrong


def test_undoing_a_day_keeps_the_results(job):
    results(job, *THREE)
    undo(job.practice, "2026-12-28", "2026-12-29", job.start)
    assert load(job.practice).results.through.isoformat() == "2026-12-28"


def test_nothing_is_read_once_the_whole_season_is_in(job):
    job.start["games.csv"] += "2026-10-20,HCG,PNH,HCG,x\n2027-04-11,none,none,none,x\n"
    job(datetime(2027, 4, 20, 13, 0, tzinfo=UTC))
    assert job.results_asked == []


@pytest.mark.parametrize(
    "text",
    [
        "The Goats waived Ab Applewhite Sr. on Monday. Ab Applewhite Sr. cleared waivers.",
        "The Miners waived Ab Applewhite Jr. Ab Applewhite III cleared waivers.",
        "Ab Applewhite Sr., father of Ab Applewhite Jr., is a coach. Applewhite cleared waivers.",
        "The Goats waived Ab Applewhite. Applewhite cleared waivers.",  # he was the Miners'
    ],
)
def test_a_relatives_waivers_on_a_page_added_by_hand_do_not_clear_him(job, text):
    with_a_page_by_hand(job, player_page(text, "Ab Applewhite"))
    assert claims(job) == [] and len(saved(job)["stories"]) == 1


def test_a_page_corrected_by_hand_takes_the_place_of_the_wrong_one(job):
    page = player_page("The Miners waived Ab Applewhite.", "Ab Applewhite")
    with_a_page_by_hand(job, page, ABS_PAGE.replace("ab-", "aa-"), **{PLAYER + "aa-applewhite": NOT_THERE})
    job.asked.clear()
    with_a_page_by_hand(job, page, hour=20)
    assert players_asked(job) == [AB] and "aa-applewhite" not in (job.practice / "player_links.csv").read_text()


def test_a_page_about_someone_else_says_how_to_add_his(job):
    report = waived_junior(job, player_page("He signed.", "Somebody Else"))
    assert "it's about Somebody Else. If he has another page there, add the end of its address" in about_him(report)[0]


THREE_MORE = (
    f"Montague Saltmarsh spent 70 days on the roster and will be on waivers for three more. He is owed ${OWED:,}."
)


def ends_on(job):
    (row,) = [row for row in (job.practice / "free_agents.csv").read_text().splitlines() if row.startswith("9073,")]
    return row.split(",")[4]


def test_a_story_that_says_he_has_three_days_on_waivers_is_read(job):
    page = '<h1 class="entry-title">Montague Saltmarsh</h1>' + news("2026-12-28", text=THREE_MORE)
    job(news=page, ends=None)
    assert [(one["what"], one["says"]) for one in claims(job)] == [("waivers end", "2026-12-31")]
    assert ends_on(job) == "2026-12-31"


def test_what_a_person_looked_up_is_used(job):
    row = "PNH,9073,2026-12-28,{},https://www.nba.com/pnh/news/x\n"
    header = "team,player_id,waived,ends,link\n"
    job(ends=header + row.format("2026-12-31"))
    assert saved(job)["waivers_end"][0]["ends"] == ends_on(job) == "2026-12-31"
    (why,) = job(ends=header + row.format("2027-01-01"))["failed"]
    assert "ends has to be 2026-12-30 or 2026-12-31" in why
