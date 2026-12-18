---
name: definition-of-ready
description: Checks and rewrites a Jira ticket so a coding agent can implement it without questions. Use before any ticket is released for development.
---

A ticket is ready only when all of these are true:

1. One outcome. It can be delivered as one pull request of roughly under 400 changed lines. If not, split it into separate tickets and link them.
2. A user story or a clear technical goal in one or two sentences.
3. Acceptance criteria as a numbered list. Each one is testable: given a state, when an action, then an observable result.
4. The files or modules likely affected are named, when you can tell from the repository.
5. Dependencies on other tickets are linked. A ticket that depends on an unfinished ticket is not ready.
6. No open question. No secrets or personal data in the text.

When a ticket fails a point you can fix from the repository and the ticket's own text, rewrite the description and fix it. When it needs a product decision, do not guess: add a comment with the exact question, assign the ticket to the product owner, and leave it in Refinement.

When the ticket passes, add the label refined.
