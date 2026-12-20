# Phase 2: Layers and new hazard sources

Epic AGPT-43. Rules for every phase: [00-rules.md](00-rules.md). Story text is
the owner's, unchanged; each story adds one machine check. Jira stories for this
phase are drafts (label `draft`) until the phase starts.

## 2.1 Layer panel

Jira draft: AGPT-51

- Groups, each layer switchable:
  1. Official alerts: CAP alerts from national authorities
  2. Automatic alerts: GDACS
  3. Forecast signals: unofficial
  4. People: population, people in need, food insecurity now, food security
     outlook
  5. Displacement
  6. Health and disasters
  7. Response: operational presence
- Default: official alerts on, everything else off. Remember the user's choices
  in the browser.

**Machine check:** a Playwright test on the fixture site asserts: on first load
only the "Official alerts" switch is on; after switching every layer off, the
map has no rendered features from any capF source
(`map.queryRenderedFeatures()` returns none with a `capf-` layer id) and no list
item remains; after a reload the switches keep the last state
(`localStorage` key `capf.layers`).

## 2.2 Styling for official and unofficial

Jira draft: AGPT-52

- Official alerts: solid fill, solid border, severity colours. Only official
  alerts use the severity colours.
- Automatic alerts: a distinct icon per hazard type and a solid outline,
  labelled "Automatic, not reviewed by experts".
- Forecast signals: dashed outline and striped fill in a different colour
  family, labelled "Unofficial forecast signal".
- The difference must be clear without reading the legend and must not depend
  on colour alone.

**Machine check:** `pytest tests/test_layer_styles.py`, which reads the MapLibre
style layers built by `site/app.js` (exported as `capfLayerStyles` in a fixture
run) and asserts: severity colour tokens appear only in `capf-official-*`
layers; `capf-gdacs-*` layers have an icon per hazard type (EQ, TC, FL, VO, DR,
WF); `capf-signal-*` layers have `line-dasharray` and a fill pattern; and the
labels "Automatic, not reviewed by experts" and "Unofficial forecast signal"
appear in `site/`.

## 2.3 GDACS layer

Jira draft: AGPT-53

- Events from the last 24 hours and events still active: earthquakes, tropical
  cyclones, floods, volcanoes, droughts, wildfires.
- Keep the request rate low and follow their terms. Link each event to its GDACS
  page.

**Machine check:**

```sh
jq -e 'all(.features[]; (.properties.eventtype | IN("EQ","TC","FL","VO","DR","WF"))
  and (.properties.url | startswith("https://www.gdacs.org/")))' _site/data/gdacs.geojson \
&& jq -e '.gdacs.requests <= 3' _site/data/status.json
```

## 2.4 Forecast signals for countries with no official feed

Jira draft: AGPT-54

- Source: MET Norway Locationforecast. Send a proper User-Agent with my email as
  contact, cache responses, respect their traffic rules, show attribution.
- Only for countries with no official CAP feed. Sample the capital and the
  largest cities, not a full grid.
- Flag simple thresholds for the next 48 hours: very heavy rain, very strong
  wind, extreme heat, extreme cold. Thresholds live in a config file and are
  documented.
- Off by default. Never worded or styled as an alert.

**Machine check:**

```sh
jq -e --slurpfile st _site/data/status.json \
  'all(.features[]; .properties.country_code as $c
     | $st[0].country_status[$c] == "no_feed")
   and all(.features[]; .properties.kind == "forecast_signal")' \
  _site/data/signals.geojson \
&& test -f config/signal-thresholds.yml \
&& ! grep -rniE "\balert\b|\bwarning\b" site/signals*.js
```

(The owner's email in the User-Agent comes from a repository variable, not from
this file or the code.)

## Phase 2 release

Jira draft: AGPT-55

**Machine check:** the checks above, the checks in [00-rules.md](00-rules.md),
and `./run-tests.sh` pass on the release commit.
