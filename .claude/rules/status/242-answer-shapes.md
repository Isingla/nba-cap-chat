# The shape of trade and signing answers (#242)
Updated: 2027-01-01

- Done: `answer-shapes/` says what the page can count on in a trade, a signing, a question back, "not checked yet" and a filled-in form: each field,
  its kind and if it can be empty. Its README says how to change one. The page reads the same files (#245).
- Done: the tests check that each answer they ask for fits. So a pull request that renames a field, or adds a reason or a kind of
  check, fails until the shape says so too. A new field is fine.
- Done: `checks/answer_shapes.py` makes sure that every field, every verdict and every way to sign a player is in some answer.
- Random answers, about 120,000, found four fields that the shape wrongly said are never empty. The check can't notice that, unless a test gives one. If a
  real answer doesn't fit, change the shape.
- Waivers and claims have no shape yet. Each will be one new file.
- Next: #243 adds its fields here, and #245 builds the page on them.
- Out of date in STATUS.md: nothing.
