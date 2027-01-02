# The data format

A league is a folder with the files on this page. It can go without `reported.csv` and `reported_signings.csv`. The made-up league in `made-up-league/` is a full example, and the private data
uses the same format. Everything is checked when it loads. If anything is wrong, there is no answer, only a
list of every problem with its file and line.

Which folder is read:
1. `--data FOLDER` in the command, if it's there.
2. The setting `NBA_CAP_DATA`, if it's there. A wrong folder is an error. It never falls back to the made-up league.
3. The made-up league.

The real teams are in a second, private repo, `nba-cap-data` (`docs/adr/0001`). To use it, clone it outside this folder
and set `export NBA_CAP_DATA=/path/to/nba-cap-data`. That also switches on the checks that need it. Without it they say
NOT RUN HERE, and that is always the case on GitHub. How to update the data after a real move is in that repo's README.

Three rules hold everywhere:
- Files join on ids, never on names. A name is only there to be read.
- An amount we don't know is left empty. It then shows as missing and the total becomes "at least". Write 0 only when
  it's known to be zero.
- Dollars are whole numbers without commas. Days look like 2026-12-26 and seasons like 2026-27. All columns must be
  there, in any order, and no others.

## Changing the format
Each change to this format has a short name, such as `game-results`. So two of them can be built side by side and merged in any order, and the real
teams keep loading in between (#174, `docs/adr/0003`). A change is one file in `format-changes/`, named after it: `format-changes/game-results.json`.

| Name | What it holds |
|---|---|
| `adds` | What it adds, in words |
| `files` | Each new file, with its columns |
| `columns` | Each file that gets new columns, and for each column the cell that says "not known". The code reads that cell where the data doesn't have the column yet |
| `without_it` | `ask`, a command on the made-up league as a list of words, and `says`, words its answer has only when the data lacks the change. A test tries it. Without the change no verdict is sure, on any move. Only if no verdict can depend on it, add `no_verdict`, which says why, and verdicts stay as they are |
| `both_halves` | In place of `without_it`: why data without the change would be read wrong. Its columns have `null` for a cell |

A made-up example:

    {
      "adds": "The day a trade exception was made",
      "columns": {"exceptions.csv": {"made_on": ""}},
      "without_it": {"ask": ["sheet", "Gulls"], "says": "We don't know when it was made",
                     "no_verdict": "Only the day it ends decides if it can be used"}
    }

A league folder says that it has a change with a file of its own, `format-game-results.txt`. Only the name of that file counts. What's in it is
for people, such as `The season's finished games (#111)`.

| The data | What happens |
|---|---|
| Has the change | Its files and columns have to be there, like any other |
| Doesn't have it yet | It loads. What the change adds isn't known, and an answer that needs it says so. No verdict is more than "likely", unless the change has `no_verdict`. `checks/data.py` lists the change |
| Doesn't have it, and both halves need it | It isn't loaded, and the message says why |
| Has one the code doesn't know | It isn't loaded, and the message names it. Get the newest code |
| Has only part of one: a mark without the column, or the other way around | An error, with the file and line |

**To make a change:**
1. Write its file in `format-changes/`. Leave `COLUMNS` in `src/nba_cap/data.py` and `assets.py` alone: they are format 21.
2. Think about what an empty cell means before you write one. In `checking`, `unclear` and `going_by` it means "confirmed", so for a column like those the
   cell has to say something else, or both halves need the change.
   - **A new file** is never read as one without rows, because that can mean "none" (`cash.csv`). `tables["camps.csv"]` stops with an error where the data
     lacks it. Read it with `tables.get("camps.csv")`, keep `None` in the league, and ask `is None` where it's used. `or ()` or `if league.camps:` would take
     it for "none" again.
   - **Each command that uses the fact** (trade, sign, claim, waive) has to say it isn't known, and each needs a test without the change. So does an amount
     that rests on it, because an amount has no "likely".
   - **If one forgets**, a wrong answer still never sounds sure: without the change, every "legal" is "likely legal" and every "not legal" is "likely not
     legal", with the reason. `no_verdict` switches that off, so only use it when no verdict can depend on the change. A test then compares the verdicts
     of the README's commands with and without it, but those can't try every case.
3. Give an existing column a new meaning, rename it or take it out only with `both_halves`. So is a new value in it, if older code would read that wrong
   without a word. If older code refuses the value anyway, that needs no change here.
4. Add it to `made-up-league/`, with its `format-NAME.txt`, and a new column to each row that `made-up-records/` adds to that file. That league always has
   every change, and a test fails if it doesn't.
5. If the daily job adds or changes rows in that file, make it write the new column (`src/nba_cap/daily*.py`). For a new file, make it keep that one up to date.
6. Explain the file or column on this page, in its own part.
7. If a check on the real teams can't do without it, give the name to `folder_or_stop` in `checks/private.py`, with `inside` for a league of its own such as
   `hand-checked/`. It then says WAITING FOR THE DATA until the data has the change.
8. The half here merges first, and the data half any time after. The steps for that one are in the private repo's README, "A new data format".

Two changes to the same csv file still conflict in that file, because every line of it changes. The new file or the csv can be put together again by hand here,
and is built again in the private repo. If a fact can have a file of its own, that saves it.

The daily job keeps running on data that is behind. It leaves out what the data has no place for, and asks a person to add it later.
For a new file it can't see which rows a move would change, so for each move in the log it asks a person to look again once the file is there. It doesn't ask
for the pay it guarantees on January 10.

`reported.csv` and `reported_signings.csv` aren't part of this, because a league can go without them. A new column there needs its own answer for data that
lacks it, in `src/nba_cap/reported.py`.

## league.json
| Name | What it holds |
|---|---|
| `format` | 21, always. Changes since then have names instead of a number: see the next part |
| `name` | What to call the league in an answer |
| `made_up` | true or false. Answers from a made-up league say so |
| `as_of` | The day the data is from: the starting point's, or the last record's. It sets the current season, which runs from July 1 to June 30. A made-up league stays on this day. For a real one, a move is checked today, or on the day asked for |

## teams.csv
`team` is the id, such as PHX. `city` and `name` make the full name.

## players.csv
`player_id` and `name`. For real players the id is the NBA's.

## salaries.csv
One row for each player, team and season. Seasons before the current one are ignored.

| Column | What it holds |
|---|---|
| `team`, `season`, `player_id` | Who pays whom, and when |
| `status` | `active`, `waived` (dead money) or `two-way` (never counts) |
| `cap_hit` | What counts in team salary, with the bonuses he is expected to earn. For a later season whose cap isn't out yet, a deal set as a share of it can be written that way: `35%`, or `25% to 30%` while an award could still raise it. Write the one he got once the winners are out, and dollars once the cap is |
| `unlikely_bonus` | Bonuses he isn't expected to earn. They count only toward the aprons |
| `min_top_up` | The extra amount that counts for the tax and the aprons when a free agent with under two years in the league signs for the minimum |
| `option` | Empty, or starts with `player option`, `team option` or `mutual option`. Add `, picked up` once it is: until then his deal could end the season before, and rule T10 stops a trade after the deadline. There is no way to write an early termination option yet, so don't write one as a `player option`: a trade can pick that up and can't pick up the other (#96) |
| `guaranteed` | Empty, or starts with `yes`, `no`, `partly`, `at least` or `not reported`. A plain `no` on a team or mutual option nobody has picked up only says nothing is owed yet. If it stays unguaranteed once it's picked up, write `no, even if picked up`. `at least $2,000,000` is for a guaranteed part that can still grow: that much counts, and the rest is something we don't know |
| `checking` | Empty when the amount is confirmed or unknown. If not, whose number it is: `news story`, `Capsheets`, `BALLDONTLIE`, `ESPN` for a story there or one that credits it, `our estimate`, or `minimum` for the least it can be, which shows as "at least" |
| `just_changed` | Why pay that isn't confirmed could still be far off: `new deal` if this is the first report of one, or `trade bonus` if he was traded with one, or might have been. Then any amount is tried, instead of 10% or $500,000 more or less. Goes once the amount is confirmed. Empty otherwise |
| `source` | Where the amount comes from. Never empty |

- `unlikely_bonus` and `min_top_up` matter for the current season, and for next season once the regular season is over (rule L1).
  Leave one empty if nobody has reported it: next season's bonuses are then taken to be this season's, and the answer says
  so when it matters. Seasons after that don't matter.
- A player has one row a season unless he was waived. A waived player can have several, such as one for each short deal,
  but not two that are exactly the same.
- A player with a later season also needs a row for the current one with the same team, and so does later dead money.
  Every team needs at least one salary.

## hard_caps.csv
One row for each move that locked a team under an apron, or one row that says the team has no lock.

| Column | What it holds |
|---|---|
| `team` | The team's id |
| `season` | The season the lock covers. A lock by rule M4, S16, T1, T3 or T4 from after the regular season needs a second row for the next season (rule L1) |
| `hard_cap` | `first apron`, `second apron` or `none` |
| `rule_id` | The rule that caused it, such as S4. It has to be one that can lock a team under that apron: `LOCKS` in `src/nba_cap/facts.py` has the list, from rule M4. Empty for `none` |
| `cause`, `date` | What the team did and when. Empty for `none` |
| `source` | Where it comes from. Never empty |

A team with no row for the current season shows as "we don't know", not as free to spend. Next season is the other way
around: only a move made after the regular season can lock a team for it, so no row means no lock.

## exceptions.csv
One row for each exception a team has, used or lost in a season. Only the current season's rows count, so a trade
exception that runs past July 1 needs a new row then. A team with no rows for the current season shows as "we don't know".

| Column | What it holds |
|---|---|
| `team`, `season` | The team's id, and the season the row is for |
| `exception` | `full mid-level`, `taxpayer mid-level`, `room mid-level`, `bi-annual`, `disabled player` or `trade`. A team has one mid-level and one bi-annual at most |
| `status` | `available`, `asked for` (the league hasn't answered), `used up` or `not available` |
| `amount` | What is left. For `asked for`, what it would be. 0 when used up, empty when not available |
| `expires` | The last day it can be used. Empty when not available |
| `locks_under` | Only for `trade`: `first apron`, `second apron` or `none`, for using it during the season. Once the regular season is over, one made before that always brings the first apron, and the code sees to it. The rules settle it for the others |
| `detail` | For `trade`, how it was made. For `not available`, why |
| `unclear` | Why the amount or status isn't settled. Empty when it is. Cap room is then only given if the dispute can't change it. Keep our best figure in `amount`: a move that rests on it is "likely". For a `disabled player` one it's shown as the reason, so write a whole sentence, such as `Only one reporter says the league granted it`. There it means that the grant isn't settled: the size follows from the CBA, so leave `amount` empty if you don't know it |
| `source` | Never empty |
| `injured_player` | For a `disabled player` exception: the id of the player it's for (rule L15). Keep it when the exception is used up, because trading him later that season then leaves no trade exception. Empty if nobody knows, and for every other kind. The change `injured-player` (#91) |

A `disabled player` exception that isn't granted or refused yet is `asked for`, and a move that needs it is "can't tell". If he plays again
before the team uses it, it's gone: a person makes it `not available`, because no source we read says so.

## january_10.csv
What was left of a mid-level, room or bi-annual exception on January 10, when they start to shrink (rule S12). Only for one that
was used after that day, because the others still have in `exceptions.csv` what they had then. A new season starts it empty.

| Column | What it holds |
|---|---|
| `team`, `season`, `exception` | Which one. It has to be in `exceptions.csv` too, once |
| `amount` | What was left on January 10. It has to be more than what is left now |
| `source` | Never empty |

## free_agents.csv
One row for each player without a contract this season who can be signed, or will be once he clears waivers. For anyone who isn't
here, `cap sign` says it can't tell. A team's own two-way player isn't here: what `cap sign` needs is in `trade_facts.csv`.

| Column | What it holds |
|---|---|
| `player_id` | He can't have a contract this season |
| `years` | Years in the league: seasons before this one with at least a day on a team's roster, two-way deals included. It sets his minimum and maximum. While only one source has it, write whose word it is too, such as `7, only Dunks and Threes`: the answer is then "likely" if another number could change it. Empty when it isn't settled |
| `pay_last_season` | What he counted last season. Someone near his maximum can get 105% of it. Empty when it isn't known, or he had no regular deal |
| `waived` | The day he was last waived this season, or `none`. Empty means we don't know |
| `free_from` | The day he clears waivers: two days after he was waived, or three if that was after 5 PM ET. The first of the two if nobody knows, and `cleared` says so. Empty when he wasn't waived this season |
| `old_salary` | What the deal he was let go from counted for a full season, or `two-way`. Rule S13 needs it for someone waived after opening night |
| `cleared` | `yes` once we know no team claimed him while he was on waivers. Until then, what we go by, worded to follow "That is only from", such as `the NBA's log, with no claim on December 29, 2026`. From `free_from` on, signing him is then "likely legal" at most, and the answer names it (rule S16). It ends with `, and nobody says if he was waived by 5 PM ET` while that isn't known. A claim on the third day is then "can't tell". Empty when he wasn't waived this season. Empty for someone who was means we don't know, which is "likely" too. Comes with the change `cleared-waivers` |
| `traded_away_by` | The teams that traded him away since the day after the last Finals game, or `none`, written as in `trade_facts.csv`. So the team that sent him to the one that waived him is left out. He takes it along when he signs or is claimed, and such a team can't trade for him this season (rule L13). Empty means we don't know, and a later trade with him is then "can't tell" where that matters. For a player whose draft rights a team holds, his row in `draft_rights.csv` counts instead. Comes with the change `free-agent-trades` |
| `source` | Never empty |

## on_waivers.csv
The contract of each player who is on waivers, because a team that claims him takes all of it over. One row for each season. A
row goes once he clears waivers or is claimed. He is also in `free_agents.csv`, which says when that is.

| Column | What it holds |
|---|---|
| `team` | The team that waived him |
| `season`, `player_id`, `status`, `cap_hit`, `unlikely_bonus`, `min_top_up`, `option`, `guaranteed`, `checking`, `just_changed` | As in `salaries.csv`, before he was waived |
| `minimum_deal`, `likely_bonus`, `two_way_ends` | As in `trade_facts.csv`. Empty in later seasons |
| `source` | Never empty |

## last_trades.csv
The trades that can stop a team from signing or claiming a player it traded away (rule L13): each player's last trade to the team he is on, and
each one where the team that got him then waived him. A player who isn't here has none that we know of. A row without `waived` goes when he signs a new deal.

| Column | What it holds |
|---|---|
| `player_id` | |
| `team`, `traded_to` | Who sent him, and who got him |
| `day` | The day of the trade |
| `waived` | The day `traded_to` waived him, or empty if it hasn't |
| `deal_ends` | The last season of the deal he had when he was waived. Empty if he wasn't, or if we don't know. An option nobody has picked up yet counts as not knowing |
| `source` | Never empty |

## let_go.csv
How a team let a player go, because a team that bought him out or stretched him can't get him back for a while (rule L9). Everyone a team still
owes needs a row. Without one, that team getting him back is "can't tell". The private repo's checks stop if one is missing. Someone bought out
in the last year whom the team owes nothing only shows if he is here, so a missing one there isn't noticed.

| Column | What it holds |
|---|---|
| `team`, `player_id` | Who let him go, and who he is |
| `ended` | The day his deal ended: when he cleared waivers, or the last day of a 10-day deal. The first day that can be if nobody knows the hour he was waived |
| `stretched` | `yes` if the team spread what it owes him over more years, `no`, or empty when we don't know |
| `bought_out` | `yes` if he gave up pay to be let go, `no`, or empty when we don't know |
| `deal_ends` | The last season of that deal. Write `2026-27, an unused option` if that is an option year nobody had picked up: after a stretch the answer is then "not legal", because the CBA counts that year too, and after a buyout "can't tell" once a year has passed. Can be empty if he was neither |
| `going_by` | Whose word it is that he was bought out or stretched, or how long that deal ran, while that isn't confirmed. Empty when it is, and when nobody has said anything |
| `source` | Never empty |

## awards.csv
One row for each player who won an award that can raise his maximum salary on his own team (rule S9). An answer looks at the three seasons before this one, so the
real list starts with 2023-24. **Add the new ones each year before July 1**, for the season that just ended.

| Column | What it holds |
|---|---|
| `season` | The season he won it in |
| `award` | `All-NBA first team`, `All-NBA second team`, `All-NBA third team`, `Defensive Player of the Year` or `MVP` |
| `player_id` | Who won it. He doesn't have to be in `players.csv` |
| `source` | Where that is from |

Each All-NBA team has five players, and each of the others one. While a season has fewer, it isn't all in the list yet: an answer that could depend on it is "can't tell" and names
the season.

## team_changes.csv
How a player with an award changed teams. After eight or nine years in the league, his awards only raise his maximum if he never did, or only by trade in his first four
seasons (rule S9). After four years it doesn't matter.

| Column | What it holds |
|---|---|
| `player_id` | Who it's about |
| `early_trades_only` | `yes` if he never changed teams since his first contract, or only by trade in his first four seasons. A trade of his rights before that contract doesn't count. `no` if he did it another way or later. Empty if it isn't known, which is the same as no row: "can't tell" if it matters |
| `source` | Where that is from |

Look at it again for a player who changes teams. No answer needs it the same season, because a player who is let go leaves no team with the rights it takes.

## departures.csv
What a player's contract guaranteed each time this season that a team waived him or traded him away. Over the limit, that team can't give him a
two-way deal until July 1 (rule L14), also if he was claimed or has had other deals since. A player waived this season who isn't here is "can't tell" for every
team. A 10-day deal that runs out is neither a waiver nor a trade. It sets off no other rule: what a team still owes and how it let him go are in
`salaries.csv` and `let_go.csv`.

| Column | What it holds |
|---|---|
| `team`, `player_id`, `day` | Who let him go, who he is, and the day he was waived or traded |
| `how` | `waived` or `traded` |
| `claimed_by` | The team that claimed him off those waivers. Empty if nobody did or it isn't known yet. `cleared` in `free_agents.csv` says which |
| `two_way` | `yes` if it was a two-way deal. What those guarantee is never printed, so the rest can stay empty and the answer is "likely" |
| `guaranteed` | What the contract itself guaranteed that day, this season and later ones together. Not what he was still owed, or what the league guarantees on January 10. Empty if there is no one figure |
| `at_least`, `at_most` | The limits, when there is no one figure or it isn't confirmed. An empty `at_most` is no limit. Both stay empty beside a confirmed figure |
| `going_by` | Whose word it is, while that isn't confirmed. Without a figure, the limits are then only that source's. Empty when it's confirmed |
| `source` | Never empty |

With no figure, no limits and nobody in `going_by`, nobody knows, and the answer is "can't tell".

## required_offers.csv
Which players new to the league signed the one-season offer that their team had to make them as second-round picks (a "Required Tender"), this
season. If that team then waives one, no other team can give him a two-way deal until July 1, and after a claim that is "likely" (rule L14). One row for each player. It stays as it is
when he is waived, claimed or traded, and a player who is still under contract can have one too.

| Column | What it holds |
|---|---|
| `player_id` | |
| `team` | The team whose offer he signed. `none` if he didn't sign one: he wasn't a second-round pick, or his first deal was another kind, such as a two-way deal or one for more seasons. Empty if nobody knows, which is the same as no row |
| `going_by` | Whose word it is, while that isn't confirmed. The answer is then "likely". Empty when it's confirmed |
| `source` | Never empty |

A newcomer waived this season without a row is "likely legal" at most, and the answer says why.

## two_way_seasons.csv
The seasons each player spent on two-way deals with each team, because three with one team is the most (rule L19). One row for each player, team
and season, however many deals he had with it then. This season's belongs here too, but it's never counted twice. Seasons still to come don't:
`two_way_ends` says when a deal ends.

| Column | What it holds |
|---|---|
| `player_id` | He doesn't have to be in `players.csv`, because someone who left the league can come back |
| `team` | |
| `season` | One in which he was on a two-way deal with that team for any part, even a few days |
| `going_by` | Whose word it is, while only one source has it or sources differ. The answer is then "likely not legal" if it needs this season. Empty when it's confirmed |
| `source` | Never empty |

A season that is missing here isn't noticed, and a team could then look free to get him. The private repo's checks compare the list with the league's log.

## holds.csv
One row for each unsigned player a team still has rights to, or one row with `none` when it is known to have none.
Only the current season's rows count. A team without one shows as "we don't know", and then its cap room is unknown too, unless the holds can't change it.

| Column | What it holds |
|---|---|
| `team`, `season`, `player_id` | Who holds whom, and when. He can't have a contract that season. Empty for `none` |
| `hold` | `full bird`, `rookie deal` (after a full rookie deal), `early bird`, `non-bird`, `minimum`, `two-way`, `first-round pick` or `none`. Rules M5 and M6 turn it into dollars |
| `pay` | His pay last season. For a first-round pick, his full scale amount |
| `years` | Years in the league. It sets his minimum and maximum |
| `offer` | For a restricted free agent, his qualifying offer or the offer his team is matching, if that is bigger |
| `declined_rookie_option` | What the option year would have paid, if his team turned down the third or fourth year of his rookie deal. Never for an option a player turned down |
| `rights` | For `minimum` and `two-way` only: which Bird rights the team has to him, `full bird`, `early bird` or `non-bird` (rule S2). Empty if we don't know, and then `cap sign` only counts on non-Bird ones. For the other kinds it stays empty, because `hold` already says it |
| `source` | Never empty |

## draft_rights.csv
One row for each player who was drafted and has never signed an NBA deal, with the team that holds the rights to him (rule P5). Someone who
isn't here is "can't tell" in a trade. Leave out a name that only one old list has. He can't have a contract this season.

| Column | What it holds |
|---|---|
| `player_id` | The player. He is in `players.csv` too, and here only once, so his rights are always with one team |
| `team` | Who holds his rights |
| `year`, `pick` | When he was drafted, and where, from 1 to 60 over both rounds. Rights as the only thing a team sends are "likely legal" when he was picked before the last five drafts (rules X12 and T19) |
| `since` | The day the team got them: the draft, or the last trade |
| `hold_off` | For a first-round pick: `yes` if he doesn't count against cap room right now, such as while he is under contract abroad, or `no` if he does, and then `holds.csv` has his hold (rule M6). Empty if we don't know, and then the cap sheet says it isn't counted. Always empty for a second-round pick, who has no hold |
| `going_by` | Whose word it is that this team holds them, while that isn't confirmed. The answer is then "likely". Empty when it is |
| `traded_away_by` | The teams that sent his rights since the day after the last Finals game, or `none`, written as in `trade_facts.csv`, each with `:rights` (rule L13) |
| `source` | Never empty |

Take him out when he signs, or when his team gives him up. The daily update does that for a signing. The league's log never shows a trade of draft
rights, so after a trade a person changes his `team`, `since` and `traded_away_by`, in that trade's own move, and the daily update asks for it.
A first-round pick's hold in `holds.csv` moves with him.

## picks.csv
Every team's own pick for each draft, first and second round. From the next draft to the last one listed, no
team's pick can be missing. With no rows at all, the sheet says we don't know.

| Column | What it holds |
|---|---|
| `team`, `year`, `round` | Whose pick it was at first, and which one |
| `owner` | The team that has it for sure, or `none` if the league took it away. Empty if that isn't settled |
| `could_go_to` | With no owner, every team that could get it, with spaces between them |
| `terms` | With no owner, what decides it |
| `frozen` | `yes` if it can't be traded (rule P3), or `no` |
| `unclear` | Why the owner isn't known, when sources disagree or nobody has published it. Empty if it only depends on where picks land |
| `source` | Never empty |
| `once_owned` | With no owner, the other teams that once owned the pick outright, put the terms on it themselves and can still get it (rule P5). See below. The change `pick-once-owned` (#81) |

`once_owned` decides if a team can add protection to another team's pick that it only has on terms:

| The cell | What it means |
|---|---|
| `PHX:1-16` | Phoenix owned it outright, then traded it with protection that leaves it the pick at 1 to 16 at most. It can likely add protection there |
| `PHX:?` | It owned it outright, but on terms that no source covers: the better of some picks, a right to swap the pick, or something that depends on another pick |
| `none` | We checked, and no other team did. Any team not named only ever had it on terms, so it likely can't add protection |
| empty | Not known, or the pick has an owner. Every answer that needs it is "can't tell" |

Several teams go with spaces between them: `PHX:1-16 UTA:?`.
The pick's first team is never named, because it can always protect its own pick. Nor is a team that traded the pick away whole and got it
back on terms: another team put those on it. Every named team has to be in `could_go_to`, and loading stops if it isn't, or if a pick with an owner has the
cell filled. The private data says for each team which trade brought the pick in, and which one put the terms on it.

A trade that's worked out changes the cell for the next one in a row. The daily update can't see the terms of a traded pick in the league's log, so it
empties the cell and asks a person to fill it in with the terms.

## linked_firsts.csv
The Stepien rule (P1) asks whether a team could be left with no first two years in a row. For firsts that are still
open, that depends on which of them are settled together: a team that gets the better of two picks always has one. So this
file lists every way each group can turn out. It has no `source`, because it follows from `terms` in picks.csv.

| Column | What it holds |
|---|---|
| `picks` | The picks in one group, such as `HCG-2028 LKF-2028`: whose pick it was at first, and the draft. A pick is in one group at most. Put picks together if one landing somewhere changes who gets another, in the same year or a later one |
| `ways` | Every way they can turn out, with `\|` between them. Each way has one owner for each pick, in the same order, such as `HCG LKF\|LKF HCG` |
| `unclear_ways` | The same, for ways that are only there because sources disagree or nobody has published it |
| `landings` | Where the picks land each way, for protection that's added later (rules P1 and P5). See below. Empty means not known. The change `pick-landings` (#97) |

`landings` has one entry for each way, in the same order: first those in `ways`, then those in `unclear_ways`, with `\|` between them. In each entry:

| Part | What it means |
|---|---|
| `1-5 1-30` | One set of places for each pick, in the order of `picks`. Any mix of them gives this way |
| `1-5+20-30` | A set with a hole in it |
| `1-5 1-30/6-30 1-5` | The way comes from either of these. Together they have to cover every draft order that gives this way, and nothing else |
| `?1-5 1-30` | Those places only give this way because sources disagree, or nobody has published the terms |

Two picks never land in the same place, so a mix where they would is ignored. With `landings` empty, a trade that adds protection to one of
the picks is "can't tell" wherever it matters. So it is for a second that's still open, because nothing says yet where those land. Loading stops
if an entry doesn't fit its group, or if one of the picks could never land in some place.

The ways have to give each pick exactly the teams in its `could_go_to`. An open first that isn't in any group is allowed.
A trade that rests on it is then "can't tell". When a pick moves, change its row here too.

## tax_history.csv
`team`, `season`, `over_tax` (`yes` or `no`: was it over the tax line when the season ended) and `source`. The last four
seasons decide who pays the repeat rate. A missing season is one we don't know, and the bill then shows both rates if it
matters.

## trade_facts.csv
What a trade check needs to know about a player besides his pay: one row for each player with a contract this season.
An empty cell means we don't know, and then a trade with him in it is "can't tell" where that matters. A player with
no row is the same as a row of empty cells.

| Column | What it holds |
|---|---|
| `player_id` | The player |
| `minimum_deal` | `yes` if he is on a minimum deal of one or two seasons, with no bonuses other than a trade bonus, which needs no matching (rule T7). Otherwise `no` |
| `likely_bonus` | The part of his `cap_hit` that is bonuses he is expected to earn. 0 for none |
| `trade_bonus` | The percent he is paid if he is traded (rule T9), such as 15, or `15, up to 1000000` if the deal has a limit in dollars. 0 for none, or once it has been used. A bonus that came with an extension goes here from the day he signs it, because it's owed even before the extension starts. Only one in an extension of a rookie deal goes in `rookie_extensions.csv` instead |
| `rookie_extension` | `yes` if he signed an extension of his rookie deal that hasn't started (rule L12). What it pays is in `rookie_extensions.csv` |
| `tradeable_from` | The first day he can be traded, or `none` if he has no wait. After a waiver claim, count it the way rule T16 says. For a player who came in a sign-and-trade with a raise above 20% and Bird rights, add the later day that some sources give, such as `none, maybe 2027-01-15` or `2026-12-15, maybe 2027-01-15` (rule T11). In between, the answer is "likely legal". It has to be later than the first day, and it stays after a trade, a claim or an extension. Leave it out for a new deal |
| `wait_rule` | The rule behind that day: T11, T12, T16 or T17. Empty when there is no day |
| `combine_from` | The first day his pay can be combined with another player's (rule T13), or `none` |
| `can_veto` | `yes` if he can block a trade (rule T14) |
| `cannot_go_to` | The team whose offer his own team matched within the last year. More than one goes with spaces between them. He can't be traded there even if he agrees (rule T14). `none` for everyone else. There is no column for the day the year ends, so if that is before June 30, leave this and `can_veto` empty |
| `traded_away_by` | The teams that traded him away since the day after the last Finals game, or `none` (rule L13, by-law 4.05(b)). Write each with the day of the trade, such as `LAL:2026-07-10`, with spaces between them and the last trade last. A team that did it twice is there once, with its last trade. Without the day the answer can't name it. Once he is waived, take out the team that traded him, or his draft rights, to the one that waived him, and put `:waived` after any others, such as `LAL:2026-07-10:waived`. If only his draft rights were traded, before he signed, put `:rights` after it. Both give "likely legal" |
| `max_percent` | For a player with a trade bonus, the percent of the cap that sets his maximum: 25, 30 or 35 by years in the league, or anything from 25 to 35 if his deal has a higher maximum (rule T9). Only matters near the maximum |
| `pay_last_season` | His salary last season, or 0 if he had no regular deal then. A trade bonus can lift him to 105% of it (rule T9), and so can a new deal once he is let go (rule S9). Only matters near the maximum. Empty when it isn't known |
| `two_way_ends` | The last season of his two-way deal: this one or the next, such as `2026-27`. After the regular season one that ends this season can't be traded (rule T10). While only one source has it, write whose word it is too, such as `2026-27, only BALLDONTLIE`: the answer is then "likely". Sources that copy each other count as one. Empty if nobody says, and for everyone who isn't on a two-way deal |
| `years` | His years in the league, written as in `free_agents.csv`. Once he is let go, they set the least and the most he can sign for (rules S8 and S9). Empty when it isn't settled, and nobody can then sign him in an answer |
| `two_way_free_agent` | For a player on a two-way deal: `yes` if he signed that deal as a free agent, or `no` if he signed it with the team that held his draft rights. A trade or claim since then doesn't change it. If he gets a regular deal with under two years in the league, `yes` makes him count for more in the tax and apron totals (rules M3 and S18). Empty if we don't know, and then the answer says so. It doesn't matter with two years or more, so it can stay empty. Empty for everyone who isn't on a two-way deal |
| `source` | Never empty |

## rookie_extensions.csv
One row for each player with a new extension of his rookie deal that hasn't started (rule L12). Until it starts, a team that gets him in a
trade has to fit his average pay over this season and the whole extension, while his old team still counts this season's pay. His pay in
`salaries.csv` stays as it is. A player with `rookie_extension` set to `yes` in `trade_facts.csv` and no row here is "can't tell" in a trade.
The data can go without this file, and then `format-changes/rookie-extensions.json` says what answers that changes.

| Column | What it holds |
|---|---|
| `player_id` | The player. He has an extension in `trade_facts.csv` too |
| `starts` | The extension's first season |
| `first_pay` | What its first season pays, without bonuses he isn't likely to earn. For a maximum deal write `25%`: nobody knows next season's cap yet, so the rule assumes one. Empty if we don't know, and then only an answer that needs it is "can't tell". Leave it empty too if the first season and its unlikely bonuses could pass the maximum together |
| `total` | What all its seasons pay, with option years in and bonuses he isn't likely to earn left out. Written the same way as `first_pay`: dollars, or for a maximum deal the seasons added up as a percent of the cap, such as `145%` for five seasons with 8% raises. Empty if we don't know |
| `seasons` | How many seasons it has, with any option year |
| `trade_bonus` | The percent he is paid if he is traded, such as `15`, or `10, up to 2000000` if the deal has a limit in dollars. 0 for none, or once it has been used. While only one source says there is none, write whose word it is too, such as `0, only Hoops Rumors`: an answer that would be "legal" is then "likely legal". Empty if we don't know. It goes here and not in `trade_facts.csv`, which is for the deal he is on now |
| `most_this_season` | For a player with a trade bonus: 120% of his rookie scale amount this season. The bonus can't lift his pay this season above it. Empty if he has no bonus, or if we don't know |
| `going_by` | Whose word the pay is, while that isn't confirmed. The answer is then "likely". Empty when it is |
| `source` | Where it comes from |

The daily update adds a row when a player signs an extension of his rookie deal, and sets `trade_bonus` to 0 when he is traded. It can't see whether
the deal is a maximum one or has a trade bonus, so it asks a person. A row whose extension has started, or whose player has no deal now, changes nothing.

## bonuses.csv
What each bonus is for, so it can be judged again on a new team (rule M9). One row for each bonus and season. A player
with bonuses but no row here is one whose bonuses we know nothing about.

| Column | What it holds |
|---|---|
| `player_id`, `season`, `amount` | Whose bonus, when, and how much. Next season's matter for every player, because a bonus he is expected to earn still counts when his base pay isn't guaranteed (rule T20). Seasons after that only matter for a player with a trade bonus. With no row for a later season, all his pay then is base pay |
| `counts` | `yes` if it counts in his `cap_hit` now, or `no` if it is in `unlikely_bonus`. This season's rows have to add up to `likely_bonus` and `unlikely_bonus` |
| `own_part` | Did the player do his own part last season: `yes` or `no`. `yes` too if there is nothing for him to do. Empty if we don't know |
| `team_part` | What his team has to do: `round 1` (make the playoffs), `round 2`, `round 3`, `finals`, `champion` or a number like `49 wins`, with commas between them if it's more than one. `none` if it doesn't depend on the team. Empty if we don't know |
| `all_known` | `no` if part of what it's for isn't published. If what is known already fails, the answer goes by that and says what it rests on. If not, it's can't tell |
| `condition` | What it's for, in words. Empty if nobody has published it |
| `source` | Never empty |

## team_results.csv
`team`, `season`, `wins`, `reached` (`missed`, `round 1`, `round 2`, `round 3`, `finals` or `champion`) and `source`. Only
last season matters. A team with no row is one we don't know, and then a team bonus can't be judged there.

## games.csv
The regular season's finished games, one row for each. If several teams claim a player, the one with the worst record on the day he was waived
gets him (rule S16), so the records are added up from here. Without rows the answer says we can't tell who comes first. Nothing else reads it.

| Column | What it holds |
|---|---|
| `day` | The day in the United States |
| `home`, `away`, `winner` | The teams' ids. Leave out the NBA Cup final, which isn't a regular-season game. The other Cup games are in |
| `source` | Never empty |

One row has `none` for all three teams. Its `day` is the last day the results are complete, also if nobody played then. No game can be after it.

The daily job writes this file, not the records of moves: it isn't built from the starting point, and undoing a day leaves it alone.

## postseason.csv
Which teams are still playing once the regular season is over (rule T21), and how many players each can have (rule T15).
One row for each team. It has no rows before that. A team with no row is one we don't know, and then a trade that sends its
players is "can't tell". Fill it in from the day after the regular season.

| Column | What it holds |
|---|---|
| `team`, `season` | The team's id, and the season |
| `status` | `missed` (not even in the play-in), `still in` (the play-in or the playoffs) or `out` |
| `out_on` | For `out`, the day of its last game. For the champion too. Empty otherwise |
| `checked_on` | For `still in`, the last day someone checked that it is. Empty otherwise |
| `roster` | The ids of the players on its playoff roster, up to 15, with spaces between them. Two-way players can't be on it. Empty if we don't have it, and for `missed` |
| `source` | Never empty |

`still in` is only sure on the day in `checked_on`. On a later day the team may be out, so the answer is "can't tell".

## reported.csv
Trades in the news that aren't official yet. The file is optional: without it there are none, and adding it doesn't change
the format. It never changes a roster. One row for each team in the trade, with the same `trade` on each.

| Column | What it holds |
|---|---|
| `trade` | A short name for it, such as `goats-herons`. People can type it |
| `reported_on` | The day of the report |
| `team` | The team's id |
| `sends` | What it sends, typed as in `cap trade` but with ids for players: `9068, 2028 second`. With three or more teams each thing says who gets it: `9068 to RDG`. `nothing` if it sends none |
| `reporter`, `link` | Who reported it, and the story. The link starts with `https://` |

A mistake in it stops the load like one in any other file. A trade that no longer fits the rosters doesn't, because that is
how it looks once it's official: a player has changed teams, or a pick's draft is over. It then gives no notes, and asking
for it says what doesn't fit. Take it off the list then, and when the deal is dead.

## reported_signings.csv
Signings in the news that aren't official yet. Optional too: without it there are none, and adding it doesn't change the format.
It never changes a roster, a salary or a cap sheet. One row for each player. If a newer report says something else, replace the row.

| Column | What it holds |
|---|---|
| `player_id`, `team` | Who signs, and the team he agreed with |
| `seasons` | How long the deal is, from 1 to 5, counting this season and any option year |
| `salary` | This season's pay in whole dollars, or `minimum`. Empty if the report doesn't say. Then `cap reported` gives the most the team could offer for that many seasons, and says so |
| `reported_on` | The day of the report |
| `reporter`, `link` | Who reported it, and the story. The link starts with `https://` |

Raises, bonuses and options aren't on the list, so a check of reported pay leaves them out and says that. Leave out two-way deals,
which this list has no way to write, and 10-day and sign-and-trade deals, which the signing check doesn't do. A team's own two-way player who gets a regular deal can be on it. People can type the player's name, or the signing's own name, which is his
id and the team's name: `9101-gulls`. No trade in `reported.csv` can have that name. A mistake stops the load. A player who is under contract again doesn't: that row gives no
notes, and asking for it says why. Take it off the list then, and when the deal is dead.

## cash.csv
Every payment of cash in a trade since July 1, one row for each (rule L11). The league's log never shows cash, so this comes from
reports. A team with no row has sent and gotten none that we know of. The totals can't be over the yearly limit, and a team that
sent cash this season can't have `none` in `hard_caps.csv` (rule M4). In a day's record, both rows go in the trade's own move.
Cash that only goes if a pick stays counts in full too, so it gets a row. The lock it brings is only our own reading, and
`hard_caps.csv` can't say that yet, so ask before adding one.

| Column | What it holds |
|---|---|
| `date` | The day of the trade. Only this season's payments count |
| `from_team`, `to_team` | Who paid, and who got it. Two payments between the same teams on one day go in one row |
| `amount` | In dollars. Empty if cash moved and nobody said how much: a trade that adds to that total is then "can't tell", unless it's over the limit without it |
| `checking` | Empty when the amount is confirmed or unknown. If only one source has it, which kind: `news story`, `Capsheets`, `BALLDONTLIE` or `ESPN`. Near the limit the answer is then "likely" |
| `source` | Never empty |

## Records of moves
All of the files but `games.csv` are built from a starting point plus one record for each day with official moves, so nothing is typed over and
any day can be taken out again. `build` in `src/nba_cap/records.py` does it. `made-up-records/` has two example days that go
with the made-up league. The real records are in the private repo, in `moves/`.

A record is one day's file, named after the day of its moves in the NBA's log, such as `2026-12-28.json`. It holds
`{"moves": [...]}`, and `as_of` becomes the day of the last one. An empty list says that nothing moved up to that day.

| In a move | What it holds |
|---|---|
| `what` | What happened, in a sentence |
| `official` | Links that show it's official: the NBA's log, a team's or the league's announcement, or a story about one |
| `facts` | Each fact it changed, in order |
| `log` | The league's own names for the move in its log, such as `Waive 9`. The daily job skips a move that has one here. Can be left out |
| `note` | Can be left out |

| In a fact | What it holds |
|---|---|
| `file` | Which of the csv files it's in. Not `games.csv` |
| `add` | A new row, with every column this data has. Or: |
| `change`, `from` and `to` | Enough columns to find one row, then the old and the new value of each column that changed. Or: |
| `remove` | Enough columns to find one row to take out |
| `state` | `confirmed`, which needs links to two different sites or one and a `rule`, or `being checked`. Whether the two copy each other is for whoever writes the record to check |
| `sources` | The links. They fill the row's `source`: a new main value, such as `cap_hit` or a pick's `owner`, replaces the old links, and any other change adds to them |
| `rule` | The rule in `rules/rules.json` that allows only this, such as S17. Can be left out |
| `checked` | The day someone last looked at those links |
| `note` | Can be left out |

- A contract with several seasons has a row for each, so each needs its own fact.
- The build stops, and says which record is wrong and why, if a player, team or row isn't there, a player ends up on two
  teams, a row is added twice, an old value doesn't match, or the files that come out don't follow this page.
- It can't see a move that is only half written down, such as a trade that leaves out the new waiting dates.
- A salary that is being checked needs `checking` in its row, so a cap sheet or a player's contract can say so. A trade or signing that rests on it
  is then "likely legal" or "likely not legal". How far off it can be depends on `checking`, `just_changed` and the season
  (`off_by` in `src/nba_cap/unconfirmed.py`). An exception says it in `unclear`, and the `amount` beside that has to be our best
  figure. A pick says it in `unclear` too, and is "can't tell".
- What a team owes someone it waived is $0 if another team claims him (rule S16). Until we know he cleared, `guaranteed` says
  `yes unless he was claimed`, and `checking` has the source of the amount. $0 is then tried, and nothing higher. If the amount
  itself isn't sure either, it's `yes unless he was claimed. The amount isn't sure either`, and the usual range up is tried too.
- The row in `free_agents.csv` of a player who was just waived is being checked until we know he cleared, and `cleared` says what we go by. A
  confirmed one has `yes`, or leaves it empty if he wasn't waived.
- In `cash.csv`, an amount that is being checked needs `checking`, and a confirmed one leaves it empty.
- In `departures.csv`, `required_offers.csv`, `let_go.csv`, `draft_rights.csv`, `rookie_extensions.csv` and `two_way_seasons.csv`, a fact that is being checked needs `going_by`, and a confirmed one leaves it empty. A `let_go.csv` row without a "yes" can also be open with an empty `going_by`, when only the day isn't known. The answer is then "likely", such as "likely not legal" for a player let go. `two_way_ends`, `years`, `tradeable_from` and an extension's `trade_bonus` say it in the cell itself.

## Saved days
What each source said on one day, already read into this form. `run` in `src/nba_cap/daily.py` takes the day, this, the
starting point's files and the records so far. It gives back the records, the league files and a report, and it never goes
online. `made-up-days/` has examples, and the real ones are in the private repo, in `saved-days/`.

| Name | What it holds |
|---|---|
| `log` | `link`, and `lines` from the NBA's log. Each has `id` (the league's name for the move), `day`, `kind` (`waive`, `claim`, `signing`, `trade` or `conversion`), `team`, `player_id` (0 for "draft consideration") and `text`. A trade has one line for each player or pick a team got, all with one `id`, and each says who sent it in `from`. The live job adds `slug`, his name in the log's links. Include older signings: a deal signed during the season is counted from that day |
| `stories` | A list. Each has a `link` and its `claims`. The live job adds `title`, `published` and `text` |
| `pages` | A list. Each has a `source` (`Capsheets` or `BALLDONTLIE`), a `link` and its `rows` |
| `again` | The league's names for recorded moves that aren't settled, and whose salary pages were all read today. The job works these out again. Without it, none |
| `announced` | Can be left out. Moves the log missed, as lines like the log's, each with the `link` of the announcement. One the log has too is ignored |
| `rights_trades` | Can be left out. Trades of draft rights that the log and the league's roster pages leave out, each with `player_id`, `team` (who sent them), `traded_to` and `day`, in the order they happened. When he signs, every team that sent them goes in `traded_away_by` (rule L13). For a player the starting point has a row for, they only say who got him. A trade that is in his row in `draft_rights.csv` too counts once. If he was waived before it was written down, change `traded_away_by` in his `free_agents.csv` row too, in a move of its own: the job never changes that cell once it's filled in |
| `rosters` | Can be left out. Where a site has every player: `source`, `link`, `rows` (`player_id`, or empty if his name fits nobody, `name` and `team`), `before` (who was already different the last time, by id or name) and `stories` (the newest one about each of them). The live job adds `different`, who is now |
| `schedules` | Can be left out. One for each team with a 10-day deal: `source`, `link`, `team` and `games`, the days it plays, by the date in the United States. A game that was put off and has no new day isn't in it |
| `team_news` | Can be left out. What teams announced: `stories` from their own pages (`team`, `title`, `link`, `published`, `changed`, `said`, the sentences used, and `moves`), `elsewhere`, Hoops Rumors' stories that say a team announced a move, and `before`, the moves that already weren't in the log on an earlier day. The live job adds `missing`, which ones aren't today |
| `waivers_end` | Can be left out. The rows of `waivers_end.csv`, below |
| `results` | Can be left out, and the job's core doesn't use it. What changed in `games.csv`: `source`, `link`, `through`, and the games that are `new`, `corrected` or `gone` |
| `experience` | Years in the league, by player id, for someone whose `years` are empty in our own files or rest on one source. Only put in a number that two sources agree on, because it is saved as confirmed. The live job does not fill this in, and asks a person instead. Without either, a waived player on a minimum deal shows the least he can count |

A claim or a row has `player_id`, `team`, `season`, `amount` and `what`: `dead money`, or `salary` if the page still has him
playing there. `trade exception` is what a team has left of one, and `player_id` is then the player it traded to get it. A claim can also have `rounded_to`, such as 100000 for "$1.6 million", and `credits`, a list of who the story says
it got the amount from. If anything is missing or can't be read, or the log is empty, the run changes nothing and says why.

`salary` is pay in the season named, this one or a later one. `total` is a whole deal, from `season` on, and needs
`seasons`, how many it covers. A deal's terms have `says` in place of `amount`:

| `what` | `says` |
|---|---|
| `exception` | What the team paid him with: `minimum`, `full mid-level`, `taxpayer mid-level`, `room mid-level`, `bi-annual`, `disabled player`, `trade`, `cap room` or `bird rights` |
| `option` | `none`, `player option`, `team option` or `mutual option`, for that season |
| `guaranteed` | `yes`, `no` or `partly, $1,000,000`, and it can end with `, until 2027-01-10` |
| `cleared waivers` | The day he was waived, once a source says outright that he cleared. The live job finds this in Hoops Rumors' stories by itself (`src/nba_cap/cleared.py`) |
| `waivers end` | The day his waivers end, once a source says how long he is on them, such as "on waivers for three more" days. "Two" only counts in a story from a later day. The live job finds this too (`src/nba_cap/waivers_end.py`) |

What the job does with each kind of move:

| Move | What changes |
|---|---|
| Waiver | His pay becomes dead money. It is being checked until we know he cleared waivers, even if two sites print it: a source says so, the log shows him signing as a free agent, or it shows no claim two days after his waivers end (`QUIET_DAYS` in `src/nba_cap/daily.py`). They end after two days, or three if he was waived after 5 PM ET (S17). The day is known from a row in `waivers_end.csv`, his team's announcement before 5 PM that day, a story, or a signing on the second day. If none of these is there, or they don't agree, the first day is used, `free_from` and `ended` are being checked, and so is this season's amount if it's only right for one of the two days, even if two sites print it. `to_check` then asks for the hour. If his team announced the waiver up to three days before the log's day (its own page or `announced.csv`), everything counts from the day of the announcement, `to_check` says so, and the hour of the announcement shows nothing. A day that only one site's stories give is used and stays being checked. When a person adds or changes a row in `waivers_end.csv`, the waiver is worked out again, also if it was settled. `cleared` in `free_agents.csv` is filled in and settled by the same test, for a two-way player too. `traded_away_by` there is what his `trade_facts.csv` row had, once this waiver counts (rule L13). His contract goes to `on_waivers.csv` until he clears, and a trade that brought him there is marked as waived in `last_trades.csv`. He gets a `let_go.csv` row that doesn't say yet if he was bought out or stretched, and `to_check` asks. A person answers with a `change` to that row in a record, and can do it again when a stretch comes later. The job never writes over the answer. He gets a `departures.csv` row too, with what his contract guaranteed, and `to_check` asks if nobody printed that and it matters. A player in his first season also gets a `required_offers.csv` row that says `none`, if he had a two-way deal or one for more seasons. After a deal for one season, or one that was turned into a two-way deal, `to_check` asks a person, unless he has a row already. If he was claimed by the time the job runs, the claim covers both |
| Trade | Players, bonuses, exceptions, hard caps, dates, each player's last trade, and a `departures.csv` row with what his contract guaranteed. A two-way player gets a `two_way_seasons.csv` row for his new team. Picks a team could have sent are marked unclear |
| Signing | His `free_agents.csv` row goes. Who traded him away is worked out again for `trade_facts.csv`, from his row in the data we started with, the log and `rights_trades`, and `to_check` says so if that isn't what his `free_agents.csv` row had. His pay, with his years in the league for a minimum deal. A deal for the rest of the season can also cover the next one, so a source has to say which amount it is. Then the exception the team used, any hard cap, his holds, and when he can be traded. If nobody says what the team used, every exception it could be shows as being checked and none gets smaller. A hard cap can't be marked as unsure, so one that isn't sure goes to a person, and a team that had none stops showing as having none. An option from one source is written down with a note, and a guarantee only with two sources |
| Two-way deal | The roster, a `two_way_seasons.csv` row for this season, and no team salary. `two_way_ends` stays empty, because the log doesn't say how long the deal is. A person fills it in once that is known, and `two_way_free_agent` too for someone with under two years in the league |
| 10-day deal | The minimum for the days it lasts: ten, or until the team has played three games if that is longer (rule L14). The log has no line for its end, so the job works it out from the team's schedule. It takes him off the roster the day after, and what it paid still counts. He was neither bought out nor stretched, and `let_go.csv` says so |
| Two-way turned into a regular deal | Like a signing. This season gets its `two_way_seasons.csv` row if it has none. The tax top-up goes by `two_way_free_agent`. If that is empty it counts, and `to_check` asks |
| Claim | Every season of his deal moves to the new team, and his old team owes nothing. His `let_go.csv` row goes too, but his `departures.csv` row stays and says who claimed him. A two-way player gets a `two_way_seasons.csv` row for his new team |
| Extension | This season stays as it is. If only the total is printed, the split with 8% raises is our estimate and still being checked. Raises over 8% are never confirmed, here or for a signing |

These go to the owner: rookie scale and substitute deals, a regular deal turned into a two-way one, and anything signed after the regular season. For a deal turned into a two-way one, that person also adds the `two_way_seasons.csv` row.

**When a 10-day deal ends:** the record's `note` says it, such as `It ends on 2027-02-24, by` and the link of the schedule. Each run compares that with the newest schedule for 30 days
after he signed. If a game was moved, the end and his pay move with it and `to_check` says so. If he was already off the roster, he is put back
until the new day. If a later move rests on the old end, nothing changes and a person is asked. Without a schedule the job goes by the end it wrote
down before. If there is none it says ten days, and marks the pay as being checked. A deal that reaches the team's last regular-season game goes to the owner,
unless the team already has 15 players and nobody left that day. Then it can only be a hardship deal, and it ends with the season. The log never says which deals those are.

A story's claim about a pick has `what` as `pick`, then `team` (whose pick it was at first), `year`, `round`, `from` and `to`.

A page can also have `team`, with `total`, what the site says the team's players and dead money add up to, and `locked`: the apron
it shows the team locked under, `first apron`, `second apron` or `none`. Its trade exceptions and `locked` count for a trade
only once the page has the players the team got and not the ones it sent. `unmatched` and
`not_read` are lists of what went wrong while the day was read, and they go straight into the report.

Some things change on a known day without a move. From January 10 all pay for the season is guaranteed (rule S17), so every
regular deal still on a roster becomes `yes`. The day is `pay_guaranteed_from` in `rules/figures.json`. A deal with another date of its
own, such as `until 2026-12-30`, is left to that date and becomes `yes` on it. If the log is late with a move from before
that day, the job takes the guarantee back and works out the move first.

Until rule T16 is confirmed, `to_check` also says when a claimed player is traded before the first day we allow.

The report has `changed`, `looked_again` (recorded moves that got a better number, if they're `settled` now, and if all that's new is that he cleared waivers, `only_cleared`), `open` (every
move that is still being checked, with what is open and how many picks), `to_check` (moves that went in with something only a person can settle, such as which pick moved), `needs_owner` (moves the job can't do), `ahead_of_the_log` (a site shows a player as waived and the log
doesn't, so he stays), `payrolls` (teams whose total isn't the site's, and which players differ), `locks` (teams a site has under another apron), `rosters` (players a site has somewhere else than we do), `announcements` (moves a team announced that the log doesn't have), `unmatched` (names that fit
no player or more than one), `not_read` (sources that were down, changed or much smaller than last time) and `failed`.
A site's total is its own rows added up, so `payrolls` is a warning and never confirms an amount.

**Looking again:** a move in `again` is worked out from the day before it, with what the sources say now. It replaces the old
version only if everything that was confirmed stays the same and no pay has a weaker source or loses a part. If a later move
rests on the old number, nothing changes and a person is asked. Only records are looked at again. What was still being
checked in the starting point stays as it is. If the confirmed pay is further from the old number than we allow for, the
fact gets a note that says so, and so does `to_check`. A fact that a later move replaced isn't open any more.

## The practice copy
`update` in `src/nba_cap/collect.py` reads today's sources, saves what each one said and runs the job. It only writes in the
folder it is given. In the private repo that is `practice/`, or the whole repo once runs are saved there ("Saving a run"
below), and the command is `python3 run_day.py`. The league files there are a whole league, so `NBA_CAP_DATA` can point at it.

| In the folder | What it holds |
|---|---|
| The league files, with each `format-NAME.txt` | The starting point with every record in the practice copy's `moves/` |
| `moves/` | A copy of the real records, plus the ones the job added |
| `player_links.csv` | Starts as the real one, and links made by hand in the real one always count. Which player each site means: `source`, `theirs` (the site's id for him, or his name if it has no ids, or for Hoops Rumors the end of his page's address), `player_id` and `how` (`name` if the job linked him, `by hand` if a person did) |
| `saved-days/DAY/TIME/` | One run, by New York time: each page as it came, `evidence.json` (a saved day, plus `read_at` and `sizes`, how many rows each source had) and `report.json`. The log is cut to this season. No run writes over another |
| `told.json` | What the owner has been told, so that it's said once, and since when each move is open |
| `undone.json` | Moves a person took out, by the league's name, with the day. The job leaves them out. Delete a line to let it try again |

It reads the log and every team's news page, then only the pages for teams and players in moves that are new or still being checked, and the schedule of each team that signed a 10-day deal in the last 30 days. Once a week it also reads BALLDONTLIE's list
of every player and compares all rosters. A new difference is looked at again the next day and only then reported, because the
log can be a day behind. Someone the log moved in the last three days is left out. A difference never changes a roster. `src/nba_cap/pages.py` has a reader for each
source, and `src/nba_cap/web.py` lists the only five sites it may ask, follows robots.txt and waits 3 seconds between pages.

**Results:** every run reads BALLDONTLIE's list of the season's games up to today and writes `games.csv` again (`src/nba_cap/results.py`), so no game is in twice and
a corrected score replaces the old one. Games that were put off or aren't over don't count. The results are complete through yesterday, or the day before the first game that should be
over and isn't. First the games have to add up to the site's own standings for every team. If they don't, the file stays as it was and `not_read` says which teams. The pages
themselves aren't saved. Once the last day of the regular season is in, nothing more is read.

**Announcements the log missed:** every run reads the news page of all 30 teams (`news` in `src/nba_cap/team_ids.json`, because
there is no single address), then each story of the last ten days whose title could be about a move. A story is read once, unless it
changed. `src/nba_cap/team_news.py` takes a move only from a sentence in which the team itself says it did it, so a report, a plan, a game
story, an injury or a coach's contract gives nothing. A move that isn't in the log or `announced.csv` is reported on the second day, with
its link and a finished line for `announced.csv`. It only reports: a person checks the line and adds it.

- A player whose name fits nobody, or more than one, or who is waived by a team we don't have him on, is a question without a line.
- A trade or an extension comes with its link only. A move that only Hoops Rumors has gets its story and no line.
- Teams often don't name the kind of deal. The line then has the log's usual name, and says so. From 2023-24 to December 2026 the log called every
  deal signed during the season two-way, 10-day, rest-of-season or an extension, also one for several years.
- In September and October it also finds training camp signings, which the log leaves out.
- Some wordings aren't understood, such as a list of moves or "X has signed with the Herons", and a trade or extension only Hoops Rumors has isn't in the report.
- The day is New York's date of the story, or the day the team gives for the move.
- A page that is down, moved, has no stories or lost most of them is in `not_read`. It's never taken as no news.
- Not every move is on these pages, and some reach back only a week. The 76ers and Nets post few stories there. So this finds more, but not all.
- Whole pages aren't saved, only titles, links, days and the sentences used. What nba.com's terms say is in `docs/research/nba-com-terms.md`.

**Names that end in Jr., Sr., II, III, IV or V:** Hoops Rumors leaves the ending out of the address of many players' pages. So if the page with it isn't there (404), or the
site sends us to the one without it, the job reads that one. Any other failure is only reported. The page without it can be a father's or someone else's, so a story
on it counts only if it writes his name with the ending, or writes no ending and names a team he is or was on (Hoops Rumors never writes
Jimmy Butler's III). The team isn't enough if someone else in our data has the same name without it. If no story counts, `not_read` says so.
He isn't `cleared waivers` if the story also names someone with another ending, or has his name both with and without the ending. A story
that never writes the ending has to say that his team waived him. When it isn't clear, he waits for the two days.

**Another first name:** Hoops Rumors calls a few players something else than the log does, such as Ron Holland for Ronald. The report then says
that his page isn't there, or is about someone else. A person adds a line to the real `player_links.csv`: `Hoops Rumors,ron-holland,1641842,by hand`, where `theirs`
is the end of the page's address. Only that page is read from then on, and its stories are searched for the site's own name for him. His Jr. or III from the log still
counts, so a story about a relative with that name doesn't clear him. Look at the page first, because a father can have one too. A line taken out of the real file is gone in the next run.

**Two players with one surname:** if a story also names another player we know of with his surname, a sentence with only the surname clears neither of them.
One with the full name still does. A shorter or longer first name counts too, such as Ron for Ronald, but not for a coach: Mike Brown isn't Mikel.

Nobody reads the amounts out of the stories yet, so until #54 their `claims` can only say `cleared waivers`.

## The separate check
`src/nba_cap/separate_check/` works every move out a second time without the daily job (#185). It reads the sites with its own
code, starts from the starting point's files and never sees the job's folder. `SHARED` in its `__init__.py` is everything the
two have in common. In the private repo the command is `python3 separate_check.py`, and the files go in `separate-check/DAY/TIME/`.

| File | What it holds |
|---|---|
| `sources.json` | What each site said, already read into rows. The stories' text isn't kept, only the sentence that says what happened |
| `answers.json` | `saved_at`, `code` (the version of the public code), `today`, `moves` (each one in the log, and where else it was found), `facts`, `open_picks` (every pick a trade could have moved without the list naming it, and who could have it now) and `outside_log`, stories about moves that the log doesn't have |
| `compared.json` | Added by the second step: every fact with both answers and a status, which answers were compared, and the `serious` ones |

What it works out:

- which team a player is on and how, when his waivers end, and whether he cleared them (S16). It looks for what shows the hour by itself
  (`separate_check/hours.py`), and shares only `waivers_end.csv` with the job. If nothing shows it, the day is `not checked`, and any day but the two it can be is serious
- every season of every deal: one that is traded or claimed goes along as it is, and nobody else's changes
- what a team owes someone it waived (S17). An amount that is only on Capsheets is never enough: our own math has to give it too
- what each team has left of its trade exceptions (T1 to T8)
- who can get each pick after a trade and the protection it moved with (#206). The log only says "draft consideration", so this comes from
  Hoops Rumors' list of the season's trades, and only if every word about the pick is one the check knows. Nobody else's picks change
- who has a player's draft rights (P5), and whose hold he is: one ends when he signs (M5), and a first-round pick's goes along with his rights (M6)
- when a player can be traded (T11, T12, T16, T17) and combined with others (T13), who can't get him back (L13), and whose offer was matched (T14)
- an extension of a rookie deal (L12). It goes along in a trade or a claim, and its trade bonus is gone after the first trade
- what a team says in a story about one move that it also did, such as waiving someone to make room in a trade (#59)
- that an old row in `linked_firsts.csv` is gone once one of its picks was traded

What stays `not checked`, each with its reason: what a new deal, an extension or a 10-day deal pays (#187) and the exceptions it used,
trade exceptions after a trade bonus, cap room, pay that wasn't guaranteed (L2) or a rookie extension (L12), a player one team waived twice, exceptions for
injured players and the trade that sends such a player (L15), and later seasons that could be given up or stretched. And:

- picks in a trade that the list doesn't have yet, calls not official, or describes in words that fit more than one pick. A wrong team that no trade
  could have given the pick to is still serious
- when a player can be traded after an extension that isn't of a rookie deal (T12), because it goes by what that pays, or after his deal became a
  two-way deal. A day that no rule gives is still serious
- when someone can be combined if his new team may have used cap room, what a new rookie extension pays, also after a trade, and a new row in `linked_firsts.csv`
- how picks go together, such as "the better of two", when the list says only which picks moved
- the rookie extension of a waived player. It stays in the file until he signs or is claimed

What a pick turns into if it never arrives is left out of the list, so such a second-round pick is `for a person`. So is a pick whose words fit two answers.

What it doesn't look at: bonuses, vetoes, and the other columns and files, such as a pick's `frozen` and all of `departures.csv` and `let_go.csv`. `compared.json` counts the rows the job changed there in `rest`.

| Status | What it means |
|---|---|
| `same`, `different` | The two have the same answer or not. An amount can be $1 off |
| `only the job has it`, `only the check has it` | A move or a fact that the other one doesn't have. An option, a guarantee or an amount from before the moves that became confirmed is listed here too, because the log never shows those |
| `being checked` | The job itself says that it isn't confirmed yet. The note says if the two differ so far. Also what the job always leaves to a person, such as draft rights and the taker's own pick in a swap, while it still says what it did at the start |
| `not checked` | The check can't work it out. It never counts as the same |
| `for a person` | Every hard cap that is new, changed or gone, and a move that may have brought one when the job has none as strict. The check doesn't decide these. Also what is right after a move that only a person or the list has, and a pick whose teams are right and whose words the check can't read |

`serious` is a wrong fact that the job calls confirmed, a move it missed or put on the wrong day, or a change with no move behind it. Nothing is compared
without the log, or when the two ran on different days or the job read more of the log than the check. A move that a person added in `announced.csv` is worked out like one in the
log. What is right then is `for a person` until the log has the move too, because only a person says that he made it. What is wrong is still serious.

## The trial
`src/nba_cap/trial/` runs the first trial of the daily update (#59). In the private repo the command is `python3 trial.py`, in place of `daily_update.py`, and
its top lists what else it does. A morning goes like this:

1. It stops, and runs nothing, if `daily.json` isn't on `practice`, or if this isn't what the trial began with: the version of the public code, every script of the
   private repo that the job or the check uses, and the names of the format changes. Once it's put right, the same day can still be run.
2. The daily update runs and saves as always. If its commit changed more than `practice/`, that could be a serious mistake.
3. The separate check runs in a copy without `practice/`, `moves/`, `saved-days/`, `trial/` and every older `compared.json`. Its answers are saved in a commit of their own.
4. Only then are the two compared. What came out is saved in `trial/`, and one message says what the job did and how it came out.

| In `trial/` | What it holds |
|---|---|
| `DAY/TIME.json` | One morning: its `day` and the time (`at`), `attempt` (which try it belongs to, 0 for a practice run), the `code` version, if the job's run was `saved`, where the `job` and the `check` saved theirs, `why` something didn't work, who the job calls `cleared`, what to `look` at by hand, `rows` (a short code for each row of four files, to see the new ones the next time), what the job changed `outside` the practice copy, and `missed`: why the announcement finder missed a move |
| `trial.json` | The trial being counted: `first_day`, `code`, `scripts`, `before` (what was there already, so it isn't counted), `earlier` tries, and `over`, why it ended |
| `looked.csv` | What a person found for each thing to look at: `attempt`, `code`, `verdict` (`right` or `mistake`), `why`, `link`, `day` and `about` |
| `report.md` | The report, written again after every day of the trial and everything a person looks at. Its first line says if it's finished |

How it stands is worked out again each time from every saved day (`record.py`), so nothing is lost if it's gone the next day.

- **Passed:** 14 days that count, the newest one among them, 10 official moves that the log got after counting began and the job did, nothing left to look at, no move in
  the log that the job hadn't read yet, and no story about a move that the log can still get. A trade is one move. What the job left to a person, or a person added, isn't one of the ten. Nothing switches on by itself then, and the version stays fixed until #60.
- **A day counts** if the job saved its run, the two were compared, and the check could read Hoops Rumors' page of moves and the news of all but three teams or fewer.
- **Could be a serious mistake:** everything the comparison calls `serious`, an official move that neither the log nor the finder had by the second day, a player called
  cleared who was claimed after all, and a day without a run. If the same one is gone for a day and comes back, it has to be looked at again. Each holds up the trial until a person settles it. `right` needs a link. `mistake` ends the trial: the day is
  saved as a test, the cause is fixed, and it starts again from zero.
- **To look at by hand:** new rows in `departures.csv`, `let_go.csv`, `required_offers.csv` and `waivers_end.csv` (both programs use that one, so a wrong row would be in both), a trade of a player with a new rookie extension (#204), a waiver of a player with a Hoops Rumors page
  by hand (#236), a story about someone we can't name, and a team whose news the check couldn't read five times in a row.
- **The second day** is two days after the move. A run that late is the second one that could have it. What the finder reads after that run is too late, so that's when a
  miss is counted. If no run was made that day, it can stay unknown if the log had the move in time.
- **Why the finder missed a move:** `wording` if a story on the team's page says it (the title and the sentence are saved), `only Hoops Rumors` for a trade or an extension
  that only that site has, `not known` if a page or a story that could have it wasn't read, and `not on the pages` for the rest. The ticket has when each one leads to a new ticket, and the message says when one is due.
- **Before it begins,** every run is a practice run that counts for nothing. `start` needs the newest one to count, with this version of the code and nothing wrong in it, and every possible mistake from practice to be settled, and the first day is the one after it. What was there already isn't counted, except a story whose move the log could still get.
- **If a day is missed,** `python3 trial.py missed` says so. That's also when the job ran and the day doesn't count.

## announced.csv
A move the NBA's log missed, added by a person once the team or the league has announced it. It's in the private repo, and
`update` takes its text. The job then does the move like a line of the log, with the announcement as its link. If the log has
the same move and kind of deal within three days, and nothing else of his in between, the log's line counts and the job doesn't do it twice.

| Column | What it holds |
|---|---|
| `day`, `kind`, `team`, `player_id` | As in the log. `kind` is `waive`, `claim`, `signing` or `conversion`. A trade needs a record by hand |
| `name` | His name, to find the stories about him |
| `text` | The move in the log's own words, such as "Utah Jazz signed guard NAME to a Two-Way Contract." The kind of deal is read from it |
| `link` | The announcement on the team's own pages on nba.com. The league's news (`nba.com/news/`) isn't accepted, because it has reported deals too, and neither is a link that says it's a report or a plan |

## waivers_end.csv
When a player's waivers end, once a person has looked it up (rule S17). It's in the private repo, `update` takes its text, and the
separate check reads it too. It decides over everything else, so correct a wrong day here. Most waivers need no row.

| Column | What it holds |
|---|---|
| `team`, `player_id`, `waived` | The waiver, with the log's day, or the day his team announced it if that was earlier |
| `ends` | Two days after `waived`, or three if it was after 5 PM ET. Nothing else is accepted |
| `link` | One link that shows it. An announcement after 5 PM doesn't show that he was waived that late |

## Saving a run
`src/nba_cap/save.py` does a whole run: it gets the newest saved version, works in a copy that is thrown away, runs the private
repo's `run_day.py` and `check.py`, and saves one commit. If anything fails, nothing is saved and the message says what. In
the private repo the command is `python3 daily_update.py`. `daily.json` has the `name` and `email` for its
commits, and `saves_to`, the one setting:

| `saves_to` | What happens |
|---|---|
| `practice` | It works in `practice/` and saves that. There is a message every day |
| `approval` | It works on the real files. A change to the league, other than its results, goes to the branch `daily-update` with a pull request, and nothing is saved until that is merged. The next run starts over from the saved data, so there is only ever one waiting. A quiet day saves only what was read |
| `real` | It works on the real files and saves them |

`src/nba_cap/message.py` makes the message. What needs a person is said once. A move that is still open, or a site with another payroll or
lock, is asked about once, three days after we first saw it. A failure is said every day. Outside the trial a day with nothing to say has no message.

- `python3 daily_update.py undo DAY` takes that day's moves out as a commit of its own. If a later move rests on it, nothing
  changes and it says so. It is saved at once, also when changes wait for approval, because a person started it.
- `python3 daily_update.py missed` fails if today has no run that was saved or waits for approval. It doesn't run any of the job.

## Real moves for the main data
While the daily update saves to its practice copy, `src/nba_cap/main_data.py` offers what is new there for the main data, and a person
says yes (#261). In the private repo the command is `python3 main_data.py`, after the daily update. It prints what to tell the owner, or
`NOTHING TO SAY`.

- Everything the main data doesn't have yet is one pull request, on the branch `main-data`. It's made again from the newest main data each time, so
  there is never a second one. It names each move with its links, what is still being checked and what a person has to look at.
- It's only offered if the private repo's `check.py` passes. After a yes, `python3 main_data.py yes COMMIT` checks again and saves it. A yes counts for the
  commit that was shown, and that commit stays in the history. If the request has changed or was closed since, nothing happens and it says so.
- Use that command, never the merge button: GitHub can't stop a merge in the private repo while a check fails.
- Closing the request is a no for that day only. The moves are offered again the next day. To keep one out for good, say yes and then take it out by hand.
- The data's date (`as_of`) goes to the day before the newest run that read the whole log, also if nothing moved. That day then gets an empty record, and it needs a yes too.
  While an official move is known to be missing, a quiet day doesn't move the date, and the message says so.
- New results in `games.csv` come along game by game. A game that the main data has differently stays as it is, and the message counts those.
  From then on the same goes for a result that the practice copy corrects later. A game that someone deletes comes back.
- `from_practice.json` in the private repo says which version of each move was approved, and has the same for `games.csv`. If the main data has another version,
  a person changed it, so it stays. The difference is shown once, and again if the practice copy's version changes. The same goes for a move someone took out.
  If only links or notes differ, nothing is said.
- If more has happened since to a move that a person changed or took out, such as a claim after a waiver, a person has to add it by hand. It's named every day until then.
- A move that was undone in the practice copy is offered as taken out.
- A move that doesn't fit, because it rests on something a person changed, stays out. It's named every day until someone settles it. The rest goes on.
- If the daily update didn't run today, or its run had a problem, the message says so.
- It never writes in `practice/`, and only does something while `saves_to` in `daily.json` is `practice`. So turning on another setting turns this off.

## League bans
Players the league barred a team from getting (rule L18) aren't in these folders either. The league announces them, so they are
in `rules/bans.json`, one entry for each: the player's NBA id and name, the team, the day it was announced, the last day (`null` if the
league gave none), the league's words and the link. A wrong entry stops every league from loading. `cannot_go_to` in `trade_facts.csv` is
only for a matched offer sheet (T14).

## Cap figures
The cap, tax and apron lines, tax rates, minimums, matching amounts and season dates aren't in these folders. They are in
`rules/figures.json`, by season, and the lines must match the quotes in rule M1. A new season is a new entry there.
`last_finals_ended` is the day of the last Finals game of the season before. Add `finals_ended`, the same for the season itself, once
that game is played: rule L13 waits for it. `finals_not_over_before` is our own guess of the first day they could be over.
