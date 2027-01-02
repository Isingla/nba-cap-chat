# NBA cap chat

What each cap term means in this project. Rules and dollar figures live elsewhere.

## Answers

**Verdict**:
The answer to whether a move is allowed: legal, likely legal, we say legal, can't tell, we say not legal, likely not legal or
not legal.
_Avoid_: Grade, result, rating

**Legal**:
Every rule we check passes. It can carry a condition, such as a player agreeing to the trade or a team first waiving a player.
_Avoid_: Valid, works, approved

**Not legal**:
At least one rule is clearly broken, even if something else is unclear.
_Avoid_: Invalid, fails, rejected

**Likely legal**, **likely not legal**:
The verdict when the evidence is strong but not confirmed: our best figure for a fact, when another figure it
could be would change the answer, or a rule we had to interpret, or that only a source other than the CBA states. It says what it rests on.
So is trading a player on after a sign-and-trade with a big raise (rule T11), though a few good sources disagree (#149).
A rule the CBA itself states outright isn't one of these: that is plain legal or not legal, with the article named.
_Avoid_: Probably, should be fine

**We say legal**, **we say not legal**:
Our own call on an unclear rule, when the evidence leans one way but no source settles this exact case, or good sources
disagree. It shows what is for it, what is against it and what would settle it. A blind second check has to lean the same way.
_Avoid_: Our guess, probably, legal (on its own)

**Scorecard**:
The list of "we say" verdicts that a real trade or an official text has settled, and whether we were right.
_Avoid_: Record, accuracy

**Can't tell**:
No rule is clearly broken, and either we have no figure at all for a fact it needs, or a rule is unclear and the evidence
doesn't lean, or the blind second check doesn't lean the same way.
_Avoid_: Maybe, unknown, warning

**Citation**:
The exact rule behind a verdict: what kind of rule it is, its name and a link to its source.
_Avoid_: Reference, footnote

**Details**:
The part of an answer that stays closed until someone taps it. It holds the rule, the sources and the exact figures.
_Avoid_: More info, fine print

**What we checked**:
The line on top of an answer that says how we read the question. A tap on any part changes it.
_Avoid_: Interpretation, summary

**Form**:
What the AI fills in from a typed question: the kind of answer and the teams, players, picks, pay and day in it, plus
a topic from our list when it's something we don't do. Example questions and taps hand one over too, without the AI.
_Avoid_: Prompt, query

**Builder**:
The page where someone picks teams, players and picks by tapping instead of typing. It needs no AI.
_Avoid_: Trade machine

**Pay words**:
Superstar, star, high-end starter, starter, rotation player and bench player. The same words for what a player is paid and how he plays.
_Avoid_: Tier, grade

**Likely range**:
The low and high ends around one of our estimates. The estimate is never shown without it.
_Avoid_: Margin of error, confidence interval

## Moves

**Move**:
One thing a team does that changes its roster, picks or salary, such as a trade or a signing.
_Avoid_: Transaction, action

**Touch**:
Dealing with another team in a trade with three or more: sending it something that counts, or getting it. Each team has to
touch two others. Sending something and getting something is a separate check, and less is enough for it.
_Avoid_: Link, connection

**Main data**:
The real teams that every answer comes from. Nothing gets in without a yes, until the daily update's trial is over.
_Avoid_: Real copy, live data

**Practice copy**:
A whole league of its own that the daily update saves to while it's on trial. No answer comes from it.
_Avoid_: Test data, sandbox

**Record**:
One day's official moves as we saved them: each fact they changed, with its sources, its state and the day it was checked.
_Avoid_: Update, patch, change log

**Saved day**:
What each source said on one day, kept so the daily job can be run on it again.
_Avoid_: Snapshot, scrape

**Trial**:
Two weeks in which the daily update saves only to the practice copy, and each move is also worked out separately and compared.
_Avoid_: Test period, beta

**Practice run**:
A morning like one of the trial's that counts for nothing, because the trial hasn't begun.
_Avoid_: Dry run

**Starting point**:
The league we worked out by hand on one day. The league today is the starting point plus every record since.
_Avoid_: Baseline, snapshot, base data

**Scenario**:
One or more made-up moves in order, starting from the real rosters.
_Avoid_: Simulation, chain, session

**Checkpoint**:
A saved point in a chat, made each time someone tries a move. Going back to it brings back the teams as they stood then.
_Avoid_: Undo, version, save

**Official**:
Announced by a team or the league, or in the NBA's transaction log. Only official moves change the real rosters.
_Avoid_: Confirmed, done

**Reported**:
In the news as agreed, but not official yet.
_Avoid_: Rumored, pending

**Confirmed**:
Two independent sources agree on a fact and our own checks fit it, or one source and a rule that allows nothing else. It describes a fact, such as an amount, not a move.
_Avoid_: Verified, official

**Being checked**:
A move is official, but a fact it changed isn't confirmed yet. The old fact is no longer shown as current.
_Avoid_: Pending, disputed, stale

## Teams

**Cap sheet**:
One team's salaries, dead money, limits, exceptions and picks at one moment, before or after a scenario.
_Avoid_: Payroll, books, outlook

**Dead money**:
Salary that still counts for a team after it waived the player.
_Avoid_: Dead cap, buried money

**Bought out**:
Let go after agreeing to give up some of the pay he was still owed. A player who is simply waived gives up nothing.
_Avoid_: Buyout for any waived player

**Stretched**:
Waived by a team that then spread what it still owes him over more seasons. A player can be both bought out and stretched.

**Cap room**:
What a team can spend without an exception, once holds and unused exceptions are counted. Being under the cap isn't enough.
_Avoid_: Cap space

**Exception**:
A right to sign or trade for a player while over the cap, up to an amount and a last day. On screen we never say "exception": one
from a trade is "trade credit", and one for signing players is "free agent money".
_Avoid_: Slot, MLE, TPE

**Injured player exception**:
An exception the league gives a team for a player who is out for the season. It brings in one player, whose deal has to end this
season. Our data calls it a `disabled player` one, as the CBA does.
_Avoid_: DPE, disabled player exception

**Hard spending limit**:
The apron a team can't go over until June 30, because of a move it made. In our notes and code it's a hard cap.
_Avoid_: Hard cap on screen

**Hold**:
The amount that counts against cap room for an unsigned player a team still has rights to.
_Avoid_: Cap hold, placeholder

**Draft rights**:
A team's right to be the only one that can sign a player who was drafted and hasn't signed yet. They can be traded or given up.
_Avoid_: Stash, rights (on its own, because Bird rights are something else)

**Bird rights**:
A team's right to go over the cap for its own free agent. Full, early or non-Bird, by how long he has gone without changing teams as a free agent.
_Avoid_: Larry Bird exception, qualifying veteran free agent

**Offer sheet**:
Another team's signed offer to a restricted free agent. It only counts if his old team doesn't match it.
_Avoid_: Qualifying offer, which is his old team's own one-year offer

**Repeat payer**:
A team that was over the tax line in at least three of the last four seasons, so it pays a higher rate.
_Avoid_: Repeater

**Swap**:
The right to take another team's pick and give your own for it, in the same draft and round. Used only if it helps.
_Avoid_: Pick exchange

**Protection**:
The places in the draft where a traded pick stays with the team that sent it.
_Avoid_: Restriction, condition

**On terms**:
How a team has a pick that it only gets if something happens, such as where the pick lands or another team's choice.

**Owns outright**:
Has a pick for sure, with nothing that can send it to someone else.
_Avoid_: Unconditionally

**Fallback pick**:
The pick a team sends instead when a protected one stays. It can be protected too, with its own fallback.
_Avoid_: Rollover, chain, conditional pick

**Promised cash**:
Cash a team sends only if a protected pick stays.
_Avoid_: Conditional cash, backup cash

**Linked picks**:
Picks where one landing somewhere changes who gets another, so they are settled together.
_Avoid_: Pick chain, conditional group

**Landing places**:
The places in the draft where a pick can land for one way its linked picks turn out.
_Avoid_: Range, slots

**Pick that can never arrive**:
A traded pick that stays wherever the team still has it, because new protection covers all that older terms leave.
_Avoid_: Dead pick, void pick

**Unclear pick**:
A pick whose owner sources disagree on or haven't published. A pick that only depends on where it lands isn't unclear.
_Avoid_: Disputed, conditional
