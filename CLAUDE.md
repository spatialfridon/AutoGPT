# Project rules

- Stack: Python 3.10, Poetry, pytest. The agent under development is AutoGPT 0.4.7 (`autogpts/autogpt`, package `autogpt`), a CLI and FastAPI agent that calls OpenAI models. The repository holds only this agent, its tests, the pipeline workflows (`.github/`), the agent files (`.claude/`) and the pipeline documents (`docs/`). Upstream files removed in Sprint 1 are kept in tag `archive/upstream-2023-10`.
- Run tests with: `./run-tests.sh` from the repository root. First run only: `cd autogpts/autogpt && poetry install`.
- Architecture: `autogpt/app` is the CLI entry point and sets up config, logging and the agent loop. `autogpt/agents` holds the agent and its prompt/response cycle, which calls `autogpt/llm` for model access and `autogpt/commands` for the actions the agent can take (files, web, code execution). `autogpt/config`, `autogpt/memory`, `autogpt/workspace`, `autogpt/plugins` and `autogpt/logs` are shared services the agent and commands depend on; commands must not import from `autogpt/app`.

## Rules for all agents

- What each agent and routine may and may not do, the files it may change, the labels it sets, and the Definition of Ready and Done are in [docs/agents/ROLES.md](docs/agents/ROLES.md).
- Work only on the ticket you were given. Do not refactor unrelated code.
- Never commit secrets, tokens or personal data. Tests use the placeholder key `sk-dummy`; never put a real API key anywhere.
- Never push to master or develop directly. All work goes through a pull request into develop.
- Application code lives in `autogpts/autogpt/autogpt/`. Tests live in `autogpts/autogpt/tests/`. Unless a ticket says otherwise, work only inside `autogpts/autogpt/`.
- Code style: black and isort (line length 88), flake8. Run `poetry run black . && poetry run isort .` inside `autogpts/autogpt` on files you change.
- Tests must not need network access or a real OpenAI key. Mock outside calls.
- If the ticket is unclear or contradicts the code, stop and say so in a pull request comment. Do not guess.
