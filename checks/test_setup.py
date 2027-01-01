"""Plant mistakes and confirm the hooks and checks catch them. Runs on temporary folders only."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "checks"), str(ROOT / ".claude" / "hooks")]

import credits  # noqa: E402
import footer  # noqa: E402
import leaks  # noqa: E402
import leaks_everywhere  # noqa: E402
import passed  # noqa: E402
import run  # noqa: E402
import run_tests  # noqa: E402
import status  # noqa: E402

try:
    from guard import blocked  # noqa: E402
except ImportError:  # Ishaan has lifted the git block
    blocked = None

GOOD_STATUS = "Updated: 2026-12-26\n**Current step: 1**\n" + "\n".join(status.SECTIONS) + "\n"
GOOD_NOTE = "# Two-way seasons (#123)\nUpdated: 2026-12-27\n\n- Done: the rule is in.\n"


class TempProject(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root)
        self.write("STATUS.md", GOOD_STATUS)
        self.write("CLAUDE.md", "@STATUS.md\n")

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path


@unittest.skipIf(blocked is None, "the git block has been lifted")
class GuardTest(unittest.TestCase):
    def test_blocks_changes(self):
        for command in [
            "git commit -m 'x'",
            'git commit -m "a \\"quoted\\" word" && git push --force',
            "git -C ../nba-trade-analyzer checkout main",
            "cd src && git add .",
            "ls\ngit stash",
            "FOO=1 git push",
            'bash -c "git reset --hard"',
            "bash <<'E'\ngit push\nE",
            "cat > a.md <<'E'\nhello\nE\ngit push",
            "echo $(git tag v1)",
            "if true; then git merge x; fi",
            "/usr/bin/git init",
            "git branch new-thing",
            "gh repo create nba-cap-chat --public",
            "gh pr merge 4",
            "echo it's; git push",
        ]:
            with self.subTest(command):
                self.assertIsNotNone(blocked(command))

    def test_allows_reading(self):
        for command in [
            "git status --short",
            "git log --oneline -20",
            "git diff HEAD",
            "git branch",
            "git branch --show-current",
            "git stash list",
            "git remote -v",
            "gh pr view 4",
            "echo 'git commit is for Ishaan'",
            "grep -rn 'git push' docs",
            "cat > notes.md <<'E'\ngit push\nit's fine\nE",
            "python3 checks/run.py",
        ]:
            with self.subTest(command):
                self.assertIsNone(blocked(command))

    def test_hook_exit_code(self):
        for command, code in [("git push", 2), ("git status", 0)]:
            event = json.dumps({"tool_input": {"command": command}})
            hook = ROOT / ".claude" / "hooks" / "guard.py"
            done = subprocess.run([sys.executable, hook], input=event, capture_output=True, text=True)
            self.assertEqual(done.returncode, code)


class LeaksTest(TempProject):
    def test_catches_planted_leaks(self):
        self.write(".private-words", "oldemployer\nother-firm\n@third.example\n")
        # Built from pieces so this file doesn't trip the check itself.
        for name, text in {
            "a.py": "key = 'sk-" + "ant-" + "x" * 30 + "'",
            "b.md": "see /Use" + "rs/someone/notes",
            "c.md": "from OldEmployer's site",
            "d.env.example": "postgres" + "://me:hunter2@host/db",
            "epm_2027.json": "{}",
            "e.md": "see old_oldemployer_2",
            "f.md": "we asked Other\nFirm about it",
            "g.md": "class OtherFirm:",
            "h.md": "write to me@third.example",
        }.items():
            with self.subTest(name):
                path = self.write(name, text)
                found = leaks.find_leaks(self.root)
                self.assertTrue(found)
                self.assertTrue(all(line.startswith(name) for line in found), found)
                self.assertNotIn("hunter2", " ".join(found))
                path.unlink()

    def test_ignores_files_that_stay_private(self):
        self.write(".env", "KEY='sk-" + "ant-" + "x" * 30 + "'")
        self.write("data/epm_2027.json", "{}")
        self.assertEqual(leaks.find_leaks(self.root), [])


class LeaksEverywhereTest(TempProject):
    def setUp(self):
        super().setUp()
        self.git("init", "-q")

    def git(self, *args):
        who = ["-c", "user.name=Someone", "-c", "user.email=someone@example.com"]
        subprocess.run(["git", *who, *args], cwd=self.root, check=True, capture_output=True)

    def found(self):
        found = leaks_everywhere.search(leaks_everywhere.git_texts(self.root), ["oldemployer"])
        return {(name, kind) for name, kind, _ in found}

    def test_finds_what_todays_files_no_longer_show(self):
        self.write("a.md", "from OldEmployer's site")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Add a note")
        self.assertEqual(self.found(), {("private word", "file version")})
        self.git("rm", "-q", "a.md")
        self.git("commit", "-q", "-m", "Remove it")
        self.assertEqual(leaks.find_leaks(self.root), [])
        self.assertEqual(self.found(), {("private word", "file version")})

    def test_finds_it_in_messages_and_names(self):
        self.write("notes/oldemployer.md", "nothing here")
        self.write("epm_2027.csv", "1")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Copy it from oldemployer")
        self.git("branch", "oldemployer-copy")
        places = {("private word", k) for k in ("file name", "commit message", "branch or tag name")}
        self.assertEqual(self.found(), places | {("paid EPM data file", "file name")})

    def test_reads_github_text_old_titles_and_earlier_edits(self):
        def item(n, **more):
            return {"node_id": f"n{n}", "html_url": f"link{n}", "url": f"link{n}", "body": None} | more

        answers = {
            "issues?": [item(1, number=1, title="t", pull_request={})],
            "issues/comments": [item(2, body="old")],
            "pulls/comments": [item(3)],
            "comments": [],
            "pulls/1/reviews": [item(4, body="looks fine")],
            "issues/events": [{"event": "renamed", "issue": item(1), "rename": {"from": "oldemployer plan"}}],
            "activity": [{"ref": "refs/heads/oldemployer-plan"}],
            "pulls?": [{"head": {"ref": "fix"}, "base": {"ref": "main"}}],
            "labels": [item(5, name="bug", description="oldemployer")],
            "milestones": [],
            "releases": [],
        }
        edits = {"totalCount": 1, "nodes": [{"diff": "said OldEmployer before"}]}
        nodes = [{"id": f"n{n}", "userContentEdits": edits if n == 2 else None} for n in (1, 2, 3, 4)]

        def reply(*args):
            if "graphql" not in args:
                runs = [{"workflow_runs": [{"html_url": "run1", "display_title": "Ask oldemployer"}]}]
                about = {"description": "A site", "homepage": None, "topics": []}
                return json.dumps(runs if "runs" in args[-1] else about).encode()
            return json.dumps({"data": {"nodes": nodes}}).encode()

        def api(path):
            return next(v for k, v in answers.items() if path.startswith(k))

        with (
            mock.patch.object(leaks_everywhere, "api", api),
            mock.patch.object(leaks_everywhere, "run", reply),
        ):
            texts = leaks_everywhere.github_texts()
            found = {kind for _, kind, _ in leaks_everywhere.search(texts, ["oldemployer"])}
            self.assertEqual(found, {"old title", "label", "earlier edit", "run title", "branch or tag name"})
            self.assertIn(("review", "link4", "\nlooks fine"), texts)
            edits["totalCount"] = 2
            with self.assertRaises(RuntimeError):
                leaks_everywhere.github_texts()

    def test_places_never_show_the_word(self):
        found = leaks_everywhere.search(
            [("file name", "notes/oldemployer.md", "notes/oldemployer.md")], ["oldemployer"]
        )
        self.assertEqual(found, [("private word", "file name", "notes/[...].md")])
        found = leaks_everywhere.search(
            [("file name", "oldemployer/epm_1.csv", "oldemployer/epm_1.csv")], ["oldemployer"]
        )
        self.assertEqual({place for _, _, place in found}, {"[...]/epm_1.csv"})

    def test_reads_branches_that_were_deleted(self):
        self.git("commit", "-q", "--allow-empty", "-m", "Start")
        self.git("checkout", "-q", "-b", "gone")
        self.git("commit", "-q", "--allow-empty", "-m", "Ask oldemployer")
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.root, capture_output=True, text=True).stdout.strip()
        self.git("checkout", "-q", "-")
        self.git("branch", "-q", "-D", "gone")
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")
        self.assertEqual(self.found(), set())
        real = leaks_everywhere.run

        def run(*args, **more):
            return real(*(str(self.root) if str(a).startswith("https://github.com/") else a for a in args), **more)

        activity = [{"activity_type": "branch_deletion", "before": sha}]
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(leaks_everywhere, "run", run),
            mock.patch.object(leaks_everywhere, "api", return_value=activity),
        ):
            texts = leaks_everywhere.git_texts(leaks_everywhere.copy_repo(Path(folder)))
        self.assertEqual([k for _, k, _ in leaks_everywhere.search(texts, ["oldemployer"])], ["commit message"])

    def test_stops_when_something_cant_be_read(self):
        with self.assertRaises(subprocess.CalledProcessError):
            leaks_everywhere.run("git", "show", "nothing-here", cwd=self.root)

    def test_fails_when_something_is_found(self):
        texts = [("comment", "link", "from oldemployer")]
        with (
            mock.patch.object(leaks_everywhere, "private_words", return_value=["oldemployer"]),
            mock.patch.object(leaks_everywhere, "copy_repo"),
            mock.patch.object(leaks_everywhere, "git_texts", return_value=[]),
            mock.patch.object(leaks_everywhere, "github_texts", return_value=texts),
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            self.assertEqual(leaks_everywhere.main(), 1)
        self.assertNotIn("oldemployer", out.getvalue())

    def test_says_not_checked_without_the_list(self):
        out = io.StringIO()
        with mock.patch.object(leaks_everywhere, "private_words", return_value=[]), contextlib.redirect_stdout(out):
            self.assertEqual(leaks_everywhere.main(), 2)
        self.assertIn("NOT CHECKED", out.getvalue())


class CreditsTest(TempProject):
    def commit(self, message="Add a rule", name="Someone", email="someone@example.com") -> list[str]:
        """Add one commit and return what the check says about it."""
        who = ["-c", f"user.name={name}", "-c", f"user.email={email}"]
        subprocess.run(["git", *who, "commit", "-q", "--allow-empty", "-m", message], cwd=self.root, check=True)
        return credits.find_credits(self.root, "HEAD~1..HEAD")

    def setUp(self):
        super().setUp()
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        who = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", *who, "commit", "-qm", "x", "--allow-empty"], cwd=self.root, check=True)

    def test_catches_credits(self):
        self.assertTrue(self.commit(name="Claude"))
        self.assertTrue(self.commit(email="noreply@anthropic.com"))
        self.assertTrue(self.commit("Add a rule\n\nCo-authored-by: Claude <noreply@anthropic.com>"))
        self.assertTrue(self.commit("Add a rule\n\nGenerated with Claude Code"))

    def test_allows_normal_commits_and_file_names(self):
        self.assertEqual(self.commit(), [])
        self.assertEqual(self.commit("Shorten CLAUDE.md and .claude/rules/skills.md"), [])

    def test_fails_when_history_is_missing(self):
        self.commit()
        clone = self.root / "clone"
        subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{self.root}", clone], check=True)
        self.assertTrue(credits.find_credits(clone))


class FooterTest(unittest.TestCase):
    LINE = "_Generated by [Claude Code](https://claude.ai/code)_"

    def test_removes_the_line_and_keeps_the_rest(self):
        text = "## What changes\n- One thing\n\n---\n\nMore"
        for end in [
            f"\n\n---\n{self.LINE}",
            f"\r\n\r\n---\r\n{self.LINE}\r\n",
            f"\n\n---\n{self.LINE}\n\n---\n{self.LINE}\n",
            "\n\n---\n_Generated by [Claude Code](https://claude.ai/code/session_0abc)_",
            "\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)",
        ]:
            with self.subTest(end):
                self.assertEqual(footer.without_footer(text + end), text)
        self.assertEqual(footer.without_footer(self.LINE), "")

    def test_only_touches_the_owners_posts(self):
        def post(url, login, body):
            return {"url": url, "user": login and {"login": login}, "body": body}

        text = f"Hi\n\n---\n{self.LINE}"
        posts = [post("a", "me", text), post("b", "you", text), post("c", "me", None), post("d", None, text)]
        self.assertEqual(footer.fixes([*posts, post("e", "me", "Hi")], "me"), [("a", "Hi")])

    def test_leaves_other_text_alone(self):
        for text in ["", "Plain\n", "A\n\n---\n", f"{self.LINE}\n\nWritten after it", f"We delete `{self.LINE}`"]:
            with self.subTest(text):
                self.assertEqual(footer.without_footer(text), text)


class StatusTest(TempProject):
    def test_good_file_passes(self):
        self.assertEqual(status.problems(self.root), [])

    def test_catches_broken_files(self):
        for name, text in {
            "missing section": GOOD_STATUS.replace("## Next", ""),
            "no step": GOOD_STATUS.replace("Current step", "Step"),
            "bad date": GOOD_STATUS.replace("2026-12-26", "2026-13-99"),
            "too long": GOOD_STATUS + "x\n" * 100,
        }.items():
            with self.subTest(name):
                self.write("STATUS.md", text)
                self.assertTrue(status.problems(self.root))

    def test_catches_claude_md_not_loading_it(self):
        self.write("CLAUDE.md", "Read STATUS.md\n")
        self.assertTrue(status.problems(self.root))

    def test_two_tickets_can_each_add_a_note(self):
        self.write(".claude/rules/status/123-two-way.md", GOOD_NOTE)
        self.write(".claude/rules/status/111-claims.md", GOOD_NOTE)
        self.assertEqual(status.problems(self.root), [])

    def test_catches_notes_a_new_session_would_miss_or_misread(self):
        for name, text in {
            "123-two-way.md": GOOD_NOTE.replace("Updated", "Written"),
            "124-bad-date.md": GOOD_NOTE.replace("2026-12-27", "2026-13-99"),
            "125-too-long.md": GOOD_NOTE + "x\n" * status.MAX_NOTE_LINES,
            "126-only-for-some-files.md": '---\npaths: ["src/**"]\n---\n' + GOOD_NOTE,
            "127-not-markdown.txt": GOOD_NOTE,
            "129-in-the-future.md": GOOD_NOTE.replace("2026-12-27", "2099-01-01"),
            "128-second-step.md": GOOD_NOTE + "**Current step: 4**\n",
        }.items():
            with self.subTest(name):
                path = self.write(f".claude/rules/status/{name}", text)
                found = status.problems(self.root)
                self.assertEqual(len(found), 1, found)
                self.assertIn(name, found[0])
                path.unlink()

    def test_notes_have_to_be_folded_in_before_they_pile_up(self):
        for number in range(status.MAX_NOTES):
            self.write(f".claude/rules/status/{number}.md", GOOD_NOTE)
        self.assertEqual(status.problems(self.root), [])
        self.write(".claude/rules/status/one-more.md", GOOD_NOTE)
        self.assertEqual(len(status.problems(self.root)), 1)


class RunTest(TempProject):
    def judge(self, step_now=1, quick=False, **check):
        base = {"id": "x", "step": 3, "what": "", "starts_with": ["src/*"], "commands": []}
        return run.judge({**base, **check}, step_now, self.root, quick)[0]

    def test_waits_until_work_starts(self):
        self.assertEqual(self.judge(), "WAIT")

    def test_fails_when_work_starts_without_a_check(self):
        self.write("src/engine.py", "")
        self.assertEqual(self.judge(), "FAIL")

    def test_fails_when_step_is_finished_without_a_check(self):
        self.assertEqual(self.judge(step_now=4), "FAIL")
        self.assertEqual(self.judge(step_now=4, commands=[["true"]]), "FAIL")

    def test_runs_commands(self):
        self.write("src/engine.py", "")
        self.assertEqual(self.judge(commands=[["true"]]), "PASS")
        self.assertEqual(self.judge(commands=[["true"], ["false"]]), "FAIL")
        self.assertEqual(self.judge(commands=[["no-such-program"]]), "FAIL")

    def test_shows_what_a_check_cannot_do_yet_and_blocks_finishing_the_step(self):
        self.write("src/engine.py", "")
        not_yet = [[sys.executable, "-c", "print('NOT CHECKED YET: real trades')"]]
        self.assertEqual(self.judge(step_now=3, commands=not_yet), "PASS")
        self.assertEqual(self.judge(step_now=4, commands=not_yet), "FAIL")
        check = {"id": "x", "step": 3, "what": "", "starts_with": [], "commands": not_yet}
        self.write("checks/checks.json", json.dumps({"checks": [check]}))
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(run.main(self.root), 0)
        self.assertIn("NOT CHECKED YET: real trades", output.getvalue())

    def test_a_check_that_needs_the_private_data_never_says_passed(self):
        def prints(*lines):
            return [[sys.executable, "-c", f"print({chr(10).join(lines)!r})"]]

        away = "NOT RUN HERE: real teams"
        self.assertEqual(self.judge(starts_with=[], commands=prints(away)), "NOT RUN HERE")
        self.assertEqual(self.judge(starts_with=[], step_now=4, commands=prints(away)), "NOT RUN HERE")
        self.assertEqual(self.judge(starts_with=[], commands=prints(away, "2 teams match")), "PASS")
        self.assertEqual(self.judge(starts_with=[], commands=[*prints(away), ["false"]]), "FAIL")
        # uv talks on the side when it sets itself up, as it does on GitHub.
        noisy = [[sys.executable, "-c", f"import sys; print({away!r}); print('Installed 7 packages', file=sys.stderr)"]]
        self.assertEqual(self.judge(starts_with=[], commands=noisy), "NOT RUN HERE")
        check = {"id": "data", "step": 3, "what": "", "starts_with": [], "commands": prints(away)}
        self.write("checks/checks.json", json.dumps({"checks": [check]}))
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(run.main(self.root), 0)
        self.assertIn("NOT RUN HERE  data", output.getvalue())
        self.assertNotIn("PASS", output.getvalue())

    def test_checks_run_side_by_side_and_a_failure_still_counts(self):
        def waits_for(mine, other):  # passes only if both checks are running at once
            code = (
                "import pathlib, time\n"
                f"pathlib.Path({mine!r}).touch()\n"
                "end = time.time() + 20\n"
                f"while not pathlib.Path({other!r}).exists():\n"
                "    assert time.time() < end\n"
                "    time.sleep(0.01)\n"
            )
            return [[sys.executable, "-c", code]]

        commands = {"first": waits_for("a", "b"), "second": waits_for("b", "a"), "third": [["false"]]}
        checks = [{"id": i, "step": 1, "what": "", "starts_with": [], "commands": c} for i, c in commands.items()]
        self.write("checks/checks.json", json.dumps({"checks": checks}))
        with contextlib.redirect_stdout(io.StringIO()) as output, mock.patch("os.cpu_count", return_value=2):
            self.assertEqual(run.main(self.root), 1)
        results = [line.split()[:2] for line in output.getvalue().splitlines() if "(step 1)" in line]
        self.assertEqual(results, [["PASS", "first"], ["PASS", "second"], ["FAIL", "third"]])

    def test_quick_skips_slow_checks(self):
        self.write("src/engine.py", "")
        self.assertEqual(self.judge(quick=True, slow=True, commands=[["false"]]), "SKIP")

    def test_shows_what_needs_a_person(self):
        check = {
            "id": "x",
            "step": 1,
            "what": "",
            "starts_with": [],
            "commands": [[sys.executable, "-c", "print('NEEDS PERSON: two sources disagree')"]],
        }
        self.write("checks/checks.json", json.dumps({"checks": [check]}))
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(run.main(self.root), 0)
        self.assertIn("NEEDS PERSON: two sources disagree", output.getvalue())


class PassedBeforeTest(TempProject):
    """A check marked "remember" isn't run twice on the same files. Each one here writes a line when it really runs."""

    def setUp(self):
        super().setUp()
        self.data, self.memory, self.log = (Path(tempfile.mkdtemp()).resolve() for _ in range(3))
        for folder in (self.data, self.memory, self.log):
            self.addCleanup(shutil.rmtree, folder)
        for folder in (self.root, self.data):
            subprocess.run(["git", "init", "-q"], cwd=folder, check=True)
        (self.data / "salaries.csv").write_text("1")
        self.write("src/engine.py", "1")
        self.settings = {"NBA_CAP_DATA": str(self.data), "XDG_CACHE_HOME": str(self.memory)}
        self.set_checks("slow")

    def set_checks(self, *remembered, then="true"):
        def check(id_, **more):
            log = f"echo {id_} >> {self.log}/ran"
            return {"id": id_, "step": 1, "what": "", "starts_with": [], "commands": [["sh", "-c", log]], **more}

        last = {**check("last"), "commands": [["sh", "-c", then]]}
        checks = [check("quick"), *(check(id_, remember=True) for id_ in remembered), last]
        self.write("checks/checks.json", json.dumps({"checks": checks}))

    def ran(self, *args, **settings) -> list[str]:
        """Which checks really ran, in one run of everything."""
        (self.log / "ran").unlink(missing_ok=True)
        env = {k: v for k, v in os.environ.items() if k not in ("CI", "NBA_CAP_DATA")} | self.settings | settings
        with contextlib.redirect_stdout(io.StringIO()) as output, mock.patch.dict(os.environ, env, clear=True):
            self.code = run.main(self.root, *args)
        self.output = output.getvalue()
        return sorted((self.log / "ran").read_text().split())

    def test_the_same_files_run_only_the_quick_checks_again(self):
        self.assertEqual(self.ran(), ["quick", "slow"])
        self.assertEqual(self.ran(), ["quick"])
        self.assertEqual(self.code, 0)
        self.assertIn("PASS  slow", self.output)
        self.assertIn("already passed on these files", self.output)

    def test_any_change_in_either_repo_runs_them_again(self):
        self.ran()
        changes = {
            "a change nobody committed": lambda: self.write("src/engine.py", "2"),
            "a new file": lambda: self.write("src/more.py", ""),
            "a file gone": lambda: (self.root / "src/more.py").unlink(),
            "a change in the data": lambda: (self.data / "salaries.csv").write_text("2"),
            "a new file in the data": lambda: (self.data / "cash.csv").write_text(""),
            "a moved line between two files": lambda: (self.write("src/a", "x"), self.write("src/b", "")),
            "the same line in the other one": lambda: (self.write("src/a", ""), self.write("src/b", "x")),
        }
        for name, change in changes.items():
            with self.subTest(name):
                change()
                self.assertEqual(self.ran(), ["quick", "slow"])
                self.assertEqual(self.ran(), ["quick"])

    def test_a_new_day_or_python_or_other_data_runs_them_again(self):
        self.ran()
        with mock.patch.object(passed, "today", return_value="2099-01-01"):
            self.assertEqual(self.ran(), ["quick", "slow"])
        self.ran()
        with mock.patch.object(sys, "version", "3.99"):
            self.assertEqual(self.ran(), ["quick", "slow"])
        self.ran()
        self.assertEqual(self.ran(NBA_CAP_DATA=""), ["quick", "slow"])
        self.ran()
        self.assertEqual(self.ran(PYTEST_ADDOPTS="-x"), ["quick", "slow"])

    def test_another_python_or_package_in_uvs_own_folder_runs_them_again(self):
        self.write(".gitignore", ".venv/\n")
        self.ran()
        for change in (
            lambda: self.write(".venv/pyvenv.cfg", "version_info = 3.12.1"),
            lambda: self.write(".venv/pyvenv.cfg", "version_info = 3.13.1"),
            lambda: self.write(".venv/lib/python3.13/site-packages/pytest-9.0.0.dist-info/METADATA", ""),
        ):
            change()
            self.assertEqual(self.ran(), ["quick", "slow"])
            self.assertEqual(self.ran(), ["quick"])

    def test_a_file_only_this_computer_ignores_still_counts(self):
        (self.root / ".git/info/exclude").write_text("scratch.py\n")
        self.ran()
        self.write("src/scratch.py", "")
        self.assertEqual(self.ran(), ["quick", "slow"])

    def test_a_failed_run_is_never_remembered(self):
        self.set_checks("slow", then="false")
        self.assertEqual(self.ran(), ["quick", "slow"])
        self.assertEqual(self.code, 1)
        self.assertEqual(self.ran(), ["quick", "slow"])

    def test_a_failed_run_clears_an_earlier_pass(self):
        flaky = self.log / "broken"
        self.set_checks("slow", then=f"test ! -e {flaky}")
        for fresh in (True, False):
            with self.subTest(fresh=fresh):
                self.ran()
                flaky.write_text("")
                self.ran(False, fresh)
                self.assertEqual(self.code, 1)
                flaky.unlink()
                self.assertEqual(self.ran(), ["quick", "slow"])

    def test_a_stopped_run_clears_an_earlier_pass(self):
        self.ran()
        with mock.patch.object(run, "judge", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.ran(False, True)
        self.assertEqual(self.ran(), ["quick", "slow"])

    def test_a_file_changed_and_put_back_during_a_run_is_not_remembered(self):
        engine = self.root / "src/engine.py"
        self.set_checks("slow", then=f"echo 2 > {engine}; printf 1 > {engine}")
        self.ran()
        self.assertEqual(engine.read_text(), "1")
        self.assertEqual(self.ran(), ["quick", "slow"])

    def test_files_that_change_during_a_run_are_not_remembered(self):
        self.set_checks("slow", then=f"date +%N >> {self.root}/src/engine.py")
        self.ran()
        self.assertEqual(self.ran(), ["quick", "slow"])

    def test_github_and_a_fresh_run_always_run_everything(self):
        self.ran()
        self.assertEqual(self.ran(CI="true"), ["quick", "slow"])
        self.ran()
        self.assertEqual(self.ran(False, True), ["quick", "slow"])

    def test_data_that_git_does_not_track_is_never_remembered(self):
        shutil.rmtree(self.data / ".git")
        self.ran()
        self.assertEqual(self.ran(), ["quick", "slow"])

    def test_a_broken_memory_runs_everything(self):
        self.ran()
        for path in self.memory.rglob("*.json"):
            path.write_text("{")
        self.assertEqual(self.ran(), ["quick", "slow"])


class TestGroupsTest(TempProject):
    def test_every_test_file_is_in_exactly_one_group(self):
        for name in ["test_a.py", "b_test.py", "deeper/test_c.py", "oddly_named.py", "conftest.py", "__init__.py"]:
            self.write(f"tests/{name}", "")
        names = [p.relative_to(self.root / "tests").as_posix() for g in run_tests.groups(self.root) for p in g]
        self.assertEqual(sorted(names), ["b_test.py", "deeper/test_c.py", "oddly_named.py", "test_a.py"])

    def test_every_group_is_run_by_exactly_one_check(self):
        checks = json.loads((ROOT / "checks" / "checks.json").read_text())["checks"]
        commands = [command for check in checks for command in check["commands"]]
        run_by = [command[-1] for command in commands if "checks/run_tests.py" in command]
        self.assertEqual(sorted(run_by), [str(n + 1) for n in range(run_tests.GROUPS)])

    def test_a_planted_mistake_in_any_group_fails_it(self):
        for number in range(run_tests.GROUPS):
            self.write(f"tests/test_{number}.py", "def test_right():\n    assert True\n")
        with contextlib.redirect_stdout(io.StringIO()):
            results = [run_tests.main(self.root, n + 1) for n in range(run_tests.GROUPS)]
        self.assertEqual(results, [0] * run_tests.GROUPS)
        for number, group in enumerate(run_tests.groups(self.root)):
            with self.subTest(number + 1), contextlib.redirect_stdout(io.StringIO()):
                group[0].write_text("def test_wrong():\n    assert False\n")
                self.assertNotEqual(run_tests.main(self.root, number + 1), 0)


class StopHookTest(TempProject):
    def setUp(self):
        super().setUp()
        for name in ["files.py", "passed.py", "private.py", "run.py", "status.py"]:
            self.write(f"checks/{name}", (ROOT / "checks" / name).read_text())
        check = {"id": "x", "step": 1, "what": "", "starts_with": [], "commands": [["test", "!", "-e", "broken"]]}
        self.write("checks/checks.json", json.dumps({"checks": [check]}))
        self.session = str(uuid.uuid4())
        memo = Path(tempfile.gettempdir()) / f"cap-chat-stop-{self.session}.json"
        self.addCleanup(memo.unlink, missing_ok=True)

    def stop(self, active=False) -> subprocess.CompletedProcess:
        event = json.dumps({"session_id": self.session, "stop_hook_active": active})
        return subprocess.run(
            [sys.executable, ROOT / ".claude" / "hooks" / "stop_check.py"],
            input=event,
            capture_output=True,
            text=True,
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)},
        )

    def test_blocks_while_a_check_fails_but_never_loops(self):
        self.assertEqual(self.stop().returncode, 0)
        self.write("broken", "")
        self.assertEqual(self.stop().returncode, 2)
        self.assertEqual(self.stop(active=True).returncode, 0)
        (self.root / "broken").unlink()
        self.assertEqual(self.stop().returncode, 0)

    def test_reminds_once_when_status_falls_behind(self):
        an_hour_ago = time.time() - 3600
        os.utime(self.root / "STATUS.md", (an_hour_ago, an_hour_ago))
        first = self.stop()
        self.assertEqual(first.returncode, 2)
        self.assertIn("status note", first.stderr)
        self.assertEqual(self.stop().returncode, 0)

    def test_a_status_note_counts_as_keeping_up(self):
        an_hour_ago = time.time() - 3600
        os.utime(self.root / "STATUS.md", (an_hour_ago, an_hour_ago))
        self.write(".claude/rules/status/123-two-way.md", GOOD_NOTE)
        self.assertEqual(self.stop().returncode, 0)


@unittest.skipUnless((ROOT / ".claude" / "allow-git.py").exists(), "already used")
class AllowGitTest(TempProject):
    def test_lifts_only_the_git_block(self):
        shutil.copytree(ROOT / ".claude", self.root / ".claude")
        self.write(
            ".claude/settings.local.json",
            json.dumps({"permissions": {"deny": ["Bash(git push:*)", "Edit(//old/**)"]}}),
        )
        subprocess.run([sys.executable, self.root / ".claude" / "allow-git.py"], check=True, capture_output=True)
        shared = json.loads((self.root / ".claude" / "settings.json").read_text())
        local = json.loads((self.root / ".claude" / "settings.local.json").read_text())
        self.assertEqual(shared["permissions"]["deny"], ["Read(./.env)", "Read(./.env.local)"])
        self.assertEqual(sorted(shared["hooks"]), ["PostToolUse", "Stop"])
        self.assertEqual(local["permissions"]["deny"], ["Edit(//old/**)"])
        self.assertFalse((self.root / ".claude" / "hooks" / "guard.py").exists())


class PushHookTest(TempProject):
    def test_failing_checks_stop_a_push(self):
        remote = self.root / "remote.git"
        clone = self.root / "clone"

        def git(*args) -> int:
            who = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=.githooks"]
            return subprocess.run(["git", *who, *args], cwd=clone, capture_output=True).returncode

        subprocess.run(["git", "init", "-q", "--bare", remote], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", clone], check=True)
        (clone / ".githooks").mkdir()
        shutil.copy(ROOT / ".githooks" / "pre-push", clone / ".githooks" / "pre-push")
        script = self.write("clone/checks/run.py", "raise SystemExit(1)")
        self.assertEqual(git("add", "."), 0)
        self.assertEqual(git("commit", "-qm", "x"), 0)
        self.assertNotEqual(git("push", "-q", str(remote), "main"), 0)
        script.write_text("raise SystemExit(0)")
        self.assertEqual(git("push", "-q", str(remote), "main"), 0)


class SetupTest(unittest.TestCase):
    def test_every_hook_in_settings_exists(self):
        settings = json.loads((ROOT / ".claude" / "settings.json").read_text())
        for groups in settings["hooks"].values():
            for hook in (h for group in groups for h in group["hooks"]):
                script = hook["command"].split("$CLAUDE_PROJECT_DIR/")[1].strip('"')
                self.assertTrue((ROOT / script).exists(), script)


if __name__ == "__main__":
    unittest.main()
