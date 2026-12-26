# Status

The one place that says where the project is. Product decisions are in [docs/PRODUCT.md](docs/PRODUCT.md).

Updated: 2026-12-26

**Current step: 1**

**No app code yet.** Ishaan hasn't said the audit of the old analyzer is done.

## Order of work (agreed 2026-12-26)
1. CBA rules list: every rule for trades, signings and free agency, marked build now, later or skip. **In progress**
2. Data: contracts, draft picks, hard caps, signing dates. **Suns contracts drafted, rest not started**
3. Rules engine and command line: cap sheets, then whether a trade or signing is legal and why
4. Trade evaluation in the command line: wins, dollars and picks first, then the letter grade
5. AI chatbot, using the same code as the command line
6. Public website: chat first, team pages behind it

## Done
- Audit of the old analyzer, all parts. Result: keep the ideas, the August wins formula and the 2026-27 cap
  figures. Rebuild the data, the rules and the grade.
- Project setup: this file, CLAUDE.md, hooks, the `verify` skill and the checks in `checks/`.
- Decided 2026-12-26: Claude does the git work, Ishaan merges, and work runs in the cloud. Skills sheet, push check
  and GitHub check are written, but GitHub hasn't run them yet.

## Next
- Finish the rules list, then bring Ishaan the disagreements and the build now, later or skip choices.
- When the list lands in `rules/`, add its check to `checks/checks.json`.

## Waiting on Ishaan
- Is the audit done?
- Say yes to Claude creating the public GitHub repo from this folder and pushing it.
- Add the Matt Pocock and impeccable plugins to his claude.ai account, so cloud threads have them.
- The 26 plan changes the audit suggests: accept, change or refuse.
- Can a bad player cost more than what is left on his contract?

## Still unknown
- Where hard caps, apron salary, trade exceptions, signing dates and no-trade clauses can come from.
- The exact rule for contender, middle and rebuilding teams.
