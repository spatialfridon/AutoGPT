# AutoGPT (agent pipeline)

This repository holds one product, the AutoGPT 0.4.7 agent in
`autogpts/autogpt`, and the agent pipeline that develops it from Jira tickets
in project AGPT.

## Layout

| Path | What it is |
| --- | --- |
| `autogpts/autogpt/` | The agent (package `autogpt`) and its tests |
| `run-tests.sh` | The test command used by people, agents and CI |
| `.github/workflows/` | CI (`tests`) and the agent workflows (developer, reviewer, QA, DevOps, Jira sync, owner approval) |
| `.claude/` | Agent definitions and skills |
| `docs/` | Pipeline documents, such as `docs/agents/ROLES.md` |
| `CLAUDE.md` | Rules every agent follows |

## Run the tests

```sh
cd autogpts/autogpt && poetry install   # first run only, Python 3.10
cd ../.. && ./run-tests.sh
```

The tests need no network and no real OpenAI key; they replay recorded calls
from the `tests/vcr_cassettes` submodule (`git submodule update --init`).

## Branches

- `develop` is staging. Every change reaches it through a pull request that
  passes `tests`, review and QA.
- `master` is production. Only the owner merges release pull requests from
  `develop` into `master`.

## History

The upstream AutoGPT monorepo files (forge, benchmark, arena, frontend, the old
docs site and workflows) were removed in Sprint 1. They remain available in tag
`archive/upstream-2023-10`.

## Licence

MIT, see [LICENSE](LICENSE). Derived from
[Significant-Gravitas/AutoGPT](https://github.com/Significant-Gravitas/AutoGPT).
