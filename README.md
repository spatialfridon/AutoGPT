# CAP alert map

A simple public web map of every official CAP (Common Alerting Protocol) alert
issued worldwide in the last 24 hours. It is a static site: a scheduled GitHub
workflow fetches the official CAP feeds, writes one GeoJSON file and publishes
the page with GitHub Pages. There is no server, no database and no API key.

This map is not an official warning service. Always follow the issuing
authority's own channels.

> Work in progress: the fetcher, the map and publishing are being built in
> Sprint 1 (Jira epic "CAP alert map").

## Layout

| Path | What it is |
| --- | --- |
| `cap_alerts/` | Alert fetcher (Python) |
| `site/` | The static map page |
| `tests/` | All tests, including the checks of the agent pipeline |
| `run-tests.sh` | The test command used by people, agents and CI |
| `.github/workflows/` | CI (`tests`) and the agent workflows (developer, reviewer, QA, DevOps, Jira sync, owner approval) |
| `.claude/`, `CLAUDE.md`, `docs/agents/` | Agent definitions, skills and rules |

## Run the tests

```sh
pip install -r requirements-dev.txt   # first run only, Python 3.12
./run-tests.sh
```

## Branches

- `develop` is staging. Every change reaches it through a pull request that
  passes `tests`, review and QA.
- `master` is production. Only the owner merges release pull requests from
  `develop` into `master`.

## History

This repository started as a fork of
[Significant-Gravitas/AutoGPT](https://github.com/Significant-Gravitas/AutoGPT)
used to build an agent pipeline. The AutoGPT code was removed in the CAP alert
map sprint; it remains in the git history and in tag `archive/upstream-2023-10`.

## Licence

MIT, see [LICENSE](LICENSE).
