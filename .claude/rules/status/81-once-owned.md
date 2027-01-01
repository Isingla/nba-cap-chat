# Adding protection to another team's pick (#81)
Updated: 2027-01-01

- Done: a team that once owned another team's pick outright and protected it itself can likely add protection to the part
  it kept (rule P5). One that only ever had it on terms likely can't, and where we don't know it's "can't tell".
- Done: `picks.csv` has a new column for it, `once_owned`, by the named format change `pick-once-owned`. Two separate passes
  read the trades behind all 147 open picks. A trade that's worked out changes it, so the next one in a row is judged right.
- Not confirmed: two cap guides say it in nearly the same words, probably from one league source. They only cover protection, so
  terms like "the better of two picks" are "can't tell". One real trade leans yes (Portland, February 2024).
- Protection that covers everything a team still has of a pick, so it could never arrive, is "can't tell".
- The daily update can't see a traded pick's terms, so it empties the cell and asks a person to fill it in.
- `checks/real_once_owned.py` tries it on all 284 claims real teams have to other teams' picks.
- Next: #97 and #171, which waited for this.
- Out of date in STATUS.md: "Next: #81 (protection added to a pick)".
