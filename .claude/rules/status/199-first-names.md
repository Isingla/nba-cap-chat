# Players Hoops Rumors calls by another first name (#199)
Updated: 2027-01-01

- Done: a line by hand in `player_links.csv` says which Hoops Rumors page is a player's, such as `ron-holland` for Ronald Holland II. The daily
  job reads only that page and looks for the site's own name for him, so a story there can clear him from waivers, and one about a relative can't (`docs/DATA-FORMAT.md`).
- Done: when a page isn't there or is about someone else, the report says what to add, with the player's number.
- The three we know of are in the private repo: Ron Holland, Chris Cenac Jr. and KJ Martin. On the real site on 2027-01-01 each opened his own
  page, and KJ Martin didn't get his father's.
- Not covered: the separate check (#185) still goes by the log's name, so for these three it can't see that waivers were cleared.
- Next: nothing. #59 no longer waits for this.
- Out of date in STATUS.md: nothing. In the note on #186, Ron Holland isn't "not fixed" any more.
