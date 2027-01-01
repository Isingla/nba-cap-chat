# Each change to the data format has a name instead of a number

The data had one format number, which went from 1 to 21 in three days. The code refused any other number, so every ticket that changed the format waited for
the one before it, and the real teams didn't load until the half in the private repo was merged. On 2026-12-31 (#174) we gave each change after 21 a short
name and its own small files. Data that doesn't have a change yet still loads, and what the change adds counts as not known.

## Considered options

- Keep the number and only accept data one number behind: the real teams would keep loading, but two tickets would still want the same next number.
- A list of names in `league.json`: two branches that each add one would conflict on that line.
- A folder of names inside each league: tidier, but many scripts here and in the private repo write a league's files into one flat folder. A file next to the
  others, `format-NAME.txt`, works with all of them.
- Work out from the columns which changes the data has: then a column that was forgotten or misspelled looks like data that is behind.

## Consequences

- Each change has to say which cell means "not known" for each new column. An empty cell means "confirmed" in some columns, so the code never picks one.
- A wrong "legal" while the data is behind is the worst that could happen, and the code for one kind of move can forget to ask. So the engine itself makes
  every verdict at most "likely" then, unless the change says why no verdict depends on it. The cost is that the real teams sound less sure for the hours
  between the two halves, about moves the change has nothing to do with too. A league kept from one day, such as `hand-checked/`, can stay that way. An amount can still be off, and only the last line of the answer covers that.
- A change that gives an old column a new meaning can't work this way. It says that both halves need it, and those two are merged right after each other.
- The names pile up. Once the data has them all, they can be folded into a new starting point: add their columns to `COLUMNS`, raise the number once, and
  delete the files, in both repos together. Nothing needs that soon.
