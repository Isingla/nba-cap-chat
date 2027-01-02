# AskGM

A public website where people ask about NBA teams, trades and signings in plain English. Our own rules and
value code works out and words the answers. An AI only reads the question. Personal project owned by Ishaan. This repo is public.

Where we are right now, loaded into every session:

@STATUS.md

## Every session
- Start from "Next" in STATUS.md and from the status notes, which are already loaded. If a request changes the plan, say so.
- Before you stop, write your work's own status note, `.claude/rules/status/<ticket number>-<short-name>.md`: what
  finished, what is next, what waits on Ishaan, any decision with its date, and which lines of STATUS.md it makes out
  of date. Leave STATUS.md alone, so open pull requests don't conflict. `docs/WORKFLOW.md` has the note's shape, and
  says when a pull request of its own folds the notes into STATUS.md.
- Where a status note and STATUS.md disagree, the later `Updated:` date wins, and on the same day the files decide. Both
  win over any other note. If STATUS.md disagrees with the files, say so in your status note.
- On Ishaan's Mac, private background is in `../nba-trade-analyzer-private/START-HERE.md`. Open it only when the
  task needs it, and never copy from it into this repo. The old version, `../nba-trade-analyzer`, is read-only.

## Check your work
- `python3 checks/run.py` runs every check that can run today and lists the ones still waiting. Slow ones that already
  passed today on exactly the same files are not run again, so the push after a full run is quick. `--fresh` runs all.
- Use the `verify` skill before you call a change done. It runs the real thing, not only the tests.
- A step isn't finished until its end-to-end check in `checks/checks.json` runs and passes. Never weaken or
  remove a check to get a pass.

## Rules
- Code works out every rule and dollar amount. The AI only reads the question, and writes no words visitors see (docs/CHAT-AI.md). The command line and the
  chatbot call the same code.
- One value formula. CBA rules and valuation stay in separate modules.
- Look up cap figures by season. Don't hard-code a season anywhere else.
- Every CBA number and rule needs a source with a link: the CBA text, the NBA, or cbaguide.com.
- Never rest a conclusion on one source. Have at least two independent sources or checks agree, or say it isn't confirmed.
  One exception: a rule the CBA itself states outright, once a second blind reader calls it outright too (`outright` in `rules/rules.json`).
- Every rating or stat carries the season and date it came from.
- Join players on ids, never on names.
- Tests use saved data, never live data. New behaviour gets a test.
- If something isn't checked or the data is old, say so in the answer.

## Never put in this repo
API keys, paid EPM data files, private notes, or anyone else's code or files, including past employers'.

## Working with Ishaan
- Claude does the git work: a branch per piece of work, commits, pushes and a pull request. Run
  `python3 checks/run.py` before every push and never push while it fails. Ishaan decides what gets merged.
- Ask before anything that can't be undone: force-pushing `main`, deleting a repo or branch with unmerged work.
- Explain in short, plain sentences. One decision at a time, with a pick.
- Ishaan can't hand-check long lists. Check them yourself, then show only disagreements and about five samples.
- Don't add dependencies without asking. Python uses uv, never pip.
- Nothing on GitHub credits or mentions Claude: commits, pull requests, issues and comments. That means no co-author,
  session or "Generated with" lines, no "Requested by" line, no claude.ai links. Files that need the name can keep it.
- Comment on GitHub only when Ishaan asks. Answer Ishaan in the thread.

## Skills
Which skill to use when is in `.claude/rules/skills.md`. Follow it. The order from starting a step to merging it is in
`docs/WORKFLOW.md`.

## Agent skills

### Issue tracker
Specs and tickets are public GitHub issues, reached with `gh api`. See `docs/agents/issue-tracker.md`.

### Triage labels
The five default labels. See `docs/agents/triage-labels.md`.

### Domain docs
Single-context: one `CONTEXT.md` and `docs/adr/`. See `docs/agents/domain.md`.

## Where this runs
Work happens in cloud threads. They load this file, `.claude/rules/`, skills and agents, but not the hooks in
`.claude/settings.json`. So in the cloud, run `sh .githooks/setup.sh` first. It makes commits Ishaan's and refuses a
push while a check fails. Write your status note yourself. GitHub runs the same checks on every pull request. Real teams
are in the private repo `nba-cap-data`. Run `export NBA_CAP_DATA=` its folder first, or the checks that need it only say
NOT RUN HERE. Cloud threads also have a copy of the private folder in the project's shared files. Never copy from either
into this repo, its issues or its pull requests.
