# Two players with the same surname in a story (#201)
Updated: 2027-01-01

- Done: if a Hoops Rumors story names another player with the same surname, "Applewhite cleared waivers" clears neither. The full
  name still clears the right one. Otherwise he waits for the two days (`docs/DATA-FORMAT.md`, "Two players with one surname").
- Tried on 1,146 real stories: none of them has a plain sentence that clears a player, so nothing stopped counting. With such a
  sentence added for each of the 6,623 times a story names a player we have, 113 stop counting. 112 of those do name another one.
  The other is "Jerami Grant and Robert Williams" read as Grant Williams too, and it only makes Robert wait.
- Not fixed, all rare: a nickname that isn't the start of his name (Nick for Nicolas), "A. J." with a space, a middle initial,
  and two written with a comma or more words between, such as "Bo, Abner Applewhite" or "Bo and his brother Abner Applewhite".
  Nor is another one counted who isn't in our data or the league's log, but a waived player always is in the log or in `announced.csv`.
- Next: nothing.
- Out of date in STATUS.md: nothing.
