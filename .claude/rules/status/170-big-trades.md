# Faster answers on big trades (#170)
Updated: 2026-12-31

- Done: the three hard made-up trades take 0.3 to 0.5 seconds on our machine, down from 0.8 to 3.9, with the same answers.
  A team is only worked out again if something it looked at has changed (`src/nba_cap/remember.py`).
- The slowest we found is six teams with five players each, about 2 seconds. Vercel took about twice as long as our
  machine in the test before this. This version hasn't been tried there.
- `uv run python checks/speed.py` times hard trades, looks for slower ones, and compares two versions' answers. Use it
  before and after a change to the trade code that shouldn't change an answer.
