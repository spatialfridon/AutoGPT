# Deployment: how the CAP alert map is built, published and rolled back

## Pieces

| Piece | Where |
| --- | --- |
| Fetcher | `cap_alerts/` (`python -m cap_alerts.fetch`) |
| Page | `site/` |
| Build script | `scripts/build-site.sh` (copies `site/`, runs the fetcher into `data/`) |
| Workflow | `.github/workflows/pages.yml` (and `pages-preview.yml` for previews) |
| Weekly people data | `.github/workflows/people-data.yml` (artifact `people-data`) |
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

Size of the data files (measured on the live site, 20 Dec 2026): alerts.geojson
10.4 MB (2,262 alerts), areas.geojson 8.9 MB (7,741 areas). About 5.7 MB of
areas.geojson is outline geometry that alerts.geojson also holds, merged per
alert. Accepted for now: GitHub Pages serves both files gzip-compressed, the
page uses each area's own outline for place selection and the alert's merged
shape for drawing, and removing either copy changes the map page. Revisit when
a sprint may change the page, for example by drawing alerts from their areas.

## Weekly people data

The `people-data` workflow runs every Monday at 04:23 UTC (and by hand:
Actions → people-data → Run workflow). Scheduled runs use the default branch (`master`).

1. `python -m cap_alerts.people --out people`: population, people in need and
   IPC food security per admin-1 region from HDX HAPI. Needs the repository
   secret `HAPI_APP_IDENTIFIER`; without it the step fails and no artifact is
   made, so the site keeps the previous one.
2. `python -m cap_alerts.idmc --out people/idmc.json`: IDMC displacement events
   of the last 180 days from HDX, one file per country, 5 s apart, stopped
   after 25 minutes or 5 failures in a row (it writes what it has).
3. `python -m cap_alerts.glide --out people/glide.json`: GLIDE disaster
   numbers of the last 90 days, one request. **Off** until ADRC replies to the
   owner's written confirmation: the step runs only when the repository
   variable `GLIDE_ENABLED` is `true` (Settings → Secrets and variables →
   Actions → Variables). While it is off, `status.json` says "no GLIDE data in
   this build". `scripts/get-people-data.sh` also deletes a `glide.json` left
   in an older artifact unless its environment has `GLIDE_ENABLED=true`, so
   no GLIDE data reaches the site from the next pages build on. The pages
   workflow does not pass that variable yet, so to switch GLIDE on, also add
   `GLIDE_ENABLED: ${{ vars.GLIDE_ENABLED }}` to the `env` of the step "Add
   the newest weekly people data" in `.github/workflows/pages.yml`.
4. Uploads the `people` folder as the artifact `people-data` (kept 90 days).

Steps 2 and 3 may fail without losing the files of step 1. Every pages build
runs `scripts/get-people-data.sh _site`, which copies the newest successful
artifact into `_site/data/people/`; `status.json` then lists `people`, `idmc`
and `glide` with their record counts, share joined and data date. GDACS is not
weekly: the pages build reads its feed once per build into
`_site/data/gdacs.geojson`.

None of these files is shown on the map yet. If a source asks us to stop, delete
its step and its status entry in one pull request; the next weekly run drops
its file.

## River flood signals

Workflow `flood-data` (`.github/workflows/flood-data.yml`) runs at 05:41 and
17:41 UTC and on demand (Actions → flood-data → Run workflow). It fills the
missing river thresholds (`python -m cap_alerts.build_flood_points`, at most
4,000 Open-Meteo calls a run), fetches the 7-day river discharge forecast
(`python -m cap_alerts.flood`) and keeps `flood_points.json`,
`flood_signals.json` and `flood_status.json` as the `flood-data` artifact (30
days). The pages build copies the newest successful artifact into `data/`
(`scripts/get-flood-data.sh`); without one, `status.json` →
`open_meteo_flood` says "no flood data in this build". No key and no secret.
Like every scheduled workflow, it runs only from the default branch.

## Staging (pull requests)

Every pull request into `develop` or `master` runs `tests` (`./run-tests.sh`)
and `build-site`. The pull request itself publishes nothing. Merging into
`develop` also needs review, QA and, for pipeline files, the owner's
`owner-approved` label. `develop` is staging; `master` is production.

## Pull request previews

Every pull request from this repository (not from forks) gets a preview of its
built site at
`https://spatialfridon.github.io/AutoGPT/preview/pr-<number>/`.

1. The pull request's `build-site` run keeps `_site` as the artifact
   `preview-site` (14 days).
2. When that run succeeds, `pages-preview.yml` (`workflow_run`) starts a
   `pages` run on `master` (`gh workflow run`).
   That run, like every master publish, builds the live site and then runs
   `scripts/add-previews.sh _site`: for each open pull request it downloads the
   newest successful `preview-site` artifact of its branch into
   `_site/preview/pr-<number>/` and marks every page with
   `scripts/mark-preview.py` (`noindex` and a banner "Preview of pull request
   #N. Not the live capF site.").
3. After the deploy, the `preview-links` job comments the preview address once
   on each pull request.

Only runs built from this repository are used (a fork pull request with the
same branch name never supplies a preview), preferring the run of the pull
request's current head. If the artifact has expired (after 14 days) or the
newest run kept none, the pull request has no preview until its next
successful build; there is no fallback to older artifacts.

A preview is replaced on the next publish after a new successful build, and
disappears at the first publish after the pull request closes. Its alert data
is fetched when the pull request was built, not refreshed every 30 minutes.

The publishing jobs never run pull request code; they only copy its built
files. **Risk, accepted by the owner when merging this set-up:** a preview's
page scripts run in visitors' browsers on the same address as the live site
(`spatialfridon.github.io`), so they could read or change what the live page
keeps in the browser (for example saved layer choices). That is why only pull
requests from this repository whose author is the owner, a member or a
collaborator (`author_association`) get a preview; fork pull requests and
other authors never do. The preview set-up works from `master`'s copy of `pages.yml`, so it
starts once this change is released to `master`: GitHub runs `workflow_run`
workflows from the default branch only.

## Publish (production)

The `deploy` job runs only on `master`:

- on every push to `master` (a release merge),
- every 30 minutes (cron `7,37 * * * *`), to refresh the alerts,
- after every successful pull request build, to update that preview,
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
