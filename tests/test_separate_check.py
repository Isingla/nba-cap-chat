"""The separate check (#185) on made-up sites: its own answers, and what it finds when the daily job is wrong.

The job's side is the real job, run on the same pages. Every mistake is then planted in the job's folder.
Expected dollars are worked out by hand. Montague Saltmarsh is on a one-season minimum deal that isn't guaranteed, and
has nine years in the league. He was waived on December 28, so his days run through December 30: 72 of the season's 174.
At his own minimum that is $1,458,254 (S17, worked out in test_daily.py too). Abner Whitlock ($13,000,000) for Jasper
Fairweather ($12,000,000) leaves the Goats an exception of $1,000,000 (T3).
"""

import json
import subprocess
import sys
from datetime import UTC, datetime

import pytest
from conftest import LEAGUE

from nba_cap.collect import Ids, update
from nba_cap.data import load
from nba_cap.links import COLUMNS
from nba_cap.separate_check import compare, fetch, run, sites
from nba_cap.separate_check.exceptions import Books, Coming, after_move, most_back
from nba_cap.separate_check.gather import LOG, MOVES

FAIRWEATHER, WHITLOCK, SALTMARSH, WINTERBOURNE = "9006", "9053", "9073", "9070"
NOW = datetime(2027, 1, 1, 13, 0, tzinfo=UTC)  # four days after the moves, so his waivers have ended
NUMBERS = {"HCG": "1", "HCM": "2", "LKF": "3", "RDG": "4", "PNH": "5"}
TEAMS = {code: {"league": n, "balldontlie": f"1{n}", "news": f"{code.lower()}/news"} for code, n in NUMBERS.items()}
NAMES = {row.id: f"{row.city} {row.name}" for row in load(LEAGUE).teams.values()}
STORY = "https://www.nba.com/pnh/news/one"
OWED = 1_458_254
LEFT = "Made by trading Abner Whitlock to HCG"


def line(id_, player, slug, team, words="", day="2026-12-28", giver=None):
    kind = id_.split()[0]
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


GOATS = {"out": (WHITLOCK,), "into": (FAIRWEATHER,)}
GULLS = {"out": (FAIRWEATHER,), "into": (WHITLOCK,)}
NEW = ("12/28/27", "TPE (Abner Whitlock)", 1_000_000)
PAGES = {
    LOG: log(WAIVED, *SWAP),
    MOVES: rumors(),
    "https://www.hoopsrumors.com/players/montague-saltmarsh": rumors(),
    at("PNH"): sheet("PNH", out=(SALTMARSH,), dead=[("Montague Saltmarsh", OWED)]),
    at("RDG"): sheet("RDG", **GOATS, exceptions=[NEW]),
    at("HCG"): sheet("HCG", **GULLS),
    **{f"https://www.nba.com/{ids['news']}": team_news() for ids in TEAMS.values()},
}


@pytest.fixture
def start():
    files = {path.name: path.read_text(encoding="utf-8") for path in LEAGUE.iterdir()}
    files["games.csv"] = "day,home,away,winner,source\n"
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

        def job(self):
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
            return update(self.practice, self.now, start, {}, ",".join(COLUMNS) + "\n", years, read, ids)

        def compare(self, mine=None):
            mine = mine or run.newest(self.mine)
            return run.compare_saved(mine, start, run.job_in(self.practice), self.now)

        def plant(self, name, old, new):
            path = self.practice / name
            text = path.read_text()
            assert text.count(old) == 1, f"{old!r} is in {name} {text.count(old)} times"
            path.write_text(text.replace(old, new))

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
    assert sorted(same) == ["move"] * 2 + ["owed"] + ["team"] * 3 + ["trade exception"] + ["waivers end"]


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


@pytest.mark.parametrize("new", [f",{LEFT},1", ",Made by trading Nobody to HCG,1000000"])
def test_a_wrong_trade_exception_is_found(both, new):
    text = (both.practice / "exceptions.csv").read_text()
    (row,) = [one for one in text.splitlines() if LEFT in one]
    wrong = row.replace("1000000", "1000500") if new.endswith(",1") else row.replace("Abner Whitlock", "Nobody At All")
    both.plant("exceptions.csv", row, wrong)
    assert ("trade exception", "RDG") in {tuple(row["about"][:2]) for row in both.compare()["serious"]}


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
    both.plant("salaries.csv", f",waived,{OWED},", f",waived,{OWED},")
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
    both.check()
    found = both.compare()
    assert status(found, "pay", "LKF", "9001", "2026-27") in ("not checked", "only the check has it")
    assert status(found, "pay", "LKF", "9001", "2026-27") != "same"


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
    assert set(loaded) - mine == {"nba_cap", "nba_cap.facts"} and len(mine) == 9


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


def test_a_story_on_hoops_rumors_page_of_moves_counts_too(both):
    both.pages[MOVES] = rumors("Herons Sign Emeric Winterbourne", "2026-12-30", ["Emeric Winterbourne"]) + rumors()
    both.now = NOW.replace(hour=14)
    (story,) = both.answers()["outside_log"]
    assert (story["where"], story["players"]) == ("Hoops Rumors", [WINTERBOURNE])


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
    claimed = line("AwardOnWaivers 8", SALTMARSH, "montague-saltmarsh", "LKF", day="2026-12-30")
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
