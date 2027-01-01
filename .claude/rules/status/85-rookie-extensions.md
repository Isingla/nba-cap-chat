# Counting a new rookie extension the right way for each team (#85)
Updated: 2027-01-01

- Done: until July 1 a player with a new extension of his rookie deal counts for this season's pay when he is sent, and for
  the average of this season and the extension when he arrives (`src/nba_cap/rookie_extensions.py`, rule L12). Only to see
  if he fits: every total after the trade uses his real pay. `uv run cap trade Foxes 9039 Goats 9054`.
- All seven real players match Hoops Rumors' figures, typed through the command line (`checks/real_rookie_extensions.py`).
  The list is the only one we found, so the other support is the CBA's own text and a blind second answer.
- A trade bonus in the extension makes the new team's answer "likely" and is named. That it comes to $0 is our reading, and no
  real trade has tested it (Ishaan's choice, 2026-12-30). Four of the seven have one.
- Not settled: how much of a saved exception is left after he goes into it. The answer says so and shows the lower amount.
- The format change is `rookie-extensions`, a new file. The daily update adds a row for a new extension and asks a person
  if it's a maximum deal or has a trade bonus.
- Next: #91, which changes the same trade code.
- Out of date in STATUS.md: "61 to build now, 12 later" is now 63 and 10.
