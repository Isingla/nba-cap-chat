# A plain explanation for each rule (#244)
Updated: 2027-01-02

- Done: 68 rules have an `explanation` in `rules/rules.json`, one to three plain sentences. The command line's data has it next to the rule's
  name and link, with the season's amounts filled in. It's null if an amount isn't out yet.
- Someone who didn't write them compared each one with its quotes, and again on 2027-01-02 for the 13 whose rule #226,
  #184 or #265 changed. After a rewrite that has to happen again (`compared`).
- `checks/rules.py` fails if a rule we build now, or one that the answers' code names, has none. Also if a text says "exception" or "hard cap",
  has an amount typed in, or doesn't say that something is open when the rule has an open point.
- Three summaries were wrong or loose and are fixed from the CBA's text: M5 (a team can still sign a free agent it gave up like anyone else's), S13
  (only during the season, and it locks a team at the first apron) and L2 (only to the end of the regular season). No answer changes.
- The rules' names still say "exception" and "hard cap", such as "Saved trade exceptions". A page that shows a name needs other words for
  eight of them first.
- Next: #248 shows them in Details.
- Out of date in STATUS.md: nothing.
