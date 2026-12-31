# Which skill to use

Load the skill before starting the work, not after. If two fit, use the one higher in the table. Skip skills for
questions and small edits. If a skill isn't available in this session, say so and do the job without it.
This file wins where a skill's own steps disagree with CLAUDE.md or STATUS.md.

The order they run in, from starting a step to merging it, is in `docs/WORKFLOW.md`. Read it before starting a
step or a ticket, and before opening a pull request.

## Claude starts these

| When | Use |
|---|---|
| Anything is about to be called done | `verify` (this repo) |
| A CBA rule needs a second answer | `rule-checker` agent (this repo) |
| Something is broken, failing or slow | `diagnosing-bugs` |
| Writing or changing rules or value code | `tdd` |
| Reading many sources, such as CBA text or data options | `research`, saved in `docs/research/` |
| Ishaan is choosing between plans, or a plan is vague | `grilling`, one question at a time |
| A cap term is unclear or used two ways | `domain-modeling` |
| Deciding how modules split or what an interface looks like | `codebase-design` |
| A design question is easier to answer by trying it | `prototype`, on its own branch, never merged |
| A merge or rebase has conflicts | `resolving-merge-conflicts` |
| A ticket's code is finished | `mattpocock-skills:code-review` against `main`. The short name runs a different skill |
| That code works out rules, dollars or grades | the built-in `code-review` as well, to hunt for bugs |
| The change touches keys, user input, limits or the chatbot | `security-review` |
| Steps only Ishaan can do, such as accounts and keys | `wizard`. Ishaan runs the script on the Mac |
| Chatbot code, prompts, models or Claude costs | `claude-api` |
| Anything people see on the site | `impeccable` (added to this repo at step 6). Follow `DESIGN.md`, today too |
| A library, API or tool we call | context7 docs, or the official docs if it isn't connected |
| Editing CLAUDE.md, this file or a skill | `writing-for-agents` |

## Only Ishaan can start these

Claude is refused if it tries. When one fits, give Ishaan the exact line to type, then carry on with other work.

| When | Ishaan types |
|---|---|
| Starting a step from the order of work | `/grill-with-docs`, then `/to-spec`, then `/to-tickets` |
| Building one ticket | `/implement` and the ticket's link |
| Steps 3 and 4 are finished, or code is getting hard to change | `/improve-codebase-architecture` |
| Strangers have opened issues on the public repo | `/triage`. Never for tickets we wrote |
| A step is too unclear to grill in one sitting | `/wayfinder`. None is today |
| An answer didn't make sense | `/wait-what` |
| Learning how something works | `/teach`, outside this repo, because it writes lesson files where it runs |
| The answer is in someone else's head | `/to-questionnaire`, for a person Ishaan names |
| Not sure which one fits | `/ask-matt` |
| Moving tickets off GitHub issues | `/setup-matt-pocock-skills`. Already run once, 2026-12-26 |

## Not used here

- `grill-me`: `/grill-with-docs` asks the same questions and saves the answers.
- `handoff`: the status note and the ticket carry the work to the next thread.
- `git-guardrails-claude-code`: puts back the git block Ishaan removed.
- `setup-pre-commit`, `migrate-to-shoehorn`, `scaffold-exercises`, `setup-ts-deep-modules`: for JavaScript or
  course projects. `.githooks/pre-push` already runs our checks.
- `implement-spec`: builds every ticket at once, so Ishaan would get one huge pull request.
- `claude-handoff`: starts a background session on the Mac. We open a new thread instead.
- `loop-me`: designs personal routines, not software.
- `writing-fragments`, `writing-beats`, `writing-shape`: for articles. Look again if Ishaan writes about the launch.
- `pr` and `retro`: useful, but they don't load. `docs/WORKFLOW.md` has what we do instead.

`pr`, `retro` and every skill from `git-guardrails-claude-code` to `writing-shape` show up in the skill list but
fail with "Unknown skill": version 1.2.3 of the plugin doesn't switch them on (four tried 2026-12-26).
