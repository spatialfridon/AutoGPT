# Phase 4: The situation window

Epic AGPT-43. Rules for every phase: [00-rules.md](00-rules.md). Story text is
the owner's, unchanged; each story adds one machine check. Jira stories for this
phase are drafts (label `draft`) until the phase starts.

## 4.1 Headline

Jira draft: AGPT-61

- One sentence at the top: "About 2.4 million people in need are under a severe
  weather warning, across 9 countries."
- Counts severe and extreme official alerts only.

**Machine check:**

```sh
jq -e '.headline.total == ([.cards_all[] | .region_total] | add)
  and ([.cards_all[] | .region_id] | length == (unique | length))
  and all(.cards_all[]; .severity | IN("Severe","Extreme"))
  and all(.cards_all[]; .source_type == "official")' \
  _site/data/situation.json
```

## 4.2 Situation cards

Jira draft: AGPT-62

- A short ranked list of hotspots: places where a severe or extreme official
  alert coincides with high need or acute food insecurity.
- Each card shows: severity and hazard, the place and country, one large number,
  one bar showing that number as a share of the region's total, the warning's
  expiry in the visitor's local time, and the year or period of the people data.
- Two buttons per card: "View on map" and "Share".
- Show the top five by default, with a way to see more.
- Document the ranking rule in plain words on the About page. Keep it simple and
  explainable.

**Machine check:** a Playwright test on the fixture site asserts 5 cards are
visible, "Show more" reveals the rest, each card has the buttons "View on map"
and "Share", a bar with `aria-valuenow` between 0 and 100, an expiry time
rendered in the browser's time zone (test runs with two time zones), and a data
year or period; and `grep -q "How the hotspots are ranked" site/about.html`.

## 4.3 Combined sentences: hazard plus food insecurity

Jira draft: AGPT-62

This is a key feature. A card states the hazard and the food security phase
together. Use these templates, chosen by what the data supports:

a) When we have the number of people per phase for the region:
   "About 5,000 people in IPC Phase 4 (Emergency) are under a severe rain
   warning in [region], [country]."
   When several phases apply, lead with the highest and add one line: "A
   further 18,000 are in Phase 3 (Crisis)."

b) When we know only the area's classification, not the people per phase:
   "About 5,000 people live in an area classified IPC Phase 4 (Emergency) that
   is under a severe rain warning."
   Never write "people in IPC Phase 4" in this case. The area's phase does not
   mean every person there is in that phase.

c) When there is needs data but no food security data:
   "About 10,000 people in need are under a severe rain warning in Sana'a
   Governorate, Yemen."

- Always write the phase name with its number on first use: Phase 3 (Crisis),
  Phase 4 (Emergency), Phase 5 (Catastrophe).
- Add a second headline line when data allows: "Of these, about 310,000 are in
  IPC Phase 4 or worse."
- When an alert covers only part of a region, do not scale the figure down by
  guesswork. Use the wording "live in a region where a severe rain warning is in
  force" and show the region's figure.

**Machine check:** `pytest tests/test_card_templates.py`, with one fixture per
case: per-phase people gives template (a) and the "A further" line; area
classification only gives template (b) and its text never matches
`people in IPC Phase`; needs only gives template (c); partial coverage gives
"live in a region where a severe rain warning is in force"; and every first
phase mention matches `Phase [345] \((Crisis|Emergency|Catastrophe)\)`.

## 4.4 Placement

Jira draft: AGPT-63

- A panel beside the map on desktop, and a sheet on a phone.
- Also a separate "Today" page with its own address, showing the headline and
  the cards, so it can be linked directly.

**Machine check:** `test -f _site/today.html` and a Playwright test: at
1280x800 the situation panel sits beside the map (no overlap with the map
canvas's centre), at 390x844 it is a bottom sheet, and `today.html#card-<id>`
scrolls to that card.

## 4.5 Share

Jira draft: AGPT-64

- "Share" gives a link to the card on the Today page and a downloadable image of
  the card with the capF logo, the source line and the date and time.
- The image must carry the line: "Not an official warning. Figures are
  estimates."

**Machine check:** a Playwright test clicks "Share" on a fixture card, asserts
the link is `.../today.html#card-<id>`, saves the PNG, and checks with OCR
(`pytesseract`) that the image contains "Not an official warning. Figures are
estimates.", "capF" and the source line.

## 4.6 How the numbers are built

- Sentences are filled in from the data by fixed templates. No AI-written text.
- Count each region once, even when several alerts cover it. Use its most
  severe alert.
- Round every figure and write "about". Never show false precision.
- Never add figures from different sources into one number.
- If the people data is older than two years, or the food security analysis
  period has ended, say so on the card or leave the card out.

**Machine check:** `pytest tests/test_situation_numbers.py`: a region under
three alerts is counted once with its most severe alert; every figure in
`situation.json` text has at most two significant digits and is preceded by
"About" or "about"; a fixture mixing two sources for one figure is rejected; a
fixture with 2023 population data or an ended IPC period is flagged or dropped.

## Phase 4 release

Jira draft: AGPT-65

**Machine check:** the checks above, the checks in [00-rules.md](00-rules.md),
and `./run-tests.sh` pass on the release commit.
