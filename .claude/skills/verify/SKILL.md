---
name: verify
description: Check a change to NBA cap chat end to end by running the real thing and trying to break it. Use before calling any change to rules, data, code, the chatbot or the site done, and before marking a step finished in STATUS.md. Not needed for wording changes in docs.
---

Run everything from the repo root.

1. Run `python3 checks/run.py`. Fix failures at the cause. Never edit a check or an expected answer to get a pass.
   If an expected answer looks wrong, show Ishaan the source that says so.
2. Use what you changed the way a person would, then try to break it:
   - **Rules:** pick the five riskiest rules you touched. Ask the `rule-checker` agent each question without
     telling it our answer. A disagreement goes to Ishaan with both quotes and links.
   - **Data:** open the source link for five random rows and compare. If one is wrong, recheck the whole batch.
   - **Command line:** run the real command, not a Python function. Try a real approved trade, one dollar over and
     under a limit, a team exactly on an apron, a player who isn't found, and last season.
   - **Chatbot:** ask it in the terminal. Compare every number with the command line. Try a wrong premise, a rule we
     don't cover, and a request to ignore its instructions.
   - **Site:** open it in a real browser at desktop and phone size. Ask a question, follow the team link, use up the
     daily limit, turn chat off. Look at screenshots and the console.
3. If you found a bug, add the case to the saved checks so it can't come back.
4. When a step begins, fill in that step's `commands` in `checks/checks.json`. A script can print
   `NEEDS PERSON: ...` for something only Ishaan can settle.

Report what you ran, what it showed, what is still waiting, and only the items that need Ishaan. If something
didn't start, give the error.
