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
  `autogpts/autogpt/tests/`, and whether every agent stayed within this document.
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

Decided by the product owner for the DevOps agent story. Its instruction files
(`.claude/agents/devops.md`, `.claude/skills/devops/SKILL.md`,
`.github/workflows/devops-agent.yml`) arrive with that story's pull request; once
merged, the skill file is the reference for allowed paths. It takes Jira tickets
labelled `devops`.

**May**

- Change environment, CI and configuration only: workflows in `.github/workflows/`,
  scripts in `scripts/`, example configuration in `ops/`, documentation in
  `docs/ops/`, and configuration files outside application code, tests and `.claude/`.
- Run `./run-tests.sh` and the scripts it adds.
- Open a pull request into `develop` and turn on auto-merge only
  (`gh pr merge --auto --squash`).

**May not**

- Change application code under `autogpts/autogpt/autogpt/` or tests under
  `autogpts/autogpt/tests/` (tests belong to QA).
- Change the gate workflows `tests.yml`, `dev-agent.yml`, `review-agent.yml`,
  `qa-agent.yml`, its own `devops-agent.yml`, or anything under `.claude/`. These
  need the product owner.
- Write real secrets, tokens, private hostnames or personal data. Merge directly.

**Files it may change**

- See "May" above, minus the exclusions in "May not".

**Labels it sets**

- `devops` on its pull request. `blocked` when it needs a decision.

## Scrum routine

A scheduled Claude routine (not a repository skill). It works in Jira and reads
GitHub; it never changes code and never merges into `master`.

**May**

- Refine Backlog tickets in the active sprint with the `definition-of-ready` skill.
- Release at most 2 tickets per run to Ready, keeping at most 2 tickets in Ready,
  In Progress or In Review. A ticket blocked by an unfinished ticket is not released.
- Move a ticket whose pull request has `blocked` to Blocked, assign it to the
  product owner and comment the question.
- Copy QA results and work summaries into the Jira ticket as comments.
- When every ticket is Done or Blocked: write the sprint report with the
  `sprint-report` skill and create the `sprint-approval` ticket.

**May not**

- Change repository files, merge pull requests, or start a sprint without the
  product owner.

**Files it may change**

- None in the repository.

**Labels it sets**

- Jira: `refined`, `sprint-approval`.

## Sprint planner

A Claude routine started by the Jira rule "AGPT 4" when the product owner moves the
`sprint-approval` ticket to Done.

**May**

- Create the next sprint and its tickets in Backlog from the approved proposal.

**May not**

- Change repository files, release tickets to Ready, or start the sprint.

**Files it may change**

- None in the repository.

**Labels it sets**

- None.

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

Approved by the product owner on 19 Dec 2026. A ticket is Done only when all of
these are true:

1. Its pull request into `develop` has the required checks green: `tests`,
   `review-gate` (the reviewer set `review-passed`) and `qa-gate` (QA tested every
   acceptance criterion and did not set `needs-fix`).
2. Every acceptance criterion is met, with the evidence in the pull request.
3. New or changed behaviour comes with its own tests. Passing the existing tests is
   not enough.
4. Documentation is updated in the same pull request when the change affects how
   something is used or operated.
5. The pull request only changes files allowed for the agent's role (this document).
6. No secrets or personal data are in the change.
7. A pull request labelled `owner-review` does not merge into `develop` (also not by
   auto-merge) until the product owner approves it. The ticket is not Done before.
   Until the `owner-approval` check is a required check on `develop`, this is a
   manual rule.
8. The pull request is merged into `develop`, the Jira ticket moved to Done on its
   own, and the ticket holds a work summary comment: what was done, the pull
   request link and the QA result.

## Definition of Release

A release from `develop` to `master` is done only when:

1. The staging checks on `develop` passed for the release commit.
2. The product owner merged the release pull request into `master`; no agent merges it.
3. A rollback path is written in the release pull request: the commit to return to
   and how (a revert pull request of the merge commit into `master`).
