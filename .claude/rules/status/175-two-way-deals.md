# Signing a player to a two-way deal (#175)
Updated: 2027-01-01

- Done: `uv run cap sign Gulls Applegate two-way 1`, for one or two seasons, also inside a scenario (`src/nba_cap/two_way_deals.py`, rule L14).
- All 19 real two-way signings since opening night come out right: 1 legal and 18 likely legal (`checks/real_two_way_signings.py`).
- Our own reading, not confirmed: only a written guarantee counts toward the $90,957 to $91,000 limit (one real case), and
  L9, L13, L18 and S13 reach two-way deals. S13 says "likely".
- "Likely legal" for a newcomer who was waived this season, because our data doesn't say who was a second-round pick on the
  offer his team had to make (CBA X 4(d)), and for a team that waived him from a two-way deal, because we don't know what
  that one guaranteed. Four teams have done that in season since 2023, by the league's log.
- "Likely legal" for most players waived this season: nobody printed their pay, so only a missing debt says little was guaranteed.
  The same if a team still owes him over the limit or bought him out, because our data doesn't show a team whose player was claimed.
- Three two-way players is now the most all year, in trades too (T15). Before, the limit wasn't checked before the season.
- Next: #183, a data row kept after a claim, and #184, who signed a second-round offer. Both after #174.
- Out of date in STATUS.md: "`cap sign` can't sign a two-way deal yet" (Trades), and "61 to build now, 12 later" is now 62 and 11.
