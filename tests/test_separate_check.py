"""The separate check (#185) on made-up sites: its own answers, and what it finds when the daily job is wrong.

The job's side is the real job, run on the same pages. Every mistake is then planted in the job's folder.
Expected dollars are worked out by hand. Montague Saltmarsh is on a one-season minimum deal that isn't guaranteed, and
has nine years in the league. He was waived on December 28, so his days run through December 30: 72 of the season's 174.
At his own minimum that is $1,458,254 (S17, worked out in test_daily.py too). Abner Whitlock ($13,000,000) for Jasper
Fairweather ($12,000,000) leaves the Goats an exception of $1,000,000 (T3).
"""

import csv
import http.client
import json
import subprocess
import sys
from datetime import UTC, datetime

import pytest
from conftest import LEAGUE

from nba_cap.collect import Ids, update
from nba_cap.data import load
from nba_cap.links import COLUMNS
from nba_cap.separate_check import compare, fetch, gather, hours, run, sites
from nba_cap.separate_check.exceptions import Books, Coming, after_move, most_back
from nba_cap.separate_check.gather import LOG, MOVES, said_of

FAIRWEATHER, WHITLOCK, SALTMARSH, WINTERBOURNE = "9006", "9053", "9073", "9070"
NOW = datetime(2027, 1, 1, 13, 0, tzinfo=UTC)  # four days after the moves, so his waivers have ended
NUMBERS = {"HCG": "1", "HCM": "2", "LKF": "3", "RDG": "4", "PNH": "5"}
TEAMS = {code: {"league": n, "balldontlie": f"1{n}", "news": f"{code.lower()}/news"} for code, n in NUMBERS.items()}
NAMES = {row.id: f"{row.city} {row.name}" for row in load(LEAGUE).teams.values()}
STORY = "https://www.nba.com/pnh/news/one"
HERONS = "https://www.nba.com/pnh/news"
IN_TIME = ("Herons waive Montague Saltmarsh", "https://www.nba.com/pnh/news/saltmarsh", "2026-12-28")  # at 10 AM ET
OWED = 1_458_254
LEFT = "Made by trading Abner Whitlock to HCG"


def line(id_, player, slug, team, words="", day="2026-12-28", giver=None):
    kind = {"AwardedOnWaivers": "AwardOnWaivers"}.get(id_.split()[0], id_.split()[0])  # the log has it both ways
    row = {"Transaction_Type": kind, "TRANSACTION_DATE": f"{day}T00:00:00", "GroupSort": id_}
    row |= {"TRANSACTION_DESCRIPTION": words or f"{kind} of {slug}.", "TEAM_ID": float(NUMBERS[team])}
    row |= {"PLAYER_ID": float(player), "PLAYER_SLUG": slug}
    return row | ({"Additional_Sort": float(NUMBERS[giver])} if giver else {})


WAIVED = line("Waive 7", SALTMARSH, "montague-saltmarsh", "PNH")
SWAP = (
    line("Trade 5", WHITLOCK, "abner-whitlock", "HCG", "Gulls received Abner Whitlock from Goats.", giver="RDG"),
    line("Trade 5", FAIRWEATHER, "jasper-fairweather", "RDG", "Goats received Jasper Fairweather.", giver="HCG"),
)
OLD = line("Signing 1", SALTMARSH, "montague-saltmarsh", "PNH", day="2026-09-08")


def log(*rows):
    return json.dumps({"NBA_Player_Movement": {"rows": [*rows, OLD]}})


def sheet(team, *, out=(), into=(), dead=(), exceptions=()):
    """A cap sheet page: the team's players in our data, after these changes."""
    league = load(LEAGUE)
    pay = {
        s.player: s.cap_hit for s in league.salaries if s.season == "2026-27" and s.status == "active"
        and (s.team == team and s.player not in out or s.player in into)
    }  # fmt: skip
    rows = [(str(n), league.players[id_].name, amount) for n, (id_, amount) in enumerate(pay.items(), 1)]
    rows += [("Total Payroll", sum(pay.values())), *dead, ("Dead Money", sum(amount for _, amount in dead))]
    rows += [("Total Salaries", sum(pay.values()) + sum(amount for _, amount in dead))]
    rows += [("First Apron", 0), ("Second Apron", 0), ("Expiration", "Exceptions", "Value")]
    rows += [("4/11/27", "Bi-Annual", 1), *exceptions, ("Player", "Waivable Salary", "Protection")]
    shown = [[f"$ {cell:,}" if isinstance(cell, int) else cell for cell in row] for row in rows]
    cells = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in shown)
    head = f"<tr><td>{NAMES[team]} (10/15 + 0/3)</td><td>Salary</td></tr>"
    return f'<title>2026/2027 Season</title><table class="sgs-table">{head}{cells}</table>'


def at(team):
    return f"https://www.capsheets.com/{NAMES[team].lower().replace(' ', '-')}-cap-sheet-2026-2027-season/"


def team_news(*stories):
    """A team's news page, or one story's page."""
    found = [{"type": "article", "title": t, "permalink": link, "date": f"{d}T15:00:00Z"} for t, link, d in stories]
    found = found or [
        {"type": "article", "title": "Tickets", "permalink": "https://x.example", "date": "2026-10-01T15:00:00Z"}
    ]
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps({"props": found})}</script>'


def text_of(words):
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps({"blocks": [{"text": words}]})}</script>'


def rumors(title="Nothing happened", day="2026-10-01", players=(), text=""):
    about = {"headline": title, "url": f"https://www.hoopsrumors.com/{day}", "datePublished": f"{day}T10:00:00-06:00"}
    about["about"] = [{"@type": "Person", "name": name} for name in players]
    script = f'<script class="lazy-schema-payload">{json.dumps(about)}</script>'
    return f'<article>{script}<div class="entry-content"><p>{text}</p></div></article>'


LIST = "https://www.hoopsrumors.com/2026/11/2026-27-in-season-nba-trades.html"


def trade_list(*trades):
    """Hoops Rumors' list of trades. Each one has its day and what each team got. It has the newest first."""
    shown = ""
    for day, gets in trades:
        got = "".join(f"<li>{team} acquire {what}.</li>" for team, what in gets.items())
        shown += f"<p><strong>{day}</strong></p><ul>{got}</ul>"
    return f'<div class="entry-content"><p>Every trade.</p>{shown}</div>'


SWAPPED = ("December 28", {"Gulls": "Abner Whitlock", "Goats": "Jasper Fairweather"})
GOATS = {"out": (WHITLOCK,), "into": (FAIRWEATHER,)}
GULLS = {"out": (FAIRWEATHER,), "into": (WHITLOCK,)}
NEW = ("12/28/27", "TPE (Abner Whitlock)", 1_000_000)
PAGES = {
    LOG: log(WAIVED, *SWAP),
    MOVES: rumors() + f'<a href="{LIST}">Trades</a>',
    LIST: trade_list(SWAPPED),
    "https://www.hoopsrumors.com/players/montague-saltmarsh": rumors(),
    at("PNH"): sheet("PNH", out=(SALTMARSH,), dead=[("Montague Saltmarsh", OWED)]),
    at("RDG"): sheet("RDG", **GOATS, exceptions=[NEW]),
    at("HCG"): sheet("HCG", **GULLS),
    **{f"https://www.nba.com/{ids['news']}": team_news() for ids in TEAMS.values()},
    HERONS: team_news(IN_TIME),
    IN_TIME[1]: text_of("The Herons have waived guard Montague Saltmarsh."),
}


@pytest.fixture
def start():
    files = {path.name: path.read_text(encoding="utf-8") for path in LEAGUE.iterdir()}
    files["games.csv"] = "day,home,away,winner,source\n"
    files["waivers_end.csv"] = "team,player_id,waived,ends,link\n"  # what people looked up
    row, about = "PNH,2026-27,9073,active,2449421,0,0,,", "9073,yes,0,0,no,none,,none,no,none,none,,,,"
    files["salaries.csv"] = files["salaries.csv"].replace(row + "yes", row + "no")
    files["trade_facts.csv"] = files["trade_facts.csv"].replace(about, about + "9")
    return files


@pytest.fixture
def world(tmp_path, start):
    """The made-up sites, with a job and a check that each read them."""

    class World:
        mine, practice, pages, asked = tmp_path / "separate-check", tmp_path / "practice", dict(PAGES), []
        now = NOW
        told_the_job = f"PNH,{SALTMARSH},2026-12-28,2026-12-30,{STORY}\n"  # the check reads it in the Herons' news

        def read(self, url):
            self.asked.append(url)
            if url not in self.pages:
                raise fetch.Unread("it answered 404")
            return self.pages[url]

        def check(self):
            return run.check(self.mine, start, self.now, self.read, TEAMS)

        def answers(self, about=None):
            found = json.loads((self.check() / run.ANSWERS).read_text())
            return found if about is None else {tuple(f["about"]): f for f in found["facts"]}[about]

        def job(self, *announced):
            """The real daily job on the same pages. What only it reads says nothing."""

            def read(url):
                if url in self.pages:
                    return self.pages[url]
                empty = {"data": [], "meta": {}}
                if "standings" in url:
                    teams = [
                        {"team": {"abbreviation": code}, "season": 2026, "wins": 0, "losses": 0} for code in NUMBERS
                    ]
                    empty["data"] = teams
                return json.dumps(empty) if "balldontlie" in url else rumors()

            ids = {code: Ids(one["league"], one["balldontlie"]) for code, one in TEAMS.items()}
            years = {SALTMARSH: 9, WHITLOCK: 5, FAIRWEATHER: 5}
            links = ",".join(COLUMNS) + "\n"
            text = "day,kind,team,player_id,name,text,link\n" + "".join(f"{one}\n" for one in announced)
            return update(
                self.practice,
                self.now,
                start,
                {},
                links,
                years,
                read,
                ids,
                text if announced else None,
                ends=start["waivers_end.csv"] + self.told_the_job,
            )

        def compare(self, mine=None):
            mine = mine or run.newest(self.mine)
            return run.compare_saved(mine, start, run.job_in(self.practice), self.now)

        def plant(self, name, old, new):
            path = self.practice / name
            text = path.read_text()
            assert text.count(old) == 1, f"{old!r} is in {name} {text.count(old)} times"
            path.write_text(text.replace(old, new))

        def against(self):
            """The newest answers against the job's folder, without asking if both saw the same log."""
            mine = run.newest(self.mine)
            answers, sources = (json.loads((mine / one).read_text()) for one in (run.ANSWERS, run.SOURCES))
            return compare.compare(answers, start, run.job_in(self.practice), sources)

    World.start = start
    return World()


@pytest.fixture
def both(world):
    """Both have run, and the check's answers are saved."""
    world.job()
    world.check()
    return world


def status(found, *about):
    (row,) = [row for row in found["facts"] if row["about"] == list(about)]
    return row["status"]


def serious(found):
    return [(row["about"][:3], row["status"]) for row in found["serious"]]


# The two together


def test_when_the_job_is_right_every_fact_is_the_same(both):
    found = both.compare()
    assert found["serious"] == [] and found["counts"]["different"] == found["counts"]["not checked"] == 0
    assert found["counts"]["only the job has it"] == found["counts"]["only the check has it"] == 0
    same = [row["about"][0] for row in found["facts"] if row["status"] == "same"]
    assert sorted(same) == sorted(
        ["cleared"]
        + ["contract"] * 2
        + ["move"] * 2
        + ["owed"]
        + ["team"] * 3
        + ["trade exception"]
        + ["waivers end"]
        + ["cannot go to", "combine date"] * 2
        + ["trade date", "traded away by"] * 3
    )


@pytest.mark.parametrize(("day", "wrong"), [("2026-12-29", False), ("2027-01-01", True)])
def test_a_move_from_these_days_is_not_called_missed_when_the_job_could_not_read_the_log(world, day, wrong):
    """The check read it an hour later. From the third day on it's a mistake all the same."""
    world.now = NOW.replace(year=int(day[:4]), month=int(day[5:7]), day=int(day[8:]))
    log = world.pages.pop(LOG)
    world.job()
    world.pages[LOG] = log
    world.check()
    assert bool([about for about, _ in serious(world.compare()) if about[0] == "move"]) == wrong


def test_its_own_answers_are_the_hand_worked_ones(world):
    answers = world.answers()
    facts = {tuple(fact["about"]): fact.get("value") for fact in answers["facts"]}
    assert facts[("owed", "PNH", SALTMARSH, "2026-27")] == OWED
    assert facts[("trade exception", "RDG", LEFT, "2027-12-28")] == 1_000_000
    assert (facts[("team", WHITLOCK)], facts[("team", FAIRWEATHER)]) == ("HCG, regular", "RDG, regular")
    assert (facts[("team", SALTMARSH)], facts[("waivers end", SALTMARSH)]) == ("on no team", "2026-12-30")
    assert answers["saved_at"] == "2027-01-01T13:00:00+00:00" and answers["shared_with_the_job"]


def test_a_wrong_team_is_found(both):
    both.plant("salaries.csv", f"RDG,2026-27,{FAIRWEATHER},", f"LKF,2026-27,{FAIRWEATHER},")
    found = both.compare()
    assert serious(found) == [(["team", FAIRWEATHER], "different")]


def test_a_missed_move_is_found(both, start):
    (day,) = (both.practice / "moves").glob("*.json")
    moves = json.loads(day.read_text())
    moves["moves"] = [one for one in moves["moves"] if one["log"] != ["Waive 7"]]
    day.write_text(json.dumps(moves))
    row = next(one for one in start["salaries.csv"].splitlines() if f",{SALTMARSH},active," in one)
    text = [one for one in (both.practice / "salaries.csv").read_text().splitlines() if f",{SALTMARSH}," not in one]
    (both.practice / "salaries.csv").write_text("\n".join([*text, row]) + "\n")
    found = both.compare()
    assert serious(found) == [(["move", "Waive 7"], "only the check has it")]
    assert (
        status(found, "team", SALTMARSH)
        == status(found, "owed", "PNH", SALTMARSH, "2026-27")
        == "only the check has it"
    )


def test_a_wrong_amount_owed_is_found(both):
    both.plant("salaries.csv", f",waived,{OWED},", ",waived,1478508,")  # a day too many
    found = both.compare()
    assert serious(found) == [(["owed", "PNH", SALTMARSH], "different")]


@pytest.mark.parametrize(
    ("old", "new"), [("1000000", "1000500"), ("Abner Whitlock", "Nobody At All"), ("2027-12-28", "2027-12-20")]
)
def test_a_wrong_trade_exception_is_found(both, old, new):
    text = (both.practice / "exceptions.csv").read_text()
    (row,) = [one for one in text.splitlines() if LEFT in one]
    both.plant("exceptions.csv", row, row.replace(old, new))
    assert ("trade exception", "RDG") in {tuple(row["about"][:2]) for row in both.compare()["serious"]}


def test_an_exception_that_is_there_twice_is_found(both):
    (row,) = [one for one in (both.practice / "exceptions.csv").read_text().splitlines() if LEFT in one]
    both.plant("exceptions.csv", row, row.replace("1000000", "9000000") + "\n" + row)
    assert serious(both.compare()) == [(["trade exception", "RDG", LEFT], "different")]


def test_an_exception_the_job_leaves_out_or_makes_up_is_found(both):
    text = (both.practice / "exceptions.csv").read_text()
    (row,) = [one for one in text.splitlines() if LEFT in one]
    both.plant("exceptions.csv", row, row.replace("RDG,", "LKF,", 1))
    found = both.compare()
    assert sorted(serious(found)) == [
        (["trade exception", "LKF", LEFT.lower()], "only the job has it"),
        (["trade exception", "RDG", LEFT], "different"),
    ]


def test_a_wrong_fact_called_confirmed_is_found(world):
    """Two days after he was waived a team can still claim him, so even the right amount isn't confirmed."""
    world.now = datetime(2026, 12, 30, 13, 0, tzinfo=UTC)
    world.job()
    world.check()
    found = world.compare()
    assert found["serious"] == [] and status(found, "owed", "PNH", SALTMARSH, "2026-27") == "being checked"
    path = world.practice / "salaries.csv"
    rows = path.read_text().splitlines()
    (row,) = [one for one in rows if f",{SALTMARSH},waived" in one]
    cells = row.split(",")
    cells[8], cells[9], cells[10] = "yes", "", ""
    path.write_text("\n".join([*[one for one in rows if one != row], ",".join(cells)]) + "\n")
    found = world.compare()
    assert serious(found) == [(["owed", "PNH", SALTMARSH], "different")]
    assert "hasn't cleared waivers" in found["serious"][0]["note"]


def test_an_amount_the_job_invents_is_found(both):
    with (both.practice / "salaries.csv").open("a") as file:
        file.write("LKF,2026-27,9001,waived,500000,0,0,,yes,,,made up\n")
    assert (["owed", "LKF", "9001"], "only the job has it") in serious(both.compare())


def test_a_hard_cap_always_goes_to_a_person(both):
    """Even a right one isn't settled here. The Goats took back less than they sent."""
    both.plant("hard_caps.csv", "RDG,2026-27,none,,,", "RDG,2026-27,first apron,T1,A trade,2026-12-28")
    (row,) = [row for row in both.compare()["facts"] if row["about"][0] == "hard cap"]
    assert (row["about"][1], row["status"], row["check"]) == ("RDG", "for a person", None)


def test_a_trade_that_may_lock_a_team_goes_to_a_person_if_the_job_has_no_lock(both):
    """The Gulls took back more than they sent (T1), and are locked already, since July. Take that away."""
    path = both.practice / "hard_caps.csv"
    path.write_text("".join(row for row in path.open() if not row.startswith("HCG")) + "HCG,2026-27,none,,,,made up\n")
    notes = [row["note"] for row in both.compare()["facts"] if row["about"] == ["hard cap", "HCG"]]
    assert any("may have brought a first apron hard cap" in note for note in notes)


def test_what_it_cannot_work_out_never_counts_as_the_same(both):
    """A new deal's pay is for the second trial. The job's number may be right, and it still isn't an agreement."""
    both.now = NOW.replace(day=2)
    both.pages[LOG] = log(WAIVED, *SWAP, line("Signing 9", "9001", "abner-applewhite", "LKF", "Signed.", "2027-01-01"))
    both.job()
    both.check()
    found = both.compare()
    assert status(found, "pay", "LKF", "9001", "2026-27") in ("not checked", "only the check has it")


# It doesn't depend on the job


def test_changing_the_jobs_answers_changes_nothing_here(both):
    mine = run.newest(both.mine)
    before = (mine / run.ANSWERS).read_text()
    both.plant("salaries.csv", f",waived,{OWED},", ",waived,1,")
    (report,) = both.practice.glob("saved-days/*/*/report.json")
    report.write_text(json.dumps(json.loads(report.read_text()) | {"needs_owner": ["Trade 5 is for you"]}))
    both.compare()
    assert (mine / run.ANSWERS).read_text() == before
    both.now = NOW.replace(hour=14)
    again = json.loads((both.check() / run.ANSWERS).read_text())
    assert again | {"saved_at": ""} == json.loads(before) | {"saved_at": ""}


def test_it_only_writes_in_its_own_folder(both):
    def everything():
        return {path: path.read_bytes() for path in both.practice.rglob("*") if path.is_file()}

    before = everything()
    both.compare()
    assert everything() == before
    kept = {path.name for path in both.mine.rglob("*") if path.is_file()}
    assert kept == {run.ANSWERS, run.SOURCES, run.COMPARED}


def test_answers_have_to_be_there_before_they_are_compared(both):
    both.now = NOW.replace(hour=12)
    with pytest.raises(ValueError, match="saved after"):
        both.compare()


def test_none_of_the_jobs_code_is_loaded():
    """Not through another module either. Only the season's figures are shared."""
    code = (
        "import sys, nba_cap.separate_check.run, nba_cap.separate_check.fetch\n"
        "print(*sorted(m for m in sys.modules if m.startswith('nba_cap')))"
    )
    loaded = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.split()
    mine = {name for name in loaded if name.startswith("nba_cap.separate_check")}
    assert set(loaded) - mine == {"nba_cap", "nba_cap.facts"} and len(mine) == 16


# Moves that aren't in the log, and pages that can't be used


def test_a_move_only_a_team_announced_is_found(both):
    both.pages["https://www.nba.com/pnh/news"] = team_news(("Herons waive Emeric Winterbourne", STORY, "2026-12-30"))
    both.pages[STORY] = text_of("The Herons have waived guard Emeric Winterbourne.")
    both.now = NOW.replace(hour=14)
    both.check()
    found = both.compare()
    assert status(found, "story", STORY) == "only the check has it"
    both.pages[STORY] = text_of("The Herons have waived guard Nobody Yet.")
    both.pages["https://www.nba.com/pnh/news"] = team_news(("Herons waive guard", STORY, "2026-12-30"))
    both.now = NOW.replace(hour=15)
    both.check()
    (row,) = [row for row in both.compare()["facts"] if row["about"][0] == "story"]
    assert row["name"] == "nobody we know"


def test_a_waiver_that_a_story_about_a_trade_only_mentions_is_found(both):
    """As on December 31, 2026, when the title only had the trade. What happened long ago isn't a move."""
    title = "Goats acquire Jasper Fairweather"
    both.pages["https://www.nba.com/rdg/news"] = team_news((title, STORY, "2026-12-28"))
    both.pages[STORY] = text_of(
        "In related transactions, the team waived Horace Inkwell. In 2024 the Goats signed Abner Whitlock."
        " The Goats signed Montague Saltmarsh on October 3."
    )
    (story,) = both.answers()["outside_log"]
    assert (story["players"], story["team"]) == ({"9054": ["waive"]}, "RDG") and "related" in story["sentence"]


@pytest.mark.parametrize(
    "words",
    [
        "the Goats waived Horace Inkwell, who signed with the team on October 3.",
        "the Goats waived Horace Inkwell, who averaged 3.1 points in 2025-26.",
        "the Goats parted ways with Horace Inkwell.",
        "the Goats have placed Horace Inkwell on waivers.",
    ],
)
def test_a_waiver_with_something_older_about_him_is_found_too(both, words):
    both.pages["https://www.nba.com/rdg/news"] = team_news(("Goats acquire Jasper Fairweather", STORY, "2026-12-28"))
    both.pages[STORY] = text_of(f"To make room, {words}")
    (story,) = both.answers()["outside_log"]
    assert story["players"] == {"9054": ["waive"]}


def test_a_plan_to_place_someone_on_waivers_is_not_a_waiver():
    assert not gather.moved("Goats To Place Horace Inkwell On Waivers")


@pytest.mark.parametrize("words", ["have requested waivers on guard {}", "have placed guard {} on waivers"])
def test_other_words_for_a_waiver(both, words):
    both.pages["https://www.nba.com/rdg/news"] = team_news(("Goats Waive Guard", STORY, "2026-12-28"))
    both.pages[STORY] = text_of(f"The Goats {words.format('Horace Inkwell')}.")
    (story,) = both.answers()["outside_log"]
    assert story["players"] == {"9054": ["waive"]}


def test_a_story_on_hoops_rumors_page_of_moves_counts_too(both):
    both.pages[MOVES] = rumors("Herons Sign Emeric Winterbourne", "2026-12-30", ["Emeric Winterbourne"]) + rumors()
    both.now = NOW.replace(hour=14)
    (story,) = both.answers()["outside_log"]
    assert (story["where"], list(story["players"])) == ("Hoops Rumors", [WINTERBOURNE])


def test_a_plan_or_a_move_in_the_log_is_not_one_that_is_missing(world):
    world.pages[MOVES] = (
        rumors("Herons Expected To Sign Emeric Winterbourne", "2026-12-30", ["Emeric Winterbourne"])
        + rumors("Herons Waive Montague Saltmarsh", "2026-12-28", ["Montague Saltmarsh"])
        + rumors()
    )
    assert world.answers()["outside_log"] == []


@pytest.mark.parametrize("page", [None, "<html>Access Denied</html>", "{}", log(WAIVED).replace('"Waive"', '"Cut"')])
def test_without_the_log_nothing_is_compared(both, page):
    both.pages[LOG] = page
    if page is None:
        del both.pages[LOG]
    both.now = NOW.replace(hour=14)
    both.check()
    found = both.compare()
    assert (found["compared"], found["facts"], found["counts"]) == (False, [], {}) and len(found["why"]) == 1
    assert "Nothing was compared" in compare.in_words(found)


def test_a_log_that_shrank_is_not_used(both):
    both.pages[LOG] = log(WAIVED)
    both.now = NOW.replace(hour=14)
    answers = both.answers()
    assert answers["moves"] is None and "had 4 last time" in answers["not_read"][0]


def test_without_capsheets_an_amount_is_not_checked(both):
    del both.pages[at("PNH")]
    both.now = NOW.replace(hour=14)
    both.check()
    found = both.compare()
    assert status(found, "owed", "PNH", SALTMARSH, "2026-27") == "not checked"
    assert found["not_read"] == [f"Capsheets on the Pinewood Herons: it answered 404. {at('PNH')}"]
    both.plant("salaries.csv", f",waived,{OWED},", ",waived,900000,")  # less than he had earned can't be right
    assert serious(both.compare()) == [(["owed", "PNH", SALTMARSH], "different")]


# Moves that haven't happened this season yet, or only once


def facts_of(world):
    return {tuple(fact["about"]): fact for fact in world.answers()["facts"]}


def test_after_a_claim_the_old_team_owes_nothing(world):
    claimed = line("AwardedOnWaivers 8", SALTMARSH, "montague-saltmarsh", "LKF", day="2026-12-30")
    world.pages[LOG] = log(WAIVED, *SWAP, claimed)
    world.pages[at("LKF")] = sheet("LKF")
    facts = facts_of(world)
    assert facts[("owed", "PNH", SALTMARSH, "2026-27")]["value"] == 0
    assert facts[("team", SALTMARSH)]["value"] == "LKF, regular"


def test_a_two_way_player_who_is_converted(world):
    two_way = next(s.player for s in load(LEAGUE).salaries if s.status == "two-way" and s.team == "RDG")
    words = "Goats converted him to a regular contract."
    world.pages[LOG] = log(WAIVED, *SWAP, line("ContractConverted 8", two_way, "someone", "RDG", words))
    facts = facts_of(world)
    assert facts[("team", two_way)]["value"] == "RDG, regular"
    assert facts[("pay", "RDG", two_way, "2026-27")]["not_checked"]


@pytest.mark.parametrize(
    ("games", "today", "team"),
    [
        (["2026-12-29", "2026-12-31", "2027-01-02"], 6, "PNH, regular"),  # day ten is January 6
        (["2026-12-29", "2026-12-31", "2027-01-02"], 7, "on no team"),
        (["2026-12-29", "2027-01-05", "2027-01-08"], 8, "PNH, regular"),  # the third game is later (L14)
        (["2026-12-29", "2027-01-05", "2027-01-08"], 9, "on no team"),
    ],
)
def test_a_ten_day_deal_ends_on_day_ten_or_with_the_third_game(world, games, today, team):
    deal = line("Signing 9", SALTMARSH, "montague-saltmarsh", "PNH", "Herons signed him to a 1st 10-Day Contract.")
    world.pages[LOG] = log(deal)
    there = {"home_team": {"abbreviation": "PNH"}, "visitor_team": {"abbreviation": "LKF"}}
    listed = [there | {"season": 2026, "date": day, "postponed": False} for day in games]
    url = "https://api.balldontlie.io/v1/games?seasons[]=2026&team_ids[]=15&per_page=100"
    world.pages[url] = json.dumps({"data": listed, "meta": {}})
    world.now = NOW.replace(day=today)
    assert facts_of(world)[("team", SALTMARSH)]["value"] == team


def test_a_trade_bonus_leaves_the_exceptions_to_a_person(world, start):
    about = f"{WHITLOCK},no,0,0,"
    assert start["trade_facts.csv"].count(about) == 1
    start["trade_facts.csv"] = start["trade_facts.csv"].replace(about, f"{WHITLOCK},no,0,15%,")
    facts = facts_of(world)
    assert "trade bonus" in facts[("trade exceptions", "HCG")]["not_checked"]


@pytest.mark.parametrize(
    ("guaranteed", "owed"),
    [
        ("yes", 2_449_421),
        ("no", OWED),
        ("no until 2026-12-20", 2_449_421),  # he was waived after the day it became guaranteed
        ("no until 2027-01-05", OWED),
        ('"partly, $2,000,000"', 2_000_000),
    ],
)
def test_what_is_owed_by_how_much_was_guaranteed(world, start, guaranteed, owed):
    start["salaries.csv"] = start["salaries.csv"].replace(
        ",9073,active,2449421,0,0,,no", f",9073,active,2449421,0,0,,{guaranteed}"
    )
    world.pages[at("PNH")] = sheet("PNH", out=(SALTMARSH,), dead=[("Montague Saltmarsh", owed)])
    assert facts_of(world)[("owed", "PNH", SALTMARSH, "2026-27")]["value"] == owed
    world.now = NOW.replace(hour=14)
    world.pages[at("PNH")] = sheet("PNH", out=(SALTMARSH,), dead=[("Montague Saltmarsh", owed - 90_000)])
    fact = facts_of(world)[("owed", "PNH", SALTMARSH, "2026-27")]
    assert fact.get("value") is None and fact["not_checked"]  # Capsheets alone is never enough


# Trade exceptions (T1 to T8), worked out by hand


def after(sent, coming, *, left=None, over_first=False, over_second=False, others=()):
    books = Books({(name, "2027-06-30"): amount for name, amount in (left or {}).items()})
    sent = {(name, "2027-12-28"): pay for name, pay in sent.items()}
    rules = {"bigger": not over_first, "combine": not over_second, "extra": 250_000, "step": 8_780_000}
    after_move(books, sent, [Coming(*one) for one in coming], others, "2026-12-28", **rules)
    return sorted(sorted((key[0], amount) for key, amount in way.items()) for way in books.ways), books.why_not


def test_a_player_sent_for_nothing_leaves_all_of_his_pay():
    assert after({"A": 10_000_000}, []) == ([[("A", 10_000_000)]], "")


def test_a_cheaper_player_leaves_the_rest_or_goes_in_an_exception_they_had():
    ways, _ = after({"A": 10_000_000}, [(6_000_000, False)], left={"B": 7_000_000}, over_first=True)
    assert ways == [[("A", 4_000_000), ("B", 7_000_000)], [("A", 10_000_000), ("B", 1_000_000)]]


def test_two_players_for_one_who_earns_more_than_either():
    trade = {"A": 10_000_000, "B": 8_000_000}, [(17_000_000, False)]
    # Combined, or A alone by the bigger rule (up to $18,780,000), and then B was sent for nothing.
    assert after(*trade) == ([[], [("B", 8_000_000)]], "")
    assert after(*trade, over_first=True) == ([[]], "")  # only combining works
    ways, why = after(*trade, over_first=True, over_second=True)
    assert ways == [[]] and "no way we know of" in why


def test_the_most_that_can_come_back():
    assert most_back([10_000_000], False, True, 250_000, 8_780_000) == -1  # he leaves an exception
    assert most_back([10_000_000, 2_000_000], False, True, 250_000, 8_780_000) == 12_000_000
    assert most_back([4_000_000], True, True, 250_000, 8_780_000) == 8_250_000  # twice, and $250,000
    assert most_back([10_000_000], True, True, 250_000, 8_780_000) == 18_780_000
    assert most_back([40_000_000], True, True, 250_000, 8_780_000) == 50_250_000  # a quarter more, and $250,000


# The reader, and pages


def test_the_reader_keeps_to_robots_and_waits():
    robots = "User-agent: *\nDisallow: /private\nAllow: /private/open$\nUser-agent: other\nDisallow: /\n"
    asked, waits = [], []

    def get(url):
        asked.append(url)
        return 200, robots if url.endswith("robots.txt") else "a page"

    reader = fetch.Reader(get, waits.append)
    assert reader.read("https://www.hoopsrumors.com/transactions") == "a page"
    assert reader.read("https://www.hoopsrumors.com/private/open") == "a page"
    for url in ("https://www.hoopsrumors.com/private/x", "https://elsewhere.example/", "http://www.nba.com/"):
        with pytest.raises(fetch.Unread):
            reader.read(url)
    assert len(asked) == 3 and max(waits) > 2


@pytest.mark.parametrize("status", [404, 503, 302])
def test_a_page_with_another_answer_is_not_read(status):
    reader = fetch.Reader(lambda url: (404, "") if url.endswith("robots.txt") else (status, "x"), lambda _: None)
    with pytest.raises(fetch.Unread):
        reader.read("https://www.hoopsrumors.com/transactions")


def test_a_site_whose_robots_is_down_is_not_read():
    reader = fetch.Reader(lambda url: (500, ""), lambda _: None)
    with pytest.raises(fetch.Unread, match=r"robots\.txt can't be read"):
        reader.read("https://www.hoopsrumors.com/transactions")


@pytest.mark.parametrize(
    ("old", "new"),
    [("2026/2027", "2025/2026"), ("Pinewood Herons", "Other"), ("$ 45,", "$ 46,"), ("Dead Money", "Dead")],
)
def test_a_cap_sheet_that_changed_is_not_half_read(old, new):
    page = sheet("PNH")
    assert sites.cap_sheet(page, NAMES["PNH"], "2026-27")["players"]
    with pytest.raises(fetch.Unread):
        sites.cap_sheet(page.replace(old, new), NAMES["PNH"], "2026-27")


# What the first reviewers got past it


@pytest.fixture
def longer(start):
    """Whitlock's deal has a second season, and an open option for a third."""
    (row,) = [one for one in start["salaries.csv"].splitlines() if f",2026-27,{WHITLOCK}," in one]
    later = row.replace("2026-27", "2027-28")
    option = later.replace("2027-28", "2028-29").replace(",0,0,,yes", ",0,0,team option,no")
    assert option != later
    start["salaries.csv"] = start["salaries.csv"].replace(row, "\n".join([row, later, option]))


def season_row(world, season):
    return next(one for one in rows_of(world, WHITLOCK) if f",{season}," in one)


def rows_of(world, player):
    return [one for one in (world.practice / "salaries.csv").read_text().splitlines() if f",{player}," in one]


@pytest.mark.parametrize("change", ["dropped", "left behind", "other pay", "twice"])
def test_a_wrong_later_season_of_a_traded_player_is_found(longer, both, change):
    assert both.compare()["serious"] == [] and status(both.compare(), "contract", WHITLOCK) == "same"
    row = season_row(both, "2027-28")
    wrong = {
        "dropped": "",
        "left behind": row.replace("HCG", "RDG"),
        "other pay": row.replace("13000000", "13500000"),
        "twice": f"{row}\n{row}x",
    }
    both.plant("salaries.csv", row + "\n", wrong[change] + "\n" * bool(wrong[change]))
    assert serious(both.compare()) == [(["contract", WHITLOCK, "2027-28"], "different")]


def test_wrong_pay_of_a_traded_player_and_of_anyone_else_is_found(both):
    both.plant("salaries.csv", f"HCG,2026-27,{WHITLOCK},active,13000000", f"HCG,2026-27,{WHITLOCK},active,99000000")
    both.plant("salaries.csv", "PNH,2026-27,9070,active,3612737", "PNH,2026-27,9070,active,")
    found = [(["contract", WHITLOCK, "2026-27"], "different"), (["contract", "9070", "2026-27"], "only the job has it")]
    assert sorted(serious(both.compare())) == sorted(found)


def test_an_option_or_a_guarantee_that_changed_is_listed_and_not_called_wrong(longer, both):
    row = season_row(both, "2028-29")
    both.plant("salaries.csv", row, row.replace("team option,no", '"team option, picked up",yes'))
    found = both.compare()
    assert found["serious"] == [] and status(found, "terms", WHITLOCK, "2028-29") == "only the job has it"


def test_other_exceptions_and_hard_caps_do_not_change_by_themselves(both):
    (row,) = [
        one for one in (both.practice / "exceptions.csv").read_text().splitlines() if one.startswith("PNH,2026-27,full")
    ]
    both.plant("exceptions.csv", row + "\n", "")
    both.plant("hard_caps.csv", "LKF,2026-27,first apron", "LKF,2026-27,second apron")
    found = both.compare()
    assert (["exception", "PNH", "full mid-level"], "only the job has it") in serious(found)
    caps = [(row["about"][1], row["job"]) for row in found["facts"] if row["about"][0] == "hard cap"]
    assert sorted(caps) == [("LKF", "second apron"), ("LKF", "taken out")]


def test_whether_he_cleared_waivers_is_checked_too(world):
    world.now = datetime(2026, 12, 30, 13, 0, tzinfo=UTC)
    world.job()
    world.check()
    assert status(world.compare(), "cleared", SALTMARSH) == "being checked"
    (row,) = [one for one in (world.practice / "free_agents.csv").read_text().splitlines() if f"{SALTMARSH}," in one]
    cells = next(csv.reader([row]))
    columns = (world.practice / "free_agents.csv").read_text().splitlines()[0].split(",")
    cells[columns.index("cleared")] = "yes"
    world.plant("free_agents.csv", row, ",".join(cells))
    assert serious(world.compare()) == [(["cleared", SALTMARSH], "different")]


def test_a_move_recorded_on_another_day_is_found(both):
    (path,) = (both.practice / "moves").glob("*.json")
    path.rename(path.with_name("2026-12-27.json"))
    assert {tuple(row["about"]) for row in both.compare()["serious"]} == {("move", "Waive 7"), ("move", "Trade 5")}


def test_answers_from_before_the_jobs_run_are_not_compared(world):
    world.pages[LOG] = log(WAIVED)
    world.check()
    world.pages[LOG] = log(WAIVED, *SWAP)
    world.job()
    found = world.compare()
    assert not found["compared"] and "Trade 5" in found["why"][0]


def test_a_page_that_could_not_be_read_is_in_the_words(both):
    del both.pages[MOVES]
    both.now = NOW.replace(hour=14)
    both.check()
    said = compare.in_words(both.compare())
    assert f"NOT READ, so something can be missing here: Hoops Rumors' page of moves: it answered 404. {MOVES}" in said
    assert "a mistake there is in both" in said


def test_two_checks_in_one_second_are_both_kept(world):
    assert world.check() != world.check()


def signed(day, team="PNH", words="Herons signed him to a Rest-of-Season Contract.", id_="Signing 9"):
    return line(id_, SALTMARSH, "montague-saltmarsh", team, words, day)


@pytest.mark.parametrize(
    ("day", "title", "missing"),
    [
        ("2026-12-29", "Herons Waive Montague Saltmarsh", False),  # the log has that waiver
        ("2026-12-30", "Foxes Sign Montague Saltmarsh", True),  # and no signing
        ("2026-12-30", "Foxes Sign Montague Saltmarsh, Will Waive Emeric Winterbourne", True),
        ("2026-12-30", "Herons Cut Emeric Winterbourne", True),
        ("2026-12-30", "Herons To Waive Emeric Winterbourne", False),
        ("2026-12-30", "Herons Waive Montague Saltmarsh, Sign Emeric Winterbourne", True),
    ],
)
def test_another_move_of_his_does_not_hide_one_that_is_missing(world, day, title, missing):
    named = [name for name in ("Montague Saltmarsh", "Emeric Winterbourne") if name in title]
    world.pages[MOVES] = rumors(title, day, named) + rumors()
    assert bool(world.answers()["outside_log"]) == missing


def test_waived_on_the_day_he_signed_still_waits(world):
    world.pages[LOG] = log(
        WAIVED, *SWAP, signed("2026-12-31"), line("Waive 8", SALTMARSH, "m-s", "PNH", day="2026-12-31")
    )
    facts = facts_of(world)
    assert facts[("team", SALTMARSH)]["value"] == "on no team"
    assert facts[("cleared", SALTMARSH)]["value"] == "not yet"
    assert "twice" in facts[("owed", "PNH", SALTMARSH, "2026-27")]["not_checked"]


def test_claimed_and_waived_on_one_day_is_on_no_team(world):
    claimed = line("AwardedOnWaivers 8", SALTMARSH, "m-s", "LKF", day="2026-12-30")
    world.pages[LOG] = log(WAIVED, *SWAP, claimed, line("Waive 9", SALTMARSH, "m-s", "LKF", day="2026-12-30"))
    assert facts_of(world)[("team", SALTMARSH)]["value"] == "on no team"


@pytest.mark.parametrize("what", ["guaranteed", "rookie extension", "injury"])
def test_pay_that_counts_in_another_way_leaves_the_exceptions_open(world, start, what):
    if what == "guaranteed":
        row = f"RDG,2026-27,{WHITLOCK},active,13000000,0,0,,"
        start["salaries.csv"] = start["salaries.csv"].replace(row + "yes", row + "no")
    elif what == "injury":  # the Goats used an exception for him, so he leaves no other one (rule L15)
        start["exceptions.csv"] += f"RDG,2026-27,disabled player,used up,0,2027-03-10,,,,made up,{WHITLOCK}\n"
    else:
        row = f"{WHITLOCK},no,0,0,"
        start["trade_facts.csv"] = start["trade_facts.csv"].replace(row + "no", row + "yes")
    assert facts_of(world)[("trade exceptions", "RDG")]["not_checked"]


def test_a_cap_sheet_from_before_a_claim_settles_nothing(world):
    """The Herons waive a $3,612,737 player. The Gulls claim him, with an exception of $6,500,000 or their
    bi-annual one."""
    waived = line("Waive 8", WINTERBOURNE, "e-w", "PNH")
    world.pages[LOG] = log(waived, line("AwardedOnWaivers 9", WINTERBOURNE, "e-w", "HCG", day="2026-12-30"))
    old, name = ("2/5/27", "TPE (Dexter Coalbrook)", 6_500_000), "Made by trading Dexter Coalbrook"
    world.pages[at("HCG")] = sheet("HCG", exceptions=[old])
    assert "doesn't show" in facts_of(world)[("trade exceptions", "HCG")]["not_checked"]
    world.pages[at("HCG")] = sheet("HCG", into=(WINTERBOURNE,), exceptions=[(*old[:2], 2_887_263)])
    assert facts_of(world)[("trade exception", "HCG", name, "2027-02-05")]["value"] == 2_887_263


def test_a_later_season_that_became_guaranteed_before_he_was_waived(world, start):
    (row,) = [one for one in start["salaries.csv"].splitlines() if f",{SALTMARSH}," in one]
    later = row.replace("2026-27", "2027-28").replace(",,no,", ',,"no, until 2026-12-15",')
    assert later.count("until") == 1
    start["salaries.csv"] = start["salaries.csv"].replace(row, f"{row}\n{later}")
    assert facts_of(world)[("owed", "PNH", SALTMARSH, "2027-28")]["not_checked"]


# What the second reviewer found: a job that is right has to come out right


def test_a_player_who_is_let_go_and_signs_there_again(world):
    """The Herons owe him for the first deal, and he is on the team."""
    world.pages[LOG] = log(WAIVED, *SWAP, signed("2026-12-31"))
    world.now = NOW.replace(day=2)
    world.job()
    world.check()
    found = world.compare()
    assert found["serious"] == [] and status(found, "owed", "PNH", SALTMARSH, "2026-27") == "same"
    (row,) = [one for one in rows_of(world, SALTMARSH) if ",waived," in one]
    world.plant("salaries.csv", row, row.replace(str(OWED), "1"))
    assert serious(world.compare()) == [(["owed", "PNH", SALTMARSH], "different")]


@pytest.mark.parametrize(("check", "job"), [(1, 2), (2, 1)])
def test_answers_from_another_day_are_not_compared(world, check, job):
    world.now = NOW.replace(day=check)
    world.check()
    world.now = NOW.replace(day=job)
    world.job()
    world.now = NOW.replace(day=3)
    assert f"the job ran on 2027-01-0{job}" in world.compare()["why"][0]


def test_a_waiver_and_its_claim_in_one_record_are_on_the_right_day(world):
    claimed = line("AwardedOnWaivers 8", SALTMARSH, "montague-saltmarsh", "LKF", day="2026-12-30")
    world.pages[LOG] = log(WAIVED, *SWAP, claimed)
    world.job()
    world.check()
    found = world.compare()
    assert status(found, "move", "Waive 7") == status(found, "move", "AwardedOnWaivers 8") == "same"


def test_a_page_whose_address_leaves_out_jr_is_found(world, start):
    world.now = datetime(2026, 12, 31, 13, 0, tzinfo=UTC)
    world.pages[LOG] = log(line("Waive 7", SALTMARSH, "montague-saltmarsh-jr", "PNH"))
    story = rumors("Montague Saltmarsh Clears Waivers", "2026-12-30", text="He cleared waivers.")
    world.pages["https://www.hoopsrumors.com/players/montague-saltmarsh"] = story
    answers = world.answers()
    assert answers["not_read"] == []
    facts = {tuple(fact["about"]): fact for fact in answers["facts"]}
    assert "a person has to read it" in facts[("cleared", SALTMARSH)]["not_checked"]


def by_hand(world, *ids):
    """A move in the job's records for the day that a person wrote down for it."""
    move = {"what": "made up", "log": list(ids), "official": [], "facts": []}
    path = world.practice / "moves" / f"{ids[0].split()[2]}.json"
    path.write_text(json.dumps({"moves": [move]}))


@pytest.mark.parametrize(
    ("title", "backed"), [("Herons Waive Emeric Winterbourne", True), ("Foxes Sign Emeric Winterbourne", False)]
)
def test_a_move_added_by_hand_needs_a_story_that_says_the_same(both, title, backed):
    id_ = f"Announced waive 2026-12-30 PNH {WINTERBOURNE}"
    by_hand(both, id_)
    both.pages[MOVES] = rumors(title, "2026-12-30", ["Emeric Winterbourne"]) + rumors()
    both.now = NOW.replace(hour=14)
    both.check()
    assert status(both.compare(), "move", id_) == ("same" if backed else "only the job has it")


def test_an_amount_from_before_that_is_called_confirmed_is_listed(both):
    """The Gulls' small exception is from two reports that differ."""
    (row,) = [one for one in (both.practice / "exceptions.csv").read_text().splitlines() if "Ansel Rookwood" in one]
    cells = next(csv.reader([row]))
    cells[8] = ""
    both.plant("exceptions.csv", row, ",".join(cells))
    found = both.compare()
    assert [row["job"] for row in found["facts"] if row["about"][0] == "confirmed"] == ["confirmed"]


# What the last review found


def test_a_player_waived_by_a_team_he_was_not_on_by_our_count(both):
    """A trade in between that the log doesn't have."""
    both.pages[LOG] = log(WAIVED, *SWAP, line("Waive 9", WHITLOCK, "abner-whitlock", "LKF", day="2026-12-31"))
    both.now = NOW.replace(hour=14)
    both.check()
    job = run.job_in(both.practice)
    found = compare.compare(json.loads((run.newest(both.mine) / run.ANSWERS).read_text()), both.start, job)
    assert status(found, "team", WHITLOCK) in ("not checked", "only the check has it")


HE_IS_WAIVED = (
    f"2026-12-29,waive,PNH,{WINTERBOURNE},Emeric Winterbourne,Herons waived him.,https://www.nba.com/pnh/news/x"
)


@pytest.mark.parametrize("caught_up", [False, True])
@pytest.mark.parametrize("log_day", [None, "2026-12-29", "2026-12-30"])
def test_a_right_move_that_a_person_added_is_not_called_wrong(both, log_day, caught_up):
    """The Herons waived Winterbourne, and the log didn't have it. Later it does, sometimes on another day."""
    both.now = NOW.replace(hour=14)
    both.start["waivers_end.csv"] += "".join(
        f"PNH,{WINTERBOURNE},{day},{ends},{STORY}\n"
        for day, ends in (("2026-12-29", "2026-12-31"), ("2026-12-30", "2027-01-01"))
    )
    both.job(HE_IS_WAIVED)
    if log_day:
        waived = line("Waive 9", WINTERBOURNE, "emeric-winterbourne", "PNH", day=log_day)
        both.pages[LOG] = log(WAIVED, *SWAP, waived)
        if caught_up:
            both.now = NOW.replace(hour=15)
            both.job(HE_IS_WAIVED)
    both.check()
    found = both.against()
    assert found["serious"] == []
    what = "same" if log_day else "for a person"
    assert status(found, "team", WINTERBOURNE) == status(found, "trade date", WINTERBOURNE) == what
    ends = "same" if log_day == "2026-12-29" else "for a person"
    assert status(found, "waivers end", WINTERBOURNE) == ends


def test_a_move_a_person_added_excuses_nothing_else(both):
    """A signing by the Foxes, and the job has him with the Goats. The Goats' dead money is wrong too."""
    by_hand(both, f"Announced signing 2026-12-30 LKF {SALTMARSH} a Two-Way Contract")
    with (both.practice / "salaries.csv").open("a") as file:
        file.write(f"RDG,2026-27,{SALTMARSH},two-way,0,0,0,,yes,,,made up\n")
        file.write("LKF,2026-27,9001,waived,500000,0,0,,yes,,,made up\n")
    found = serious(both.compare())
    assert {("team", SALTMARSH), ("owed", "LKF")} <= {tuple(about[:2]) for about, _ in found}


@pytest.mark.parametrize("log_id", [(), ("Waive 9",)])
@pytest.mark.parametrize("log_day", ["2026-12-29", "2026-12-30"])
def test_a_move_a_person_added_is_called_that_whatever_day_the_log_has(both, log_id, log_day):
    """Also once the job has the log's own name for it. The trial counts only what the job did by itself."""
    by_hand(both, f"Announced waive 2026-12-30 PNH {WINTERBOURNE}", *log_id)
    both.pages[LOG] = log(WAIVED, *SWAP, line("Waive 9", WINTERBOURNE, "emeric-winterbourne", "PNH", day=log_day))
    both.now = NOW.replace(hour=14)
    both.check()
    (row,) = [row for row in both.against()["facts"] if row["about"] == ["move", "Waive 9"]]
    assert row["note"].startswith("a person added it")


def test_a_move_a_person_added_for_another_team_does_not_excuse_a_missed_one(both):
    by_hand(both, f"Announced waive 2026-12-30 LKF {WINTERBOURNE}")
    both.pages[LOG] = log(WAIVED, *SWAP, line("Waive 9", WINTERBOURNE, "emeric-winterbourne", "PNH", day="2026-12-29"))
    both.now = NOW.replace(hour=14)
    both.check()
    found = both.against()
    assert (["move", "Waive 9"], "only the check has it") in serious(found)


def test_a_later_waiver_does_not_excuse_a_trade_on_the_wrong_day(both):
    both.pages[LOG] = log(WAIVED, *SWAP, line("Waive 9", WHITLOCK, "abner-whitlock", "HCG", day="2026-12-31"))
    both.now = NOW.replace(hour=14)
    both.job()
    both.check()
    (path,) = [one for one in (both.practice / "moves").glob("*.json") if "Trade 5" in one.read_text()]
    other = both.practice / "moves" / "2026-12-31.json"
    moves = json.loads(path.read_text())["moves"]
    there = json.loads(other.read_text())["moves"] if other.exists() else []
    other.write_text(json.dumps({"moves": [one for one in moves if "Trade 5" in one["log"]] + there}))
    path.write_text(json.dumps({"moves": [one for one in moves if "Trade 5" not in one["log"]]}))
    assert (["move", "Trade 5"], "different") in serious(both.compare())


def test_a_day_that_does_not_exist_only_loses_that_page(world):
    world.pages[at("RDG")] = sheet("RDG", **GOATS, exceptions=[("2/29/27", "TPE (Abner Whitlock)", 1_000_000)])
    world.pages[MOVES] = PAGES[MOVES].replace('"about": []', '"about": ["text"]')
    answers = world.answers()
    assert len(answers["not_read"]) == 2 and answers["facts"]


def test_a_connection_that_breaks_off_is_a_page_not_read(monkeypatch):
    class Broken:
        def open(self, *_, **__):
            raise http.client.IncompleteRead(b"half")

    monkeypatch.setattr(fetch.urllib.request, "build_opener", lambda *_: Broken())
    with pytest.raises(fetch.Unread):
        fetch.get("https://www.hoopsrumors.com/transactions")


def test_a_run_that_was_stopped_while_it_saved_does_not_stop_the_next(world):
    path = world.check() / run.SOURCES
    path.write_text(path.read_text()[:50])
    assert world.check()


def test_a_claimed_player_on_a_minimum_deal_needs_no_exception(world, start):
    """He was on waivers already when the starting point was made."""
    row = next(csv.DictReader(start["on_waivers.csv"].splitlines()))
    start["on_waivers.csv"] = (
        start["on_waivers.csv"].replace(",4200000,", ",2449421,").replace(",no,0,,made", ",yes,0,,made")
    )
    start["exceptions.csv"] = start["exceptions.csv"].replace(
        "HCG,2026-27,bi-annual,available,5477000", "HCG,2026-27,bi-annual,used up,0"
    )
    world.pages[LOG] = log(line("AwardedOnWaivers 9", row["player_id"], "someone", "HCG", day="2026-12-27"))
    world.pages[at("HCG")] = sheet("HCG", exceptions=[("2/5/27", "TPE (Dexter Coalbrook)", 6_500_000)])
    facts = facts_of(world)
    assert facts[("team", row["player_id"])]["value"] == "HCG, regular"
    assert ("trade exception", "HCG", "Made by trading Dexter Coalbrook", "2027-02-05") not in facts


def test_dead_money_from_before_that_is_called_confirmed_is_listed(both):
    with (both.practice / "salaries.csv").open("a") as file:
        file.write("LKF,2026-27,9001,waived,500000,0,0,,yes,,,made up\n")
    both.start["salaries.csv"] += "LKF,2026-27,9001,waived,500000,0,0,,yes,Capsheets,,made up\n"
    rows = [row for row in both.compare()["facts"] if row["about"][0] == "confirmed"]
    assert [row["about"] for row in rows] == [["confirmed", "owed", "LKF", "9001", "2026-27"]]


@pytest.mark.parametrize(
    ("title", "said"),
    [
        ("Winterbourne Waived By Herons, Signs With Foxes", "waive"),
        ("Herons Sign Saltmarsh, Winterbourne Waived", "waive"),
        ("Herons Waive Recently Acquired Winterbourne", "waive"),
        ("Foxes Claim Winterbourne", "claim"),
        ("Herons Waive Winterbourne To Sign Saltmarsh", "waive"),
        ("Foxes Just Claimed Winterbourne", "claim"),
    ],
)
def test_what_a_title_says_about_one_player(title, said):
    assert said_of(title, "Emeric Winterbourne") == {said}


# A late waiver (#263). With three days on waivers it's 73 days, $1,478,508, and December 31

LATE, THIRD = 1_478_508, "2026-12-31"
THREE_MORE = "Saltmarsh spent 70 days on the roster and will be on waivers for three more."
HIS_PAGE = "https://www.hoopsrumors.com/players/montague-saltmarsh"


@pytest.fixture
def late(world):
    """The check finds it in a story on his own page. Somebody looked it up for the job."""
    world.pages[HERONS] = team_news()
    world.pages[HIS_PAGE] = rumors("Herons Waive Montague Saltmarsh", "2026-12-28", ["Montague Saltmarsh"], THREE_MORE)
    world.pages[at("PNH")] = sheet("PNH", out=(SALTMARSH,), dead=[("Montague Saltmarsh", LATE)])
    world.told_the_job = world.told_the_job.replace("2026-12-30", THIRD)
    world.now = NOW.replace(day=2)
    return world


def test_three_days_are_the_same_in_both(late):
    late.job()
    answers = {tuple(fact["about"]): fact.get("value") for fact in late.answers()["facts"]}
    assert answers[("waivers end", SALTMARSH)] == THIRD and answers[("owed", "PNH", SALTMARSH, "2026-27")] == LATE
    found = late.compare()
    assert found["serious"] == []
    for about in (("waivers end", SALTMARSH), ("owed", "PNH", SALTMARSH, "2026-27"), ("cleared", SALTMARSH)):
        assert status(found, *about) == "same"


def test_a_day_too_few_in_the_job_is_found(late):
    late.told_the_job = late.told_the_job.replace(THIRD, "2026-12-30")
    late.job()
    late.check()
    assert serious(late.compare()) == [(["waivers end", SALTMARSH], "different")]  # and its amount isn't confirmed
    late.pages[at("PNH")] = sheet("PNH", out=(SALTMARSH,), dead=[("Montague Saltmarsh", OWED)])
    late.now = NOW.replace(day=2, hour=14)
    late.plant("salaries.csv", f",waived,{OWED},0,0,,yes,our estimate,", f",waived,{OWED},0,0,,yes,,")
    late.check()
    assert (["owed", "PNH", SALTMARSH], "different") in serious(late.compare())


def test_a_day_too_few_in_the_check_is_found(late):
    """Its page has nothing about three days, and the Herons' announcement came early by mistake."""
    late.pages[HERONS] = team_news(IN_TIME)
    late.pages[HIS_PAGE] = rumors()
    late.job()
    late.check()
    assert (["waivers end", SALTMARSH], "different") in serious(late.compare())


def test_without_the_hour_the_day_is_not_checked(world):
    world.pages[HERONS] = team_news()
    world.told_the_job = ""
    world.job()
    world.check()
    found = world.compare()
    assert found["serious"] == [] and status(found, "waivers end", SALTMARSH) == "not checked"
    world.plant("free_agents.csv", ",2026-12-28,2026-12-30,", ",2026-12-28,2027-01-02,")
    assert serious(world.compare()) == [(["waivers end", SALTMARSH], "different")]


@pytest.mark.parametrize(
    ("day", "text", "days"),
    [
        ("2026-12-28", THREE_MORE, 3),
        ("2026-12-28", "Saltmarsh will spend two days on waivers.", None),
        ("2026-12-29", "Saltmarsh will spend two days on waivers.", 2),
        ("2026-12-29", "Saltmarsh has three years left. He is on waivers.", None),
        ("2026-12-29", "Winterbourne and Saltmarsh are on waivers for three days.", None),
        ("2027-01-20", THREE_MORE, None),
    ],
)
def test_what_the_check_reads_out_of_a_story(day, text, days):
    story = {"day": day, "text": text, "players": ["Montague Saltmarsh", "Emeric Winterbourne"]}
    assert hours.counted(story, {"day": "2026-12-28"}, "Montague Saltmarsh") == days


TRADED = ("Herons Acquire Two Players", "https://www.nba.com/pnh/news/trade", "2026-12-28")
LOGGED_LATE = line("Waive 7", SALTMARSH, "montague-saltmarsh", "PNH", day="2026-12-29")


@pytest.fixture
def log_late(world):
    """The Herons announced a trade on December 28 and say in it that they waived him. The log has that on the 29th. The
    job goes by the 28th."""
    world.told_the_job = ""
    world.job()
    world.pages[LOG] = log(LOGGED_LATE, *SWAP)
    world.pages[HERONS] = team_news(TRADED)
    text = "The Herons acquired two players. In a related move, the team waived Montague Saltmarsh."
    world.pages[TRADED[1]] = text_of(text)
    return world


def test_a_waiver_the_log_has_late_counts_from_the_announcement(log_late):
    """It was before 5 p.m., but with the log a day late that doesn't show that he was waived in time."""
    fact = log_late.answers(("waivers end", SALTMARSH))
    assert fact["one_of"] == ["2026-12-30", "2026-12-31"] and fact["day"] == "2026-12-28"
    log_late.pages[HERONS] = team_news()  # the story is gone, and the check knows it from the last time
    log_late.now = NOW.replace(hour=14)
    assert log_late.answers(("waivers end", SALTMARSH))["one_of"] == ["2026-12-30", "2026-12-31"]


def test_the_two_agree_on_a_waiver_the_log_has_late(log_late):
    log_late.check()
    found = log_late.compare()
    assert found["serious"] == [] and status(found, "move", "Waive 7") == "same"


def test_a_wrong_amount_is_still_found_when_the_log_is_late(log_late):
    log_late.check()
    log_late.plant("salaries.csv", "1458254", "1300000")
    (row,) = [one for one in log_late.compare()["facts"] if one["about"] == ["owed", "PNH", SALTMARSH, "2026-27"]]
    assert row["status"] != "same"


def test_without_such_a_story_an_earlier_day_in_the_job_is_wrong(log_late):
    log_late.pages[HERONS] = team_news()
    log_late.check()
    assert ("move", "Waive 7") in {tuple(about) for about, _ in serious(log_late.compare())}


def test_the_job_can_have_recorded_it_before_it_read_the_announcement(log_late):
    (path,) = (one for one in (log_late.practice / "moves").glob("*.json") if "Waive 7" in one.read_text())
    record = json.loads(path.read_text())
    mine = [one for one in record["moves"] if "Waive 7" in one["log"]]
    path.write_text(json.dumps({"moves": [one for one in record["moves"] if one not in mine]}))
    path.with_name("2026-12-29.json").write_text(json.dumps({"moves": mine}))
    log_late.check()
    found = log_late.compare()
    assert found["serious"] == [] and status(found, "move", "Waive 7") == "for a person"


@pytest.mark.parametrize(
    ("title", "text", "counts"),
    [
        ("Roster Update", "The Herons waived Montague Saltmarsh.", True),
        ("Roster Update", "Montague Saltmarsh was waived by the Herons.", True),
        ("Roster Update", "Montague Saltmarsh was waived by the Gulls this fall.", False),
        ("Roster Update", "Montague Saltmarsh, who was waived in March, scored 20.", False),
        ("Herons Waive Saltmarsh", "The Herons have waived guard Montague Saltmarsh, who signed in October.", True),
        (
            "Roster Update",
            "The team waived Ed Roe and Montague Saltmarsh, who was waived by the Gulls last year.",
            True,
        ),
        ("HERONS WAIVE MONTAGUE SALTMARSH", "He played 20 games.", True),
        ("Recap", "Montague Saltmarsh cut the lead to three.", False),
        ("Recap", "The Herons cut the deficit to five on a three by Montague Saltmarsh.", False),
        ("Recap", "The Herons released their injury report, and Montague Saltmarsh is questionable.", False),
        ("Recap", "Last season the Gulls waived Montague Saltmarsh, and the Herons signed him.", False),
        ("Recap", "The Herons signed him after the Gulls waived Montague Saltmarsh.", False),
        ("Recap", "If the Herons waive Montague Saltmarsh, they have room.", False),
        ("Recap", "The Herons plan to waive Montague Saltmarsh.", False),
        ("News", "The Herons announced they have signed Ed Roe to a deal and waived guard Montague Saltmarsh.", True),
        ("News", "The Herons acquired Abner Whitlock from the Goats and waived Montague Saltmarsh.", True),
        ("News", "The Herons have placed Montague Saltmarsh on waivers.", True),
        ("News", "The team waived A.J. Roe and Montague Saltmarsh.", True),
        ("News", "The Herons waived Dexter Coalbrook to make room for Montague Saltmarsh.", False),
        ("News", "The Herons waived Dexter Coalbrook and signed Montague Saltmarsh.", False),
        ("News", "The Herons have not waived Montague Saltmarsh.", False),
        ("News", "The Herons waived Ed Roe and recalled Montague Saltmarsh from the G League.", False),
        ("News", "The Herons waived Ed Roe, leaving Montague Saltmarsh as the only point guard.", False),
        ("Herons Waive Ed Roe, Sign Montague Saltmarsh", "He is a guard.", False),
        ("News", "The Herons have signed former Gulls guard Ed Roe and waived Montague Saltmarsh.", True),
        ("News", "The Herons signed Ed Roe, who was with the Gulls last season, and waived Montague Saltmarsh.", True),
        ("News", "Reports: Herons waive Montague Saltmarsh", False),
        ("News", "His old team waived Montague Saltmarsh.", False),
    ],
)
def test_which_story_says_that_he_was_waived_earlier(log_late, title, text, counts):
    log_late.pages[HERONS] = team_news((title, *TRADED[1:]))
    log_late.pages[TRADED[1]] = text_of(text)
    first = "2026-12-30" if counts else "2026-12-31"
    assert log_late.answers(("waivers end", SALTMARSH))["one_of"][0] == first


def test_a_story_on_the_logs_day_says_that_the_log_is_not_late(log_late):
    """Then the earlier one is about something else, or only looked like it."""
    log_late.pages[HERONS] = team_news(TRADED, ("Herons Waive Montague Saltmarsh", HERONS + "/w", "2026-12-29"))
    log_late.pages[HERONS + "/w"] = text_of("The Herons have waived Montague Saltmarsh.")
    assert log_late.answers(("waivers end", SALTMARSH))["value"] == "2026-12-31"
