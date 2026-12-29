# Product decisions

Decided by Ishaan. Add a date when something changes.

## What it is
- A public site and portfolio piece, so the math has to hold up to questions.
- The main feature is a chatbot. It explains a team's cap and apron situation, trades and signings.
- Visitors see the chat first. Answers link to team pages.
- Our own design and code.

## Trades and signings
- Trades come before signings in each step.
- Each team in a trade gets a letter grade. Both wins and money count, and both teams can do well.
- The grade depends on the team. Wins now count more for a contender, future value and money for a rebuilding team.
- The first version checks hard caps, the Stepien rule, frozen picks, trade dates and no-trade clauses.
- Later: trades with three or more teams, sign-and-trades, cash. The chatbot says when something isn't checked.

## Data
- Salaries come from our own contracts file with a source link on every row (2026-12-26).
- EPM is shown with credit and its date. No league-wide table.

## How we say what a player is paid (2026-12-29)
- The same shape for everyone: "Based on this season's performance, we estimate Embiid is overpaid by about $31M. He's
  paid $58M and playing like a $27M player. That's 35% of the salary cap for 16% worth of play."
- Others get "underpaid by about $40M" or "paid about right". Dollars are rounded.
- For an underpaid player on a maximum deal, add: "He's on a maximum contract, so his team couldn't have paid him more."
- A small note says missed games lower the number, and that it includes our forecast for the rest of the season.
- Tapping "salary cap" explains it in one line.
- These numbers are never added up across players or used to pick a trade winner.

## Cost
- Free for visitors, with a daily question limit each and a monthly spending cap, $20 to start.
- Team pages keep working when chat is off.
