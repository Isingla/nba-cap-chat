# Status

The one place that says where the project is. Product decisions are in [docs/PRODUCT.md](docs/PRODUCT.md).

Updated: 2026-12-27

**Current step: 1**

**No app code yet.** Ishaan hasn't said the audit of the old analyzer is done.

## Order of work (agreed 2026-12-26)
1. CBA rules list: every rule for trades, signings and free agency, marked build now, later or skip. **Approved, not in
   this repo yet**
2. Data: contracts, draft picks, hard caps, signing dates. **Collected for all 30 teams, private, waiting on review**
3. Rules engine and command line: cap sheets, then whether a trade or signing is legal and why
4. Trade evaluation in the command line: wins, dollars and picks first, then the letter grade
5. AI chatbot, using the same code as the command line
6. Public website: chat first, team pages behind it

## Done
- Audit of the old analyzer, all parts. Result: keep the ideas, the August wins formula and the 2026-27 cap
  figures. Rebuild the data, the rules and the grade.
- Project setup: this file, CLAUDE.md, hooks, the `verify` skill and the checks in `checks/`.
- CBA rules list, approved by Ishaan 2026-12-26: 43 to build now, 15 later, 13 skipped. Luxury tax moved to now.
- Data for all 30 teams, checked 2026-12-26: contracts, 420 draft picks for 2027-2033, and hard caps, exceptions, trade
  dates and no-trade clauses. It stays out of this repo until the sources' terms are cleared.
- Skills and workflow: [docs/WORKFLOW.md](docs/WORKFLOW.md) has the order, `.claude/rules/skills.md` has a rule for all
  38 of Matt Pocock's skills. In the cloud Claude can start 11, only Ishaan can start 14, and 13
  aren't switched on in the plugin (2026-12-26).
- Decided 2026-12-26: specs and tickets are GitHub issues with the default labels, and there is one `CONTEXT.md`.
  How to use them is in `docs/agents/`.
- Decided 2026-12-26: nothing on GitHub credits or mentions Claude. `checks/credits.py` checks every commit.
  `main` was rewritten twice, the same day, to remove credit lines. The files didn't change.
- Decided 2026-12-26: Claude does the git work, Ishaan merges, and work runs in the cloud. The `impeccable` skill waits
  until the website step.
- Value math checked by an outside reviewer 2026-12-26. The wins formula holds. The dollar surplus and the trade grade
  aren't ready: ratings came from two model versions, a win is priced too high, and long contracts fade stars too fast.
- Decided 2026-12-27: the trade forecast uses Actual EPM. It tied with Expected EPM at predicting the next season over
  330 team-seasons and beat DARKO, in our own test. None is used raw, because they exaggerate gaps. The forecast's record on
  138 past summer trades holds when DARKO judges it: 69% right, against 67%. On 147
  mid-season trades it was right 64% of the time, judged by EPM only.

## Next
- Once the audit is done: finish step 1 by putting the approved list in `rules/` with its check in `checks/checks.json`.
- Step 2: decide what data the public repo can hold and where the rest lives, then add its check.
- Before step 4: refit all the constants together on the EPM seasons downloaded 2026-12-26, all on one day. Score wins and money
  separately. Publish no letter grade until it passes on real past trades.
- Step 3 then starts at the top of docs/WORKFLOW.md, with `/grill-with-docs`.

## Waiting on Ishaan
- Is the audit done? Nothing gets built before this.
- Look over the contracts, draft pick and team status data.
- The 26 plan changes the audit suggests: accept, change or refuse.
- Can a bad player cost more than what is left on his contract?

## Still unknown
- Whether the sources' terms let us publish the contracts, picks and team status data.
- The exact rule for contender, middle and rebuilding teams.
