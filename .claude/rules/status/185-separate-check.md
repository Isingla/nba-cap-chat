# Checking each daily move separately (#185)
Updated: 2027-01-01

- Done: `src/nba_cap/separate_check/` reads the sites itself, works each move out without the daily job's code, saves its answers
  with the time and only then compares them. What it does and doesn't look at is in `docs/DATA-FORMAT.md`, "The separate check".
- On this season's 76 real moves since opening night 160 facts are the same as our data and none is different. 21 can't be
  checked, 11 of them what a new deal pays. `python3 separate_check.py season` in the private repo runs that, and fails on
  anything that isn't explained.
- Live on 2026-12-31, next to the daily job on the new Davis trade: 12 the same, none different.
- Not independent: both read the same log and the same Capsheets pages, so a mistake there is in both.
- It doesn't look at picks, holds or trade dates, and the trial report has to say so. A hard cap always goes to a person.
- Next: the trial (#59) runs it each morning and keeps the answers. Amounts from stories are #187.
- Out of date in STATUS.md: nothing.
