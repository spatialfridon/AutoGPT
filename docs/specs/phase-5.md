# Phase 5: More themes

Epic AGPT-43. Rules for every phase: [00-rules.md](00-rules.md). Story text is
the owner's, unchanged; each story adds one machine check. Jira stories for this
phase are drafts (label `draft`) until the phase starts.

## 5.1 Food security outlook, from FEWS NET

Jira draft: AGPT-66

- API base: https://fdw.fews.net/api. Start with public data, no login.
- Use ipcphase in GeoJSON for three scenarios: current situation (CS), near-term
  projection (ML1), medium-term projection (ML2).
- Use ipcpopulationsize for the number of food-insecure people in Phase 3 and
  above.
- Layer with a three-way switch: now, next 3 months, 4 to 6 months.
- Read the data usage policy of each series first. If it does not allow public
  display, stop and tell me.
- Where both FEWS NET and HDX have food security data for a place, show one and
  name it. Document the rule.
- A card may add one outlook line: "Projected to worsen to Phase 4 (Emergency)
  in the next 3 months (FEWS NET)."

**Machine check:**

```sh
for s in CS ML1 ML2; do test -s "_site/data/fewsnet-$s.geojson" || exit 1; done \
&& jq -e 'all(.series[]; .usage_policy_checked == true and .public_display == true)' \
     _site/data/fewsnet-meta.json \
&& jq -e '[.regions[] | select(.food_security_sources | length > 1)] | length == 0' \
     _site/data/regions.json
```

## 5.2 Displacement, from IDMC

Jira draft: AGPT-67

- Displacement events of the last 180 days, with location, figure and cause:
  disaster, conflict and violence, or development.
- First check what HDX Signals already publishes on displacement. If its signal
  can be reused under its terms, prefer it over building our own.
- Label every figure "preliminary estimate". Default view: the last 30 days.
- A card may add one line: "About 12,000 people were displaced here in the last
  30 days (preliminary, IDMC)."

**Machine check:**

```sh
jq -e 'all(.features[];
    (.properties.cause | IN("disaster","conflict_violence","development"))
    and ((now - (.properties.date | strptime("%Y-%m-%d") | mktime)) <= 180*86400)
    and .properties.label == "preliminary estimate")' \
  _site/data/displacement.geojson
```

## 5.3 Ongoing disasters and epidemics, from ReliefWeb

Jira draft: AGPT-68 (on hold: the ReliefWeb terms allow only personal,
non-commercial use without redistribution; owner decides before this phase, see
[data-sources.md](../research/data-sources.md))

- Disasters with status alert or ongoing, by type, at country level, with the
  GLIDE number and a link to the ReliefWeb page.
- Epidemics from this list form the health layer for now. Use neutral styling
  and calm wording: state what is reported and link to the source.

**Machine check:**

```sh
jq -e 'all(.disasters[]; (.status | IN("alert","ongoing")) and .glide
  and (.url | startswith("https://reliefweb.int/disaster/")))' _site/data/disasters.json
```

plus `pytest tests/test_layer_styles.py::test_health_layer_neutral`: the health
layer uses no severity colour token.

## 5.4 Displaced people, operational presence and rainfall, from HDX

Jira draft: AGPT-69

- Displaced people per region and organisations present per region, from HAPI.
- Rainfall anomaly per region from the WFP rainfall indicators, as a slow-hazard
  layer.

**Machine check:**

```sh
for f in _site/data/people/*.json; do
  jq -e 'all(.regions[] | select(.displaced or .org_presence or .rainfall_anomaly_pct);
    .pcode and .source and .reference_period)' "$f" || exit 1
done
```

## 5.5 Air quality, from OpenAQ (only if capacity allows)

Jira draft: AGPT-70

- Latest measurements where stations exist. Follow the rate limits. Attribute
  both the original provider and OpenAQ.

**Machine check:**

```sh
jq -e 'all(.features[]; .properties.provider and .properties.attribution
  and (.properties.attribution | test("OpenAQ")))' _site/data/airquality.geojson \
&& jq -e '.openaq.requests <= .openaq.rate_limit' _site/data/status.json
```

## Not in this work

- WHO Disease Outbreak News. Its API returns report text, which would need
  parsing. Revisit later.

## Phase 5 release

Jira draft: AGPT-71

**Machine check:** the checks above, the checks in [00-rules.md](00-rules.md),
and `./run-tests.sh` pass on the release commit.
