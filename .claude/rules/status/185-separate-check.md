# Checking each daily move separately (#185)
Updated: 2027-01-01

- Done: `src/nba_cap/separate_check/` reads the sites itself, works each move out without the daily job's code, saves its answers
  with the time and only then compares them. What it does and doesn't look at is in `docs/DATA-FORMAT.md`, "The separate check".
- On this season's 76 real moves since opening night nothing is different from our data. 191 facts are the same, and 76 of those
  only say that the move is in both. `python3 separate_check.py season` in the private repo fails on anything it can't explain.
- Live on 2026-12-31 next to the daily job, with the new Davis trade: nothing different.
- Three fresh reviews planted about 120 mistakes. The ones that got past it are tests now.
- Not independent: both read the same log and the same Capsheets pages, so a mistake there is in both.
- For the trial's report (#59): a wrong amount that the job still calls "being checked" isn't serious here, and picks, holds and trade
  dates aren't checked. Run the check on the same day as the job, or nothing is compared.
- Next: #59 runs it each morning and keeps the answers. Amounts from stories are #187.
