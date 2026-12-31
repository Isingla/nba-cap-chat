# Less waiting on checks and pull requests (#172)
Updated: 2026-12-31

- Done: each piece of work writes a note in this folder instead of editing STATUS.md, which was in about 80 of 90 conflicts.
- Done: in `nba-cap-data`, a pull request is checked with the open pull request here that has the same branch name, and
  with `main` if there is none. So a data half can be green first. The half here still merges first.
- Next: the second half of #172. Tests in four groups side by side, no second run of slow checks on the same files, and
  fewer GitHub minutes for the data repo.
- Waits on Ishaan: turning on "Allow auto-merge" in this repo's settings.
