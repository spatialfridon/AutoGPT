# Deployment: how the CAP alert map is built, published and rolled back

## Pieces

| Piece | Where |
| --- | --- |
| Fetcher | `cap_alerts/` (`python -m cap_alerts.fetch`) |
| Page | `site/` |
| Build script | `scripts/build-site.sh` (copies `site/`, runs the fetcher into `data/`) |
| Workflow | `.github/workflows/pages.yml` |
| Hosting | GitHub Pages, source "GitHub Actions", environment `github-pages` |
| Public address | https://spatialfridon.github.io/AutoGPT/ |

## Build

The `pages` workflow job `build-site`:

1. checks out the code and installs `requirements.txt` (Python 3.12);
2. runs `scripts/build-site.sh _site`, which copies the page, adds the commit id
   to every local `.css` and `.js` link (`scripts/stamp-assets.py`, for example
   `app.js?v=6934631`) and fetches all official feeds into
   `_site/data/alerts.geojson`, `areas.geojson`, `regions.json` and `status.json`
   (a failing feed never stops the build; it is listed in `status.json`).
   GitHub Pages lets browsers cache files for 10 minutes; the version in the
   links makes sure a new page never runs with an old cached script or style;
3. runs `scripts/data-report.py _site/data`, which writes the alert, country
   and feed counts, failed feeds, feeds with unreadable alert files and a
   10-alert QA sample to the run summary;
4. uploads `_site` as the Pages artifact.

## Staging (pull requests)

Every pull request into `develop` or `master` runs `tests` (`./run-tests.sh`)
and `build-site`. Nothing is published from a pull request. Merging into
`develop` also needs review, QA and, for pipeline files, the owner's
`owner-approved` label. `develop` is staging; `master` is production.

## Publish (production)

The `deploy` job runs only on `master`:

- on every push to `master` (a release merge),
- every 30 minutes (cron `7,37 * * * *`), to refresh the alerts,
- on demand: Actions → pages → Run workflow (branch `master`).

It deploys the artifact with `actions/deploy-pages`. GitHub may delay or skip
scheduled runs when it is busy; the page header always shows the time of the
last update.

One-time setup (owner): Settings → Pages → Build and deployment → Source:
**GitHub Actions**.

## Roll back

- **Bad code on master:** open a pull request that reverts the release merge
  (`git revert -m 1 <merge sha>`), merge it into `master`; the push triggers a
  new deploy of the previous version.
- **Fast rollback without a code change:** Actions → pages → pick the last good
  run on `master` → Re-run all jobs. It rebuilds that commit with fresh data.
- **Stop publishing:** Actions → pages → ⋯ → Disable workflow (the last page
  stays online), or Settings → Pages → Unpublish site.

## Check after a deploy

1. Open https://spatialfridon.github.io/AutoGPT/ ; the header shows alerts,
   countries and an update time less than an hour old.
2. Open https://spatialfridon.github.io/AutoGPT/data/status.json and look at
   `feeds_failed` and the `failed` list.
3. Click one alert and open its "Official alert" link.
4. View the page source: the `.css` and `.js` links end in `?v=` and the short
   commit id of the release.
