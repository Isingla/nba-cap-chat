# AskGM

Ask about an NBA team's salary cap, a trade, a signing or a waiver, and get an answer with the rule behind it. The code works
out every rule and dollar. This will be a public website where an AI reads your question and the code writes the answer. Today it's a command line, `cap`.

**What works now:** cap sheets, contracts, trades between any number of teams, signings, waivers, claims, and several of those
in a row. **Not yet:** extensions, sign-and-trades, who gets more out of a trade, the chatbot and the website.
[STATUS.md](STATUS.md) has where we are and what's next. Newer news is in [.claude/rules/status/](.claude/rules/status/).

**The league in this repo is made up.** The real contracts, picks and exceptions are in a private repo until the sources' terms
let us publish them ([why](docs/adr/0001-data-in-a-private-repo.md)). Every example below runs on the made-up league.

## Start
You need [uv](https://docs.astral.sh/uv/). It gets Python and everything else by itself.

    git clone https://github.com/Isingla/nba-cap-chat
    cd nba-cap-chat
    uv run cap sheet Gulls

For the real teams, clone the private repo `nba-cap-data` outside this folder and say where it is. Update both together: if the code
is older than the data, it says so and stops. If the data is a step behind, answers that need the missing part say it isn't known.

    export NBA_CAP_DATA=/path/to/nba-cap-data
    uv run cap sheet lakers

## The commands
| Command | What it does | What you get |
|---|---|---|
| `cap sheet TEAM` | Adds up a team's books | Every salary, dead money, the three totals, the distance to the cap, tax and both aprons, cap room, the tax bill, any hard cap and why, exceptions, picks, draft rights, and contracts for later seasons |
| `cap player PLAYER` | Looks up a contract | His team and pay in each season, with options and what isn't guaranteed |
| `cap trade TEAM "SENDS" TEAM "SENDS"` | Checks a trade between two or more teams | A verdict, then for each team: what it sends and gets, how the salaries match or how far off they are, new trade exceptions, an injured player exception it uses or loses, pick problems, roster size and distance to the aprons |
| `cap sign TEAM PLAYER SALARY YEARS` | Checks signing a free agent, or moving a team's own two-way player to a regular deal | A verdict, which exception or cap room pays for it, what's left of that, any new hard cap, and the most the team can pay if it fails |
| `cap sign TEAM PLAYER two-way YEARS` | Checks signing a free agent to a two-way deal, for 1 or 2 seasons. It can't turn a training camp deal into one | A verdict, how many two-way spots are left, what he is paid, and when he can be traded |
| `cap sign TEAM PLAYER` | Finds the most a team can offer him | The amount, the number of seasons and what pays for it. If that brings a new hard cap, also the most without one |
| `cap waive TEAM PLAYER` | Checks letting a player go | A verdict, the dead money for each season, how low a buyout could take it, and when he clears waivers |
| `cap claim TEAM PLAYER` | Checks claiming a player off waivers, or what would happen if his team waived him | A verdict, what pays for him, the deadline to claim him, which teams come first if they claim him too, and when he can be traded |
| `cap reported NAME` | Checks a trade or signing that's in the news but not official | Who reported it and the link, then the same answer as `trade` or `sign` |
| `cap scenario MOVE then MOVE` | Checks several moves in a row | Each move's answer, then every team's totals at the start and the end |
| `cap form FILE` | Answers a filled-in form, the way the chat will | The same answer as the typed command, for each question on the form. A form that doesn't fit gets a question back |
| `cap extend`, `cap sign-and-trade` | Nothing yet | Always "can't tell" |

Nothing is ever saved. Every move is made up, and the rosters stay as they are. `uv run cap COMMAND --help` shows the exact wording.

## Read the answer
Every move gets one of these. If its rules come out differently, the one highest in this table wins.

| Verdict | What it means |
|---|---|
| NOT LEGAL | At least one rule is broken. The answer says which one, and often how to fix it |
| LIKELY NOT LEGAL | It breaks a rule, but that rests on something that isn't confirmed. The answer names it |
| WE SAY NOT LEGAL | No source settles the rule for this case, and our own call is no |
| CAN'T TELL | A fact or a rule is missing. The answer says which |
| WE SAY LEGAL | No source settles the rule for this case, and our own call is yes |
| LIKELY LEGAL | It passes, but that rests on something that isn't confirmed. The answer names it |
| LEGAL | Every rule we check passes. It can come with a condition, such as "if the Gulls first waive a player" |

At the end, "Not counted yet" is what we leave out, "Rules used" has a link for each rule, and the last line is the day the data is from.
The rule numbers, such as T1, are in the [rules list](rules/README.md).

If a name fits more than one team or player, `cap` lists them instead of guessing, and marks the likeliest if there is one. Type the full name or the id in
brackets, such as `9002`. Common nicknames work too. They are in `src/nba_cap/nicknames.json`.

## Add to a command
| Add | Works with | What it does |
|---|---|---|
| `--on 2027-01-15` | every move | Checks it on that day. Without it, real teams use today and the made-up league uses December 26, 2026. The rosters stay as they are now |
| `--all-ways` | `trade`, `sign`, `claim`, `reported` | Also shows the other kinds of legal ways to do it |
| `--json` | everything | Prints the answer as data, for other code to read |
| `--data FOLDER` | everything | Reads the league from another folder. It wins over `NBA_CAP_DATA` |
| `--raise 5` | `sign` | His pay goes up 5% a year. Without it, it stays the same |
| `--option` | `sign` | The last season is an option |
| `--unlikely-bonuses 500,000` | `sign` | This season's bonuses that he isn't likely to earn |
| `--guaranteed 2027-28 no` | `sign` | How much of that season is guaranteed: `yes`, `no` or an amount. Repeat it for each season. One you leave out counts as fully guaranteed. It only matters if he is waived or traded later |

## Examples
The part after `#` is the verdict you get.

**Put quotes around anything with a space. If there's a dollar sign, use single quotes**, as in `'$1,000,000'`. In double quotes the
terminal changes `$1` before `cap` sees it.

### Look something up

    uv run cap sheet Gulls
    uv run cap player "Horace Larkspur"

### Trade
Write each team, then what it sends, with commas in between.

    uv run cap trade Gulls 9006 Goats 9053                          # LEGAL
    uv run cap trade Gulls 9001 Goats 9053                          # NOT LEGAL: the salaries don't match
    uv run cap trade Herons "9068, 2028 second" Goats 9054          # LEGAL
    uv run cap trade Herons '9068, $1,000,000' Goats 9054           # LEGAL
    uv run cap trade Herons "9068, 2027 second top-45 protected, then 2028 second" Goats 9054    # LEGAL
    uv run cap trade Herons "9068, 2027 first" Goats 9054           # NOT LEGAL: it could have no first two drafts in a row
    uv run cap trade Gulls "draft rights to Lindqvist" Goats "2028 second"    # LEGAL
    uv run cap trade Gulls "draft rights to Marchmain" Goats "2028 second"    # LIKELY LEGAL: he was picked long ago
    uv run cap trade Foxes 9039 Goats 9054                          # NOT LEGAL: with his new extension he counts for more on the Goats
    uv run cap trade Herons "2028 second" Goats nothing             # NOT LEGAL: each team has to send something

With three or more teams, say who gets each thing:

    uv run cap trade Gulls "9006 to Goats" Goats "9053 to Herons" Herons "9067 to Gulls"    # LEGAL

| To send | Write |
|---|---|
| A pick | `2029 first`, or `2028 second from the Goats` if it came from another team |
| A protected pick | `2029 first top-4 protected` |
| What it turns into if it stays | `2029 first top-4 protected, then 2030 second`, or `then $1,000,000` |
| A swap | `2029 first swap` |
| Cash | `$1,000,000` |
| The draft rights to someone who hasn't signed yet | `draft rights to PLAYER` |
| A player whose option is picked up in the trade | `PLAYER with his option picked up` |
| Nothing | `nothing` |

The made-up league only has picks for 2027 and 2028, so later ones come back as CAN'T TELL there.

### Sign
The salary is this season's pay, and the years count this season.

    uv run cap sign Gulls Dovetail                                  # LEGAL if they first waive a player. The most they can offer
    uv run cap sign Gulls Dovetail most 3                           # NOT LEGAL: nothing they have pays for 3 seasons
    uv run cap sign Gulls Dovetail 5,477,000 2 --raise 5            # LEGAL if they first waive a player
    uv run cap sign Gulls Dovetail minimum 1 --all-ways             # LEGAL if they first waive a player. Shows two ways
    uv run cap sign Gulls Pemberley minimum 1                       # CAN'T TELL: we don't know his years in the league
    uv run cap sign Goats 9062 minimum 1                            # LEGAL: their own two-way player
    uv run cap sign Gulls Applegate two-way 1                       # LEGAL: a two-way deal takes no cap room
    uv run cap sign Gulls Dovetail two-way 1                        # NOT LEGAL: he has too many years in the league

### Waive and claim

    uv run cap waive Gulls 9006                                     # LEGAL
    uv run cap claim Herons Quimby                                  # LIKELY LEGAL: he's on waivers now
    uv run cap claim Herons 9014                                    # LEGAL: if the Gulls waive him

### Reported moves
Type a player in it, or its own name on the list. There's one trade and two signings in the made-up league.

    uv run cap reported 9054                                        # LEGAL
    uv run cap reported Dovetail                                    # LEGAL if they first waive a player

## Put commands together
`cap scenario` runs moves in order, with the word `then` in between. Each one starts from where the last one left the teams. Type each
move the way you would on its own, with its own `--on` if it's on another day.

You can mix `trade`, `sign`, `waive`, `claim` and `reported` in any order and any number. `sheet` and `player` can't go in one, because
they aren't moves. You don't need `sheet` to see the result: every scenario ends with each team's totals.

| What you want to know | What to type after `uv run cap scenario` | Verdicts |
|---|---|---|
| Open a roster spot, then sign someone | `waive Gulls 9014 then sign Gulls Dovetail minimum 1` | LEGAL, LEGAL |
| Open a roster spot, then see the most they can offer | `waive Gulls 9014 then sign Gulls Dovetail` | LEGAL, LEGAL |
| Waive someone, then trade | `waive Gulls 9014 then trade Gulls 9012 Goats 9055` | LEGAL, LEGAL |
| Trade, then fill the roster | `trade Gulls 9006 Herons 9067 then sign Herons Dovetail` | LEGAL, LEGAL |
| Sign someone, then waive him with next season not guaranteed | `sign Herons Dovetail 3,000,000 2 --guaranteed 2027-28 no then waive Herons Dovetail` | LEGAL, LEGAL |
| Two trades in a row | `trade Gulls 9006 Goats 9053 then trade Goats 9054 Herons 9068` | LEGAL, LEGAL |
| One team waives him, another claims him | `waive Gulls 9014 then claim Herons 9014` | LEGAL, LEGAL |
| He clears waivers, then signs somewhere else | `waive Goats 9054 then sign Herons 9054 minimum 1 --on 2027-01-15` | LEGAL, LEGAL |
| A reported trade goes through. What next? | `reported 9054 then waive Goats 9068` | LEGAL, LEGAL |
| Make room for a reported signing | `waive Gulls 9014 then reported Dovetail` | LEGAL, LEGAL |

Good to know:
- It stops at the first move that isn't legal, or that has a name to clear up. The moves after it aren't checked.
- A move with no `--on` is on the same day as the one before it. Days can't go backwards.
- If an earlier move is only "likely" or "can't tell", the later ones say that they build on it.
- `--json`, `--data` and `--all-ways` count for the whole scenario, wherever you put them.

Outside a scenario, two commands that go well together:
- `cap sheet TEAM` and then `cap trade` or `cap sign`: the sheet shows which exceptions and picks there are to use.
- `cap sign TEAM PLAYER` and then `cap sign TEAM PLAYER SALARY YEARS`: find the most, then try your own offer.

## Answer a form
A form says what someone asked. The chat's AI, example questions and taps all hand one over, and `src/nba_cap/form.py` says what can be on it.
A name is as typed, and empty text or 0 means nobody said it. Save this as `form.json`:

    {"left_out": false, "questions": [{"kind": "moves", "lined_up": "new", "asks": "legal", "moves": [
      {"move": "trade", "when": "", "sides": [
        {"team": "Gulls", "sends": [{"what": "player", "player": "Jasper Fairweather", "option": "", "to": ""}]},
        {"team": "", "sends": [{"what": "player", "player": "Abner Whitlock", "option": "", "to": ""}]}]}]}]}

    uv run cap form form.json                                       # LEGAL. It fills in the Goats, who have Whitlock

It answers trades, signings, reported moves and several of those in a row. Anything else comes back as "not in this version yet" or "we don't
do this" with its topic, as "off topic" or "trick", or as a question when it isn't clear. `-` instead of a file reads the form from what is piped in.

## Try the chat page
Type a trade between two made-up teams and see the verdict. A stand-in reads the question until the AI is there, so it
only knows questions like the examples the page shows. It needs [Node](https://nodejs.org) 22 or later.

    cd site && npm ci && npm run build && cd ..
    uv run python -m nba_cap.chat_server                            # then open http://127.0.0.1:8000

`python3 checks/site.py` tests the page in a real browser, at computer and phone size. It compares each verdict with the command line, and
with a saved picture in `site/tests/pictures/`. If a picture changed on purpose, run `python3 checks/site.py pictures` on Linux and
look at each new one before you commit it. The first time, get the browser with `cd site && npx playwright install chromium`.

## Use it from other code
`--json` prints `moves`, `scenario`, `started_from`, `cap_sheets`, `players`, `reported`, `questions` and `rules`. An unanswered question,
such as a name that fits two players, is in `questions`. If the data can't be loaded, you get `error` and `problems` instead.
Each rule in `rules` has its name, link, what isn't confirmed, and `explanation`: the rule in a few plain sentences with this season's amounts. It's null
if one of those amounts isn't out yet.

The command ends with 0 for any answer, "not legal" included, 1 if a name or the data has to be cleared up first, and 2 if it was typed
wrong. In Python, `answer()` in `src/nba_cap/engine.py` gives the same data, and `answer_form()` in `src/nba_cap/form_answers.py` is for a form. The chatbot
and the website will call that one.

## What's in this repo
| Where | What it holds |
|---|---|
| `src/nba_cap/` | The code. `cli.py` reads what you type, `engine.py` is the one way in, and the rest is a file for each kind of rule. The files that start with `daily`, and the ones they use to read websites, keep the real data up to date. `separate_check/` works each daily move out again without any of their code, and `trial/` compares the two each morning. The three that start with `main_` offer those moves for the main data, for a person's yes |
| `rules/` | Every rule with its source and link (`rules.json`, or [README.md](rules/README.md) to read), cap figures by season (`figures.json`), players a team is barred from getting (`bans.json`), and how our own calls turned out (`scorecard.json`) |
| `made-up-league/` | A whole made-up league in the same format as the real data |
| `format-changes/` | Each change to that format since the 21st, by name |
| `answer-shapes/` | What the page can count on in each kind of answer, and [how to change it](answer-shapes/README.md) |
| `site/` | The chat page. Its server is `src/nba_cap/chat_server.py` |
| `made-up-days/`, `made-up-records/` | Made-up days for testing the daily job |
| `tests/` | The tests. They never go online |
| `checks/` | The end-to-end checks, listed in `checks.json` |
| `docs/` | [The data format](docs/DATA-FORMAT.md), [product decisions](docs/PRODUCT.md), [how work gets done](docs/WORKFLOW.md) and decisions about the code |
| [STATUS.md](STATUS.md) | Where the project is: done, next and still unknown. Newer news is in [.claude/rules/status/](.claude/rules/status/) |
| [DESIGN.md](DESIGN.md) | How the website will look |
| [brand/](brand/) | The logo |
| [CONTEXT.md](CONTEXT.md) | What each cap term means here |

## Change something
1. Turn on the push check, once for each clone: `sh .githooks/setup.sh`. A push is then refused while a check fails.
2. Start a branch, and give any new behaviour a test.
3. Run `python3 checks/run.py`. It runs every check, except slow ones that already passed today on the same files, and lists the ones that are waiting. Checks on real teams say NOT RUN HERE unless
   `NBA_CAP_DATA` is set.
4. Open a pull request. GitHub runs the same checks.

- **A rule changed:** edit `rules/rules.json`, with its source and link. If that changes what its `explanation` says, rewrite it, have someone else compare it with the quotes, and put the day in `compared`. Then run `python3 checks/rules.py --page` to make the readable list again.
- **A real move happened:** that goes in the private repo. Its README has the steps.
- **A command changed:** fix it here too, and run its examples.

This is a personal project. It isn't connected to the NBA, and it isn't legal advice.
