---
name: devops
description: Rules and checklist for environment, CI and configuration work in this repository. Use for any ticket labelled devops.
---

# DevOps work in this repository

Scope: environment, CI and configuration only. No feature code.

## Allowed
- New or changed workflows in `.github/workflows/`, except `tests.yml`, `review-agent.yml`, `qa-agent.yml` and `dev-agent.yml` (the agent gates; changing them needs the product owner).
- Scripts in `scripts/` (bash, `set -euo pipefail`, executable, a usage line at the top).
- Example configuration in `ops/` (placeholders only, never real values).
- Documentation in `docs/ops/`: what it is, when to run it, how to read the result.
- Configuration files (`*.toml`, `*.ini`, `*.cfg`, `*.yaml`, `*.yml`, `.env.example` style files) outside application code, tests and `.claude/`.

The four gate workflows above, `devops-agent.yml` itself and everything under `.claude/` are excluded under every rule, including the config-file globs. Changing them needs the product owner.

## Not allowed
- `cap_alerts/**` and `site/**` (application code) and `tests/**` (QA owns tests).
- Real secrets, tokens, hostnames of private systems, personal data.
- Network calls in CI checks that can fail for reasons outside the repository, unless the ticket asks for them.

## Checklist before opening the pull request
1. Every acceptance criterion is met, and each one is easy to check from the repository.
2. `./run-tests.sh` passes.
3. Any new script runs locally and exits non-zero on failure.
4. New workflow jobs use Python 3.12 and `pip install -r requirements-dev.txt` like `tests.yml`.
5. `git diff --name-only origin/develop` lists only allowed paths.
