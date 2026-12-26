# Which skill to use

Load the skill before starting the work, not after. If two fit, use the one higher in the table. Skip skills for
questions and small edits. If a skill isn't available in this session, say so and do the job without it.
This file wins where a skill's own steps disagree with CLAUDE.md or STATUS.md.

## Claude starts these

| When | Use |
|---|---|
| Anything is about to be called done | `verify` (this repo) |
| A CBA rule needs a second answer | `rule-checker` agent (this repo) |
| Something is broken, failing or slow | `diagnosing-bugs` |
| Writing or changing rules or value code | `tdd` |
| Reading many sources, such as CBA text or data options | `research` |
| Ishaan is choosing between plans, or a plan is vague | `grilling`, one question at a time |
| A cap term is unclear or used two ways | `domain-modeling` |
| Deciding how modules split or what an interface looks like | `codebase-design` |
| A design question is easier to answer by trying it | `prototype` |
| A merge or rebase has conflicts | `resolving-merge-conflicts` (cloud only) |
| Code is ready for a pull request | `code-review`, then `pr` for the description |
| The change touches keys, user input, limits or the chatbot | `security-review` |
| Steps only Ishaan can do, such as accounts and keys | `wizard` |
| Chatbot code, prompts, models or Claude costs | `claude-api` |
| Anything people see on the site | `impeccable` (added to this repo at step 6) |
| A library, API or tool we call | context7 docs |
| Editing CLAUDE.md, this file or a skill | `writing-for-agents` |

## Only Ishaan can start these

Claude can't run them. When one fits, name it in one line and carry on.

| When | Suggest |
|---|---|
| Starting a step from the order of work | `/grill-with-docs`, then `/to-spec` and `/to-tickets` |
| Building from a spec or ticket | `/implement`, or `/implement-spec` for all of it |
| A step is finished, or went badly | `/retro` |
| The code is getting hard to change | `/improve-codebase-architecture` |
| An answer didn't make sense | `/wait-what` |
| Learning how something works | `/teach` |
| Not sure which one fits | `/ask-matt` |

Before the first `/to-spec`, `/to-tickets`, `/triage` or `/wayfinder`, Ishaan runs `/setup-matt-pocock-skills` once.
Less useful here: `/handoff` (STATUS.md does this), `/grill-me`, `/to-questionnaire`.
Don't use `git-guardrails-claude-code`: it puts back the git block Ishaan removed. `setup-pre-commit`,
`migrate-to-shoehorn`, `scaffold-exercises` and `setup-ts-deep-modules` are for JavaScript projects.
