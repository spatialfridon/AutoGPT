# Health check

`scripts/health-check.sh` checks with one command that the AutoGPT agent
environment (`autogpts/autogpt`) is ready. It needs no network and no real
OpenAI key.

## When to run it

- After setting up a new machine or CI runner, before running the agent or tests.
- After changing Python, Poetry or the agent's dependencies.
- When `./run-tests.sh` fails in a way that looks like a setup problem, to tell an
  environment problem from a code problem.
- In CI: the `health-check` job (`.github/workflows/health-check.yml`) runs it on
  every pull request into `develop`.

## How to run it

From the repository root:

```bash
# First run only
cd autogpts/autogpt && poetry install --without benchmark && cd ../..

# Optional: load the smoke-test placeholder settings
set -a; . ops/smoke.env.example; set +a

./scripts/health-check.sh
```

`ops/smoke.env.example` lists the variables the agents use, with placeholder
values only (for example `OPENAI_API_KEY=sk-dummy`). Do not put real values in it.
If you need local changes, copy it to a file that is not committed.

The script uses `python3` by default. Set `PYTHON=/path/to/python` to check a
different interpreter.

## Reading the result

The last line is a one-line summary:

```
health-check: OK (4/4 passed: python3.10 poetry autogpt-import unit-test)
health-check: FAILED (1/4 failed: python3.10)
```

Exit code `0` means every check passed; `1` means at least one failed. For each
failed check the script prints `--- FAIL: <name> ---` and the check's output on
stderr, above the summary.

## What each check means

| Check | What it runs | If it fails |
|---|---|---|
| `python3.10` | `python3` reports version 3.10 | Install Python 3.10 or set `PYTHON` to a 3.10 interpreter. |
| `poetry` | `poetry --version` | Install Poetry (`pipx install poetry`) and make sure it is on `PATH`. |
| `autogpt-import` | `poetry run python -c 'import autogpt'` in `autogpts/autogpt` | Dependencies are missing: run `poetry install --without benchmark` in `autogpts/autogpt`. |
| `unit-test` | `pytest tests/unit/test_url_validation.py` in `autogpts/autogpt` | The test environment is broken, or the code it tests changed. Read the pytest output above the summary. |

The unit test file was picked because it runs in about a second, has no network
calls and needs no API key. The full test suite is still `./run-tests.sh`.
