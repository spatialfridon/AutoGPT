# Project rules

- Product: CAP alert map, a static public web map of every official CAP (Common Alerting Protocol) alert issued worldwide in the last 24 hours. No server, no database, no paid services, no API keys.
- Stack: Python 3.12 and pytest for the alert fetcher, plain HTML/CSS/JavaScript with an open map library for the page, GitHub Actions and GitHub Pages for building and publishing.
- Run tests with: `./run-tests.sh` from the repository root. First run only: `pip install -r requirements-dev.txt`.
- Layout: `cap_alerts/` is the fetcher (reads the CAP source list, fetches and parses feeds, writes `data/alerts.geojson` and `data/status.json`). `site/` is the static map page. `tests/` holds all tests, including the pipeline checks. `data/` is generated at build time and never committed.

## Rules for all agents

- What each agent and routine may and may not do, the files it may change, the labels it sets, and the Definition of Ready and Done are in [docs/agents/ROLES.md](docs/agents/ROLES.md).
- Work only on the ticket you were given. Do not refactor unrelated code.
- Never commit secrets, tokens or personal data. The product needs no keys; never add one.
- Never push to master or develop directly. All work goes through a pull request into develop.
- Application code lives in `cap_alerts/` and `site/`. Tests live in `tests/`.
- Code style: black and isort (line length 88). Run `black . && isort .` on Python files you change.
- Tests must not need network access. Mock outside calls and use local sample CAP files.
- Respect the licence and terms of use of every CAP source and library. Every alert shown keeps its issuing authority and a link to the original.
- If the ticket is unclear or contradicts the code, stop and say so in a pull request comment. Do not guess.
