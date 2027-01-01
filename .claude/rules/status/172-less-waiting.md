# Less waiting on checks and pull requests (#172)
Updated: 2026-12-31

- Done: each piece of work writes a note in this folder instead of editing STATUS.md, which was in about 80 of 90 conflicts.
- Done: in `nba-cap-data`, a pull request is checked with the open pull request here that has the same branch name, and
  with `main` if there is none. So a data half can be green first. The half here still merges first.
- Done: tests run in four groups side by side (`checks/run_tests.py`), and a slow check that passed isn't run again on the
  same files that day (`checks/passed.py`). A new check that reads only the two repos' files can say `remember` too.
- Done: the data repo's checks take about half the computing, because most scripts share one search for linked picks.
- Waits on Ishaan: turning on "Allow auto-merge" in this repo's settings.
