# Product decisions

Decided by Ishaan. Add a date when something changes.

## What it is
- A public site and portfolio piece, so the math has to hold up to questions.
- The main feature is a chatbot. It explains a team's cap and apron situation, trades and signings.
- Visitors see the chat first. Answers link to team pages.
- The site leads with two strengths: checking several moves in a row, and the exact rule with a link (2026-12-29).
- Our own design and code.
- What the chat page does is in [CHAT-PAGE.md](CHAT-PAGE.md), and how its AI works is in [CHAT-AI.md](CHAT-AI.md) (2026-12-31).

## Trades and signings
- Trades come before signings in each step.
- Each team in a trade gets its own result, in wins. What players are paid is shown beside it, not mixed in (2026-12-26).
  In a two-team trade one side's win gain is the other's loss, so the win number never says both teams did well. Picks, pay
  and each team's reasons can (2026-12-29).
- A side is named only at a gap of 2 or more wins, and never when a first-round pick moved. Closer trades are "too close
  to call" (2026-12-29).
- We never say "winner". We say "Team A likely gets more this season" (Ishaan, 2026-12-29). For a summer trade our number
  covers the season ahead, so we suggest "Team A likely gets more next season".
- Our suggestion, not decided: don't show that line until scores on new trades back it up. In our test on last season's
  mid-season trades it named four sides and got two right.
- Still open: the 2-win rule was tested on the rest of this season plus next season. A mid-season line that says "this
  season" has to use this season's wins only, so its cutoff has to be settled before it shows.
- For a trade made during the season, we say so when next season's wins count a player whose contract ends this summer
  (2026-12-29).
- When a first-round pick moved, we show two things and still name no side (2026-12-29):
  - The win gap for the players only, with its 80% range: "Players only: Team A +3 wins (likely between -1 and +7)". It covers
    next season, plus the rest of this one for a mid-season trade. We say a team is ahead only if it also got the best player.
  - What the pick has to become, in words: "Team B comes out ahead if the pick becomes a really good player. About 1 in 3
    picks like this do." The odds are about the pick, never about who wins the trade, and top-three picks get none.
- A first-round pick swap counts as a first, so we never name a side there either. If only second-round picks moved, we still
  name one at 2 or more wins and list the seconds beside it (2026-12-29).
- If a player in the trade has no forecast, or a key player is hurt, we give no win result. We name the player and say it's
  too hard to tell who comes out ahead. Legality, the cap impact, picks and pay still show (2026-12-29). In our tests a key
  player was one worth 2 or more wins who had barely played in the last 30 days.
- No letter grades for now, but getting there is a goal. They have to pass on real past trades first (2026-12-30).
- Later, with the website: a fan vote on who won a trade, beside our answer and never mixed into it, and a trade finder
  (2026-12-30).
- A bad player's value stops at $0. A line beside it says how many fewer wins he gave than an average player would have in
  the same minutes. Good enough for now, and built in step 4 (2026-12-30).
- Each team's page says if it's a contender, in the middle or rebuilding, and why. The rule for it gets researched before
  step 4 (2026-12-30).
- What a trade is worth depends on the team. Wins now count more for a contender, future value and money for a
  rebuilding team. The exact rule isn't set.
- The first version checks hard caps, the Stepien rule, frozen picks, trade dates and no-trade clauses, for trades with
  any number of teams (2026-12-28).

## What the rules engine answers
- A new level, "we say legal" or "we say not legal", is for an unclear rule where the evidence leans one way (agreed by
  Ishaan 2026-12-30, built in #61 on 2026-12-31). It always shows what is for it, what is against it and what would settle it. On the site
  it has to look different at a glance, not only in small text, so nobody shares it as plain "legal".
  - A second check that can't see our answer has to lean the same way. If it doesn't, the answer stays "can't tell".
  - We keep a scorecard. When a real trade or an official text settles one, we record if we were right. If we miss too often,
    we go back to "can't tell". How many misses is too many isn't set.
  - What the official CBA says outright is enough by itself for a firm "legal" or "not legal", and the answer names the article
    (Ishaan, 2027-01-01, #265). A second reader who can't see our answer has to call the passage outright too. If the NBA or a
    real move points the other way, it's "likely" with both sides. This is for rules only: salaries, picks, and who was traded or let
    go still need two sources. Guides, the by-laws and the NBA's own summaries aren't the CBA. `rules/rules.json` lists each
    point under `outright`, and `checks/rules.py` fails without the second reader.
  - The line between the two, our pick: "likely" when we had to interpret the CBA and one reading is clearly the better one, when
    another source states the rule outright and nothing clearly says otherwise, or for a fact with a best figure. "We say" when no
    source settles this exact case, or good sources disagree.
  - Two separate "we say legal" leans in one move make it "can't tell", because two leans together can be worse than even
    odds (Ishaan, 2026-12-30).
  - How the rest combine, our pick: "not legal" wins, then "likely not legal", then "we say not legal". If nothing leans
    against the move, the weakest answer wins: can't tell, then we say legal, then likely legal.
  - Our own calls so far, each agreed by Ishaan 2026-12-31. We say legal: combining salaries for two groups in one trade (T5),
    using room the trade itself opens (T6), and cap room with the room mid-level (T6, only our own reading). We say not legal: a
    pick that might never go as all a team has with a second team (T19). They are in `rules/rules.json`, each with a day it was
    agreed, and the code reads them from there.
  - Two more on waiver claims, both we say legal (#27, agreed by Ishaan 2026-12-31): the buyout rule doesn't stop a claim (S13), and
    unlikely bonuses don't have to fit when cap room or a trade exception pays for him (S16). A claim that needs both is "can't tell".
  - One on restricted free agents (agreed by Ishaan 2026-12-31). We say legal: his team giving up early Bird rights for non-Bird
    ones (S3).
  - No longer one: a new offer sheet after the deadline that only fits what an exception had before it shrank. It's "not legal",
    because the CBA says so outright (S12, 2027-01-01).
  - Two more, both we say legal (agreed by Ishaan 2026-12-31): a pick that might not go counts as dealing with a second team when $1.1 million
    or more goes if it stays (T19), and a first can go for another first, or a first-round swap, plus cash with no player (P6). A first for only
    seconds and cash stays "can't tell". Our own limits on that one, not decided by Ishaan: a first or swap has to come back for each first given
    up, from a team that is sure to have it, and every team that pays cash has to give one. Giving up only a swap counts the same as a first. When
    older terms could take the pick with the promised cash, the link stays "can't tell".
  - One on cash, agreed by Ishaan with the ticket (#136, 2026-12-31). We say it holds a team under the second apron: promising cash that only goes if a protected
    pick stays (M4). Cash that goes for sure does that by the CBA's own words.
  - Built this way in #61, not decided by Ishaan: an unconfirmed amount with no limit below could be any
    amount, down to zero and up without a limit. A disputed exception goes by the figure in our data. If salaries match in a
    surer way, that way is used first.
  - How far off unconfirmed pay can be (#108, agreed by Ishaan 2026-12-31): this season's pay that one
    source prints can be 10% off, or $500,000 if that's more. If nothing in that range changes the verdict it's a
    plain "legal" or "not legal", and the answer still names the salary and says how far off it would have to be. If
    something does, it's "likely". Our own test of 2026-27 pay, 2026-12-31: 0 of 35 of our amounts and 0 of 410 of BALLDONTLIE's were further off, but
    the sources overlap, and we picked the size after seeing the data.
  - Any amount is still tried for later seasons, our own estimates, a minimum nobody reported, bonuses and exceptions, and for
    pay that rests on ESPN alone, because 4 of its 399 were far off. So is the first report of a new deal, and pay after a trade
    bonus, until someone confirms it. The data marks those two in `just_changed`.
  - A confirmed amount that turns out further off is written down, so we can see if the range is too small.
  - Not decided by Ishaan: if pay in that range only changes how much of a trade bonus a player gives up, the answer stays
    "legal" and says how much it could be. If it could bring a tighter lock or another way to pay, the answer goes by our
    numbers and says so beside it.
- One clearly broken rule makes it not legal, even if something else is unclear (2026-12-29).
- Built this way in #24, not decided by Ishaan: a pick with a new protection counts as gone for the Stepien rule, because it could go. A pick that is still open counts
  every way it can turn out. Sending cash locks a team under the second apron.
- Built in #75 (2026-12-31): each team's cash since July 1 is added up, sent and gotten apart, and checked against the yearly limit. If one source
  has an amount in that total, a trade that ends $500,000 or less from the limit is "likely", and names it. Of two teams, one that sends nothing, or
  only cash under $110,000, makes it "not legal". Less is fine next to something else, and
  the answer says that isn't confirmed. The $500,000 is our choice, from the ticket.
- Built in #136 (2026-12-31): a protected pick can turn into cash, "2029 first top-4 protected, then $1,000,000". The cash counts in full for both teams on
  the day of the trade, even if it's never paid. The answer also says the promise locks the sender under the second apron, by our reading. Cash can't
  wait for anything else, such as a playoff spot. Built this way, not decided by Ishaan: a first given for a pick like that counts as given
  for cash and a pick, which is "can't tell" (P6). Looked at again the same day, and no real case was found. $1.1 million promised beside a pick that
  might not go counts as a link, by our own call (T19). Less, or an unknown amount, doesn't settle it.
- Built this way in #77, not decided by Ishaan: a protected pick can be typed with its fallback pick, the one that goes if it stays, and every way it could
  turn out counts. Each pick is judged by its own year: top-12 to top-15 protection is "not legal" on a 2027 to 2029 first, "likely not legal"
  if it is a fallback, because no source says that outright, and "can't tell" on a later one (#80). On a swap, or as a range such as 5-14, it's "can't tell" (Ishaan, 2026-12-31). It's "can't tell" when a later pick came
  from another team on terms, or when older terms may send the first pick to someone else before it, because no source says what
  happens then. A swap can't be part of one of these yet. One that always ends in a pick counts as dealing with the other
  team (T19). One that can end with nothing doesn't count, like any protected pick, by our own call (2026-12-31).
- Built this way in #97 (2027-01-01), not decided by Ishaan: new protection on a pick with older terms is judged by where the pick lands. A pick that can
  never arrive is "can't tell" (P5), and it likely doesn't count as dealing with another team (T19). The answer is also "can't tell" when our data
  doesn't say where the pick lands, as with every second that's still open.
- Built this way in #25, not decided by Ishaan: in a trade with three or more teams each one has to deal with two others
  (rule T19). A team that doesn't makes it "not legal", and every such answer says the rule is only on cap sites. If the second
  link is only a protected pick, we say not legal (2026-12-31). If it's only an unknown amount of cash, the answer is
  "can't tell". A team that only sends or only gets something is "likely not legal". Any player, pick or swap is enough there, or $110,000 in cash in total (#80, agreed 2026-12-30). If it's only a pick swap, it's "likely not legal" (2026-12-30).
- Built this way in #76, not decided by Ishaan: draft rights are enough on their own when the player was picked in the last five drafts. For someone
  picked earlier it's "likely legal", and the answer says he has to have a real chance in the NBA or play for a good team abroad, which we don't check.
  A team that sent a player's rights and wants them back the same season is "likely legal" too, with what's for and against (L13). Decided 2026-12-31:
  a name only one old list has is left out of our list, and a trade with it is "can't tell".
- If a move is only legal when a player agrees, such as waiving a veto or part of a trade bonus, the answer is legal with
  that condition right beside it. We never guess whether he would (2026-12-29).
- A trade can pick up a player's option or turn it down ("Whitlock with his option picked up"). After the season, picking one up is
  "likely legal", with both sides shown. He has to agree, and the trade has to follow within 48 hours. Only next season's option
  can be used (#96, 2026-12-31).
- Built in #95 (2026-12-31): from the day after the regular season to June 30, a move that locks a team also has to fit under next season's apron (L1). The
  answer shows next season's total, the line, and that both go by this season's cap until July 1. It names each open option, because the CBA
  counts them all as picked up. If another way to match doesn't need next season's line, we use that one. Built this way, not decided by Ishaan:
  unlikely bonuses nobody has reported for next season are taken to be this season's, and can be up to 15% of his pay (S11). If that could
  change the verdict, it's "likely" and names the player.
- If the only thing wrong with a trade is too many players, the answer is legal if the team first waives enough players it
  isn't trading. We don't pick who (2026-12-30, agreed by merging it).
- "Not legal" and "can't tell" cite the exact rule: whether it's a salary cap, apron, trade date, draft pick or other rule,
  its name, and a link to the source. "Can't tell" also says what is unclear or missing (2026-12-29).
- If a move breaks several rules, we list them all. If it needs a rule we haven't built yet, we say can't tell and name
  that rule (2026-12-29).
- "Not legal" also says the size of the gap: how much salary is missing or extra, or the first day the move could happen
  (2026-12-29).
- A made-up move is checked on the day it's entered, unless the person names another date up to June 30, 2027. For a
  later date we assume rosters and contracts stay as they are now, and say so (2026-12-29).
- People can line up several moves in a row, such as a rebuild, and see where their team ends up. Each move is checked
  against where the earlier ones left the teams. If one isn't legal, we stop there and say which one (2026-12-29).
  Built this way (2026-12-31, #31). The first point is from the ticket, the others are our suggestion, not decided:
  - "Likely" and "we say" not legal stop it too. After anything less sure than "legal" it carries on, and each later answer
    names the moves it builds on.
  - When we can't tell how a signing or claim is paid for, he still goes on the team. We count the way that limits the team
    least, of those that may work, and say which. If we can't work out what a move does at all, it's left out and we say so.
  - A move with no day is on the day of the one before it. They have to be in order.
  - A team with too many players doesn't have to waive anyone between moves. At the end we say who still has to.
- The first version handles trades between any number of teams, signing a free agent, waiving a player and claiming a
  waived player. For any other move, such as an extension or a sign-and-trade, we say we don't check it yet (2026-12-29).
- Real rosters change only when a move is official. A question about a player in a reported trade starts from his current
  team, with a note that the trade was reported. People can ask to see the reported trade, and we add it as a made-up move
  they can build on. We keep a short list of reported trades by hand until daily updates exist (2026-12-29). The list is
  `reported.csv` for trades (#31) and `reported_signings.csv` for signings (#140), both with the rosters.
- When a move is legal in more than one way, we show the one that limits the team least and name the rule it used. If every
  way locks the team under an apron, we say so. The other ways are there if someone asks (2026-12-29).
- When someone asks about a signing without a salary, we give the most the team could offer (first-year salary, years and
  the rule that allows it) and any apron it would lock the team under. We don't say if the player would accept
  (2026-12-29).
- Built this way in #30, not decided by Ishaan: "the most" is the biggest pay this season, and then the longest deal at that
  pay. A shorter or longer deal can be asked for. "Without the lock" means no new lock under either apron. An offer that is
  only "likely legal" or "we say legal" can be the most, and it says what it rests on. If a bigger offer is "can't tell",
  such as one that needs to know how a player changed teams, we say why, and how high it could go if we know. We also give the biggest yearly raise, what
  stops a dollar more, and the most from a later day when a date is all that is in the way (2026-12-31).

## What a team's cap sheet shows (2026-12-29)
- Every player's salary, with dead money for waived players on its own line.
- The team's total and how far it is from the cap, the tax and both aprons.
- Any apron it's locked under and the move that caused it, the exceptions it has left, and the picks it owns and owes.
- Later seasons show each contract, but not the distance to those lines, because those caps aren't set.
- On the site, most of this is charts and other visuals, not text. It has to be easy to read and never crowd the page. So the rules engine hands over plain numbers that a
  chart can use, not only sentences.

## When the rules engine is done (2026-12-29)
- Every trade the NBA approved this season, and a mix of signings, never comes back not legal. Can't tell is fine only
  with a named reason. Each is checked against the teams as they were just before it.
- There is a limit on how many of those real moves may come back can't tell. We run them first, Ishaan sees how many did and
  why, then sets the limit. The engine isn't done until it's under it.
- At least one illegal move for every rule that can block one comes back not legal, for the right reason.
- Three teams' cap sheets match numbers worked out separately by hand.
- Limits hold one dollar and one day on either side of each line.
- Someone who hasn't seen our code or answers works out a batch of made-up moves from the CBA text, and the engine agrees.
- Taking away a fact a rule needs gives can't tell, never legal. An unconfirmed fact gives at most likely legal
  when an amount it could have changes the answer.
- Listing the teams in another order gives the same answer, and after a move every player and pick is on exactly one team.

## Later
- Sign-and-trades, needed before July 1. Until then the chatbot says these aren't checked. The part of a signing
  bonus that the old team pays then has to count as cash (rule L11).
- Picks owed "two years after" another pick is sent, instead of in a named year (2026-12-31). We found six trades that
  used it from 2019 to 2023 and none since, mostly on one site, so there may be a few more. Until then the answer says it
  isn't covered. The rest of protected picks is built (#77). This adds which earlier pick it waits on, the latest year it could
  land, and the limit of two such picks at once (cbaguide, and a 2016 ESPN report).
- Each team's likely reasons for or against a trade, never a yes or no. It gets its own planning after the rules engine
  (2026-12-29). The starting idea, to settle then: only facts we can check, such as tax saved, room under the aprons, new
  trade exceptions, ages, years left and picks, with two or three short reasons each way.
- An expected role line for traded players, after launch (2026-12-29). For example: "Expected role on the new team: about
  24 minutes and 9 shots a game." Only for mid-season trades, only minutes and shots, and shown as a rough range, because
  our own test missed by about 4 minutes and 2 shots a game. It stays apart from who won, which it doesn't help with.
  Check it on new trades before showing it.
- About what a free agent is worth, from his past play and our forecast, shown beside the most a team could offer
  (2026-12-29). It belongs to player value (step 4), not the rules engine. Test it on past signings first, because our
  "underpaid" label was right on only 39 of 66 new free-agent deals.
- A wins number for each team, when we expand the features (Ishaan, 2026-12-29). We read it as a team's projected win
  total, such as "on pace for 48 wins", and settle the form when we plan it. It isn't a separate trade number for each
  team: that failed its tests. The total needs a range, because our preseason ones missed by about 5.6 wins. It has to be
  worked out game by game, so no team passes 82 wins and the league adds up to 1,230. It needs its own tests first.
- Suggesting actual players or picks to add that would make a trade legal or fairer, built on top of the size of the gap
  (2026-12-29).
- Pricing next year's draft picks from the actual draft class, using the prospects' college stats, instead of only our
  average for each group of picks (2026-12-29). Test it on past drafts first.

## Data
- Salaries come from our own contracts file with a source link on every row (2026-12-26).
- Automatic daily updates are their own feature with their own spec, not part of the rules engine. Until then the data is
  updated by hand after real moves, and every answer says what date it's from (2026-12-29).
- EPM is shown with credit and its date. No league-wide table of EPM. Our own ranking of every player is fine (2026-12-31).
- Our suggestion, not decided: leave EPM's number from past seasons off past-trade pages.
- The site shows the real salaries, picks, hard caps and exceptions. If a source objects, we deal with it then (Ishaan, 2026-12-31). The raw data stays private.

## Daily updates (interview 2026-12-30)
- After a two-week trial that changes nothing (there are two since 2027-01-01, see below), a confirmed change saves by itself. Confirmed means the NBA log shows the
  move, two independent sources agree on the amount, and our checks pass. Ishaan gets one short message, and any day can be
  undone. Anything else is marked "being checked", and the old number is never shown as current. If the trial gets
  something wrong, Ishaan approves every change until that's fixed (2026-12-30).
- When the trial ends, Ishaan gets a message with its results that says saving by itself is starting. Nothing saves by
  itself before that message goes out (2026-12-30).
- The job updates everything a move changes: players, pay, dead money, hard caps, exceptions and holds. Each part saves
  separately once it's confirmed. No site gives a feed for draft picks, so a pick that moves is marked unclear and a check
  on it opens. It doesn't hold up the rest (2026-12-30).
- While an amount is being checked, the player shows on the new team and the amount shows with how many sources it has. If
  the amount can't change the verdict, we give the verdict as usual. If it could, we avoid "can't tell": we give the most
  likely verdict from what we have and say what it rests on, such as "likely legal, going by $2.4M from one source"
  (2026-12-30). The wording is our suggestion.
- "Likely legal" and "likely not legal" apply everywhere, not only to daily updates: whenever a fact isn't confirmed but we
  have a best figure for it. "Can't tell" stays for when we have no figure at all, or the rule is unclear and the evidence
  doesn't lean (2026-12-30). The rules engine does this for every fact since #61 (2026-12-31). Since #108, pay that can only
  be so far off makes an answer "likely" only when that much could change it.
- Every "likely", "we say" and "can't tell" names exactly what it's held up on: the fact that is missing or unconfirmed, or the
  rule that is unclear (2026-12-30).
- The job runs once every morning. It also runs in the evening during the week of the trade deadline (February 11, 2027)
  and from June 30 to mid July. Every run looks again at anything still being checked (2026-12-30).
- The job also keeps the list of reported trades and signings. A deal goes on when a news story says it's agreed and names
  the reporter. One is enough, because the list never changes real rosters or salaries. It's labelled "reported, not
  official yet" with the link, and comes off when it's official or reported dead. After two weeks it's flagged to Ishaan.
  Rumors and talks never go on it (2026-12-30).
- An amount is confirmed when a news story and Capsheets both print it, or when one of them does and the pay scale or contract
  rules give exactly the same amount. A story that quotes Capsheets or its owner is the same source as Capsheets.
  Capsheets plus BALLDONTLIE isn't enough (2026-12-30). Built the same day with two details of our own: a story that credits
  Spotrac or another salary site can't confirm Capsheets either, and a waived player's later season with nothing guaranteed
  counts $0 by the contract and the rule alone, because nobody prints a zero.
- Built for trades 2026-12-31, with details of our own. The players change teams at once, whatever else is open. A trade
  exception is confirmed when Capsheets prints exactly what our rules give for a legal way to match. A trade bonus needs a
  story and Capsheets, because a player can give some of it up. If the log says a team sent "draft consideration" and no
  story names the pick, every pick it could have sent is unclear until someone checks, and the Stepien rule can say "can't
  tell" for its firsts. If a story names a pick, only that one is. A swap can
  also touch the other team's picks, and the report says to look, because nothing in the log shows it. The log never shows cash, so the report says so when a
  team sent nothing in it. The data can't mark a hard cap as unsure. So one we aren't sure of goes to a person to check,
  and a team that had none shows as "we don't know" until then, not as free to spend.
- When the sources disagree or don't have an amount, we still show one number and say we're still checking sources. We
  don't show two side by side. It goes to Ishaan only if it's still open after three days (2026-12-30).
- The number we show is the first of these we have: the exact amount in a news story, Capsheets, BALLDONTLIE, then our own
  estimate from the pay scale or the contract's reported total. With none, we show the minimum for his experience as "at
  least". The label always says where it came from (2026-12-30).
- The job messages Ishaan in the project chat when something changed, needs Ishaan or failed, plus a short Monday summary of
  runs and what's still being checked. In the trial it messages every day. A separate check looks for a missed run and says
  so the same day (2026-12-30).
- There are two trials (split 2027-01-01). The first tests moves: who is on which team, waivers, claims, what a team owes a waived player, and
  trade exceptions when no trade bonus is involved (#59). The second tests dollar amounts from news stories, once the job can read those (#187).
  Moves can save by themselves after the first. An amount from a story stays "being checked" until the second is passed. Each has its own two weeks.
- The first trial doesn't test amounts from stories, trade bonuses, or hard caps that go to a person. During its two
  weeks both programs run from one fixed version of the code. Details of our own: only a day that was saved and compared counts, so a missed day
  makes the trial longer, and anything that looks like a serious mistake counts as one until a person has looked at it, with a link.
- To pass the trial, the job never calls a wrong amount or fact confirmed, never misses an official move, and never misses a
  run without saying so. A separate check works out each move without seeing the job's answer. "Being checked" isn't a
  failure. It needs at least 10 moves, so a quiet trial runs longer. After a serious mistake we fix the cause and the two
  weeks start again. If it isn't passed by the February 11 deadline, Ishaan approves each change that day (2026-12-30).
- Also agreed: moves since 2026-12-26 are added before the trial. All 30 rosters are compared
  once a week, because the log misses some signings. The job also runs on known dates such as January 10, when contracts
  become guaranteed. An AI may read news stories, but code checks that the number is in the story and decides what saves.
  (2026-12-30).
- Built for saving and messages 2026-12-31 (#57), with details of our own. "The third day" is three days after the job first
  saw the move. A pick nobody is sure of is only asked about at once, not again. A run where one move fails still saves the rest,
  and says what failed every day. Undoing a day means the day of the moves, not the day of the run, and the job then leaves
  those moves out. A page that is down never makes a number worse.
- Tests replay saved days through the whole job. Three parts also get their own tests: judging a fact, checking a number
  is in the story, and reading each source's page (2026-12-30).

## How we say what a player is paid (2026-12-29)
- Decided 2026-12-31: show what he's playing like as our estimate, to the nearest $1M, big, with the range small right under
  it. Example: "$49M" and under it "$35M to $60M". Always call it our estimate, for this season. Never show the estimate
  without its range, and never say an exact amount such as "overpaid by about $31M" or a percent of the cap.
- Pay words, the same for pay and play (decided 2026-12-31), as a share of the cap: superstar 35%, star 24%, high-end starter 18%,
  starter 10%, rotation player 3%, bench player below that. Our own test, run once. Only star and superstar have awards behind
  them (All-Star and All-NBA picks), the rest is our judgement. Redo them after the step 4 refit.
- The words show only when he's overpaid or underpaid: "Paid like a starter. Playing like a star." Otherwise it's just "Paid about right", with his
  pay and our estimate (2026-12-31). In our test 46 of 95 players paid about right would have had two different words.
- The label below comes from the range, never from the estimate alone. How it looks is in `DESIGN.md`.
- The range is $10M either way, widened to the nearest $5M and never below $0. It averages about $23M wide, because the
  player ratings disagree that much.
- Pay above the range is "overpaid", below it is "underpaid", and inside it is "paid about right".
- Our own test, one run, on 149 players paid $10M or more: DARKO's own value for a player was inside the range 80% of the
  time. DARKO agreed on 35 of the 36 we'd call overpaid and 20 of the 21 underpaid. We chose the $10M after seeing these
  players, and it isn't tested on players paid less. Check both before showing it.
- The range doesn't cover how the rest of the season could go. The small note below has to say so.
- For an underpaid player on a maximum deal, add: "He's on a maximum contract, so his team couldn't have paid him more."
- A small note says missed games lower the number, and that it includes our forecast for the rest of the season.
- These numbers are never added up across players or used to say who gets more from a trade.

## Cost
- Free for visitors, with a daily question limit each and a monthly spending cap, $20 to start.
- Team pages keep working when chat is off.
