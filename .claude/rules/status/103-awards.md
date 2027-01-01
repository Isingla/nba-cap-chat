# A higher maximum for players with awards (#103)
Updated: 2027-01-01

- Done: after four years in the league, or eight or nine, All-NBA teams, MVP and Defensive Player of the Year can raise a
  player's maximum on his own team (`src/nba_cap/awards.py`, rule S9). The answer names the awards, or says what's missing.
- Done: `awards.csv` and `team_changes.csv`, by the named format change `awards`. The 51 real awards since 2023-24 are the
  same on NBA.com and a second site. **Add the new ones each year before July 1.**
- Done: a deal above the usual maximum after eight or nine years can't be traded for a year (rule T12), also in a scenario.
- `checks/real_awards.py`: Jalen Duren's maximum with the Pistons last October comes out as the $287 million that was
  reported. No unsigned player has such an award today, so no other real answer changes yet.
- Done: the daily update gives such a deal the year's wait too, or asks a person when the pay isn't known.
- Not confirmed, so "can't tell": a four-year player with no team holding his rights, and one who sat out a season and has an
  award but not enough. Both are in S9's list of what isn't confirmed.
- Ty Lawson's years stay open: he signed late in 2017-18 and isn't on either list of players for the games after it.
- Next: #198, which waited for this.
- Out of date in STATUS.md: nothing.
