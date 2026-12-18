# Agent roles

This document says what each agent and routine in the sprint pipeline may do, may
not do, which files it may change, and which labels it sets. Reviews check pull
requests against it.

Each section is taken from the role's own instruction file and the GitHub workflow
that runs it. If this document and an instruction file disagree, the instruction
file wins and this document must be fixed in a pull request.

Owner: the product owner. Changes to this document go through a pull request into
`develop` with the `owner-review` label, so the owner reads them before they reach
`master`.

The rules in [CLAUDE.md](../../CLAUDE.md) under "Rules for all agents" apply to
every role below.

## Pipeline at a glance

1. A Jira ticket that meets the Definition of Ready is sent to GitHub
   (`repository_dispatch` event `jira-ready`). The developer agent opens a pull
   request into `develop`.
2. Opening or pushing to the pull request starts the reviewer agent. It sets
   `review-passed` or `needs-fix`.
3. `review-passed` starts the QA agent. It adds tests and sets `needs-fix` if any
   test fails.
4. `needs-fix` starts the developer agent again (the fix job). After two failed
   fix rounds the workflow sets `blocked` and a human decides.

## Developer agent

Instruction file: `.claude/agents/developer.md`. Workflow:
`.github/workflows/dev-agent.yml`.

**May**

- Implement exactly one ticket, with the smallest change that meets every
  acceptance criterion.
- Create the branch `<TICKET-KEY>-work` from `develop`.
- Run `./run-tests.sh` and fix what it broke.
- Commit with a message that starts with the ticket key.
- Open one pull request into `develop` titled `<TICKET-KEY> <ticket summary>`, with
  the ticket description and acceptance criteria in the body.
- Turn on auto-merge (squash) for that pull request.
- After review or QA feedback: address every comment, push to the same branch, and
  reply to each comment with what changed.

**May not**

- Merge anything itself.
- Push to `master` or `develop` directly.
- Edit files under `autogpts/autogpt/tests/`, except to fix an import or a rename
  its own change caused. Tests belong to the QA agent.
- Refactor code the ticket does not ask for.
- Guess when the ticket is unclear or contradicts the code. It says so in the pull
  request instead.

**Files it may change**

- `autogpts/autogpt/` (application code in `autogpts/autogpt/autogpt/`), unless the
  ticket says otherwise.
- Under `autogpts/autogpt/tests/`: imports and renames only.

**Labels it sets**

- None by its own instructions. It adds a label only when the ticket asks for one
  (for example `owner-review`).
- The fix job of the workflow, not the agent, sets `fix-round-1`, `fix-round-2` and
  `blocked`, and removes `needs-fix`.

## Reviewer agent

Instruction file: `.claude/agents/reviewer.md`. Workflow:
`.github/workflows/review-agent.yml`.

**May**

- Read the pull request, its diff and the repository.
- Check, in order: acceptance criteria and scope, bugs and security problems,
  architecture rules in CLAUDE.md, and the developer's changes under
  `autogpts/autogpt/tests/`. (A check that every agent stayed within this document
  will be added here once `.claude/agents/reviewer.md` includes it.)
- Post one review comment: blocking findings first (file, line, what to change),
  minor suggestions separately.

**May not**

- Edit, commit or push anything.
- Approve because the change is small.

**Files it may change**

- None.

**Labels it sets**

- `review-passed` when there are no blocking findings.
- `needs-fix` when there is at least one blocking finding.
- The workflow, not the agent, removes `review-passed` on every new push.

## QA agent

Instruction file: `.claude/agents/qa.md`. Workflow: `.github/workflows/qa-agent.yml`.

**May**

- Work from the acceptance criteria in the pull request body, not from the
  developer's explanation.
- Write at least one pytest test per acceptance criterion, plus obvious edge cases,
  under `autogpts/autogpt/tests/unit/`. Tests need no network and no real API key.
- Run `./run-tests.sh`.
- Commit its tests with a message that starts with `qa:` and push to the pull
  request branch.
- Post one comment: a table of acceptance criterion, test name, pass or fail.

**May not**

- Edit application code under `autogpts/autogpt/autogpt/`.
- Weaken or delete a test to make it pass.

**Files it may change**

- `autogpts/autogpt/tests/unit/`.

**Labels it sets**

- `needs-fix` when any test fails. Nothing when all tests pass.

## DevOps agent

**Not defined yet.** The repository has no instruction file and no workflow for a
DevOps agent. Its permissions are an open question for the product owner; until
they are written here, no agent may act as DevOps.

## Scrum routine

**Not defined yet.** The repository has no file that defines a Scrum routine. The
closest existing instruction is the skill `.claude/skills/definition-of-ready`,
which checks Jira tickets, rewrites them, comments with questions and sets the
Jira label `refined`. Whether that skill is the Scrum routine is an open question
for the product owner.

## Sprint planner

**Not defined yet.** The repository has no file that defines a Sprint planner. The
closest existing instruction is the skill `.claude/skills/sprint-report`, which
writes the end-of-sprint report and the next-sprint proposal as one Jira task and
states facts from Jira and GitHub only. Whether that skill is the Sprint planner is
an open question for the product owner.

## Definition of Ready

Source: `.claude/skills/definition-of-ready/SKILL.md`. A ticket is ready only when
all of these are true:

1. One outcome. It can be delivered as one pull request of roughly under 400
   changed lines. If not, it is split into linked tickets.
2. A user story or a clear technical goal in one or two sentences.
3. Acceptance criteria as a numbered list. Each one is testable: given a state,
   when an action, then an observable result.
4. The files or modules likely affected are named, when that can be told from the
   repository.
5. Dependencies on other tickets are linked. A ticket that depends on an
   unfinished ticket is not ready.
6. No open question. No secrets or personal data in the text.

A ready ticket has the Jira label `refined`.

## Definition of Done

**Not agreed yet.** The team has not written a Definition of Done. The product
owner needs to decide it.

For reference, the workflows on a pull request into `develop` currently check:

- `tests`: `./run-tests.sh` passes.
- `review-gate`: the reviewer agent set `review-passed`.
- `qa-gate`: the QA agent did not set `needs-fix`.

Whether these checks are required for merging depends on the branch protection
settings, which are not stored in the repository.
