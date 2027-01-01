# Who traded each free agent away this season (#139)
Updated: 2027-01-01

- Done: `free_agents.csv` has `traded_away_by`, by the named format change `free-agent-trades`. A player takes it along in a made-up
  signing, two-way deal or waiver claim, so a later trade says "not legal", "likely legal" or nothing about rule L13, as if he had been there all along.
- Done: the daily update fills it in when a player is waived or his 10-day deal ends. When he signs it's worked out again from the row we started
  with, the log and the written-down trades of draft rights. If that differs from his row, the report tells a person.
- On 2026-12-26 it's `none` for all 445 real free agents. The six who were traded since the last Finals were all waived by the team that got
  them, which ends the ban. So no real player shows a "not legal" yet: that part rests on made-up players.
- Checked: `traded_away.py` in the private repo works it out another way, and for 100 players who signed since July 1 the list of the day before says what the data says now (all `none`).
- Next: #103 and #183, which waited for this.
- Out of date in STATUS.md: nothing.
