"""Saving a run, with real git repos in a temporary folder and a made-up job in place of the private repo's scripts."""

import json
import subprocess
from datetime import UTC, datetime, timedelta

import pytest

from nba_cap import save

OWNER = {"name": "Isingla", "email": "owner@example.com"}
NOW = datetime(2027, 1, 5, 12, 0, tzinfo=UTC)
# A made-up run_day.py. job.json says what the sources would have led to. It works where the setting says.
JOB = """
import json, pathlib, sys
here = pathlib.Path(__file__).parent
where = here / "practice" if json.loads((here / "daily.json").read_text())["saves_to"] == "practice" else here
job = json.loads(pathlib.Path(r"PLAN").read_text())
if "--undo" in sys.argv:
    (where / "moves" / f"{sys.argv[2]}.json").unlink()
    sys.exit(print("The Gulls waived him"))
if "crash" in job:
    sys.exit(job["crash"])
if job.get("move"):
    (where / "moves").mkdir(parents=True, exist_ok=True)
    (where / "moves" / f"{job['day']}.json").write_text(job["move"])
if "games" in job:
    (where / "games.csv").write_text(job["games"])
if "links" in job:
    (where / "player_links.csv").write_text(job["links"])
where.mkdir(exist_ok=True)
told = where / "told.json"
told.write_text((told.read_text() if told.is_file() else "") + job["day"])
run = where / "saved-days" / job["day"] / job.get("time", "070000")
run.mkdir(parents=True)
(run / "report.json").write_text("{}")
print(json.dumps({"news": job["news"]}))
sys.exit(job.get("code", 0))
"""
CHECK = """
import pathlib, sys
bad = [p for p in pathlib.Path(__file__).parent.rglob("moves/*.json") if "bad" in p.read_text()]
print("PASS picks\\n" + ("FAIL contracts check.py\\na raise is odd" if bad else "PASS contracts"))
sys.exit(bool(bad))
"""


def git(where, *args):
    me = ("-c", "user.name=Me", "-c", "user.email=me@example.com")
    return subprocess.run(["git", *me, *args], cwd=where, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def job(tmp_path):
    """The private repo in small: a saved version and the folder the job is started from."""

    def run(days=0, setting=None, **plan):
        if setting:
            edit({"daily.json": json.dumps(OWNER | {"saves_to": setting})})
        now = NOW + timedelta(days=days)
        plan = {"day": now.date().isoformat(), "news": []} | plan
        (tmp_path / "plan.json").write_text(json.dumps(plan))
        return save.daily(run.repo, now, ask)

    def ask(copy, title, text):
        run.asked.append((title, text))
        return "https://github.example/pull/1"

    def edit(files):
        """Someone else saves something."""
        git(other, "pull", "-q", "origin", "main")
        for name, text in files.items():
            (other / name).parent.mkdir(parents=True, exist_ok=True)
            (other / name).write_text(text)
        git(other, "add", "-A")
        git(other, "commit", "-qm", "By hand")
        git(other, "push", "-q", "origin", "HEAD:main")

    saved, other = tmp_path / "saved.git", tmp_path / "other"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(saved))
    git(tmp_path, "init", "-q", "-b", "main", str(other))
    git(other, "remote", "add", "origin", str(saved))
    (other / "daily.json").write_text(json.dumps(OWNER | {"saves_to": "practice"}))
    (other / "run_day.py").write_text(JOB.replace("PLAN", str(tmp_path / "plan.json")))
    (other / "check.py").write_text(CHECK)
    git(other, "add", "-A")
    git(other, "commit", "-qm", "Start")
    git(other, "push", "-q", "origin", "main")
    git(tmp_path, "clone", "-q", str(saved), "repo")
    run.repo, run.saved, run.asked, run.edit = tmp_path / "repo", saved, [], edit
    return run


def files(job, branch="main"):
    return git(job.saved, "ls-tree", "-r", "--name-only", branch).splitlines()


def commits(job, branch="main"):
    return git(job.saved, "log", "--format=%an %s", branch).splitlines()


MOVE = {"move": "{}", "news": [["What changed", ["The Gulls waived him"]]]}


def test_a_run_is_one_commit_and_one_message(job):
    said = job(**MOVE)
    assert said == "**Daily update, January 5, practice copy**\n\nWhat changed:\n- The Gulls waived him"
    assert commits(job) == ["Isingla Daily update 2027-01-05", "Me Start"]
    assert {"practice/moves/2027-01-05.json", "practice/saved-days/2027-01-05/070000/report.json"} < set(files(job))
    assert git(job.repo, "status", "--porcelain") == "" and git(job.repo, "worktree", "list").count("\n") == 0


def test_a_quiet_day_is_saved_and_only_the_trial_says_so(job):
    assert job().endswith("Nothing new.")
    assert job(1, "real") is None
    assert "saved-days/2027-01-06/070000/report.json" in files(job)


def test_a_failed_check_saves_nothing_and_is_named(job):
    before = commits(job)
    said = job(**MOVE | {"move": "bad"})
    assert "nothing was saved" in said and "A check failed: contracts check.py" in said and "a raise is odd" in said
    assert "The Gulls waived him" not in said and commits(job) == before


def test_a_job_that_stops_saves_nothing_and_says_so(job):
    before = commits(job)
    assert "The job stopped before it was done. no memory left" in job(crash="no memory left")
    assert commits(job) == before


def test_a_report_with_a_failure_is_still_told(job):
    said = job(code=1, news=[["What went wrong", ["The NBA's log wasn't used"]]])
    assert "The NBA's log wasn't used" in said


def test_a_change_waits_for_approval(job):
    before = commits(job)
    said = job(0, "approval", **MOVE)
    assert "Nothing is saved until you merge this: https://github.example/pull/1" in said
    assert commits(job) == ["Me By hand", *before] and "moves/2027-01-05.json" in files(job, "daily-update")
    assert job.asked[0][0] == "Daily update 2027-01-05" and "The Gulls waived him" in job.asked[0][1]
    job(1, **MOVE)  # nobody approved it, so the next run starts from the saved data again
    assert commits(job, "daily-update") == ["Isingla Daily update 2027-01-06", *commits(job)]


def test_what_a_waiting_message_said_is_remembered(job):
    job(0, "approval", **MOVE)
    job(1, **MOVE)
    assert git(job.saved, "show", "daily-update:told.json") == "2027-01-052027-01-06"
    kept = {f"saved-days/2027-01-0{day}/070000/report.json" for day in (5, 6)}
    assert kept < set(files(job, "daily-update"))


def test_a_new_player_link_is_not_saved_without_approval(job):
    job.edit({"player_links.csv": "old"})
    assert job(0, "approval", links="new") is None and job.asked == []
    assert git(job.saved, "show", "main:player_links.csv") == "old"
    job(1, links="new", **MOVE)
    assert git(job.saved, "show", "daily-update:player_links.csv") == "new"


def test_a_quiet_day_has_nothing_to_approve(job):
    assert job(0, "approval") is None
    assert job.asked == [] and commits(job)[0] == "Isingla Daily update 2027-01-05"


def test_new_game_results_have_nothing_to_approve(job):
    job.edit({"games.csv": "old"})
    assert job(0, "approval", games="new") is None and job.asked == []
    assert git(job.saved, "show", "main:games.csv") == "new"


def test_a_change_that_is_out_of_date_does_not_keep_waiting(job):
    job(0, "approval", **MOVE)
    job(1)  # the move is gone from the log, or someone put it in by hand
    assert commits(job, "daily-update") == commits(job)


@pytest.mark.parametrize("text", [json.dumps(OWNER | {"saves_to": "everywhere"}), "{}", "real"])
def test_a_setting_nobody_knows_saves_nothing(job, text):
    job.edit({"daily.json": text})
    before = commits(job)
    assert "daily.json" in job(**MOVE) and commits(job) == before


def test_undoing_a_day_leaves_the_days_around_it(job):
    for days in range(3):
        job(days, **MOVE)
    said = save.undo(job.repo, "2027-01-06", NOW)
    assert "2027-01-06 is undone" in said and "The Gulls waived him" in said
    left = [name for name in files(job) if "/moves/" in name]
    assert left == ["practice/moves/2027-01-05.json", "practice/moves/2027-01-07.json"]
    assert commits(job)[0] == "Isingla Undo 2027-01-06"
    assert "nothing was undone" in save.undo(job.repo, "2027-01-06", NOW)


def test_something_saved_during_a_run_is_kept(job, monkeypatch):
    check = save._check

    def meanwhile(copy):
        check(copy)
        monkeypatch.setattr(save, "_check", check)
        job.edit({"picks.csv": "a fix"})

    monkeypatch.setattr(save, "_check", meanwhile)
    assert "The Gulls waived him" in job(**MOVE)
    assert commits(job)[:2] == ["Isingla Daily update 2027-01-05", "Me By hand"] and "picks.csv" in files(job)


def test_a_save_that_is_refused_twice_is_said(job):
    hook = job.saved / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'no room' >&2\nexit 1\n")
    hook.chmod(0o755)
    said = job(**MOVE)
    assert "It couldn't be saved" in said and "nothing was saved" in said and commits(job) == ["Me Start"]


def test_a_missed_run_is_noticed_the_same_day(job):
    assert "There has never been one" in save.missed(job.repo, NOW)
    job()
    assert save.missed(job.repo, NOW) is None
    said = save.missed(job.repo, NOW + timedelta(days=1))  # the run on January 6 is skipped
    assert "No run of the daily update was saved today. The last one is from 2027-01-05" in said


def test_a_run_that_waits_for_approval_was_not_missed(job):
    job(0, "approval", **MOVE)
    assert save.missed(job.repo, NOW) is None


def test_the_check_for_a_missed_run_says_when_it_does_not_work(job):
    job()
    job.saved.rename(job.saved.with_name("gone"))
    assert "The check itself didn't work" in save.missed(job.repo, NOW)


def test_approval_is_asked_once_and_then_brought_up_to_date(job, tmp_path, monkeypatch):
    """gh is a made-up one that writes down what it was asked."""
    asked, answer = tmp_path / "asked", tmp_path / "answer"
    gh = tmp_path / "bin" / "gh"
    gh.parent.mkdir()
    gh.write_text(f'#!/bin/sh\necho "$@" >> "{asked}"\ncase "$2" in *state=open*) cat "{answer}";;')
    gh.write_text(gh.read_text() + ' *) echo \'{"html_url": "https://github.example/pull/7"}\';; esac\n')
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", str(gh.parent), prepend=":")
    git(job.repo, "remote", "set-url", "origin", "https://github.example/someone/data.git")
    answer.write_text("[]")
    assert save.ask_on_github(job.repo, "Title", "Text") == "https://github.example/pull/7"
    assert "repos/someone/data/pulls -f title=Title -f body=Text -f head=daily-update -f base=main" in asked.read_text()
    answer.write_text('[{"number": 7}]')
    save.ask_on_github(job.repo, "Title", "More")
    assert "-X PATCH repos/someone/data/pulls/7 -f title=Title -f body=More" in asked.read_text()


def test_the_command(job, capsys, monkeypatch):
    """What the scheduled task and GitHub see."""
    assert save.main(job.repo, ["missed"]) == 1 and "missed run" in capsys.readouterr().out
    monkeypatch.setattr(save, "today", lambda now: "2027-01-05")
    assert job(**MOVE) and save.main(job.repo, ["missed"]) == 0
    assert save.main(job.repo, ["undo", "2027-01-05"]) == 0 and "is undone" in capsys.readouterr().out
    monkeypatch.setattr(save, "daily", lambda *_: None)
    assert save.main(job.repo, []) == 0 and capsys.readouterr().out == "NOTHING TO SAY\n"
    assert save.main(job.repo, ["undo"]) == 2


def test_a_save_that_arrived_without_an_answer_is_not_done_twice(job, monkeypatch):
    real = save._git

    def lost(where, *args):
        said = real(where, *args)
        if args[0] == "push":
            raise save.Failed("the connection was lost")
        return said

    monkeypatch.setattr(save, "_git", lost)
    assert "The Gulls waived him" in job(**MOVE)
    assert commits(job) == ["Isingla Daily update 2027-01-05", "Me Start"]
