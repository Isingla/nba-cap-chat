# Answer shapes

What the page can count on in every answer: each field it uses, what kind of value it is, and if it can be empty. They are
written once, here. The engine's tests read them, and so does the page (`site/src/lib/shapes.ts`). A shape says what an answer holds, and nothing about how
it looks.

| File | What it's for |
|---|---|
| `answer.json` | What is around every answer, such as the cap sheets and the rules used |
| `trade.json`, `signing.json` | A trade, and a signing or the most a team can offer |
| `not-checked.json` | A move we can't check yet |
| `form.json` | The answers to a filled-in form, which is what the page gets. Each one has an answer, a question back, or what we can't do |
| `question.json` | A question back, such as "which one did you mean" |
| `shared.json` | Parts that more than one of them uses |

They are [JSON Schema](https://json-schema.org/draft/2020-12/schema), which most languages have a reader for. `src/nba_cap/shapes.py`
is ours, and it reads only the words we use.

## What is checked
- **The tests** check each answer they ask for with `--json` (`fits_shape` in `tests/conftest.py`). If a field is gone, has another
  name or is another kind, that test fails. A new field that no shape has is fine.
- **`checks/answer_shapes.py`**, in `checks/run.py` and on GitHub, makes sure nothing in these files goes untested. Some
  answer has to show each field filled in, each one that can be empty empty, and each word on each list, such as every verdict and every way to sign
  a player. So a field that's only there sometimes can't go away without anyone noticing. The exceptions are named in that file, each with its reason.

Waivers and claims have no shape yet, so those moves aren't checked. The rest of an answer with one in it is.

## Changing one
- **The engine has a new field that the page needs:** add it here, and to `required` if it's always there. If it isn't, leave it out of
  `required` and start its `description` with "Only there if". Without that, `tests/test_answer_shapes.py` fails.
- **The engine has a new reason, verdict or kind of check:** add it to the list or the `oneOf` it belongs to. The tests fail until you do.
- **A field gets another name or goes away:** change it here in the same pull request, and the page too once it's there.
- **A new kind of move:** add one file, such as `waiver.json`, with the move's `kind` in it. No other shape or code changes. A cap sheet is
  in `answer.json` already. What `cap player` gives has no shape yet, and would be a field there.

If the check says that no answer shows something, write a test that does, and add its name to `checks/answer_shapes.txt`. Or let
`uv run python checks/answer_shapes.py pick` write that list again. It runs every test, which takes about two minutes.

## Good to know
- Some fields are empty only when we don't know something, such as a player's years in the league. Made-up data can have gaps that the real
  data doesn't have today. The page has to expect them anyway.
- Where a value can be one of a few things, such as the checks of a trade, `about`, `why`, `what`, `note` or `two_way` says which one it is.
- A field can be in the answer and not here. Then the page doesn't use it, and it can change at any time. The cap sheet's picks are one.
