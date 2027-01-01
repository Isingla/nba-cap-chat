# Signing a player to a two-way deal (#175)
Updated: 2027-01-01

- Done: `uv run cap sign Gulls Applegate two-way 1`, for one or two seasons, also inside a scenario (`src/nba_cap/two_way_deals.py`, rule L14).
- All 19 real two-way signings since opening night come out right: 15 legal and 4 likely legal (`checks/real_two_way_signings.py`).
- Our own reading, not confirmed: only a written guarantee counts toward the $90,957 to $91,000 limit (one real case), and
  L9, L13, L18 and S13 reach two-way deals. S13 says "likely".
- "Likely" for a newcomer who was waived this season, because our data doesn't say who was a second-round pick on the
  one-season offer his team had to make (CBA X 4(d)). A column for that would make most of them "legal".
- "Can't tell" for a team whose waived player was claimed by another one, because we don't know what his contract guaranteed.
- Three two-way players is now the most all year, in trades too (T15). Before, the limit wasn't checked before the season.
- Not seen: a trade before a player's last one. Next: nothing, unless that second-round column becomes a ticket.
- Out of date in STATUS.md: "`cap sign` can't sign a two-way deal yet" (Trades), and "61 to build now, 12 later" is now 62 and 11.
