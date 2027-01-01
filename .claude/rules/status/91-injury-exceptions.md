# An injury exception can take in a player (#91)
Updated: 2027-01-01

- Done: in a trade an injured player exception takes in one player paid up to its amount and $100,000, if his deal ends this season
  (`src/nba_cap/injured_player.py`, rule L15). Nothing is left of it then. It's gone once the injured player is traded, and after it's
  used he leaves no trade exception that season. The daily update does the same.
- Two real teams have one, each by one reporter, so "likely" at best. `checks/real_injured.py` tries both. It can be used in a trade
  until the February 11 deadline. The extra $100,000 over the first apron rests on the CBA's text alone, so that is "likely" too.
- Likely, not confirmed: a player with an open option doesn't fit, unlikely bonuses don't have to, it works in the trade the injured
  player leaves in, and his pay then matches nobody. If he isn't on the team any more for another reason, "can't tell".
- Our own choice: if it works as well as matching, we show it, because the players sent out then leave bigger trade exceptions.
  If matching would have kept it, a later move in the scenario is never firmly "not legal" for lack of it.
- The format change is `injured-player`, a column in `exceptions.csv`. Nothing tells us when he plays again, so a person has to.
- Next: signing or claiming a player with one is still "can't tell".
- Out of date in STATUS.md: "61 to build now, 12 later" is now 64 and 9.
