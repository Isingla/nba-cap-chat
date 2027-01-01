# Two players with the same surname in a story (#201)
Updated: 2027-01-01

- Done: if a Hoops Rumors story names another player with the same surname, "Applewhite cleared waivers" clears neither. The full
  name still clears the right one, and everyone else clears after the two days as before (`docs/DATA-FORMAT.md`, "Two players with one surname").
- Tried on 1,146 real stories: none of them has a sentence that clears a player today, so nothing stopped counting. With such a
  sentence added for each of the 6,623 times a story names a player we have, 115 stop counting. All were looked at.
  One is a mistake, "Jerami Grant and Robert Williams" read as Grant Williams, and it only makes him wait.
- Not fixed: the other player counts only if he's in our data or the league's log under that name or a shorter or longer form of it, not a nickname.
- Next: nothing.
- Out of date in STATUS.md: nothing.
