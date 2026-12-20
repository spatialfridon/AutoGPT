# Phase 3: Who lives there

Epic AGPT-43. Rules for every phase: [00-rules.md](00-rules.md). Story text is
the owner's, unchanged; each story adds one machine check. Jira stories for this
phase are drafts (label `draft`) until the phase starts.

## 3.1 HDX connection

Jira draft: AGPT-56

- Use the HDX Humanitarian API (HAPI) with the app identifier. If it should be
  kept private, store it as a GitHub secret.
- A scheduled job refreshes the data weekly and writes small static files per
  country.
- Join everything to our regions by P-code.

**Machine check:**

```sh
grep -q "cron:" .github/workflows/people-data.yml \
&& for f in _site/data/people/*.json; do
     test "$(stat -c%s "$f")" -lt 500000 || exit 1
     jq -e 'all(.regions[]; (.pcode | test("^[A-Z]{2,3}[0-9]+$")) and .source and .reference_period)' "$f" || exit 1
   done \
&& ! grep -rq "HAPI_APP_IDENTIFIER\|app_identifier=" _site
```

## 3.2 Population exposed

Jira draft: AGPT-57

- For every region with an active alert, the number of people living there, from
  baseline population.
- In the place panel: "About 1.2 million people live in this region", with
  source and year.

**Machine check:** `pytest tests/test_people_text.py::test_population_line`, which
renders the place panel text for fixture regions and asserts it matches
`^About [0-9.,]+( thousand| million)? people live in this region$` with a source
and a four-digit year next to it, and that a region without population data gets
no line.

## 3.3 People in need

Jira draft: AGPT-58

- A layer shading regions by people in need.
- In the place panel when data exists: people in need, with the sector
  breakdown if available.

**Machine check:** `pytest tests/test_people_text.py::test_people_in_need`, which
asserts the layer's fill uses the people-in-need scale (not the severity
tokens), the panel shows the sector breakdown when the fixture has sectors, and
shows nothing for a fixture region without needs data.

## 3.4 Food insecurity now

Jira draft: AGPT-59

- From HAPI food security data: for each region, the number of people in each
  IPC phase, where published.
- A layer shading regions by phase.
- In the place panel: people in Phase 3 (Crisis), Phase 4 (Emergency) and Phase
  5 (Catastrophe).

**Machine check:**

```sh
for f in _site/data/people/*.json; do
  jq -e 'all(.regions[] | select(.ipc); (.ipc.basis | IN("people_per_phase","area_classification")) and .ipc.analysis_period)' "$f" || exit 1
done
```

plus `pytest tests/test_people_text.py::test_ipc_phase_names`: phase names are
written "Phase 3 (Crisis)", "Phase 4 (Emergency)", "Phase 5 (Catastrophe)".

## 3.5 Rule for missing data

- Where a country has no such data, show nothing. Do not estimate or fill gaps.

**Machine check:** `pytest tests/test_people_data.py::test_no_gap_filling`: a
fixture country with no HAPI rows produces no file in `data/people/`, and no
region in any file has a figure whose `source` is empty or `estimated_by_capf`.

## Phase 3 release

Jira draft: AGPT-60

**Machine check:** the checks above, the checks in [00-rules.md](00-rules.md),
and `./run-tests.sh` pass on the release commit.
