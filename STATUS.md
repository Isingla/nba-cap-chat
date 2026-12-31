# Status

The one place that says where the project is. Product decisions are in [docs/PRODUCT.md](docs/PRODUCT.md).

Updated: 2026-12-31

**Current step: 3**

**The audit of the old analyzer is done (2026-12-29).** The rules list, all 30 real teams' cap sheets and simple trades are in.

## Order of work (agreed 2026-12-26)
1. CBA rules list: every rule for trades, signings and free agency, marked build now, later or skip. **Done, in
   [rules/](rules/README.md)**
2. Data: contracts, draft picks, hard caps, signing dates. **Done for all 30 teams, in the private repo `nba-cap-data`**
3. Rules engine and command line: cap sheets, then whether a trade or signing is legal and why
4. Trade evaluation in the command line: wins, dollars and picks. No letter grades for now (2026-12-30)
5. AI chatbot, using the same code as the command line
6. Public website: chat first, team pages behind it

## Done
- Audit of the old analyzer: keep its ideas, wins formula and 2026-27 cap figures. Rebuild the data, rules and grade.
- CBA rules list, approved by Ishaan 2026-12-26 and extended 2026-12-28 to 2026-12-30: 53 to build now, 16 later, 13
  skipped. In [rules/](rules/README.md) since 2026-12-29 (#16), with links and quotes added for the 13 skipped ones. All
  82 have a blind second answer, except T15's newest part. Every quote is matched to a saved copy in the private folder's `sources/`. What isn't
  confirmed is at the top of the list, such as each team in a big trade having to deal with two others (cap sites only).
- Data for all 30 teams, checked 2026-12-26: contracts, 420 draft picks for 2027-2033, and hard caps, exceptions, trade
  dates and no-trade clauses. Contracts and hard caps were checked again 2026-12-29. It moved to the private repo
  `nba-cap-data` that day and stays out of this one until the sources' terms are cleared. As of 2026-12-28. Four match a blind check.
- Skills and workflow: [docs/WORKFLOW.md](docs/WORKFLOW.md) has the order, `.claude/rules/skills.md` has a rule for all
  38 of Matt Pocock's skills. In the cloud Claude can start 11 and only Ishaan can start 14 (2026-12-26).
- Cap sheets checked on all 30 teams 2026-12-30 (#19): tax bills are within $14 of JJNBA's, trade exceptions match Hoops
  Rumors. M5, M7 and M8 are settled. Holds are in for all 30 teams, but which teams kept their rights rests on one source.
- Decided 2026-12-30: a trade that leaves over 15 players is "legal, if the team first waives a player it isn't trading" (T15).
- Decided 2026-12-26: specs and tickets are GitHub issues (`docs/agents/`), Claude does the git work, Ishaan merges, and
  nothing on GitHub credits or mentions Claude (`checks/credits.py`, `.github/workflows/footer.yml`).
- Value math checked by an outside reviewer 2026-12-26. The wins formula holds. The dollar surplus and the trade grade
  aren't ready: ratings came from two model versions, a win is priced too high, and long contracts fade stars too fast.
- Decided 2026-12-27: the trade forecast uses Actual EPM. It tied with Expected EPM at predicting the next season over
  330 team-seasons and beat DARKO, in our own test. None is used raw, because they exaggerate gaps.
- Decided 2026-12-28: past trades are judged by the average of DARKO and Box Plus/Minus, which we work out from Basketball
  Reference's published formula. EPM is shown but has no vote, because the forecast is built from it. The forecast named
  the better side in 70% of 137 summer trades and 69% of 145 mid-season ones (67% and 66% by EPM). Naming whoever got
  the best player does as well: 70% and 69%. Our own test, players only.
- Decided 2026-12-29: we name a side only at a gap of 2 or more wins, never when a first-round pick or swap moved. We say
  "Team A likely gets more this season", never "winner". At 2 or more wins the forecast was right on 84% of 93 past trades,
  77% by EPM. The best player rule did the same. By how the teams then did, about two in three. Our own test.
- Trades with first-round picks retested 2026-12-29, back to June 2015: right on 67% of 87, best player rule 68%, so we name
  no winner there. Decided the same day: show the players' win gap with its 80% range (it held 80% of the time on 60 trades,
  75% by EPM) and odds for the pick only. Odds of who wins failed: 78% calls came true 58% of the time. Our own tests.
- Decided for the next forecast version: players fade from 28 and draft position counts one more season (2026-12-28),
  mid-season trades use the newer method, and playoff wins stay out of the number (2026-12-29).
- Decided 2026-12-28: draft picks are priced in five tiers (1-3, 4-14, 15-30, 31-45, 46-60) with the odds shown. A bad
  season counts as a minus for drafted and traded players alike, and not playing counts as zero. Our own work, so not
  confirmed by a second source: the exact cuts and the second-round values.
- Decided 2026-12-29: the site says in plain words what a player is paid against how he plays, never "surplus" or
  "+24% of the cap". How he plays is a dollar range, display still open (docs/PRODUCT.md). Percent of the cap beat
  percent of his own pay on 3,525 past contract forecasts (labels right 81% against 78%). Our own test, run once.
- Decided 2026-12-29: the player ranking stays as it is. Our top 30 shares 22 names with EPM, 19 with Basketball
  Reference's formula, which we ran ourselves, and 18 with DARKO. It is built from EPM, so that match isn't independent.
- Decided 2026-12-28: a replacement player stays at -2.0 EPM. It held up on one clean set of ratings, but the true level is
  probably between -1.5 and -2.3. Our own tests, not confirmed: outside sources use -2.0 to -2.75 on other ratings. An
  average first is 3.2 wins at -2.0, 1.9 at -1.5 and 4.1 at -2.3. Changing it means redoing every value and forecast.
- Contract value tested 2026-12-28, our own work, not reviewed by Ishaan. A label was right 81% of the time on past contracts
  at gaps of 3% of the cap or more. "Underpaid" is weak for players just traded and new free-agent deals (59% of 66).
  A win costs about 3.9% of the cap, not confirmed. Pay is shown beside the trade result, not in it.
- Decided 2026-12-28: points per win stays at 36.7 for today, likely range 35 to 38.5. Past seasons use 0.32 times that
  season's points a game, because 36.7 failed on 2013-14 to 2022-23. Betting lines agree (37.5). Published figures split:
  36.6 from Win Shares, about 30 from the common 2.7 rule. Our own tests: no past trade changes sides. Pick values keep 36.7.
- Decided 2026-12-30: points for awards and rings, one value total per side and playoff chances before and after a trade all
  failed our own tests, so none goes in a trade. Plain playoff chances are saved privately this season and scored in April
  2027 against the standings alone. If they do better we use them, if not we drop them.
- Decided 2026-12-30: no letter grades for now, but we work towards them. In step 4 a bad player's dollars stop at $0, with a
  line on how many fewer wins he gave than an average player. For the website: a fan vote on who won, a trade finder, and
  contender, middle or rebuilding labels with reasons on team pages, researched before step 4 (docs/PRODUCT.md).

## Next
- Building the rules engine (step 3). Interview answers: docs/PRODUCT.md, `CONTEXT.md`, `docs/adr/`. The spec is issue #15, split into tickets #16 to
  #33. #16 to #26 and #77 are done. Since #23 (2026-12-30) a trade counts trade bonuses, and judges other bonuses by each team's own last season: `uv run cap
  trade Gulls "Edmund Nightingale" Herons Winterbourne --on 2027-01-15`, or real teams once `NBA_CAP_DATA` is set (format 8). A waiver claim blocks
  trades through day 30 (T16). "Likely" verdicts cover only partly published bonuses, some protection on picks (P4, P5) and T19. Since #24 picks,
  swaps, draft rights and cash count, but cash is "can't tell" until #75 is built. Since #25 (2026-12-30) a trade can have any number of teams (T19 is
  only on cap sites): `uv run cap trade Gulls "9006 to Goats" Goats "9053 to Herons" Herons "9067 to Gulls"`. Since #26 (2026-12-31) trades from April 12 to June 30, 2027 work: a deal that could end is "not legal" (T10), playoff teams can't trade their playoff roster (T21), and what next season's aprons could change is "can't tell" (L1). By 2027-04-12, build L1 and start filling in `postseason.csv`. #32 (2026-12-31): the private repo's `history/` gives the league before each of this season's 22 real trades, for #33. 18 tried, none "not legal", many "can't tell". New: #75 (yearly cash limit), then #76 (draft rights), #80 (one-way teams, 2030+ protection) and #81 (adding protection to a pick). A "we say legal" verdict was agreed 2026-12-30 and goes in #61. Since #77 a protected pick can have a fallback: "2029 first top-4 protected, then 2030 second". "Two years after" wording and putting a pick off by choice can't be typed yet.
- Daily updates: spec #49, tickets #51 to #62. Each official move is a dated record on top of the 2026-12-26 start (#51). `src/nba_cap/daily.py` works
  out a waived player from a saved day (#52), and #27 has to use the same `dead_money.py`. Since #53 (2026-12-30) `python3 run_day.py` in the private
  repo reads the four live sources and changes only `practice/`. Stories' amounts aren't read until #54, so few new amounts are confirmed. Next: #54,
  #55 and #56, in any order. The trial (#59) has to start by about 2027-01-27.
- Before step 4: refit all the constants together on the EPM seasons downloaded 2026-12-26, all on one day. Score wins and money separately.
  Publish no letter grade until it passes on real past trades. A player with no forecast counts as zero wins today: fix that first (docs/PRODUCT.md). Just before the refit, check ageing (keep players who left the league
  in, look at award winners 31 and older) and compare our 2 and 3 season forecasts with an outside model.

## Waiting on Ishaan
- What the site starts with: only what's legal and what it does to the cap (our pick), or trade winners too.
- The audit's 26 plan changes, one at a time. Two new tickets after #26: L1, and picking up an option as part of the trade (T10).

## Still unknown
- Whether the sources' terms let us publish the contracts, picks and team status data.
- The exact rule for contender, middle and rebuilding teams.
- A few open items in the private data, such as eight draft picks and whether pay from a waived player's new team lowers
  his old team's tax total. Each one has a note there saying why.
