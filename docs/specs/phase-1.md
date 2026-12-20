# Phase 1: Fix and show coverage

Epic AGPT-43. Rules for every phase: [00-rules.md](00-rules.md).

The story text is the owner's, unchanged. Each story adds one machine check:
a command that passes only when the story is done. Checks run on a fresh build
(`scripts/build-site.sh _site`) unless they say otherwise. Field names in a check
that do not exist yet are part of the story: the story creates them.

Phase 1 reuses what the design work built for alert areas (AGPT-41 spec and
AGPT-42 per-area data and region matching) instead of redoing it.

## 1.1 Fix what we already have

Jira: AGPT-44

- Failed feeds: add retries, longer timeouts and tolerant XML reading. Priority:
  India (in-ndma-xx), Philippines, Viet Nam, Brazil.
- Unreadable alerts: fix the 239 from br-sedec-pt and the rest. Target: under 20
  unreadable.
- Report before and after numbers from data/status.json.

**Machine check:**

```sh
jq -e '.alerts_unreadable < 20
  and ([.sources[] | select(.source_id | IN("in-ndma-xx","ph-pagasa-en","vn-nchmf-xx","br-sedec-pt","br-inmet-pt")) | select(.ok | not)] | length == 0)' \
  _site/data/status.json
```

## 1.2 Place codes (everything later depends on this)

Jira: AGPT-45

- Keep one map feature per CAP area, not one merged shape per alert. Each
  feature carries its own area name and a shared alert id.
- Keep the area codes (geocodes) from the CAP message. They are discarded today.
- Add open first-level administrative boundaries with P-codes from the HDX
  common operational datasets wherever they exist. Use another open boundary set
  elsewhere and record which is used where.
- Match every alert area to a region: by the authority's code first, then by
  name. Store how each match was made: authority outline, code match, name
  match, or no match.
- Report the share of alerts matched, per country.

Built (Sprint 3): match values are `outline`, `code`, `name`, `none` (the
names AGPT-42 shipped; `outline` means authority outline). The map keeps the
Natural Earth shapes; HDX COD-AB P-codes are attached per region
(`cap_alerts/admin1_pcodes.json`). `boundary_set_by_country` says `cod-ab`
when at least half of a country's regions carry a P-code.

**Machine check:**

```sh
jq -e 'all(.features[]; .properties.alert_id and .properties.area_name
  and (.properties.geocodes | type == "array")
  and (.properties.match | IN("outline","code","name","none")))' \
  _site/data/areas.geojson \
&& jq -e '(.match_share_by_country | length > 0)
  and all(.boundary_set_by_country[]; IN("cod-ab","natural-earth"))' \
  _site/data/status.json
```

## 1.3 Click a place, not an alert

Jira: AGPT-46

- A click selects the region. The panel title is the place, for example "Kyiv
  oblast, Ukraine".
- List every alert active for that place, most severe first. Selecting one shows
  its detail for this place only.
- One quiet line: "Also affects 15 other areas", collapsed by default, which
  highlights them on the map when opened.
- Side panel on desktop, bottom sheet on a phone. It must not cover the selected
  region.

**Machine check:** a Playwright test (`tests/e2e/test_place_panel.py`, run on a
fixture site) clicks a fixture region with three alerts at 1280x800 and 390x844
and asserts: the panel title equals "<region>, <country>"; the alert list has 3
items in severity order Extreme > Severe > Moderate > Minor; the "Also affects"
line is collapsed (`aria-expanded="false"`); the panel's bounding box does not
overlap the selected region's bounding box on screen.

## 1.4 Region shading in place of numbered circles

Jira: AGPT-47

- Shade each region by its most severe active alert. Show a small count when a
  region has more than one.
- When an alert cannot be matched to a region, shade the whole country with a
  lighter striped fill and one count badge.
- A region shaded from our own matching gets a dashed border, to show it is an
  approximation.
- At world zoom, one colour per country by highest severity. Zooming in reveals
  regions.
- No glow, blur or gradient heat effects.

**Machine check:**

```sh
! grep -nE "heatmap|circle-blur|shadowBlur|line-blur|radial-gradient|[^-]linear-gradient" \
    site/app.js site/style.css \
&& jq -e 'all(.regions[]; .severity and (.alert_count >= 1))' _site/data/regions.json
```

plus a Playwright test on the fixture site: at world zoom every country has one
fill colour; a fixture unmatched alert gives its country the striped pattern and
exactly one badge; a name-matched region has a dashed outline.

## 1.5 Show coverage honestly

Jira: AGPT-48

- Shade every country by status: active alerts, monitored with no active alerts,
  feed failing, no official feed.
- Add the four statuses to the legend and the counts to the header.

**Machine check:**

```sh
jq -e '(.country_status | length > 150)
  and all(.country_status[]; IN("active","monitored","failing","no_feed"))
  and ((.country_status | to_entries | map(.value) | unique | length) >= 3)' \
  _site/data/status.json
```

## 1.6 List the real gaps

Jira: AGPT-49

- Produce docs/research/coverage-gaps.md: every country with no official CAP
  feed in our source list.
- For each, search for an official feed we are missing: national met service,
  disaster agency, the WMO register. Add any you find to a supplementary source
  list, marked with where it came from.

**Machine check:** `pytest tests/test_coverage_gaps.py`, which asserts that every
country with status `no_feed` in a fixture status file has a row in
`docs/research/coverage-gaps.md`, and that every entry in the supplementary
source list has a non-empty `found_via` and `url`.

## Phase 1 release

Jira: AGPT-50 (data sources and terms, QA, docs, release)

**Machine check:** the checks above, the checks in
[00-rules.md](00-rules.md), and `./run-tests.sh` all pass on the release commit.
