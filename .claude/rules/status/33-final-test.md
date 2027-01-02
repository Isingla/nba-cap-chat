# The final test on real moves (#33)
Updated: 2027-01-02

- Done: `checks/real_season.py`, in the `real-moves` check, types every real trade and signing this season. None is "not legal" of any kind and none rests
  on our own call. Of 131 that we check, 52 are legal, 2 likely legal and 77 "can't tell". 67 more are of kinds we don't check yet (#144, #193 to #198).
- 72 of the 77 only lack what nobody saved in July: open offers, and whose rights a team had. If their
  teams had nothing else open then, all 72 are legal. #294 looks for both, after the daily update's trial. The other five are named in the file, two of them wait for #293.
- The limit is 77, and each one is named, so a new "can't tell" on a real move fails the check. Add it with its reason, or fix it. It was 71 until S14 was fixed.
- Fixed (S14): an offer that can't be an offer sheet, to a player who may be restricted, was "legal" when we had no list of whose rights a team
  holds. Now it's "can't tell". No answer today changes, six past signings did. It matters again in July 2027.
- `tests/test_every_rule.py`: each rule that can stop a move has one that just fits, one that doesn't, and one where a fact it needs is missing. A new rule has to be added there. Six need no fact beyond what's typed.
- `tests/blind_moves.json`: 36 moves that two readers worked out from the CBA without our code. No rule of ours was wrong. 27 agree word for word, and the
  file says how the other nine were settled. Five of those wait for #295.
- Next: #262, the full audit.
- Out of date in STATUS.md: "18 of 22 trades tried, none not legal" (Past days), and "for #33".
