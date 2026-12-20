# Dashboard plan: vulnerable people under a hazard warning today

Status: plan only, nothing built. Written 2026-12-20 at the end of Sprint 3
"Sources", from the data that actually arrived that night. Rules for every
phase still apply: [00-rules.md](00-rules.md). This plan feeds Phase 4
([phase-4.md](phase-4.md)) and replaces its guesses with measured numbers.

## The question

"How many vulnerable people are under a hazard warning today?"

- **Hazard warning**: an official CAP alert (Severe or Extreme) whose area
  matches a region, or, as a separate and clearly labelled count, a GDACS
  Orange or Red event inside a region. GDACS is automatic and not an official
  warning, so the two numbers are never added together.
- **Vulnerable people**, per region, each figure with its own source and date:
  - people in need (HDX HAPI, humanitarian needs, intersectoral);
  - people in IPC phase 3 or worse (HDX HAPI, food security, current);
  - newly displaced people in the last 180 days (IDMC, preliminary);
  - total population, shown only as context, never as "vulnerable".

## What arrived (one-night snapshot, measured 2026-12-20, about 22:00 UTC)

| Data | Records | Join to regions | Note |
| --- | --- | --- | --- |
| CAP alerts | 2,125 alerts, 52 countries | 46 regions shaded (11 Severe, 35 Moderate) | Mostly Portugal, Australia, Croatia, Bosnia, France, Italy, Greece, Slovakia, Belgium |
| HDX HAPI people data | 81 countries, 1,184 region ids | 72% of HAPI areas joined | Population 1,055 areas, people in need 106, IPC 445 |
| GDACS events | 267 (248 wildfires, 10 floods, 8 earthquakes, 1 drought) | 97% | 265 Green, 2 Orange, 0 Red |
| IDMC displacement | 3,445 events in 180 days, 79 countries (2,250 disaster, 1,195 conflict) | 94% | Weekly, preliminary estimates; a full run took about 35 minutes from a test machine |

### The overlap is the finding

- Official CAP alerts today fall almost entirely in countries that have no
  humanitarian people data. Of the 46 alerted regions, only 2 (Slovakia,
  Banská Bystrica and Žilina) have any HAPI figure, and that figure is
  population, not need.
- Countries with people in need and IPC data (Sahel, Horn of Africa,
  Afghanistan, Myanmar and others) mostly publish no CAP feed that we can read,
  or publish country-wide alerts that do not match a region.
- GDACS overlaps much better: 110 of 267 events fall in 34 regions with people
  data (population 117.7 million, people in need 0.41 million, IPC 3+
  15.8 million). But 108 of those 110 are Green, and almost all are wildfire
  hot spots. Only 2 Orange events land in such regions (an earthquake in
  Van, Türkiye, and a drought in Vietnam).
- IDMC displacement events fall in none of the 46 CAP-alerted regions, and in
  the two GDACS Orange regions only 3 events (705 people) appear.

So a headline built from official alerts alone would read "0 people in need
under a severe warning" on most days. That is true, and it is the honest
result, but it hides the real picture.

## Proposed dashboard (next sprint)

One static page, `site/today.html`, built from one file,
`data/situation.json`, at every Pages build. No new sources.

1. **Headline, official only.** "N people in need are under a Severe or
   Extreme official warning today, across M countries." When N is 0, the
   sentence says so and names the countries with official warnings instead.
2. **Second line, GDACS.** "GDACS also reports K Orange or Red events in
   regions where X people are in need." Always labelled "automatic, not an
   official warning".
3. **Hotspot cards.** One card per region where a warning meets need, IPC 3+
   or recent displacement. Each card shows the hazard, the warning's issuer and
   link, each people figure with its source and date, and "no data" where a
   figure is missing. Ranked by people in need, then IPC 3+, then displaced.
4. **Coverage strip.** For transparency: how many countries have CAP feeds,
   how many have people data, and how many have both. Today "both" is a short
   list, and the page should say that plainly.
5. **Data dates.** Every number links to `data/status.json` and shows how old
   it is. HAPI figures can be a year old; this must be visible.

## Rules for counting

- Count a region once even if several alerts or events cover it.
- Use the newest period per region and figure; never add periods together.
- Never add population to people in need, and never add GDACS to official.
- Country-wide alerts (no region match) are listed by country, not counted
  against regional people figures, to avoid counting a whole country.
- Skip any dataset whose licence does not allow public display (already done
  for four HAPI population datasets).

## Gaps to close before building

| Gap | Effect today | Proposed fix |
| --- | --- | --- |
| Few CAP feeds in humanitarian countries | Official headline is near 0 | Keep the GDACS line; add more feeds when sources publish them |
| Country-wide CAP alerts | Not counted against regions | Count them in a separate "country-level" line |
| HAPI people in need only in 106 areas | Many hotspots show "no data" | Show "no data"; do not estimate |
| GDACS wildfires are mostly Green | Noise in the second line | Count Orange and Red only; list Green as a number |
| FEWS NET deferred (API limit) | No food-security outlook | Revisit when the API allows paging |
| IDMC run time | The weekly job stops after 25 minutes; a full run took about 35 minutes from a test machine, so some countries may be missing in a week | Spread the countries over two weekly runs, or keep last week's file for countries not fetched |
| Pages build time | Extra join step | The join runs on files already in the build; expect a few seconds |

## Machine checks (for the build tickets)

- `situation.json` headline total equals the sum of its official cards.
- No region id appears twice in the cards.
- Every card figure has `source` and `data_date`.
- Every GDACS card carries `source_type: "automatic"`; every official card
  carries `source_type: "official"`.

## Suggested tickets (to estimate at sprint planning)

1. Build `situation.json` from alerts, GDACS, HAPI and IDMC (developer, 5).
2. Today page with headline, cards and coverage strip (developer + design, 5).
3. Data dates and source links on every number (developer, 2).
4. QA with a fixed sample day, including a day where the official total is 0
   (qa, 3).
