# Counting a new rookie extension the right way for each team (#85)
Updated: 2027-01-01

- Done: until July 1 a player with a new extension of his rookie deal counts for this season's pay when he is sent, and for the average of this
  season and the extension when he arrives (`src/nba_cap/rookie_extensions.py`, rule L12). Totals use his real pay. `uv run cap trade Foxes 9039 Goats 9054`.
- All seven real players match Hoops Rumors' list (`checks/real_rookie_extensions.py`), the only one we found. The CBA's text and a blind second answer agree.
- Four have a trade bonus in the extension, so their new team's answer is "likely". That it comes to $0 is our untested reading (Ishaan's choice, 2026-12-30).
- For the other three only one source has "no trade bonus", so "legal" is "likely legal" and names it. `0, only` and the source in the data say so (2027-01-01).
  "Not legal" stays firm, because a bonus only adds. A player known to have none gets a firm answer.
- Not settled: how much of a saved exception is left after he goes into it. The answer shows the lower amount, and a scenario's table says "not sure".
- The format change is `rookie-extensions`, a new file. The daily update adds a row and asks a person about a maximum deal or a trade bonus.
- Next: #91, which changes the same trade code.
- Out of date in STATUS.md: "61 to build now, 12 later" is now 63 and 10.
