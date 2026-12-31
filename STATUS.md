# Status

The one place that says where the project is. Product decisions are in [docs/PRODUCT.md](docs/PRODUCT.md).
The site is called **AskGM** (Ishaan, 2026-12-31). It starts free on Vercel with a small group, and its web address is bought later.

Updated: 2026-12-31

**Current step: 3**

**The audit of the old analyzer is done (2026-12-29).** The rules list, all 30 real teams' cap sheets, trades and signings are in.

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
- CBA rules list, approved by Ishaan 2026-12-26 and extended 2026-12-28 to 2026-12-31: 61 to build now, 12 later, 12
  skipped. In [rules/](rules/README.md) since 2026-12-29 (#16), with links and quotes added for the skipped ones. All
  85 have a blind second answer, except T15's newest part. Every quote is matched to a saved copy in the private folder's `sources/`. What isn't
  confirmed is at the top of the list, such as each team in a big trade having to deal with two others (cap sites only).
- Data for all 30 teams, checked 2026-12-26: contracts, 420 draft picks for 2027-2033, and hard caps, exceptions, trade
  dates and no-trade clauses. As of 2026-12-28. Decided 2026-12-31: the site shows all of it, and the player ranking, and we deal with it if a source objects. The raw data stays in the private repo `nba-cap-data`.
- Cap sheets checked on all 30 teams 2026-12-30 (#19): tax bills are within $14 of JJNBA's. Which teams kept rights rests on one source.
- Decided 2026-12-26: specs and tickets are GitHub issues (`docs/agents/`), Claude does the git work, Ishaan merges, and
  nothing on GitHub credits or mentions Claude (`checks/credits.py`, `.github/workflows/footer.yml`).
- Value math checked by an outside reviewer 2026-12-26. The wins formula holds. The dollar surplus and the trade grade
  aren't ready: ratings came from two model versions, a win is priced too high, and long contracts fade stars too fast.
- Decided 2026-12-27: the trade forecast uses Actual EPM. It tied with Expected EPM at predicting the next season over
  330 team-seasons and beat DARKO, in our own test. None is used raw, because they exaggerate gaps.
- Decided 2026-12-28: past trades are judged by the average of DARKO and Box Plus/Minus, which we work out from Basketball Reference's published formula. EPM is
  shown but has no vote, because the forecast is built from it. The forecast named the better side in 70% of 137 summer trades and 69% of 145 mid-season ones (67%
  and 66% by EPM). Naming whoever got the best player does as well: 70% and 69%. Our own test, players only.
- Decided 2026-12-29: we name a side only at a gap of 2 or more wins, never when a first-round pick or swap moved. We say "Team A likely gets more this season",
  never "winner". At 2 or more wins the forecast was right on 84% of 93 past trades, 77% by EPM. The best player rule did the same. By how the teams then did, about
  two in three. Our own test.
- Trades with first-round picks retested 2026-12-29, back to June 2015: right on 67% of 87, best player rule 68%, so we name no winner there. Decided the same day:
  show the players' win gap with its 80% range (it held 80% of the time on 60 trades, 75% by EPM) and odds for the pick only. Odds of who wins failed: 78% calls came
  true 58% of the time. Our own tests.
- Decided for the next forecast version: players fade from 28 and draft position counts one more season (2026-12-28),
  mid-season trades use the newer method, and playoff wins stay out of the number (2026-12-29).
- Decided 2026-12-28: draft picks are priced in five tiers (1-3, 4-14, 15-30, 31-45, 46-60) with the odds shown. A bad
  season counts as a minus for drafted and traded players alike, and not playing counts as zero. Our own work, so not
  confirmed by a second source: the exact cuts and the second-round values.
- Decided 2026-12-29: the site says in plain words what a player is paid against how he plays, never "surplus" or "+24% of the cap". How he plays is our
  estimate with its range under it (2026-12-31, docs/PRODUCT.md). How the site looks is in `DESIGN.md`, what the chat page does is in `docs/CHAT-PAGE.md`, and how its AI works is in `docs/CHAT-AI.md` (both interviews finished 2026-12-31). Percent of the cap beat percent of his own pay on 3,525 past contract forecasts (labels right 81% against 78%). Our own test,
  run once.
- Decided 2026-12-29: the player ranking stays as it is. Our top 30 shares 22 names with EPM, 19 with Basketball
  Reference's formula, which we ran ourselves, and 18 with DARKO. It is built from EPM, so that match isn't independent.
- Decided 2026-12-28: a replacement player stays at -2.0 EPM. It held up on one clean set of ratings, but the true level is
  probably between -1.5 and -2.3. Our own tests, not confirmed: outside sources use -2.0 to -2.75 on other ratings. An
  average first is 3.2 wins at -2.0, 1.9 at -1.5 and 4.1 at -2.3. Changing it means redoing every value and forecast.
- Contract value tested 2026-12-28, our own work, not reviewed by Ishaan. A label was right 81% of the time on past contracts at gaps of 3% of the cap or more.
  "Underpaid" is weak for players just traded and new free-agent deals (59% of 66). A win costs about 3.9% of the cap, not confirmed. Pay is shown beside the trade result, not in it.
- Decided 2026-12-28: points per win stays at 36.7 for today, likely range 35 to 38.5. Past seasons use 0.32 times that season's points a game, because 36.7 failed
  on 2013-14 to 2022-23. Betting lines agree (37.5). Published figures split: 36.6 from Win Shares, about 30 from the common 2.7 rule. Our own tests: no past trade
  changes sides. Pick values keep 36.7.
- Decided 2026-12-30: points for awards and rings, one value total per side and playoff chances before and after a trade all failed our own tests, so none goes in a
  trade. Plain playoff chances are saved privately this season and scored in April 2027 against the standings alone. We drop them if they don't do better.
- Decided 2026-12-30: no letter grades for now, but we work towards them. In step 4 a bad player's dollars stop at $0, with a
  line on how many fewer wins he gave than an average player. For the website: a fan vote on who won, a trade finder, and
  contender, middle or rebuilding labels with reasons on team pages, researched before step 4 (docs/PRODUCT.md).

## Next
- Building the rules engine (step 3). Answers: docs/PRODUCT.md, `CONTEXT.md`, `docs/adr/`. Spec: #15, tickets #16 to #33. #16 to #31, #61, #77, #80, #84, #92, #93, #94, #95, #96, #107, #108, #109, #121, #127, #132, #134, #75, #76, #136, #137, #138, #140, #147, #149, #159, #123, #111 and #170 are done.
  Every command, what it gives and what goes together is in [README.md](README.md) (2026-12-31). Next: #81 (protection added to a pick). Real teams load once `NBA_CAP_DATA` is set (format 21). By 2027-04-12 fill in `postseason.csv`.
- Trades: `uv run cap trade Gulls "9006 to Goats" Goats "9053 to Herons" Herons "9067 to Gulls" --on 2027-01-15`, any number of teams (T19 is only on cap
  sites). With three or more, a team that only sends or only gets is "likely not legal" (T19), and top-12 to top-15 protection on a 2030 or later first is "can't tell" (P4, #80, 2026-12-31). Trade bonuses count, and other bonuses are judged by each team's own last season. A waiver claim blocks trades through day 30 (T16). From April
  12 to June 30 a deal that could end can't be traded (T10), unless its option is picked up: "Whitlock with his option picked up" is likely legal (#96, 2026-12-31). Nor can a playoff roster (T21), and a move that locks a team, cash included, also has to fit under next season's apron (L1, #95, 2026-12-31): the total is right for all 30 real teams, added up a second way. Fifteen players' bonuses for next season aren't reported, so near a line that's "likely". Since #93 (2026-12-31) the data says when 88 of the 90 two-way deals end (Hoops Rumors, compared with a second site). The other two rest on BALLDONTLIE alone, so they are "likely not legal" (one source counts since 2026-12-31, which replaces a line in #93). A player who came in a sign-and-trade with a big raise is "likely legal" from December 15 to January 14, because some sources say he has to wait until January 15 (T11, #149, 2026-12-31). The data marks who that is. A two-way deal can't put a player in a fourth season with one team, by a trade or a claim (L19, #123, 2026-12-31). The seasons since 2017 come from the league's log, compared with BALLDONTLIE and Hoops Rumors. `cap sign` can't sign a two-way deal yet: when it can, it has to check this too.
  Cash (#75, 2026-12-31): a team can send $8,495,000 a season and get as much, counted apart (L11), and two teams each have to send something, at least $110,000 if it's only cash (X12). The league's log never shows cash, so a person adds each payment to `cash.csv` after a trade. Hoops Rumors' totals for all 30 teams match ours. Six of its nine amounts rest on it alone. Not confirmed: whether a smaller extra is fine between two teams. No trade from July 1 to 5, and one on July 6 has to be after noon ET (L17, #107, 2026-12-31). A protected pick can have a fallback: "2029 first top-4 protected, then 2030 second", or cash: "then $1,000,000" (#136, 2026-12-31). That cash counts in full on the day of the trade (L11), and by our reading locks the sender under the second apron (M4, a blind check was 75% sure). "Two years after" wording and putting a pick off by choice can't be typed yet.
- Draft rights (#76, 2026-12-31): `uv run cap trade Gulls "draft rights to Lindqvist" Goats "2028 second"`. The private repo says who holds 58 real players, 19 of them not confirmed ("likely"). About 50 old names only one list has are left out ("can't tell"). Rights alone are enough for the last five drafts, and "likely legal" for anyone older (X12, T19). A first-round pick's hold moves with him (M6). The league's log never shows these trades, so a person changes `draft_rights.csv` after one. `checks/real_rights.py` types all 58. Can't be done yet: giving up a first-round pick's rights in a signing to open cap room.
- Speed (#170, 2026-12-31): the three hard made-up trades take 0.3 to 0.5 seconds on our machine, from 0.8 to 3.9, with the same answers. Six teams with five players each is the slowest we found, about 2 seconds. Vercel took about
  twice as long in our test before this, and hasn't been tried since. A team is only worked out again if something it looked at changed (`remember.py`). `uv run python checks/speed.py` times it and compares two versions' answers.
- How sure (#61): a move that rests on an unconfirmed amount is "likely" and names it. Since #108 (2026-12-31) this season's pay from one source is tried 10% or $500,000 off,
  whichever is more. ESPN alone, a new deal's first report, pay after a trade bonus (`just_changed` in the data) and everything else can be any amount.
  Eleven "we say" calls (T5, two on T6, two on T19, P6 on a first for a first and cash, M4 on promised cash, S13 and S16 on claims, S3 and S12 on restricted free agents) are in `rules/rules.json`, scored in `rules/scorecard.json`.
- Signings (#28, 2026-12-31): `uv run cap sign Gulls Dovetail 5,477,000 2`, or `minimum` as the salary. It names the way that limits the team least, any new lock, and the most the team can pay if it fails. Who can be signed is in the private repo (445 players). Anyone else is "can't tell". For the most a team can offer (#30, 2026-12-31), leave out the salary, `uv run cap sign Gulls Dovetail`, or `most 3` for three seasons. If it brings a new lock, it also gives the most without one, and it names a bigger offer we can't rule out. `checks/real_most.py` types it back in for all 30 real teams. When we don't know a player's years in the league, a typed offer that no number of years would make legal is "not legal", or "likely" if it rests on an unconfirmed amount (#134, 2026-12-31). Two-way players (#94, 2026-12-31): `uv run cap sign Goats 9062 minimum 1` also moves a team's own two-way player to a regular deal, and says if the team can do it alone or he has to agree (S18). No other team can. The one real move this season, Jaden Bradley's with the Raptors, comes out legal to the dollar (`checks/real_two_way.py`). `two_way_free_agent` in the data says who counts for more tax. Three small points aren't confirmed (S18).
- Trading for a player back (#84, 2026-12-31): a team that traded him away can't until the day after the season's last Finals game (L13). If a later team waived him, or only his draft rights were traded, it's "likely legal". From 2027-06-01 it's "can't tell" until `finals_ended` is filled in, in `rules/figures.json`. Every team that sent his draft rights on draft night is named too (#127, 2026-12-31): the ones the league leaves out are kept by hand in the private repo, and the daily update uses them when a draftee signs. If the team that got his rights waives him, the one that sent them there is free, after a claim too (#132, 2026-12-31) and in a made-up waiver (#147, 2026-12-31). A made-up one stays "likely legal" if the data hints that he joined some other way.
- Waivers and claims (#27, 2026-12-31): `uv run cap waive Gulls 9006`, `uv run cap claim Herons Quimby`. Six real waivers came out right, one a day off. No real claim could be tested yet. A team can't get back a player whom the team it traded him to waived (L13). Nor one it bought out or stretched, for a while (L9, #109). `let_go.csv` says who, and the daily update asks after each waiver. If several teams claim him, the answer names the ones that come first (#111, 2026-12-31): the worst record through the day before he was waived, then the tied teams' own games, then a coin toss. The records come from `games.csv`, which the daily update keeps in the practice copy for now. All 30 match Basketball Reference through December 30, and the ten worst on December 1 match Hoops Rumors. With three or more tied teams it can depend on who claims, and the answer says so. A team can't get a player the league barred it from getting, by any move (L18, #92), or match an offer sheet to him (#121, our reading): `rules/bans.json`, so far Trent and the Bucks.
- Own free agents and offer sheets (#29, 2026-12-31): `--option` is for a last season that's an option. Of 33 real ones this summer, 32 are legal and 1 is "can't tell", with the ten old salaries confirmed in the private repo.
- Scenarios (#31, 2026-12-31): `uv run cap scenario waive Gulls 9014 then trade Gulls 9012 Goats 9055`. Nine real December moves in a row end where our data does, to the dollar for four of the five teams in the three trades. The Nuggets differ only by DeRozan, who moved after them. Since #137 (2026-12-31) `trade_facts.csv` has each player's years in the league, so one a team lets go can be signed again: all 525 have two sources that agree. Years from one source give "likely" where another number could change the answer. `--guaranteed 2027-28 no` (or `yes`, or an amount) after a signing says how much of a season is guaranteed, for when he is waived or traded later (#138, 2026-12-31). A season left out counts as fully guaranteed, and the later answer says so. A second trade counts the cash the first one sent (#75). Trades and signings that are only reported (`cap reported 9054`, `cap reported Dovetail`) go in two optional lists in the private repo, `reported.csv` and `reported_signings.csv` (#140, 2026-12-31), kept by hand until #62. With no pay reported it gives the most the team could offer.
- Past days (#32): the private repo's `history/` gives the league before each real trade or signing since July 1, for #33. 18 of 22 trades tried, none "not legal".
- Daily updates: spec #49, tickets #51 to #62. Each official move is a dated record on top of the 2026-12-26 start (#51). Since #57 (2026-12-31) `python3 daily_update.py` in
  the private repo does a whole run: read the sources, look again at what's open, check, save one commit and print the message. `saves_to` in `daily.json` says where, now `practice`.
  It does waivers, trades, signings, extensions and claims. This season's 4 trades and 42 other moves, done again, match our file within $2.
  Since #58 it compares all 30 rosters once a week, does announced moves the log missed (`announced.csv`) and guarantees pay on January 10. Claims and two-way conversions rest on
  made-up tests. Since #101 (2026-12-31) it reads all 30 teams' nba.com news pages each morning. An announcement the log lacks is reported on the second day with a line for `announced.csv`, and a person adds it. Of 60 real players or trades in 40 announcements, 8 aren't in the log, all training camp signings. Some teams' pages miss moves. Most new pay stays open until #54 (parked). Since #98 (2026-12-31) a 10-day deal ends by the team's schedule. BALLDONTLIE's and Basketball Reference's had the same 133 games for February 12 to March 7. Since #159 (2026-12-31) what a team owes a waived player is "being checked" until he has cleared waivers, because a claim makes it $0: a source says so, he signs somewhere, or the log shows no claim two days after his waivers end. Ishaan agreed to the two days on 2026-12-31. The log has all 55 claims on Hoops Rumors' lists since 2018. How late one can show up isn't confirmed, and the trial measures it. Next: #54, then #106 (salaries unconfirmed from the start). The trial (#59) has to start by about 2027-01-27.
- Before step 4: refit all the constants together on the EPM seasons downloaded 2026-12-26, all on one day. Score wins and money separately. Publish no letter grade until it
  passes on real past trades. A player with no forecast counts as zero wins today: fix that first (docs/PRODUCT.md). Just before the refit, check ageing (keep players who left
  the league in, look at award winners 31 and older) and compare our 2 and 3 season forecasts with an outside model.
## Waiting on Ishaan
- `/to-tickets` for the chat page and its AI (spec #165). It can wait for step 4.
- What the site starts with: only what's legal and what it does to the cap (our pick), or trade winners too. Look again after step 4.
- The audit's 26 plan changes, one at a time.
## Still unknown
- The exact rule for contender, middle and rebuilding teams.
- A few open items in the private data, such as eight draft picks. Each one has a note there saying why, and so has whether a waived player's new pay lowers his old team's tax total.
