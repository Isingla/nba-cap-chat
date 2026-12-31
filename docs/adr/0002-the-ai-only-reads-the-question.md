# The AI only reads the question

On 2026-12-31 Ishaan decided that the chatbot's AI turns a question into a filled-in form and does nothing else. Our code works out
the answer and writes every word. A chatbot whose AI never writes to anyone is unusual, but people come here to get cap rules right, and an AI can word a
correct verdict with a wrong reason.

## Considered options

- The AI adds a line or two under the answer: it reads more naturally, but it can be wrong or be talked into saying something silly.
- The AI explains only "why?" questions: it could handle odder ones, but it would need its own test, and cap rules are easy to explain slightly wrong.

## Consequences

- The AI never needs the answer, so private data can't leak through it, and each question costs less.
- Any company's AI that fills in the form correctly can replace another without visitors noticing.
- We have to write and check a plain explanation for each rule, and the site sounds less like a conversation.
