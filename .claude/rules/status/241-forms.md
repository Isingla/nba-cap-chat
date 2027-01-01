# Answering a filled-in form (#241)
Updated: 2027-01-01

- Done: `uv run cap form FILE` answers a form with the same data as the typed command: trades, signings, reported moves and several in a row. The form
  (`src/nba_cap/form.py`) is exactly the AI test's draft of 2027-01-01. If that test changes it, change it here too.
- Done: a new kind of question is one line in `form.py` and one in `form_answers.py`, two if it isn't answered yet.
  Waivers, claims, a named exception such as the mid-level, and who gets more come back as "not in this version yet". For who gets more, the verdict comes with it.
- Done: nicknames (`nicknames.json`, by id) work in every command. Each finds its player on the real teams (`checks/real_forms.py`), but the list is from
  general knowledge, with no source for each one. "Luka" used to be a question and is now Luka Dončić.
  A nickname is never read as the start of a teammate's name: "send Luka" from a team with another Luka is a question.
- Done: a question back has `likeliest`. The cutoffs are our own pick, in `likeliest.py`. A misspelled name is still a question, for #251 to answer.
- Our own pick too: a trade on a form can have 10 teams and 50 pieces. Pay for a whole deal is split over its seasons.
- A form that goes on from an earlier move asks back, because the earlier moves come with #253.
- Next: #242 lists `likeliest` in its shape, then #245.
- Out of date in STATUS.md: nothing. In `docs/CHAT-PAGE.md`, "Unclear name" is no longer missing.
