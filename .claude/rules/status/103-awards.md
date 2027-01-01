# A higher maximum for players with awards (#103)
Updated: 2027-01-01

- Done: after four years in the league, or eight or nine, All-NBA teams, MVP and Defensive Player of the Year can raise a
  player's maximum on his own team (`src/nba_cap/awards.py`, rule S9). The answer names the awards, or says what's missing.
- Done: `awards.csv` and `team_changes.csv`, by the named format change `awards`. The 51 real awards since 2023-24 are the
  same on NBA.com and a second site. **Add the new ones each year before July 1.**
- Done: a deal above the usual maximum after eight or nine years can't be traded for a year (rule T12), also in a scenario.
- `checks/real_awards.py`: Jalen Duren's maximum with the Pistons last October comes out as the $287 million that was
  reported. No unsigned player has such an award today, so no other real answer changes yet.
- Not confirmed: a four-year player who sat out a season is "can't tell" if he has an award but not enough of them. Two more
  readings of ours are in the list of open questions.
- Ty Lawson's years stay open: he signed late in 2017-18 and isn't on either list of players for the games after it.
- Next: #198, which waited for this.
- Out of date in STATUS.md: nothing.
