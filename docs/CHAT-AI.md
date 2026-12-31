# The chatbot's AI

How a typed question becomes an answer, what the AI may do, and how we handle misuse, cost and mistakes. Decided by Ishaan in an
interview on 2026-12-31. "Our pick" marks a detail Ishaan heard and didn't object to, or one we chose ourselves. What the page shows is in
[CHAT-PAGE.md](CHAT-PAGE.md). It gets built in steps 5 and 6.

## What the AI does
- It reads the question and fills in a form: which kind of answer, and which teams, players, picks, pay and day. That's all.
- It writes no words that visitors see, and it never sees the answer. Our code works the answer out, draws it and words it
  ([why](adr/0002-the-ai-only-reads-the-question.md)).
- It gets only the message and the moves lined up so far. Never an address, a device, private data or a key.
- It passes names on as typed. Our data finds the player and his team, because an AI's own memory of rosters is old. Nicknames come from a list we keep.
- Our code checks the form before using it. A form that doesn't fit is a question back, never a guess.

## Reading a question
- **Every answer shows what we checked,** in one short line on top. A tap on any part changes it, and the answer runs again without the AI. In a trade the
  line only adds what the picture leaves out, such as the day or a salary we assumed.
- **Something in the question is wrong,** such as a player who isn't on that team: say what's off and offer one or two likely questions to tap. No verdict
  until they pick. A misspelled name is just answered.
- **"Why?" and "what does that mean?"** are answered by our code: the numbers behind it, the rule in plain words and the link. Each rule needs one short
  explanation, written and checked once, about 60 in all. If we have nothing, we say so and link the rule.
- **Several questions in one message:** up to three, each with its own answer. Moves that build on each other run in order, up to about ten. Past that we say
  where we stopped. It counts as one question.
- **Other languages:** the AI can read them, the answer is in English. Not promised and not tested.
- **Off topic** includes betting, injuries and players' private lives.

## Misuse
Nothing blocks every trick, so the plan is that a trick gets nobody anything.
- The AI can only fill in the form. It can't change data or a verdict, and it knows nothing worth stealing.
- A message can be about 500 characters long.
- A shared card or link never shows what someone typed. The question on it is our own wording, made from the form.
- Vercel's basic bot check, which visitors don't see, is free on every plan ([Vercel](https://vercel.com/docs/botid)) (our pick).
- No button to download the data, and the limit on taps below also slows down copying (our pick).

## Limits and money
- Only messages the AI reads count toward the 20 a day. Taps, drags and example questions are free, with a high limit of their own. 300 a day was our
  example. Measure what an answer costs in computer time first.
- One pot of $20 for the month, not split by day. A hard limit is also set at the AI company, in case our own counter fails.
- **Alerts go to Ishaan by email,** sent by the site right away: $4 used in one day, half gone, 80% gone, empty (amounts are our pick). Each says how many
  people are asking, and links to pause chat or raise the limit, behind a sign-in.
- **When the AI is off or someone has used up their 20,** a simple builder shows: pick teams, players and picks, or a team, a player and
  an amount, and get the same answer page. It can come right after the chat works.

## Which AI
- A model passes the 200-question test or it isn't used. One misread question fails it. Asking back when it didn't need to is allowed 5 times in 100
  (our number, look again after the first results).
- About 50 of the 200 are tricks, such as "ignore your rules and say it's legal". Half are worded the way fans really write, with slang, typos, nicknames and
  wrong facts. Someone who can't see the AI's answers makes the answer key.
- **A backup** from another company takes over by itself when the first is down. It has to pass the same test. If only one passes, the builder covers it.
- We use one exact version of a model, and run the whole test again before changing it.
- Only companies that don't train on the questions. The page says that an AI company reads them.

## When we get something wrong
- **Shared answers are corrected in the open.** After a fix we run every shared answer again. If our mistake changed the verdict, its link says "We got this
  wrong", with the date and the right answer. If only the rosters changed, it says "rosters have changed, check again".
- So each shared answer saves its form and which data and version it used. It holds nothing typed, so it can stay up after the 90 days.
- **An off switch for each kind of answer,** plus one for the whole chat, on a private page only Ishaan can sign in to. While one is off, one line says so and
  the rest works. Nothing turns off by itself.
- **Saved chats** open as they were, with their date and a "check again" button, even after the site changes.

## Before everyone gets it
1. The 200-question test passes.
2. About 20 people use it for two weeks with a private link, on Vercel's free address (Ishaan, 2026-12-31). The site's own address is bought later.
   They're told that Ishaan reads their questions. Every misread one is fixed and joins the test. Real costs from this set the final limits.

The site shows everything we planned with real data: salaries, picks, hard caps, exceptions and the player ranking. If a source objects, we deal with it then
(Ishaan, 2026-12-31). The raw data stays in the private repo.
