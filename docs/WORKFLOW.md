# How work gets done

From starting a step to merging it. Which skill fits which job is in `.claude/rules/skills.md`.

**Before the first step:** Ishaan says the audit is done, and types `/setup-matt-pocock-skills` once. That settles
where tickets live. `/to-spec` and `/to-tickets` need it.

## 1. Plan the step: one thread per step

| | Who starts it | What happens | Finished when |
|---|---|---|---|
| 1 | Ishaan: `/grill-with-docs` | Claude asks one question at a time, each with a pick. Cap terms go in `CONTEXT.md`, product decisions in `docs/PRODUCT.md` | Ishaan says the plan is right |
| 2 | Ishaan: `/to-spec` | Claude writes the plan up as a spec, including where the tests go | Ishaan agrees where the tests go |
| 3 | Ishaan: `/to-tickets` | Claude splits the spec into small pieces that each work on their own | Ishaan approves the list |
| 4 | Claude | Puts the first ticket under "Next" in STATUS.md | It is merged |

Stay in one thread for all four, so nothing agreed gets lost. The first ticket of a step always fills in that
step's `commands` in `checks/checks.json`, because the checks fail as soon as the step's files appear without them.

## 2. Build a ticket: a new thread for each one

| | Who starts it | What happens | Finished when |
|---|---|---|---|
| 1 | Ishaan: `/implement` and the ticket's link | Claude reads STATUS.md and the ticket, makes a branch and turns on the push check | On a branch, push check on |
| 2 | Claude: `tdd` | One failing test, the code that passes it, repeat. Expected answers come from the CBA text or a real move, never from our own code | Everything the ticket asked for has a passing test |
| 3 | Claude: `rule-checker` | For any CBA rule added or changed, a second answer from someone who hasn't seen ours | They agree, or Ishaan has both quotes and links |
| 4 | Claude: `mattpocock-skills:code-review` | Checks the change against our rules and against the ticket. Rules, dollar and grade code also gets the built-in `code-review`. Keys, user input, limits and the chatbot also get `security-review` | Every finding is fixed or answered in the pull request |
| 5 | Claude: `verify` | Runs the real thing and tries to break it, after the last fix | It holds up, and the report says what was run |
| 6 | Claude | Updates STATUS.md on the same branch, runs `python3 checks/run.py`, pushes, opens the pull request | GitHub's checks are green |
| 7 | Ishaan | Merges, or says what to change | Merged, and the ticket closes |

Something broken along the way goes to `diagnosing-bugs` first, and its test stays. A question that needs trying
goes to `prototype`. A change to the plan goes back to Ishaan before any more code.

Small fixes and wording changes skip the ticket. They still get a branch, the checks and a pull request.

### What a pull request says
In plain sentences: what changes for a person using it, the ticket it closes, what was run and what it showed, and
what could go wrong if it's merged. If it can't be easily undone, say that first.

## 3. Finish the step

1. The step's end-to-end check in `checks/checks.json` runs and passes.
2. Claude moves "Current step" in STATUS.md. The checks fail if the step's own check doesn't run.
3. Ishaan asks Claude to look back at the step. Claude reads the merged pull requests, lists what went wrong, and
   suggests a new check for each one a check could catch, or a line in CLAUDE.md or `skills.md` if not.
4. After steps 3 and 4, Ishaan types `/improve-codebase-architecture`.

## In a cloud thread

The hooks in `.claude/settings.json` are for the Mac. This is what covers for them:

| On the Mac | In the cloud |
|---|---|
| Checks run each time Claude stops | `git config core.hooksPath .githooks`, once per thread. A push is then refused while a check fails |
| Reminder to update STATUS.md | Row 6 above. No check can tell that STATUS.md is out of date, so look at it yourself |
| Python is tidied after each edit | `uv run ruff format .` from step 3. The `code` check catches what was missed |
| Private words are checked | They can't be: the list stays on the Mac. Read the change for private details before pushing |

GitHub runs the checks again on every pull request, whatever happened before it.

`gh pr` and `gh issue` don't work in the cloud. Use `gh api repos/...` when a skill says to use them.

## Tickets are public

The repo is public, so its issues and pull requests are too, and `checks/leaks.py` only reads files. Keep private
notes, contract, pick and team status data, paid EPM numbers and past employers out of specs, tickets and comments.
