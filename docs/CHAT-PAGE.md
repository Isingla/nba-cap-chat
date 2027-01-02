# The chat page

What the chat page does, decided by Ishaan in an interview on 2026-12-30 and 2026-12-31. How it looks is in
[DESIGN.md](../DESIGN.md). The other product decisions are in [PRODUCT.md](PRODUCT.md). It gets built in steps 5 and 6.

All of it was tried on a mockup with made-up teams, players and win numbers, in Chrome only.

## Rules for every answer
- Keep it simple. Comparing comes first, and a picture beats numbers and text.
- No small text that explains the screen. People skim, so use short rows, not sentences.
- The same thing uses the same chart in every answer.
- Say every term in plain words. A word a casual fan may not know gets a dotted underline, and a tap explains it. They can also
  ask the chat.
- The verdict comes first, with how sure we are. The rule, sources and exact figures are a tap away in Details.
- An answer never hides something important. If a phone has no room, it moves to Details.

## The page
- **Opening:** faint, still court lines. The question is typed straight onto the half-court line, with no box. Example questions
  type and delete themselves there, about one every 7 seconds. They stop on a click, and don't type when animations are off.
- **Example questions** come from a big shuffled bank, with no repeats until all are used. Each one is tested, so the site can answer it.
- **After the first question** the court fades, a rounded ask box sits at the bottom and answers stack above it.
- **The Ask button** is a white see-through ball of dots with the word Ask. The dots fly into three rings on hover, or on a tap.
- **While it works,** the same rings turn beside one line that says the real step, such as "checking the aprons". Never a made-up step.
- **More below:** a small down chevron shows when the answer goes on under the ask box.
- **Sound:** crowd noise and shoe squeaks are on by default. They start quietly at the first click, because browsers block sound before
  that. A button turns them off, and the device remembers it. Silent when the tab isn't in front.
- **Dark only.**

## Chats and sharing
- Saved chats stay on the visitor's own device, with no login. Safari can delete them after 7 days of use without a tap or
  typing on our site ([WebKit](https://webkit.org/tracking-prevention/)), so say that beside the list.
- Every trade or signing someone tries is a **checkpoint**. Tapping it goes back to how the teams stood then, and the other path stays saved.
- From the second move on, a small line above the box says "3 moves". A tap lists them, any can be removed, and the later ones are checked again.
- Sharing makes a picture card with a link to just that answer, and a box to ask a question of their own. The card shows the verdict,
  who gets what, wins and one line, with the logo and the data's date at the bottom. If a first moved, it shows no wins.
- Compare two versions of a trade: both on one chart, and below it only what's different.

## Questions it can't fully answer
- **Unclear question:** answer the likeliest reading, say which at the top, and put the others a tap away. Ask first only when none is likelier or
  the missing part would change the verdict.
- **Off topic:** one short line and two example questions.
- **A rule we haven't built:** "We don't check this rule yet", with the official text when we have it.
- **Advice, such as who to trade for:** show what the team can do now, and say in one line that we don't suggest players yet.
- **A reported trade:** a line says it isn't counted, and "Count it" runs the answer again with it. It starts from `reported.csv`.
- **Old data:** the answer still shows, and the date says how old it is.
- **The AI is down:** a backup AI takes over. If that's down too, say so in one line, show the simple builder and link the team pages.

## Trades
- **Order:** the verdict and one short reason, who gets what, wins, payroll, then Details. Each player shows his pay and when his contract ends.
- **Two teams** sit side by side. Three or more get a row per player and pick, with a button for each team, above the payroll chart.
- **Payroll chart:** each player is a piece of the bar, as wide as his pay. Traded pieces cross over and can be dragged to try something else. Under it, how far each team
  is over or under its closest line after the trade: cap, tax, 1st or 2nd apron. If the trade is blocked, it shows the limit it broke.
- **Money that isn't a player's pay,** such as dead money, looks different from player money in every payroll chart.
- **Picks** are listed under the player with their protection. Up to three firsts are written out, then "2 more firsts". Seconds are a count, and a tap gives
  the years. A pick that breaks a rule always shows, in red.
- **Cash** is one more line. Details shows how much of the season's limit it uses.
- **Changing a trade:** ask in the chat, tap a team button when there are three or more teams, or tap a pick or cash to change it right there, with Undo. The next chat
  message builds on those changes. If we don't understand an edit, the trade stays as it was and we say so.
- **Not legal:** what's wrong and by how much, the rule's name with a link, and a fix the engine has checked. Finding fixes isn't built yet, so it's left
  out until then. If a pick rule blocks it, the payroll chart stays as
  it is and the fix is a pick that works.
- **Details** has only what matters to each team: salary in with its limit, tax bill change, hard spending limit, trade credit, free agent money, roster spots,
  and when a player can be traded again.

### Who gets more
We haven't decided if the site launches with this. The page works with or without it.
- It sits above payroll: each team's wins with the likely range, or "too close to call". PRODUCT.md has the rules for naming a side.
- A trade that isn't legal shows nothing about who gets more.
- **Mid-season:** two numbers, this season and next season, with next season marked "if he stays". **Offseason:** one number, for the season ahead.
- Which mid-season number names the side: this season's, once its own cutoff passes a test. If it doesn't pass, we add both seasons and use the 2-win
  rule. That test isn't done.
- A range can't get wider only because a pick was added.

## Other answers
- **Signing:** the same page in one team's color. The bar shows payroll and the most they can offer, up to the closest line. Details lists
  every way to pay, with how much is spare or short. Matching an offer, re-signing, claiming and waiving work the same way.
- **A team:** where it stands, such as "Over the tax", its payroll by player, four big numbers, then what it can do today. Details lists every first and second by year:
  can trade, has to keep, or gone.
- **A player's contract or trade status:** the answer in the ball, a bar for each season left with options drawn differently, then the rows that apply.
- **Is he worth it:** his pay beside what he's playing like, then his wins and his rank. PRODUCT.md has the wording.
- **A cap rule:** one line, a picture of the rule, what a team can and can't do, and a link.
- **The whole league:** one line and a sorted bar for each team, 8 first and then all 30. Player rankings and the map of all contracts work the same way.
  Every player is ranked (2026-12-31). Our suggestion: whole-number wins, no EPM column, and the credit and date beside it.
- **How we work it out:** pictures with real numbers, such as dragging a player's pay to see when he becomes overpaid.

## The AI
- It only fills in a fixed form that says what was asked. Our code checks the form, works out the answer, draws it and writes every word (2026-12-31). See "The
  same picture every time".
- Any company's model is fine, and so is a local one. Accuracy decides. We test about 200 questions, three times each, cheapest first, and take the first that passes. One wrong verdict or number fails it.
- How it reads questions, and what we do about misuse, cost and mistakes, is in [CHAT-AI.md](CHAT-AI.md).

## Limits, privacy and hosting
- 20 questions a visitor a day to start. The final number comes after we measure real costs. Only messages the AI reads count. When someone runs out, one line says
  so and the simple builder takes the place of the ask box. Saved chats and team pages still work.
- We keep questions and answers for 90 days, without a name or address, and the page says so in one line. That line also says why, who
  reads them and not to type anything private (our pick). The code that counts a visitor's
  questions is deleted every day and never attached to them.
- "This looks wrong" sits in Details. One tap, with a note if they want, sends the question, the answer and the data's date to a private list for Ishaan.
- Questions we couldn't answer, or may have got wrong, are marked and counted by topic, so we see what to build and fix (Ishaan, 2026-12-31). The details are in
  [CHAT-AI.md](CHAT-AI.md#learning-from-questions).
- The page starts on Vercel's free plan, with a warning before its limits. That plan is for non-commercial use only
  ([Vercel](https://vercel.com/docs/plans/hobby)). First test that our Python code runs there.
- Parts: shadcn/ui with its AI Elements, and Vercel's AI SDK on the page only. The rules stay in our Python code.

## When the chat page is done
1. It gives the same verdict and numbers as the command line for the same question.
2. About 200 test questions, three times each, with no wrong verdict or number.
3. It works on a real iPhone, in Safari and on a computer.
4. The answer shows within about 5 seconds.
5. The daily question limit and the monthly spending cap hold, and team pages still work when chat is off.
6. It works with only a keyboard, with a screen reader and with animations off.
7. The shape check and the saved pictures pass (added 2026-12-31).
8. Five people who don't follow the cap can say what the verdict was and why.

## The same picture every time
Agreed by Ishaan 2026-12-31. The AI never draws anything. The same data always gives the same picture, because our code draws it.

1. The AI fills in the form: which kind of answer, and which teams, players, picks and pay.
2. The rules engine works it out and returns data, the same data as `--json` on the command line.
3. The page hands that data to one fixed picture for that kind of answer. Our code also writes every word on it.

What keeps it from breaking:
- **One fixed shape for each kind of answer:** trade, signing, waive, claim, team, player, cap rule, league, compare, not checked, and "which one did you mean". The shape lists
  every field the page uses, what kind of value it is and if it can be empty. It's written once, and both the engine and the page use it.
  The first ones are in [answer-shapes/](../answer-shapes/README.md): trade, signing, not checked, the question and a filled-in form (#242).
- **A check on every pull request.** It runs each command on the made-up league and compares the result with its shape. A field that is renamed, removed or
  changes kind fails before it can merge. A new field is fine. It covers every verdict, two teams and more, and answers with empty fields.
- **Saved pictures.** A picture of each kind of answer, from the made-up league, at phone and computer size with animations off. If one changes, the check fails until
  someone has looked at it and saved the new one.
- **Data the page can't read** shows one plain line, never half a picture.

The shapes and their check come first. They don't need the page, so they can be built before step 6. The pictures come with the page. A misread question,
such as the wrong player, isn't caught by any of this. The 200 test questions are for that.

## What the engine doesn't return yet
Compared on 2026-12-31: what `--json` gives for the made-up league, against what the mockup shows. These aren't tickets yet.

| Answer | What's missing |
|---|---|
| Trade | The most a team can take in by any rule, held to its own hard limit. Today each rule has its own number, and one of them can be over that limit |
| Trade | When a player it just got can be combined with another salary again (T13). The date only comes when that rule blocks this trade |
| Trade | A fix that names players or picks. Today it's only how much less to take or more to send |
| Trade | The reason in a few words. The data says which check failed and by how much, and the page would have to word it |
| Player | If he can be traded, from which day, if he can say no, if he can be combined and what he counts for. Today it's only his contract |
| Team | Which firsts it can send, how many at once, and which it has to keep. Today each pick has an owner and terms, and the Stepien rule is only checked in a trade |
| Cap rule | The plain summary, the figures, and what a team can and can't do. Today it's the name, kind, link, a plain explanation and what isn't confirmed. The figures are in `rules/rules.json` |
| League | All 30 teams in one answer from the command line. The code behind it already takes a list of teams |
| Step 4 | Wins with their range, who gets more, what a player is playing like, his rank, and the odds for a pick |

Already there: the ways to pay for a signing and why the others fail (ones already used are on the cap sheet), the longest deal, the tax bill before and after, dead money, top-ups and holds on their own, how far each
team is from every line, new trade credits, new locks, roster spots, the cash left this season, and reported trades.

The page also rounds limits down, never up.

## For the build
- Something at rest has to show that players can be moved. On a phone a tap moves one, a short hold picks him up, and a swipe scrolls.
- Details can't sit under the ask box. On phones a link by the date also opens it.
- Test 200% text, long team and player names, and Details with four teams on a phone.
- Test on Android and for color blindness, above all green against red.
- A fix names players so they can't be mixed up.
- Details also needs rows that show only when a trade has them: a trade bonus, an option, a no-trade clause, the first day a player can be traded, a frozen pick, what a
  protected pick turns into, and a new hard spending limit.

## Not settled
- The site's web address. The name is AskGM (Ishaan, 2026-12-31), but no address is bought yet, so don't write one as ours.
- Whether we launch with who gets more. We look again after step 4.
- Names Ishaan has seen but not picked: Trade credit, Yearly signing money, Every-other-year money, Own player rule, Can say no, Why he waits.

## Later
- Tap any chart or number for a bigger view that explains it.
- Everything on the page can be moved or changed.
- A slider between before and after a trade.
- A row of years for picks on the team page.
- Drag the offer on a signing.
- Team logos. We'd have to check if we may use them.
- Accounts, if people ask for them.
