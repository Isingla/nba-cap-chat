# Checking picks, holds and trade dates separately too (#206)
Updated: 2027-01-01

- Done: the separate check works out picks, draft rights, holds, trade dates and rookie extensions without the daily job's code.
  What it does and doesn't is in `docs/DATA-FORMAT.md`, "The separate check". Which picks moved comes from Hoops Rumors' list of trades.
- Done: a right answer after a move that a person added isn't serious any more, and a wrong one is.
- On this season's 76 real moves nothing is different. 383 facts are the same, 192 more than before. All 17 picks that the list names are right.
  Tried on the summer's trades too: 69 of 75 picks right, and the other 6 have words that fit two answers.
- Fresh reviews found three more false alarms and two wrong "same" answers, all fixed with tests. Live on 2027-01-01 nothing was different.
- Planted 115 mistakes in the real data: 114 are serious. The last is a hold of a team whose holds nobody knew at the start,
  which can't be checked. How picks go together, such as "the better of two", isn't checked either: 10 real picks.
- For the trial (#59): Hoops Rumors can take days to call a trade official. Until then its picks are "not checked", so compare again later.
- Not independent: a person who fixes a pick may read the same list. It's one site, and nobody has compared it with the teams' own pages.
- Next: #59.
- Out of date in STATUS.md: nothing. The note of #185 says picks, holds and trade dates aren't checked. They are now.
