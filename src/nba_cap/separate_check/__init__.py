"""A second answer for every move, worked out without the daily job (#185).

It reads the sites itself, starts from the data as it was before the moves, and saves its answers before anyone compares
them with the job's. Nothing here may import the job's code: tests/test_separate_check.py looks at what gets loaded.
The two share only what is in SHARED, so a mistake in one of those would be in both.
"""

SHARED = (
    "the starting point's files, which people made, and how the private repo puts them together (build_league.py)",
    "the season's figures in rules/figures.json, such as the minimums and the league's dates",
    "the addresses and the sites' numbers for each team, in team_ids.json",
    "the sites themselves: if the NBA's log or Capsheets is wrong, both can be wrong",
    "what people looked up about when waivers end, in waivers_end.csv",
    "Hoops Rumors' list of trades, if that is also where a person read which picks and draft rights moved",
)
