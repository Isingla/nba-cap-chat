# The reason in a few words, the most a team can take in, and when a player can be combined (#243)
Updated: 2027-01-02

- Done: every trade answer has a `reason`, such as "Gulls take back $2.10M too much", with any others behind it in `others`. It reads the finished
  answer (`src/nba_cap/reasons.py`). A rule broken for sure comes first, then a player who can't go, money, picks and cash, and last a wait that ends by itself.
- Done: each team has `most_it_can_take_in`, by any rule or several together, never over its hard spending limit (`take_in.py`, `take_most` in `ways.py`).
- It's for as many players as the trade brings, and `pieces` has one split that fits. With two or more, less pay split another way can still be too much. Our own choice.
- It's empty if a player counts as an average after a new rookie extension (L12), because one number can't say it. The reason then has no amount either.
- Done: each player a team gets has `combine`, the first day his pay can be combined with another's (T13), or at once if he comes with cap room.
- No verdict changed on random trades with made-up and real teams, asked of the old and the new code.
- Next: #247 draws the picture with these.
- Out of date in STATUS.md: nothing. In `docs/CHAT-PAGE.md` the three are no longer missing.
