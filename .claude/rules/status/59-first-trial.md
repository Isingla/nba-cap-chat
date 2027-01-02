# The daily update's first trial (#59)
Updated: 2027-01-02

- Done: `python3 trial.py` in the private repo runs a morning of the trial: the job, then the separate check in a copy without the job's files, then the
  two compared. It prints one message. How it works is in `docs/DATA-FORMAT.md`, "The trial".
- It passes after 14 days that count and 10 moves, and anything that looks like a mistake holds it up until a person settles it with a link.
- It records what the announcement finder missed, with the ticket's conditions, and how late each waiver claim got into the log.
- **While it's being counted, nothing may change the private repo's scripts that the job, the check or `check.py` use, or the data's format.** The trial
  stops with a message if something does. Work here can merge as usual, because the trial has a fixed version of its own.
- Next: practice runs each morning. Counting begins once the newest practice run is clean. #275 lists three rare false alarms of the separate check: read the team's own announcement first.
- The separate check now reads what a team's story about one move says it did besides. Two real waivers on December 31 were only in a story about a trade.
- Out of date in STATUS.md: "The trial (#59) has to start by about 2027-01-27" (Daily updates) is still the latest day, but the plan is early January.
