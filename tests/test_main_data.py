"""Real moves go from the practice copy to the main data with a yes. Real git repos in a temporary folder, the made-up
league, and the private repo's scripts in small."""

import json
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from conftest import LEAGUE

from nba_cap import main_data, save
from nba_cap.main_moves import compare, moves_of, put_in
from nba_cap.records import read

RECORDS = read(Path(__file__).resolve().parent.parent / "made-up-records")
WAIVER, TRADE = (json.loads(RECORDS[day])["moves"] for day in ("2026-12-27", "2026-12-29"))
OWNER = {"name": "Isingla", "email": "owner@example.com", "saves_to": "practice"}
LOG, NEWS = "https://log.example/moves", "https://news.example/story"
# build_league.py in small: the starting point is in start/, and the league files are beside it.
BUILD = """
import pathlib, sys
from nba_cap import data, records
here = pathlib.Path(__file__).parent
start = {path.name: path.read_text() for path in (here / "start").iterdir()}
start["games.csv"] = (here / "games.csv").read_text()
try:
    files = records.build(start, records.read(here / "moves"))
except data.BadData as error:
    sys.exit("\\n".join(["Nothing was written. Fix these first:", *error.problems]))
if "--check" in sys.argv:
    sys.exit(any((here / name).read_text() != text for name, text in files.items()))
for name, text in files.items():
    (here / name).write_text(text)
"""
CHECK = """
import pathlib, subprocess, sys
here = pathlib.Path(__file__).parent
bad = (here / "broken").exists() or subprocess.run([sys.executable, "build_league.py", "--check"], cwd=here).returncode
print("FAIL contracts check.py\\na raise is odd" if bad else "PASS contracts")
sys.exit(bool(bad))
"""
GAMES = "day,home,away,winner,source\n2026-12-25,HCG,RDG,HCG,made up\n{}2026-12-{},none,none,none,made up\n"
OLD_GAMES, NEW_GAMES = GAMES.format("", 25), GAMES.format("2026-12-26,LKF,PNH,PNH,made up\n", 26)


def git(where, *args):
    me = ("-c", "user.name=Me", "-c", "user.email=me@example.com")
    return subprocess.run(["git", *me, *args], cwd=where, check=True, capture_output=True, text=True).stdout.strip()


def fact(file, state="confirmed", **changes):
    return {"file": file, "state": state, "sources": [LOG, NEWS], "checked": "2026-12-31"} | changes


def guarantee(what="Jules Fairweather's pay for 2026-27 is now guaranteed", to="yes", **more):
    """A move of the daily job's own, without a name in the log."""
    change = {"player_id": "9006", "season": "2026-27", "team": "HCG"}
    row = next(r for r in (LEAGUE / "salaries.csv").read_text().splitlines() if r.startswith("HCG,2026-27,9006,"))
    return {
        "what": what,
        "official": [LOG],
        "facts": [
            fact("salaries.csv", change=change, **{"from": {"guaranteed": row.split(",")[8]}}, to={"guaranteed": to})
        ],
    } | more


class Asked:
    """The requests. A pull request closes by itself when nothing is left in it."""

    def __init__(self, saved):
        self.saved, self.open, self.texts = saved, False, []

    def link(self, repo):
        return "https://github.example/pull/1" if self.open else None

    def ask(self, repo, title, text):
        self.open = True
        self.texts.append(text)
        return self.link(repo)


class Repo:
    def __init__(self, tmp_path):
        self.saved, self.other, self.repo = (tmp_path / name for name in ("saved.git", "other", "repo"))
        git(tmp_path, "init", "-q", "--bare", "-b", "main", str(self.saved))
        git(tmp_path, "init", "-q", "-b", "main", str(self.other))
        git(self.other, "remote", "add", "origin", str(self.saved))
        shutil.copytree(LEAGUE, self.other / "start")
        shutil.copytree(LEAGUE, self.other, dirs_exist_ok=True)
        files = {"daily.json": json.dumps(OWNER), "build_league.py": BUILD, "check.py": CHECK}
        files |= {"moves/2026-12-26.json": '{"moves": []}', "practice/moves/2026-12-26.json": '{"moves": []}'}
        files |= {"games.csv": OLD_GAMES, "practice/games.csv": OLD_GAMES, ".gitignore": "__pycache__/\n"}
        self.edit(files)
        git(tmp_path, "clone", "-q", str(self.saved), "repo")
        self.asked = Asked(self.saved)

    def edit(self, files):
        """Someone saves something on main. None takes a file away."""
        if git(self.saved, "for-each-ref"):
            git(self.other, "pull", "-q", "origin", "main")
        for name, text in files.items():
            (self.other / name).parent.mkdir(parents=True, exist_ok=True)
            (self.other / name).unlink() if text is None else (self.other / name).write_text(text)
        git(self.other, "add", "-A")
        git(self.other, "commit", "-qm", "By hand")
        git(self.other, "push", "-q", "origin", "HEAD:main")

    def by_hand(self, day, moves):
        """A person changes a record in the main data and builds."""
        git(self.other, "pull", "-q", "origin", "main")
        (self.other / "moves" / f"{day}.json").write_text(json.dumps({"moves": moves}))
        subprocess.run([save.sys.executable, "build_league.py"], cwd=self.other, check=True)
        self.edit({})

    def daily(self, day, moves=None, log=True, **report):
        """The daily update ran on this morning, and this is what its practice copy has for some days."""
        report = {"needs_owner": [], "announcements": [], "ahead_of_the_log": [], "failed": []} | report
        run = f"practice/saved-days/{day}/062300"
        files = {
            f"{run}/report.json": json.dumps(report),
            f"{run}/evidence.json": json.dumps({"log": {"lines": []} if log else None}),
        }
        files |= {f"practice/moves/{on}.json": json.dumps({"moves": some}) for on, some in (moves or {}).items()}
        self.edit(files)

    def offer(self, day):
        said, self.well = main_data.offer(
            self.repo, datetime.fromisoformat(f"{day}T12:00:00").replace(tzinfo=UTC), self.asked
        )
        return said

    def yes(self):
        said, self.well = main_data.approve(self.repo, git(self.saved, "rev-parse", "main-data"), self.asked)
        if self.well:
            self.asked.open = False
        return said

    def main(self, name, branch="main"):
        return git(self.saved, "show", f"{branch}:{name}")

    def whats(self, day, branch="main"):
        return [move["what"] for move in json.loads(self.main(f"moves/{day}.json", branch))["moves"]]


@pytest.fixture
def data(tmp_path, monkeypatch):
    # the small scripts run on their own, so they need to find the code
    monkeypatch.setenv("PYTHONPATH", str(Path(main_data.__file__).parents[1]), prepend=os.pathsep)
    return Repo(tmp_path)


def test_new_moves_are_one_request_in_plain_words(data):
    data.daily("2026-12-30", {"2026-12-27": WAIVER, "2026-12-29": TRADE})
    before = git(data.saved, "rev-parse", "main")
    said = data.offer("2026-12-30")
    assert data.well and "https://github.example/pull/1" in said
    assert f"December 27: {WAIVER[0]['what']}" in said
    assert "December 29: The Goats traded Cormac Quillfeather to the Gulls" in said
    assert "The Gulls are locked under the first apron (rule T3)" in said
    assert "The Gulls' 2027 second-round pick goes to the Goats" in said
    assert "Still being checked: The Gulls' exception: $3,662,262. Made by trading Dexter Coalbrook" in said
    assert "https://news.example/quillfeather-trade" in said
    assert "The data's date goes from December 26 to December 29." in said
    assert git(data.saved, "rev-parse", "main") == before  # nothing without a yes
    assert len(data.asked.texts) == 1 and data.whats("2026-12-29", "main-data") == [TRADE[0]["what"]]


def test_a_yes_puts_them_in_the_main_data(data):
    data.daily("2026-12-30", {"2026-12-27": WAIVER, "2026-12-29": TRADE})
    data.offer("2026-12-30")
    assert "is in the main data, and its checks pass" in data.yes() and data.well
    assert json.loads(data.main("league.json"))["as_of"] == "2026-12-29"
    assert "HCG,2027,2,RDG," in data.main("picks.csv")
    assert data.offer("2026-12-30") is None  # and nothing is left to say
    assert data.yes() == "Nothing changed. Nothing waits for a yes" and not data.well
    data.asked.open = True
    assert data.yes() == "Nothing changed. It's in the main data already" and not data.well


def test_a_yes_to_an_older_request_changes_nothing(data):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    old = git(data.saved, "rev-parse", "main-data")
    data.daily("2026-12-30", {"2026-12-29": TRADE})
    data.offer("2026-12-30")
    before = git(data.saved, "rev-parse", "main")
    said, well = main_data.approve(data.repo, old, data.asked)
    assert not well and "Look at the newest request first" in said
    assert not main_data.approve(data.repo, "", data.asked)[1]
    assert git(data.saved, "rev-parse", "main") == before


def test_checks_that_fail_stop_the_request_and_the_yes(data):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    data.edit({"broken": ""})
    before = git(data.saved, "rev-parse", "main")
    assert "A check failed: contracts check.py. a raise is odd" in data.yes() and not data.well
    said = data.offer("2026-12-28")
    assert "Nothing was offered, and nothing changed. A check failed" in said and not data.well
    assert git(data.saved, "rev-parse", "main") == before and len(data.asked.texts) == 1


def test_a_quiet_day_moves_the_date_forward(data):
    data.daily("2026-12-30")
    said = data.offer("2026-12-30")
    assert "No new moves. The data's date goes from December 26 to December 29." in said
    assert json.loads(data.main("league.json"))["as_of"] == "2026-12-26"
    data.yes()
    assert json.loads(data.main("league.json"))["as_of"] == "2026-12-29" and data.whats("2026-12-29") == []


def test_an_open_request_gets_the_next_days_moves_too(data):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    data.daily("2026-12-30", {"2026-12-29": TRADE})
    said = data.offer("2026-12-30")
    assert WAIVER[0]["what"] in said and TRADE[0]["what"] in said
    assert (
        git(data.saved, "log", "--format=%an %s", "main..main-data")
        == "Isingla Real moves for the main data, 2026-12-30"
    )


def test_a_better_number_replaces_what_was_approved(data):
    data.daily("2026-12-30", {"2026-12-29": TRADE})
    data.offer("2026-12-30")
    data.yes()
    better = json.loads(json.dumps(TRADE))
    row = next(f for f in better[0]["facts"] if f["file"] == "exceptions.csv" and "change" in f)
    row["to"], row["state"] = {"amount": 3_662_262 - 1000}, "confirmed"
    row["from"] = {"amount": 6_500_000}
    row["sources"] = [LOG, NEWS]
    data.daily("2026-12-31", {"2026-12-29": better})
    said = data.offer("2026-12-31")
    assert "  - The Gulls' exception: $3,661,262. Made by trading Dexter Coalbrook" in said
    assert "No longer: The Gulls' exception: $3,662,262" in said and "locked under" not in said
    data.yes()
    assert "HCG,2026-27,trade,available,3661262," in data.main("exceptions.csv")


def test_what_a_person_fixed_by_hand_stays_and_is_shown_once(data):
    data.daily("2026-12-30", {"2026-12-29": TRADE})
    data.offer("2026-12-30")
    data.yes()
    fixed = json.loads(json.dumps(TRADE))
    pick = next(f for f in fixed[0]["facts"] if f["file"] == "picks.csv")
    pick["to"] = {"owner": "PNH"}
    data.by_hand("2026-12-29", fixed)
    data.daily("2026-12-31")  # the practice copy is as it was
    assert "by hand" not in data.offer("2026-12-31")
    newer = json.loads(json.dumps(TRADE))
    newer[0]["note"] = "Looked at again"
    data.daily("2027-01-01", {"2026-12-29": newer})
    said = data.offer("2027-01-01")
    assert "Changed by hand in the main data, so it stays" in said
    assert "The Gulls' 2027 second-round pick, owner: main data PNH, practice copy RDG" in said
    data.yes()
    assert "HCG,2027,2,PNH," in data.main("picks.csv")
    data.daily("2027-01-02")
    assert "by hand" not in data.offer("2027-01-02")


def test_a_move_someone_put_in_by_hand_first_is_not_added_twice(data):
    mine = [move | {"note": "By hand"} for move in WAIVER]
    data.by_hand("2026-12-27", mine)
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    assert data.offer("2026-12-28") is None  # only the note differs
    assert json.loads(data.main("moves/2026-12-27.json"))["moves"] == mine


def test_a_move_someone_took_out_by_hand_does_not_come_back(data):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    data.yes()
    data.by_hand("2026-12-27", [])
    data.daily("2026-12-29")
    data.offer("2026-12-29")
    assert data.whats("2026-12-27", "main-data") == []
    data.daily("2026-12-30", {"2026-12-27": [WAIVER[0] | {"note": "New"}]})
    assert "A person took it out of the main data" in data.offer("2026-12-30")
    assert data.whats("2026-12-27", "main-data") == []


def test_a_move_that_was_undone_in_the_practice_copy_is_offered_as_gone(data):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    data.yes()
    data.daily("2026-12-29", {"2026-12-27": []})
    assert "The practice copy doesn't have it any more" in data.offer("2026-12-29")
    data.yes()
    assert data.whats("2026-12-27") == [] and data.main("salaries.csv") == (LEAGUE / "salaries.csv").read_text().strip()


def test_a_move_that_does_not_fit_stays_out_and_the_rest_goes_on(data):
    other = guarantee("The same player's pay changed by hand", to="no")
    data.by_hand("2026-12-26", [other | {"log": ["Hand 1"]}])
    wrong = guarantee(to="partly, $1,000,000")
    data.daily("2026-12-30", {"2026-12-27": [wrong], "2026-12-29": TRADE})
    said = data.offer("2026-12-30")
    assert data.well and "It doesn't fit what is there" in said and "from doesn't match salaries.csv" in said
    assert data.whats("2026-12-29", "main-data") == [TRADE[0]["what"]]
    data.yes()
    data.daily("2026-12-31")
    assert "It doesn't fit what is there" in data.offer("2026-12-31")  # it isn't forgotten


def test_what_the_daily_update_asks_a_person_comes_along(data):
    asks = {"to_check": ["Trade 3, 2026-12-29: If any cash moved", "Waive 8, 2026-12-20: An old one"]}
    data.edit({"practice/told.json": json.dumps({"said": asks})})
    data.daily(
        "2026-12-30",
        {"2026-12-27": WAIVER, "2026-12-29": TRADE},
        needs_owner=["Signing 9, 2026-12-29: The Foxes signed him to a substitute deal"],
        ahead_of_the_log=["A site has dead money for him", "A site has dead money for Jocelin Brambleton"],
    )
    said = data.offer("2026-12-30")
    assert "If any cash moved" in said and "An old one" not in said
    assert (
        "The data's date goes" in said  # the trade is newer than the signing that is missing
        and "Signing 9, 2026-12-29: The Foxes signed him" in said
        and "Not in the NBA's log: A site has dead money for him" in said
        and "for Jocelin" not in said
    )


def test_a_day_without_a_run_is_said_and_the_date_stays(data):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    data.yes()
    said = data.offer("2026-12-30")
    assert "No run of the daily update was saved today. The last one is from 2026-12-28" in said
    assert "pull/1" not in said and json.loads(data.main("league.json"))["as_of"] == "2026-12-27"


def test_a_run_that_had_a_problem_is_said_and_does_not_move_the_date(data):
    data.daily("2026-12-30", log=False)
    said = data.offer("2026-12-30")
    assert "The daily update's run of December 30 had a problem. The NBA's log wasn't read" in said
    data.daily("2026-12-31", failed=["Trade 3: it broke"])
    said = data.offer("2026-12-31")
    assert "Trade 3: it broke" in said and "date goes" not in said


def test_game_results_come_along_unless_someone_changed_them(data):
    data.edit({"practice/games.csv": NEW_GAMES})
    data.daily("2026-12-27")
    assert "Game results that are new or corrected: 1." in data.offer("2026-12-27")
    data.yes()
    assert data.main("games.csv") == NEW_GAMES.strip()
    mine = NEW_GAMES.replace("PNH,PNH", "PNH,LKF")
    data.edit({"games.csv": mine})
    data.daily("2026-12-28")
    data.offer("2026-12-28")
    assert data.main("games.csv", "main-data") == mine.strip()
    more = NEW_GAMES.replace("2026-12-26,none", "2026-12-27,RDG,HCG,RDG,made up\n2026-12-27,none")
    data.edit({"practice/games.csv": more})
    data.daily("2026-12-29")
    said = data.offer("2026-12-29")
    assert "new or corrected: 1." in said and "stay as they are in the main data" in said and "differs: 1." in said
    assert data.main("games.csv", "main-data") == more.replace("PNH,PNH", "PNH,LKF").strip()


def test_a_request_someone_added_to_is_not_written_over(data):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    git(data.other, "fetch", "-q", "origin", "main-data")
    git(data.other, "checkout", "-q", "FETCH_HEAD")
    (data.other / "fix.txt").write_text("a fix")
    git(data.other, "add", "-A")
    git(data.other, "commit", "-qm", "A fix")
    git(data.other, "push", "-q", "origin", "HEAD:main-data")
    git(data.other, "checkout", "-q", "main")
    data.daily("2026-12-29")
    assert "Someone added to the open request by hand" in data.offer("2026-12-29") and not data.well
    assert data.main("fix.txt", "main-data") == "a fix"
    data.yes()
    assert data.main("fix.txt") == "a fix"


def test_saving_by_itself_turns_this_off(data):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    data.edit({"daily.json": json.dumps(OWNER | {"saves_to": "real"})})
    before = git(data.saved, "for-each-ref")
    assert "Close this old request: https://github.example/pull/1" in data.offer("2026-12-28")
    assert "the daily update brings its moves in itself" in data.yes() and not data.well
    data.asked.open = False
    assert data.offer("2026-12-28") is None and git(data.saved, "for-each-ref") == before


def test_something_saved_during_a_yes_is_kept(data, monkeypatch):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    check = save._check

    def meanwhile(copy):
        check(copy)
        monkeypatch.setattr(save, "_check", check)
        data.edit({"note.txt": "new"})

    monkeypatch.setattr(save, "_check", meanwhile)
    data.yes()
    assert (
        data.well and data.main("note.txt") == "new" and data.whats("2026-12-27") == [move["what"] for move in WAIVER]
    )


def test_a_claim_replaces_the_waiver_it_covers():
    """One move in the practice copy can have the names of two that were approved."""
    waived, claimed = (
        {"what": w, "official": [LOG], "facts": [], "log": ids} for w, ids in (("a", ["W 1"]), ("b", ["W 1", "C 2"]))
    )
    main = moves_of({"2026-12-27": json.dumps({"moves": [waived]})})
    first = compare({}, main, {})
    practice = {"2026-12-27": [], "2026-12-28": [claimed]}
    found = compare(main, practice, first.taken)
    after, left = put_in(main, practice, found.offered, lambda moves: "")
    assert after == practice and not left and compare(after, practice, found.taken).offered == []


def made_up(what, *log, **more):
    return {"what": what, "official": [LOG], "facts": [], "log": list(log)} | more


def test_a_claim_on_a_waiver_a_person_changed_is_named_every_day():
    waived, claimed = made_up("The Gulls waived him", "Waive 1"), made_up("The Foxes claimed him", "Waive 1", "Claim 2")
    for mine in ([waived | {"note": "By hand"}], []):  # changed, and taken out
        taken = compare({}, {"2026-12-27": [waived]}, {}).taken
        for _ in range(2):
            found = compare({"2026-12-27": mine}, {"2026-12-28": [claimed]}, taken)
            assert [change.move for change in found.owed] == [claimed] and not found.offered and not found.by_hand
            taken = found.taken
        found = compare({"2026-12-27": mine, "2026-12-28": [claimed]}, {"2026-12-28": [claimed]}, taken)
        assert not found.owed and not found.offered  # a person added it


def test_a_claim_on_a_waiver_a_person_changed_keeps_the_date(data):
    data.by_hand("2026-12-27", [WAIVER[0] | {"note": "By hand"}])
    both = {"log": [*WAIVER[0]["log"], "Claim 2"], "what": "The Foxes claimed him"}
    data.daily("2026-12-30", {"2026-12-27": [WAIVER[0] | both]})
    for day in ("2026-12-30", "2026-12-31"):
        said = data.offer(day)
        assert "The Foxes claimed him. A person changed what came before it" in said
        assert "The data's date stays at December 27 until what is missing is in." in said


def test_the_logs_name_for_an_announced_waiver_is_not_something_new():
    mine, theirs = made_up("a", "Announced waive 7"), made_up("a", "Announced waive 7", "Waive 1")
    found = compare({"2026-12-27": [mine]}, {"2026-12-27": [theirs]}, {})
    assert not found.owed and [change.move for change in found.by_hand] == [theirs]
    for ours, logs in (("claim", "AwardedOnWaivers"), ("conversion", "ContractConverted"), ("signing", "Signing")):
        mine, theirs = (made_up("a", *ids) for ids in ([f"Announced {ours} 7"], [f"Announced {ours} 7", f"{logs} 1"]))
        assert not compare({"2026-12-27": [mine]}, {"2026-12-27": [theirs]}, {}).owed


def test_only_what_does_not_fit_stays_out():
    """The second and third only fit together. The first doesn't fit at all."""
    bad, two, three = (made_up(name, name) for name in ("bad", "two", "three"))
    practice = {"2026-12-27": [bad, two, three]}

    def fits(moves):
        there = {move["what"] for every in moves.values() for move in every}
        return "no" if "bad" in there or len(there & {"two", "three"}) == 1 else ""

    after, left = put_in({}, practice, compare({}, practice, {}).offered, fits)
    assert after == {"2026-12-27": [two, three]} and [change.move for change, _ in left] == [bad]


def test_a_move_that_waits_to_be_taken_out_says_so(data):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    data.yes()
    data.daily("2026-12-30", {"2026-12-27": [guarantee(to="odd"), *WAIVER[1:]]})
    said = data.offer("2026-12-30")
    assert "doesn't have it any more, but it stays for now: what came in its place doesn't fit" in said


def test_nothing_is_taken_out_while_something_stays_out():
    gone, one, two = (made_up(name, name) for name in ("gone", "one", "two"))
    main, practice = {"2026-12-27": [gone]}, {"2026-12-27": [one, two]}
    found = compare(main, practice, compare({}, main, {}).taken)
    after, left = put_in(main, practice, found.offered, lambda moves: "" if moves == main else "no")
    assert after == main and len(left) == 3
    # one of the two that came in its place fits
    after, left = put_in(main, practice, found.offered, lambda moves: "no" if one in moves["2026-12-27"] else "")
    assert after == {"2026-12-27": [gone, two]} or after == {"2026-12-27": [two, gone]}
    assert {change.move["what"] for change, _ in left} == {"gone", "one"}


def test_one_of_many_that_does_not_fit_is_found_without_many_builds():
    many = [made_up(str(n), str(n)) for n in range(25)]
    practice, builds = {"2027-01-10": many}, []

    def fits(moves):
        builds.append(1)
        return "no" if many[7] in moves["2027-01-10"] else ""

    after, left = put_in({}, practice, compare({}, practice, {}).offered, fits)
    assert after == {"2027-01-10": many[:7] + many[8:]} and len(left) == 1 and len(builds) < 15


def test_the_date_stays_while_a_move_is_missing(data):
    data.daily("2026-12-30", needs_owner=["Signing 9, 2026-12-29: The Foxes signed him"])
    said = data.offer("2026-12-30")
    assert "Signing 9, 2026-12-29" in said and "The data's date stays at December 26" in said
    assert json.loads(data.main("league.json"))["as_of"] == "2026-12-26" and not data.asked.open


def test_a_missing_announcement_keeps_the_date_and_an_undone_move_does_not(data):
    undone = "Waive 8, 2026-12-29: The Herons waived him. It was undone on 2026-12-29, so the job leaves it out"
    told = "The Foxes announced on 2026-12-29 that they signed him, and the NBA's log doesn't have it"
    data.daily("2026-12-30", needs_owner=[undone], announcements=[told])
    assert "The data's date stays at December 26" in data.offer("2026-12-30")
    data.daily("2026-12-31", needs_owner=[undone])
    assert "goes from December 26 to December 30" in data.offer("2026-12-31")


def test_a_closed_request_cannot_be_approved_and_is_offered_again(data):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    data.asked.open = False
    assert "Nothing waits for a yes" in data.yes() and not data.well
    data.daily("2026-12-29")
    assert WAIVER[0]["what"] in data.offer("2026-12-29") and data.asked.open


def test_an_open_requests_words_change_before_its_moves(data, monkeypatch):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    old = git(data.saved, "rev-parse", "main-data")
    data.daily("2026-12-30", {"2026-12-29": TRADE})

    def fails(repo, title, text):
        raise save.Failed("GitHub couldn't be asked")

    monkeypatch.setattr(data.asked, "ask", fails)
    data.offer("2026-12-30")
    assert not data.well and git(data.saved, "rev-parse", "main-data") == old


def test_something_that_is_not_sure_any_more_is_said(data):
    data.daily("2026-12-30", {"2026-12-29": TRADE})
    data.offer("2026-12-30")
    data.yes()
    doubted = json.loads(json.dumps(TRADE))
    next(f for f in doubted[0]["facts"] if f["file"] == "hard_caps.csv")["state"] = "being checked"
    data.daily("2026-12-31", {"2026-12-29": doubted})
    said = data.offer("2026-12-31")
    assert "Still being checked: The Gulls are locked under the first apron" in said and "No longer" not in said


def test_only_new_links_are_said(data):
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    data.offer("2026-12-28")
    data.yes()
    data.daily("2026-12-29", {"2026-12-27": [WAIVER[0] | {"official": ["https://log.example/new"]}, *WAIVER[1:]]})
    said = data.offer("2026-12-29")
    assert "Only its links, days or notes are new" in said and "https://log.example/new" in said


def test_picks_nobody_knows_moved_are_counted(data):
    facts = [
        fact(
            "picks.csv",
            "being checked",
            change={"team": "HCG", "year": year, "round": 2},
            **{"from": {"unclear": ""}},
            to={"unclear": "It may have moved"},
        )
        for year in (2028, 2029)
    ]
    league = main_data.load(LEAGUE)
    assert main_data.main_words.details({"facts": facts}, league) == (
        [],
        ["2 picks. We don't know yet which ones moved"],
    )
    paid = fact("cash.csv", add={"from_team": "HCG", "to_team": "RDG", "amount": 1_000_000})
    assert main_data.main_words.details({"facts": [paid]}, league)[0] == ["The Gulls paid the Goats: $1,000,000"]


def test_a_list_of_approved_moves_that_cannot_be_read_stops_it(data):
    data.edit({"from_practice.json": "oops"})
    data.daily("2026-12-28", {"2026-12-27": WAIVER})
    assert "from_practice.json can't be read" in data.offer("2026-12-28") and not data.well


def test_a_move_keeps_its_place_among_the_days_others():
    one, two, three, mine = ({"what": w, "official": [LOG], "facts": [], "log": [w]} for w in ("1", "2", "3", "mine"))
    main, practice = {"2026-12-27": [mine, one, three]}, {"2026-12-27": [one, two, three]}
    after, _ = put_in(main, practice, compare(main, practice, {}).offered, lambda moves: "")
    assert after == {"2026-12-27": [mine, one, two, three]}


def test_github_gets_one_request_that_is_brought_up_to_date(data, tmp_path, monkeypatch):
    """gh is a made-up one that writes down what it was asked."""
    asked, answer, gh = tmp_path / "asked", tmp_path / "answer", tmp_path / "bin" / "gh"
    gh.parent.mkdir()
    gh.write_text(
        f'#!/bin/sh\necho "$@" >> "{asked}"\ncase "$2" in *state=open*) cat "{answer}";;'
        ' *) echo \'{"html_url": "https://github.example/pull/7"}\';; esac\n'
    )
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", str(gh.parent), prepend=":")
    git(data.repo, "remote", "set-url", "origin", "https://github.example/someone/data.git")
    answer.write_text("[]")
    github = main_data.GitHub()
    assert github.link(data.repo) is None and github.ask(data.repo, "Title", "Text").endswith("/pull/7")
    assert "repos/someone/data/pulls -f title=Title -f body=Text -f head=main-data -f base=main" in asked.read_text()
    answer.write_text('[{"number": 7, "html_url": "https://github.example/pull/7"}]')
    github.ask(data.repo, "Title", "More")
    assert "-X PATCH repos/someone/data/pulls/7 -f title=Title -f body=More" in asked.read_text()
    assert "state=open&head=someone:main-data" in asked.read_text()


def test_the_command(data, capsys, monkeypatch):
    monkeypatch.setattr(main_data, "GitHub", lambda: data.asked)
    monkeypatch.setattr(main_data, "offer", lambda *_: (None, True))
    assert main_data.main(data.repo, []) == 0 and capsys.readouterr().out == "NOTHING TO SAY\n"
    assert main_data.main(data.repo, ["yes", "abcdefg"]) == 1 and "Nothing waits for a yes" in capsys.readouterr().out
    assert main_data.main(data.repo, ["no"]) == 2
