# The data format

A league is a folder with five files. The made-up league in `made-up-league/` is a full example, and the private data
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

## league.json
| Name | What it holds |
|---|---|
| `format` | 1. It goes up when this page changes in a way old data can't follow |
| `name` | What to call the league in an answer |
| `made_up` | true or false. Answers from a made-up league say so |
| `as_of` | The day the data was last checked. It sets the current season, which runs from July 1 to June 30 |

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
| `cap_hit` | What counts in team salary, with the bonuses he is expected to earn |
| `unlikely_bonus` | Bonuses he isn't expected to earn. They count only toward the aprons |
| `min_top_up` | The extra amount that counts for the tax and the aprons when a free agent with under two years in the league signs for the minimum |
| `option` | Empty, or starts with `player option`, `team option` or `mutual option` |
| `guaranteed` | Empty, or starts with `yes`, `no`, `partly` or `not reported` |
| `source` | Where the amount comes from. Never empty |

- `unlikely_bonus` and `min_top_up` only matter for the current season. Leave them empty for later ones.
- A player has one row a season unless he was waived. A waived player can have several, such as one for each short deal,
  but not two that are exactly the same.
- A player with a later season also needs a row for the current one with the same team, and so does later dead money.
  Every team needs at least one salary.

## hard_caps.csv
One row for each move that locked a team under an apron, or one row that says the team has no lock.

| Column | What it holds |
|---|---|
| `team` | The team's id |
| `season` | The season the lock covers. A move in June can lock the next one |
| `hard_cap` | `first apron`, `second apron` or `none` |
| `rule_id` | The rule that caused it, such as S4. It has to be one that can lock a team under that apron: `LOCKS` in `src/nba_cap/facts.py` has the list, from rule M4. Empty for `none` |
| `cause`, `date` | What the team did and when. Empty for `none` |
| `source` | Where it comes from. Never empty |

A team with no row for the current season shows as "we don't know", not as free to spend.

## Cap figures
The cap, tax and apron lines aren't in these folders. They are in `rules/figures.json`, by season, and must match the
quotes in rule M1. A new season is a new entry there.
