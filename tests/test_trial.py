"""The trial of the daily update (#59): its record on made-up days, and a morning with real git repos and made-up jobs.

The two weeks, the ten moves, and when a miss leads to a ticket are the ticket's own numbers."""

import json
import subprocess
from datetime import UTC, date, datetime, timedelta

import pytest

from nba_cap import save
from nba_cap.separate_check import run as checking
from nba_cap.trial import record, run, words

FIRST = "2027-01-05"
NOBODY = {"moves": [], "stories": [], "cleared": []}
NAMES = {"1": "Abner Whitlock", "2": "Jasper Fairweather", "3": "Montague Saltmarsh"}
SLUGS = {number: name.lower().replace(" ", "-") for number, name in NAMES.items()}


def on(days):
    return (date.fromisoformat(FIRST) + timedelta(days=days)).isoformat()


def move(id_, day, player="1", kind=None, team="HCG", words="Gulls waived Abner Whitlock.", where=()):
    about = {"id": id_, "day": day, "kind": kind or id_.split()[0].lower(), "words": [words]}
    return about | {"players": [player], "teams": [team], "where": ["the NBA's log", *where]}


def story(day, player="1", kinds=("waive",), team="HCG", title="Gulls Waive Abner Whitlock", link="https://x/1"):
    about = {"where": "team" if team else "Hoops Rumors", "team": team, "title": title, "link": link, "day": day}
    return about | {"sentence": "", "players": {player: list(kinds)} if player else {}, "names": []}


def fact(id_, **how):
    return {"about": ["move", id_], "name": "", "status": "same", "job": "on", "note": "", "serious": False} | how


def read_by_finder(day, player="1", kind="waive", name="Abner Whitlock", team="HCG", title="A story"):
    one = {"kind": kind, "player": player, "name": name, "day": ""}
    return {"team": team, "title": title, "published": f"{day}T18:00:00Z", "link": "https://x/f", "moves": [one]}


@pytest.fixture
def days(tmp_path):
    """Saves one made-up day after another, the way a morning does."""

    def write(name, data):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    class Days:
        data, log = tmp_path, []

        def add(
            self,
            n,
            *,
            moves=(),
            outside=(),
            finder=(),
            serious=(),
            stories=(),
            pages=None,
            unread=(),
            facts=None,
            **info,
        ):
            day, self.log = on(n), [*self.log, *moves]
            check, job = f"separate-check/{day}/070000", f"practice/saved-days/{day}/062300"
            write(f"{check}/answers.json", {"moves": self.log, "outside_log": list(outside)})
            lines = [{"player": p, "slug": slug, "kind": "x", "day": day} for p, slug in SLUGS.items()]
            write(f"{check}/sources.json", {"stories": list(stories), "log": lines})
            facts = [fact(one["id"], **(facts or {}).get(one["id"], {})) for one in self.log]
            compared = {"compared": True, "facts": facts, "counts": {"same": 3}, "serious": list(serious), "why": []}
            write(f"{check}/compared.json", compared | {"not_read": list(unread)})
            write(f"{job}/evidence.json", {"team_news": {"stories": list(finder), "elsewhere": []}})
            write(f"{job}/team-news.json", pages or {})
            about = {"attempt": 1, "day": day, "saved": True, "job": job, "check": check, "why": [], "code": "abc"}
            write(f"trial/{day}/070000.json", about | {"cleared": [], "look": [], "missed": {}, "outside": []} | info)

        def look(self, code, verdict):
            row = {
                "attempt": "1",
                "code": code,
                "verdict": verdict,
                "why": "Looked",
                "link": "https://x",
                "day": FIRST,
                "about": "",
            }
            path = tmp_path / "trial" / record.LOOKED
            had = path.read_text() if path.is_file() else ",".join(record.LOOKED_COLUMNS) + "\n"
            path.write_text(had + ",".join(row.values()) + "\n")

        def stands(self, before=NOBODY):
            return record.standing(tmp_path, record.every_run(tmp_path, 1), FIRST, before)

    return Days()


WRONG = {"about": ["team", "1"], "name": "Abner Whitlock", "job": "LKF", "check": "HCG", "note": "", "serious": True}


# When it's passed


def two_weeks(days, moves=10, length=14):
    for n in range(length):
        new = [move(f"Waive {n}", on(n))] if n < moves else []
        days.add(n, moves=new, finder=[read_by_finder(on(n))] if new else [])


def test_two_weeks_and_ten_moves_without_a_mistake_pass(days):
    two_weeks(days)
    assert days.stands().passed


@pytest.mark.parametrize(("moves", "length"), [(9, 14), (10, 13)])
def test_a_quiet_or_a_short_trial_goes_on(days, moves, length):
    two_weeks(days, moves, length)
    assert not days.stands().passed


def test_it_does_not_pass_on_a_day_that_does_not_count(days):
    """The tenth move came on a day on which the job saved nothing."""
    two_weeks(days, 9)
    days.add(14, moves=[move("Waive 99", on(14))], finder=[read_by_finder(on(14))], saved=False)
    assert not days.stands().passed
    days.add(15)
    assert days.stands().passed


NOT_YET = {"status": "only the check has it", "job": "nothing"}


@pytest.mark.parametrize("how", [NOT_YET, NOT_YET | {"job": "asked a person"}, {"note": "a person added it"}])
def test_a_move_the_job_has_not_done_is_not_one_of_the_ten(days, how):
    two_weeks(days, 9)
    days.add(13, moves=[move("Waive 99", on(13))], finder=[read_by_finder(on(13))], facts={"Waive 99": how})
    assert len(days.stands().counted) == 9 and not days.stands().passed


def test_only_a_move_the_job_has_not_read_yet_holds_up_the_ten_others(days):
    two_weeks(days)
    for how, passed in ((NOT_YET, False), (NOT_YET | {"job": "asked a person"}, True)):
        days.add(13, facts={"Waive 0": how}, moves=[move("Waive 98", on(12))] if passed else ())
        found = days.stands()
        assert bool(found.waiting) != passed and found.passed == passed


def test_moves_from_before_it_began_do_not_count(days):
    two_weeks(days)
    assert not days.stands(NOBODY | {"moves": ["Waive 0"]}).passed


def test_a_day_that_was_not_saved_or_compared_does_not_count(days):
    two_weeks(days)
    days.add(13, saved=False)
    assert len(days.stands().days) == 13


def test_what_looks_like_a_mistake_holds_it_up_until_someone_has_looked(days):
    """Also when it was gone again the next day."""
    two_weeks(days)
    days.add(3, serious=[WRONG], moves=[])
    (item,) = days.stands().open
    assert item.what == record.POSSIBLE and "the job has LKF, the check has HCG" in item.words
    assert not days.stands().passed
    days.look(item.code, "right")
    assert days.stands().passed


def test_a_mistake_is_one_even_after_two_weeks(days):
    two_weeks(days)
    days.add(3, serious=[WRONG])
    days.look(days.stands().open[0].code, "mistake")
    assert days.stands().mistakes and not days.stands().passed


def test_another_wrong_value_is_another_thing_to_look_at(days):
    days.add(0, serious=[WRONG])
    days.look(days.stands().open[0].code, "right")
    days.add(1, serious=[WRONG | {"job": "PNH"}])
    assert len(days.stands().open) == 1


def test_the_same_wrong_value_again_after_it_was_gone_is_another_thing_to_look_at(days):
    days.add(0, serious=[WRONG])
    days.look(days.stands().open[0].code, "right")
    days.add(1, serious=[WRONG])
    assert days.stands().open == []  # still the same one
    days.add(2)
    days.add(3, serious=[WRONG])
    (item,) = days.stands().open
    assert item.day == on(3) and item.now


def test_what_was_found_in_an_earlier_try_does_not_count_in_this_one(days):
    days.add(0, serious=[WRONG])
    row = {"attempt": "0", "code": days.stands().open[0].code, "verdict": "right"}
    path = days.data / "trial" / record.LOOKED
    path.write_text("attempt,code,verdict\n" + ",".join(row.values()) + "\n")
    assert len(days.stands().open) == 1


def test_it_does_not_pass_while_a_story_waits_for_the_log(days):
    """On the last day there's a story about a move that the log and the finder don't have yet."""
    two_weeks(days)
    days.add(13, outside=[story(on(13), "2", title="Gulls Waive Jasper Fairweather")])
    assert days.stands().enough and days.stands().open == [] and not days.stands().passed
    assert "It isn't passed while 1 thing can change" in words.daily(days.stands(), days.stands(), counting=True)
    days.add(14, moves=[move("Waive 99", on(13), "2")])
    assert days.stands().passed


@pytest.mark.parametrize(
    ("unread", "counts"),
    [
        (["Hoops Rumors' page of moves: it gave 500. https://x"], False),
        ([f"The {one}' news: it gave 500. https://x" for one in ("Gulls", "Goats", "Herons", "Otters")], False),
        ([f"The {one}' news: it gave 500. https://x" for one in ("Gulls", "Goats", "Herons")], True),
    ],
)
def test_a_day_on_which_the_check_read_too_little_does_not_count(days, unread, counts):
    days.add(0, unread=unread)
    assert bool(days.stands().days) == counts
    assert ("Today doesn't count" in words.daily(days.stands(), days.stands(), counting=True)) != counts


def test_a_team_page_that_cannot_be_read_for_days_goes_to_a_person(days):
    for n in range(5):
        assert days.add(n, unread=["The Gulls' news: it gave 500. https://x"]) is None
        assert len(days.stands().open) == (n == 4)
    assert days.stands().open[0].what == record.LOOK


def test_a_day_without_a_run_is_asked_about(days):
    days.add(0)
    days.add(2)
    (item,) = days.stands().open
    assert item.what == record.POSSIBLE and on(1) in item.words


def test_a_practice_day_without_a_run_is_nothing(days):
    for n in (0, 2):
        days.add(n, attempt=0)
    assert record.standing(days.data, record.every_run(days.data, 0), FIRST, NOBODY).open == []


# What the announcement finder missed


def test_what_the_finder_read_is_not_a_miss(days):
    days.add(0, moves=[move("Waive 1", FIRST)], finder=[read_by_finder(FIRST)])
    days.add(1, moves=[move("Signing 2", on(1), "2", words="Gulls signed Jasper Fairweather.")])
    days.add(2, finder=[read_by_finder(on(1), "", "conversion", "Jasper Fairweather")])  # a name it wasn't sure of
    assert days.stands().missed == []


@pytest.mark.parametrize("wrong", [{"player": "2", "name": "Jasper Fairweather"}, {"kind": "claim"}])
def test_another_player_or_kind_is_not_the_same_move(days, wrong):
    days.add(0, moves=[move("Waive 1", FIRST)], finder=[read_by_finder(FIRST, **wrong)])
    days.add(2)
    assert len(days.stands().missed) == 1


@pytest.mark.parametrize(("title", "missed"), [("Gulls Trade For Abner Whitlock Jr.", 0), ("Gulls Make a Trade", 1)])
def test_a_trade_the_finder_read_without_names_counts_if_the_story_has_one(days, title, missed):
    """Another trade of the same team on the same day isn't this one."""
    swap = move("Trade 1", FIRST, words="Gulls received Abner Whitlock from Goats.")
    days.add(0, moves=[swap], finder=[read_by_finder(FIRST, "", "trade", "", title=title)])
    days.add(2)
    assert len(days.stands().missed) == missed


def test_what_the_finder_reads_after_the_second_day_is_too_late(days):
    days.add(0, moves=[move("Waive 1", FIRST)])
    days.add(1)
    assert days.stands().missed == []  # too soon to say
    days.add(2)
    days.add(3, finder=[read_by_finder(FIRST)])
    assert len(days.stands().missed) == 1


def why(days, *kinds):
    """One missed move of each kind, all of which the log had at once."""
    moves = [move(f"Waive {n}", FIRST, str(n + 1)) for n in range(len(kinds))]
    days.add(0, moves=moves, missed={f"Waive {n}": {"why": kind, "link": "https://x"} for n, kind in enumerate(kinds)})
    days.add(2)
    return {name: one["due"] for name, one in record.tickets(days.stands()).items()}


def test_two_wordings_lead_to_a_ticket_even_if_the_log_had_them(days):
    assert why(days, record.WORDING, record.WORDING)[record.WORDING]


def test_one_miss_of_each_kind_that_the_log_had_leads_to_none(days):
    assert why(days, record.PAGES, record.WORDING, record.RUMORS) == dict.fromkeys(
        (record.PAGES, record.WORDING, record.RUMORS), False
    )


@pytest.mark.parametrize("kind", [record.PAGES, record.WORDING, record.RUMORS])
def test_one_miss_that_the_log_did_not_have_by_the_second_day_either_is_enough(days, kind):
    """It's a missed official move too, so it holds up the trial."""
    one = {"missed": {"Story https://x/1 1": {"why": kind, "link": "https://x/1"}}}
    for n in (0, 1):
        days.add(n, outside=[story(FIRST)], **one)
        assert not record.tickets(days.stands())[kind]["due"] and days.stands().open == []
    days.add(2, outside=[story(FIRST)], **one)
    assert record.tickets(days.stands())[kind]["due"]
    (item,) = days.stands().open
    assert item.what == record.POSSIBLE and "Neither the log nor the finder" in item.words


def test_a_story_that_was_no_official_move_leads_to_nothing(days):
    for n in range(3):
        days.add(n, outside=[story(FIRST)], missed={"Story https://x/1 1": {"why": record.PAGES}})
    days.look(days.stands().open[0].code, "right")
    assert days.stands().missed == [] and not record.tickets(days.stands())[record.PAGES]["due"]


def test_a_move_the_log_got_late_was_not_there_on_the_second_day(days):
    for n in range(3):
        days.add(n, outside=[story(FIRST)])
    days.add(3, moves=[move("Waive 1", FIRST)])
    (one,) = days.stands().official
    assert (one.logged, one.first_run, one.in_time) == (True, on(3), False)
    assert len(days.stands().open) == 1


def test_nobody_knows_if_the_log_was_late_when_there_was_no_run_on_the_second_day(days):
    days.add(1)
    days.add(3, moves=[move("Waive 1", FIRST)])
    (one,) = days.stands().official
    assert one.in_time is None and not [one for one in days.stands().open if "Neither" in one.words]


@pytest.mark.parametrize(
    ("reads", "missed"),
    [(read_by_finder(FIRST), "2"), (read_by_finder(FIRST, "", name="Jasper Fairweather"), "1")],
)
def test_reading_one_of_two_players_does_not_hide_the_other(days, reads, missed):
    title = "Gulls Waive Abner Whitlock, Jasper Fairweather"
    both = story(FIRST, title=title) | {"players": {"1": ["waive"], "2": ["waive"]}}
    for n in range(3):
        days.add(n, outside=[both], finder=[reads])
    (one,) = days.stands().missed
    assert one.players == {missed} and len(days.stands().open) == 1
    assert f"{NAMES[missed]}: " in days.stands().open[0].words


def test_a_story_from_just_before_the_start_is_not_forgotten(days):
    """What the log can still get isn't left out. What it couldn't get for days is from before."""
    old, new = story(on(-3), "2", link="https://x/old"), story(on(-1), "1", link="https://x/new")
    days.add(-1, outside=[old, new], attempt=0)
    before = record.already_there(record.every_run(days.data, 0)[0])
    assert before["stories"] == ["https://x/old"]
    for n in range(3):
        days.add(n, outside=[old, new])
    (item,) = days.stands(before).open
    assert "https://x/new" in item.words


def test_two_stories_about_one_move_are_one(days):
    rumor = story(on(1), team="", link="https://www.hoopsrumors.com/1", title="Gulls Waive Whitlock")
    days.add(1, outside=[story(FIRST), rumor])
    assert len(days.stands().official) == 1


def test_which_kind_of_miss_it_is(days):
    rumors = {"where": "Hoops Rumors", "players": ["1"], "day": FIRST, "title": "Trade"}
    page = [{"title": "Roster update", "link": "https://x/page", "published": f"{FIRST}T18:00:00Z"}]
    days.add(0, moves=[move("Trade 1", FIRST), move("Waive 2", FIRST)], stories=[rumors], pages={"HCG": page})
    found = days.stands()
    trade, waiver = found.official
    assert record.without_a_story(trade, found.runs[0]) == record.RUMORS
    assert record.without_a_story(waiver, found.runs[0]) == record.PAGES
    assert [one["title"] for one in record.may_be_about(waiver, found.runs[0], NAMES)] == ["Roster update"]
    told = "It was a cold day. Abner Whitlock has been waived by the Gulls. He had 12 points."
    assert record.says_it(waiver, [told], NAMES) == "Abner Whitlock has been waived by the Gulls."
    assert record.says_it(waiver, ["Abner Whitlock had 12 points."], NAMES) == ""


# Claims


def test_when_each_claim_showed_up(days):
    told = {"where": "Hoops Rumors", "players": ["1"], "day": FIRST, "title": "Gulls Claim Abner Whitlock", "link": "l"}
    days.add(0, stories=[told])
    days.add(1)
    days.add(2, moves=[move("Claim 1", FIRST, kind="claim", words="Gulls claimed Abner Whitlock")])
    (claim,) = days.stands().claims
    assert (claim["day"], claim["story"], claim["log"], claim["runs_before"]) == (FIRST, FIRST, on(2), 2)


def test_a_claim_after_he_was_called_cleared_is_a_mistake(days):
    cleared = [{"player": "1", "waived": FIRST, "what": "The Goats waived Abner Whitlock", "quiet": True}]
    days.add(4, cleared=cleared)
    assert [one["claimed"] for one in days.stands().cleared] == [""]
    claim = move("Claim 1", on(2), kind="claim", words="Gulls claimed Abner Whitlock")
    days.add(5, moves=[claim], finder=[read_by_finder(on(2), kind="claim")])
    assert any("called him cleared" in one.words and one.what == record.POSSIBLE for one in days.stands().open)
    assert days.stands(NOBODY | {"cleared": [f"1 {FIRST}"]}).cleared == []


def test_who_the_job_calls_cleared_and_by_what():
    def waived(player, sources, state="yes"):
        add = {"player_id": player, "waived": FIRST, "cleared": state}
        return {"what": "W", "facts": [{"file": "free_agents.csv", "add": add, "sources": sources}]}

    rumor = "https://www.hoopsrumors.com/players/x"
    moves = [waived("1", ["log"]), waived("2", ["log", rumor]), waived("3", ["log"]), waived("4", [], "the log")]
    log = [{"player": "3", "kind": "signing", "day": on(3)}]
    found = record.cleared_now([json.dumps({"moves": moves})], log)
    assert {one["player"]: one["quiet"] for one in found} == {"1": True, "2": False, "3": False}


# What a person looks at, and the words


def test_what_no_program_checks_goes_to_a_person(days):
    swap = move("Trade 1", FIRST, "1", words="Gulls received Abner Whitlock.")
    days.add(0, moves=[swap, move("Waive 2", FIRST, "3")], outside=[story(FIRST, None, title="Gulls sign guard")])
    now = {
        "players.csv": "player_id,name\n" + "".join(f"{one},{name}\n" for one, name in NAMES.items()),
        "let_go.csv": "team,player_id,ended\nHCG,3,2027-01-07\n",
        "departures.csv": "team,player_id,day\nHCG,2,2026-12-01\n",
        "required_offers.csv": "player_id,team\n2,none\n",
        "rookie_extensions.csv": "player_id,starts\n1,2027-28\n",
        "player_links.csv": "source,theirs,player_id,how\nHoops Rumors,monty-saltmarsh,3,by hand\n",
    }
    assert record.nameless(story(FIRST)) is False
    assert record.nameless(story(FIRST) | {"unknown": True})  # one we can name, and one we can't
    before = record.added_rows(now | {"let_go.csv": "team,player_id,ended\n"})
    (this,) = record.every_run(days.data, 1)
    found = record.to_look_at(before, now, this, [], set())
    assert [one.split(":")[0].split(" was ")[0] for one in found] == [
        "New in let_go.csv",
        "Abner Whitlock",
        "Montague Saltmarsh",
        "A story about someone we can't name",
    ]
    assert record.to_look_at(record.added_rows(now), now, this, ["Trade 1", "Waive 2"], {"https://x/1"}) == []


def test_the_message_says_how_it_came_out_and_everything_once(days):
    days.add(0, serious=[WRONG], look=["New in let_go.csv: X"])
    first = words.daily(days.stands(), record.standing(days.data, [], FIRST, NOBODY), counting=True)
    assert first.startswith("**Trial: 1 of 14 days, 0 of 10 moves**") and "3 facts are the same" in first
    assert "Could be a serious mistake: Abner Whitlock" in first and "To look at by hand: New in let_go.csv" in first
    days.add(1)
    before = record.standing(days.data, record.every_run(days.data, 1)[:1], FIRST, NOBODY)
    second = words.daily(days.stands(), before, counting=True)
    assert "1 possible mistake from earlier still has to be looked at" in second and "Abner" not in second
    assert "No serious mistake found" not in second


def test_the_report_has_each_condition_and_what_was_not_tested(days):
    two_weeks(days)
    settings = {"first_day": FIRST, "code": "abc", "earlier": [{"first_day": "2027-01-01", "over": "A wrong team"}]}
    text = words.report(days.stands(), settings)
    assert text.startswith("# The first trial of the daily update: passed")
    assert text.count("Not met, so no ticket") == 3 and "10 moves were looked at" in text
    assert "There was no claim" in text and "ended: A wrong team" in text
    assert all(one in text for one in words.NOT_TESTED)


# One morning, with real git repos

JOB = """
import json, pathlib, sys
here = pathlib.Path(__file__).parent
plan = json.loads(pathlib.Path(r"PLAN").read_text())
if plan.get("crash"):
    sys.exit("no memory left")
run = here / "practice" / "saved-days" / plan["day"] / plan["time"]
run.mkdir(parents=True)
(run / "report.json").write_text(json.dumps({"secret": "the job's answer"}))
(run / "evidence.json").write_text(json.dumps({"team_news": {"stories": [], "elsewhere": []}}))
if plan.get("outside"):
    (here / "salaries.csv").write_text("changed")
print(json.dumps({"news": [["What changed", ["The Gulls waived him"]]]}))
"""
CHECK = """
import json, pathlib, subprocess, sys
here = pathlib.Path(__file__).parent
plan = json.loads(pathlib.Path(r"PLAN").read_text())
if sys.argv[1:] == ["compare"]:
    mine = max(here.glob("separate-check/*/*/answers.json")).parent
    left = subprocess.run(["git", "status", "--porcelain"], cwd=here, capture_output=True, text=True).stdout
    found = {"compared": True, "facts": [], "counts": {"same": 3}, "serious": plan["serious"], "why": [], "left": left}
    (mine / "compared.json").write_text(json.dumps(found))
    sys.exit()
if plan.get("no_check"):
    sys.exit("the sites are down")
mine = here / "separate-check" / plan["day"] / plan["time"]
mine.mkdir(parents=True)
(mine / "sources.json").write_text(json.dumps({"stories": [], "log": []}))
sees = [str(path.relative_to(here)) for path in here.rglob("*.*") if ".git" not in path.parts]
(mine / "answers.json").write_text(json.dumps({"moves": plan["moves"], "outside_log": [], "sees": sees}))
"""


def git(where, *args):
    me = ("-c", "user.name=Me", "-c", "user.email=me@example.com")
    return subprocess.run(["git", *me, *args], cwd=where, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(checking, "version", lambda: World.code)
    saved, other = tmp_path / "saved.git", tmp_path / "other"

    class World:
        code, repo = "a1b2c3d", tmp_path / "repo"

        def morning(self, n=0, time="070000", read=None, **plan):
            plan = {"day": on(n), "time": time, "moves": [], "serious": []} | plan
            (tmp_path / "plan.json").write_text(json.dumps(plan))
            self.now = datetime.fromisoformat(f"{on(n)}T{time[:2]}:{time[2:4]}:{time[4:]}-05:00").astimezone(UTC)
            return run.morning(self.repo, self.now, None, read or (lambda url: ""))

        def edit(self, **files):
            git(other, "pull", "-q", "origin", "main")
            for name, text in files.items():
                (other / name.replace("_py", ".py").replace("_json", ".json").replace("_csv", ".csv")).write_text(text)
            git(other, "add", "-A")
            git(other, "commit", "-qm", "By hand")
            git(other, "push", "-q", "origin", "HEAD:main")

        def read(self, name):
            return json.loads(git(saved, "show", f"main:{name}"))

        def titles(self):
            return git(saved, "log", "--format=%s", "main").splitlines()

    plan = str(tmp_path / "plan.json")
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(saved))
    git(tmp_path, "init", "-q", "-b", "main", str(other))
    git(other, "remote", "add", "origin", str(saved))
    owner = {"name": "Isingla", "email": "owner@example.com", "saves_to": "practice"}
    (other / "daily.json").write_text(json.dumps(owner))
    (other / "run_day.py").write_text("import helper\n" + JOB.replace("PLAN", plan))
    (other / "helper.py").write_text("")
    (other / "unused.py").write_text("")
    (other / "separate_check.py").write_text(CHECK.replace("PLAN", plan))
    for name in ("check.py", "daily_update.py", "trial.py"):
        (other / name).write_text("")
    for name in ("practice", "moves", "trial"):
        (other / name).mkdir()
    (other / "practice" / "salaries.csv").write_text("a\n")
    (other / "practice" / "players.csv").write_text("player_id,name\n1,Abner Whitlock\n")
    (other / "moves" / "2026-12-28.json").write_text("{}")
    (other / "trial" / "note.txt").write_text("x")
    git(other, "add", "-A")
    git(other, "commit", "-qm", "Start")
    git(other, "push", "-q", "origin", "main")
    git(tmp_path, "clone", "-q", str(saved), "repo")
    World.code = "a1b2c3d"
    return World()


def test_the_check_sees_nothing_of_the_jobs_and_is_saved_before_the_two_are_compared(world):
    text, fine = world.morning()
    assert fine and text.startswith("**Daily update, January 5, practice copy**")
    assert "**Trial: a practice run, so it doesn't count yet**" in text
    world.morning(1)
    assert world.titles()[:3] == [f"Trial {on(1)}", f"Separate check {on(1)}", f"Daily update {on(1)}"]
    sees = world.read(f"separate-check/{on(1)}/070000/answers.json")["sees"]
    assert f"separate-check/{on(0)}/070000/answers.json" in sees  # its own, for the size of the log
    assert not [one for one in sees if one.startswith(("practice", "moves", "trial/")) or "compared" in one]
    assert world.read(f"separate-check/{on(1)}/070000/compared.json")["left"] == ""  # nothing was waiting to be saved
    assert git(world.repo, "worktree", "list").count("\n") == 0


def test_from_the_start_to_a_mistake_to_a_new_start(world):
    world.morning(0, moves=[move("Waive 1", on(0))])
    assert "begins on 2027-01-06" in run.start(world.repo, on(1))
    began = world.read("trial/trial.json")
    assert (began["code"], began["before"]["moves"]) == ("a1b2c3d", ["Waive 1"])
    assert {"run_day.py", "helper.py", "separate_check.py"} < set(began["scripts"]) and "unused.py" not in began[
        "scripts"
    ]
    text, _ = world.morning(1, serious=[WRONG], moves=[move("Waive 1", on(0))])
    assert "1 of 14 days, 0 of 10 moves" in text and "Could be a serious mistake" in text
    code = run.still_open(world.repo).split()[0]
    with pytest.raises(save.Failed, match="needs a link"):
        run.settle(world.repo, code, "right", "The log is wrong", "", world.now)
    assert "The trial is over" in run.settle(world.repo, code, "mistake", "He is a Gull", "", world.now)
    assert "He is a Gull" in world.read("trial/trial.json")["over"]
    world.code = type(world).code = "c3d4e5f"  # the fix
    with pytest.raises(save.Failed, match="newest practice run"):
        run.start(world.repo, on(2))
    assert "doesn't count yet" in world.morning(2)[0]
    run.start(world.repo, on(3))
    assert world.read("trial/trial.json")["attempt"] == 2
    assert "1 of 14 days" in world.morning(3)[0]
    assert "An earlier try began on 2027-01-06" in run.report(world.repo)


def test_it_does_not_start_while_something_looks_wrong(world):
    world.morning(0, serious=[WRONG])
    with pytest.raises(save.Failed, match="possible mistakes"):
        run.start(world.repo, on(1))
    run.settle(world.repo, run.still_open(world.repo).split()[0], "mistake", "He moved", "", world.now)
    with pytest.raises(save.Failed, match="possible mistakes"):  # the newest run still has it
        run.start(world.repo, on(1))
    world.morning(0, "080000")
    assert "Counting begins" in run.start(world.repo, on(1))


def test_other_code_stops_it_before_anything_runs(world):
    world.morning(0)
    run.start(world.repo, on(1))
    world.edit(unused_py="1")
    assert "1 of 14 days" in world.morning(1)[0]
    type(world).code = "fffffff"
    text, fine = world.morning(2)
    assert not fine and "It began with version a1b2c3d of the public code, and this is fffffff" in text
    type(world).code = "a1b2c3d"
    world.edit(helper_py="1")
    text, fine = world.morning(2)
    assert not fine and "These changed in the private repo since it began: helper.py" in text
    assert world.titles()[1] == "By hand" or world.titles()[0] == "By hand"
    assert f"Daily update {on(2)}" not in world.titles()


def test_a_job_or_a_check_that_fails_is_said_and_does_not_count(world):
    world.morning(0)
    run.start(world.repo, on(1))
    text, fine = world.morning(1, crash=True)
    assert not fine and "no memory left" in text and "0 of 14 days" in text and "the job saved nothing" in text
    text, fine = world.morning(2, no_check=True)
    assert not fine and "What changed:" in text and "the sites are down" in text and "0 of 14 days" in text
    assert "No run on" not in run.still_open(world.repo)


def test_the_real_data_is_not_touched(world):
    owner = {"name": "I", "email": "o@example.com", "saves_to": "real"}
    (world.repo / "daily.json").write_text(json.dumps(owner))
    text, fine = world.morning(0)
    assert not fine and "only runs on the practice copy" in text
    assert f"Daily update {on(0)}" not in world.titles()


def test_a_job_that_changed_the_real_data_is_saved_as_a_possible_mistake(world):
    world.morning(0)
    run.start(world.repo, on(1))
    said = "The job changed more than the practice copy: salaries.csv"
    assert f"Could be a serious mistake: {said}" in world.morning(1, outside=True)[0]
    assert "1 possible mistake from earlier" in world.morning(2)[0]
    assert said in run.still_open(world.repo)


def test_a_new_row_is_found_also_after_a_morning_that_was_not_saved(world, monkeypatch):
    """The job saved it in a morning whose own part broke, and a person still hears about it."""
    world.morning(0)
    row = "team,player_id,ended\nHCG,1,2027-01-07\n"
    job = JOB.replace('if plan.get("outside")', f'(here / "practice" / "let_go.csv").write_text({row!r})\nif 0')
    world.edit(run_day_py=job.replace("PLAN", str(world.repo.parent / "plan.json")))
    with monkeypatch.context() as broken:
        broken.setattr(run, "_write", lambda *_: 1 / 0)
        text, fine = world.morning(1)
    assert not fine and "What changed:" in text and "today isn't saved, so it doesn't count" in text
    assert "New in let_go.csv: Abner Whitlock" in world.morning(2)[0]
    assert "New in let_go.csv" not in world.morning(3)[0]


def test_a_row_that_a_person_added_for_both_programs_is_looked_at_too(world):
    world.morning(0)
    world.edit(waivers_end_csv="team,player_id,waived,ends,link\nHCG,1,2027-01-05,2027-01-08,https://x\n")
    text = world.morning(1)[0]
    assert "New in waivers_end.csv: Abner Whitlock. team HCG" in text
    assert "New in waivers_end.csv" not in world.morning(2)[0]


def test_a_file_that_the_last_run_did_not_look_at_yet_is_compared_with_the_day_before(world, monkeypatch):
    monkeypatch.setattr(record, "ADDED", ("let_go.csv",))
    world.morning(0)
    monkeypatch.setattr(record, "ADDED", ("let_go.csv", "waivers_end.csv"))
    world.edit(waivers_end_csv="team,player_id,waived,ends,link\nHCG,1,2027-01-05,2027-01-08,https://x\n")
    assert "New in" not in world.morning(1)[0]


def test_what_it_found_is_told_also_when_it_could_not_be_saved(world, monkeypatch):
    def fails(*_):
        raise save.Failed("GitHub is down")

    world.morning(0)
    monkeypatch.setattr(run, "_keep", fails)
    text, fine = world.morning(1, serious=[WRONG])
    assert not fine and "Could be a serious mistake: Abner Whitlock" in text and "GitHub is down" in text


def test_days_before_the_first_one_do_not_count(world):
    world.morning(0)
    for day in (on(0), on(2)):
        with pytest.raises(save.Failed, match="only begin on the day after"):
            run.start(world.repo, day)
    run.start(world.repo, on(1))
    assert "doesn't count yet" in world.morning(0, "090000", serious=[WRONG])[0]
    assert "1 of 14 days" in world.morning(1)[0]
    assert "Nothing is open" in run.still_open(world.repo)
    assert "1 days that count" in git(world.repo.parent / "saved.git", "show", "main:trial/report.md")


def test_the_sentence_the_finder_did_not_understand_is_saved(world):
    """The team's page has the story, and the finder read nothing in it."""
    world.morning(0)
    job = JOB.replace(
        'if plan.get("outside")',
        '(run / "team-news.json").write_text(json.dumps({"HCG": [{"title": "Roster update", "link": "https://x/r", '
        '"published": plan["day"] + "T18:00:00Z"}]}))\nif plan.get("outside")',
    )
    world.edit(run_day_py=job.replace("PLAN", str(world.repo.parent / "plan.json")))
    said = {"blocks": [{"text": "Abner Whitlock has been waived by the Gulls."}]}
    page = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(said)}</script>'
    world.morning(1, moves=[move("Waive 1", on(1))], read=lambda url: page)
    text, _ = world.morning(3, moves=[move("Waive 1", on(1))], read=lambda url: page)
    assert '"Roster update": "Abner Whitlock has been waived by the Gulls."' in text
    (kept,) = world.read(f"trial/{on(1)}/070000.json")["missed"].values()
    assert (kept["why"], kept["link"]) == (record.WORDING, "https://x/r")


def test_why_it_was_missed_is_not_known_while_a_page_was_not_read(days):
    def down(url):
        raise run.Unread("it gave 500")

    page = [{"title": "Roster update", "link": "https://x/page", "published": f"{FIRST}T18:00:00Z"}]
    days.add(0, moves=[move("Waive 1", FIRST)], pages={"HCG": page})
    found = days.stands()
    assert run._why_missed(found.official[0], found.runs[0], NAMES, down)["why"] == record.UNKNOWN
    empty = '<script id="__NEXT_DATA__" type="application/json">{"blocks": [{"text": "He had 12 points."}]}</script>'
    assert run._why_missed(found.official[0], found.runs[0], NAMES, lambda url: empty)["why"] == record.PAGES
    days.add(2, missed={"Waive 1": {"why": record.UNKNOWN}})
    assert "1 more missed, and why isn't known" in words.report(
        days.stands(), {"first_day": FIRST, "code": "abc", "earlier": []}
    )


def test_a_morning_without_a_comparison_is_noticed(world):
    world.morning(0)
    assert run.missed(world.repo, world.now) is None
    world.morning(1, no_check=True)
    said = run.missed(world.repo, world.now)
    assert "today doesn't count" in said and "the sites are down" in said
    world.morning(1, "080000")
    assert run.missed(world.repo, world.now) is None
    assert "No run of the daily update was saved today" in run.missed(world.repo, world.now + timedelta(days=1))


def test_which_version_of_the_code_runs(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "a").write_text("1")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "One")
    saved = git(tmp_path, "rev-parse", "HEAD")
    assert checking.version(tmp_path) == saved
    (tmp_path / "a").write_text("2")
    assert checking.version(tmp_path) == f"{saved} changed"
