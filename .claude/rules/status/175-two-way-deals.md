# Signing a player to a two-way deal (#175)
Updated: 2027-01-01

- Done: `uv run cap sign Gulls Applegate two-way 1`, for one or two seasons, also inside a scenario (`src/nba_cap/two_way_deals.py`, rule L14).
- All 19 real two-way signings since opening night come out right: 12 legal and 7 likely legal (`checks/real_two_way_signings.py`).
- Our own reading, not confirmed: only a written guarantee counts toward the $90,957 to $91,000 limit (one real case), and
  L9, L13, L18 and S13 reach two-way deals. S13 says "likely".
- "Likely legal" for a newcomer who was waived this season, because our data doesn't say who was a second-round pick on the
  offer his team had to make (CBA X 4(d)), and for a team that waived him from a two-way deal, because we don't know what
  that one guaranteed. Four teams have done that in season since 2023, by the league's log.
- Not in the data: a team whose waived player was claimed, and a trade before his last one. The answer says it can't see that.
- Three two-way players is now the most all year, in trades too (T15). Before, the limit wasn't checked before the season.
- Next: a data column for the second-round offers, and keeping a `let_go.csv` row after a claim. No ticket yet.
- Out of date in STATUS.md: "`cap sign` can't sign a two-way deal yet" (Trades), and "61 to build now, 12 later" is now 62 and 11.
