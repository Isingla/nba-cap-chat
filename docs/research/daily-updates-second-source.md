# Daily updates: which source replaces ESPN

Checked 2026-12-30. ESPN blocks AI readers, so the daily job can't use it. This compares what could take its place.
Our own tests, on small samples. The reading of each site's rules is ours, not legal advice.

## Pick

- **To spot a move:** the NBA transaction log. Only official moves count.
- **First source for the dollars:** Hoops Rumors stories.
- **Second source, in place of ESPN:** Capsheets.
- **Extra check:** BALLDONTLIE. It can raise a flag. It can't confirm an amount alone or next to our own math.
- **Minimum deals and waived players:** the pay scale and the day count give a figure of our own to compare with both.

## What was tested

| Source | New moves | Waived players | Can the job read it? | Counts as |
|---|---|---|---|---|
| [Hoops Rumors](https://www.hoopsrumors.com/robots.txt) | Same day | Often prints the exact charge | Yes, directly, one page a second | Its own source, unless the story credits someone else |
| [Capsheets](https://www.capsheets.com/robots.txt) | Within about a day on the two newest moves | Yes | robots.txt allows everyone. No terms page found, "All Rights Reserved" | Separate from BALLDONTLIE as far as we can tell. Not proven |
| [BALLDONTLIE](https://balldontlie.io/terms) | Within about two days on the same two moves | No, it drops them | Yes, with our key | One source together with Spotrac |
| [JJNBA](https://jjnba.com) | Within about a day | Yes | Reuse allowed with credit | Follows Capsheets, so not a second source next to it |
| [ShamSports](https://www.shamsports.com/disclaimer/) | Behind: Aaron Gordon was still on Denver's page two weeks after his trade | Not checked | Asks people not to harvest its data | Independent, for single lookups by hand |
| [SalaryLeaks](https://www.salaryleaks.com/nba/teams) | Not tested | Not tested | Not checked | Not used: several team totals are $30M or more from ours |
| [SalarySwish](https://www.salaryswish.com/transactions) | Same day | Lists the move, no dollars on that page | Not checked | On our do-not-use list for amounts |

- **Every active salary this season:** Capsheets is within $1 of ours on 428 of 436. Of the other eight, five are off by $400
  or less, two players had just moved (our file is from Dec 26), and one team's page was an old copy. Of the 192 amounts
  that lean on ESPN, 186 match within $1. The other six are the five small ones and one player who had just been waived.
- **The 13 minimum deals signed or cut from Oct 29 to Dec 28:** Capsheets has the charge for 12. The 13th was missing from
  the old copy, and is on the live page. Hoops Rumors printed a charge for 7. For the other 6 the pay scale is the second check.
- **DeMar DeRozan, waived Dec 28:** Hoops Rumors and Capsheets both print $1,604,081. That is 72 of 174 days of his full
  pay, which matches our own count. JJNBA still showed $2.45M and BALLDONTLIE had dropped him.
- **Draymond Green, in a trade reported Dec 29:** Capsheets had added his 15% trade bonus, and the amount fits the 104 days
  left. BALLDONTLIE had not.

## Limits

- Capsheets names no sources. It and BALLDONTLIE agree to the dollar on almost every player, which is what two correct
  lists would do, but also what two linked lists would do. They differ on at least five players and on both new moves.
- Hoops Rumors sometimes quotes Yossi Gozlan, who runs Capsheets, or Spotrac. Such a story can't be paired with that site.
- Capsheets counts a few things for the tax where we count for the cap, such as Lawson Lovering's 10-day deal.
- Salary sites run ahead of the league. On Dec 30 three of them had already moved Anthony Davis, while the NBA log had not
  and Hoops Rumors called the trade not yet complete. So the log decides when a move counts.
- The page reader used here can return saved copies. Portland's Capsheets page was five days old. A daily job has to read
  the site directly. That worked the same day on three team pages, from the cloud and without an AI in between.
- How each source handles a big contract signed in July isn't tested.
