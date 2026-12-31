# Domain docs

One set for the whole repo.

| File | Holds |
|---|---|
| `CONTEXT.md` | What each cap term means here, and nothing else. No rules, dollar figures or code details |
| `docs/adr/` | Technical choices that are hard to undo, would surprise a reader, and had real alternatives |
| `docs/PRODUCT.md` | What Ishaan decided the product does |
| `STATUS.md` and `.claude/rules/status/` | Where the work is. They win over the others, and the newest status note wins over `STATUS.md` |

The first two don't exist yet. `domain-modeling` creates them when the first term or choice is settled, so carry on
without them until then.

- Read `CONTEXT.md`, and any `docs/adr/` file about the area, before exploring or changing code.
- Use its words in tickets, tests and code. If a term is missing, either we don't use that word or it needs adding
  with `domain-modeling`.
- If your work goes against a `docs/adr/` file, say so and name it. Don't quietly override it.
