# The first chat page (#245)
Updated: 2027-01-02

- Done: type a trade between two made-up teams on the page and see the verdict in the ball, what each team sends, the day and a link to the rule.
  README.md, "Try the chat page", says how to run it. The page is in `site/`, its server is `src/nba_cap/chat_server.py`.
- A stand-in reads the question (`chat_stand_in.py`). It knows one kind of sentence, and the real AI replaces it in #252. Everything that
  isn't a trade between two teams is one plain line for now.
- `checks/site.py` tests the page in a real browser and compares it with the command line and with saved pictures. `checks/chat.py` asks the server
  the seven trades, the trick questions and every example. `checks/site.py pictures` saves the pictures again: look at each one before committing.
- Eight rules have a `screen_name` in `rules/rules.json`, words for the page without "exception" or "hard cap". A new rule name with those words needs one.
- Our own picks: the box says "Ask another" until follow-ups work (#253), made-up teams borrow real teams' colors, and the line about keeping
  questions comes once we keep them (#256).
- A legal trade that needs something first says so under the ball: "Only if Nestor Eventide agrees to it". A matching that fails with nothing to send
  back names rule T2 now, in the command line too. No verdict moved.
- Left for later tickets: Details (#248), the whole drawing (#247), the white date for old data (#246), two examples after an off-topic question (#251), sounds.
- Next: #246 and #247.
- Out of date in STATUS.md: nothing.
