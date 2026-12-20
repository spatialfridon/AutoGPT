# Design spec: capF map page

Tickets: AGPT-36 (design system), AGPT-37 (brand), AGPT-38 (this spec and the
mock-ups), AGPT-39 (subscribe button), AGPT-40 (trust and About page). Built in
AGPT-35. System: [system.md](system.md). Brand: [brand.md](brand.md).
Developer handoff: [handoff.md](handoff.md). Mock-ups and screenshots:
[mockups/](mockups/README.md).

## Goal

A public web map of official CAP alerts from the last 24 hours, worldwide, that
looks like a professional product someone would trust in an emergency, and that
a first-time visitor understands without instructions. Calm and serious: this is
safety information, not a marketing page.

Within three seconds a visitor sees:

1. **What this is**: the capF logo and "Official alerts worldwide · last 24 hours".
2. **How many alerts are active**: "1,284 active alerts · 46 countries".
3. **How fresh the data is**: "Updated 12 min ago" (clock icon in the good
   colour), or "Data is 3 h old" in the warning colour with its icon.

## The map is the page

The map fills the screen. Everything else floats on top of it on dark cards.
The first screen holds only three things besides the map's own controls: the
map, a compact filter control (severity, hazard type, country) and a place
search. The brand card, the "Get alerts for my city" button, the legend and the
trust line are small and quiet so they do not compete with the alerts.

### Desktop (768 px and wider), mock-up `capf-map.html?view=main`

```
+------------------------------------------------------------------------------------+
| [capF] Official alerts worldwide · last 24 h   [ Search a place      (o)]  [Get alerts for my city] [About and sources] |
| 1,284 active alerts  46 countries                                                   |
| (clock) Updated 12 min ago                                                         |
| [Severity: All v][Hazard: All v][Country: All v]                                    |
|                                                                                     |
|                         MAP (dark, English labels)                         [ + ]    |
|                                                                            [ - ]    |
| +-----------+                                                              [locate] |
| | Legend    |        (Mock-up ribbon only in mock-ups)                     [legend] |
| +-----------+   capF shows official alerts ... not an official warning service. About |
+------------------------------------------------------------------------------------+
```

- Brand card: top-left. Filter bar: under it. Search: top centre, 26 rem wide.
  Actions: top-right ("Get alerts for my city", "About and sources").
- Map controls bottom-right: zoom in, zoom out, then locate me and places in view.
- Legend bottom-left, open by default. Its head is one button ("Legend" with a
  chevron) that minimizes it to that head bar and opens it again. It never
  disappears completely; the choice is kept for the visit.
- Trust line bottom centre, one line, small.
- Detail panel and "Coming soon" panel: right side, under the top bar,
  400 px (`--detail-width`). Filters panel: left, under the filter bar
  (the legend hides while it is open).

### Phone (below 768 px), mock-up at 390 × 844

```
+------------------------------+
| [capF]                       |  brand card: logo, figures, freshness,
| 1,284 active alerts 46 ctry  |  trust line (small)
| Updated 12 min ago           |
| capF shows official alerts…  |
+------------------------------+
| [ Search a place        (o)] |
|                              |
|            MAP               |
|                     [locate] |
|                     [legend] |
| [Filters (2)] [Get alerts for my city] |
+------------------------------+
```

- No zoom buttons (pinch). Legend minimized by default to its head bar;
  one tap opens it.
- Filters, alert details and "Coming soon" slide up from the bottom as sheets,
  at most 58 % of the screen high, with a grab handle. The map stays visible
  above them, and the selected alert area is moved into that visible part.
- Map attribution moves above the bottom buttons so it is never covered.

## Basemap

Water is recoloured to `--map-water` (#262a31) after the style loads: a
little lighter than land, so coasts and small islands stand out on the dark
map, while alert colours stay the brightest things on it.

**Choice: OpenFreeMap, style "dark"** (`https://tiles.openfreemap.org/styles/dark`),
drawn with MapLibre GL JS (BSD-3-Clause, vendored in `site/vendor/maplibre/`).

- English labels: the page rewrites every place label to
  `coalesce(name:en, name_en, name:latin, name)`. Where OpenStreetMap has an
  English name (all countries, most cities and regions) the label is English;
  elsewhere it falls back to the Latin-script name. No free option has English
  names for every small place, because they come from OpenStreetMap volunteers.
- Licence and limits: free, no API key, no registration, no stated request
  limit; no warranty and no uptime guarantee ([terms](https://openfreemap.org/tos/)).
  Attribution: OpenFreeMap, © OpenMapTiles, data © OpenStreetMap contributors
  (shown by the map).
- Fallback: if the style cannot load, the page switches to the standard
  OpenStreetMap raster tiles, inverted and desaturated to stay dark. Labels are
  then in the local language.
- Rejected: CARTO Dark Matter now needs a CARTO API key
  ([basemap terms](https://www.carto.com/legal/basemap-terms/)); our rule is no keys.
- To do better (guaranteed service, support): **Stadia Maps Starter, US$20 per
  month** (1,000,000 credits, commercial use, dark "Alidade Smooth Dark" style),
  [pricing](https://stadiamaps.com/pricing/). MapTiler Flex is US$30 per month
  but includes only 25,000 map loads, too few if an emergency brings traffic.
  Not needed now; that would be your decision because it costs money.

## Alert areas: places, not alerts

Owner's brief of 20 Dec 2026 (Jira AGPT-41). Mock-ups:
`docs/design/mockups/areas.html?view=…`, screenshots
`docs/design/mockups/screenshots/{phone,desktop}-areas-*.png`. The data it
needs is in [handoff.md](handoff.md#data-requirements-for-alert-areas).

### How an area gets on the map

Every CAP area (`<area>`) is its own map feature with its own name and the id
of the alert it belongs to. It is placed in one of four ways, and the map says
which:

| How it was placed | Drawn as | Legend text |
| --- | --- | --- |
| **Outline**: the authority gave a polygon or circle | Severity fill, **solid** border, weight by severity (Extreme 3 px … Unknown 1 px) | "Area drawn by the issuing authority" |
| **Code match**: a geocode matched a first-level region | The region, severity fill, **dashed** 1.25 px border | "Region matched by capF. From the place names or codes in the alert. Borders are approximate." |
| **Name match**: the area name matched a region | Same as code match (dashed) | (same) |
| **No match** | The whole country, **striped** fill in the severity colour, plus one count badge with a map-pin icon | "Somewhere in this country. The alert does not say exactly where." |

Matched regions are dashed because our matching is an approximation; the
detail panel says how the match was made in plain words.

### Region shading (replaces the numbered country circles)

- Each region is shaded by its **most severe** active alert, in the same
  severity colours as everywhere else. Flat fill only (`--map-region-fill-opacity`
  0.34): **no glow, blur, heat gradient or density map**, because they suggest
  a precision we do not have.
- When a region has more than one alert, a small **neutral count chip**
  (`.count-chip`: surface colour, light text, grey border) sits at the region's
  label point. Colour means severity only; the count is never coloured.
- A country with alerts that cannot be placed gets the striped fill
  (`--map-stripe-opacity` 0.5, stripes every `--map-stripe-gap` 6 px) under any
  matched regions, and one count chip with a map-pin icon at its centre.
- Overlaps: the most severe area is drawn on top.
- Count chips must not overlap each other or hide a region: build them as a
  map symbol layer with collision detection (the mock-up uses HTML markers for
  speed); when two collide, the one for the less severe place is hidden.

### Zoom levels

| Zoom | What is drawn |
| --- | --- |
| below 3.5 (`--map-zoom-regions`) | **World view**: one flat fill per country in the colour of its most severe alert (`--map-country-fill-opacity` 0.42), a 1 px border in the same colour, and a count chip when the country has more than one alert. Clicking a country zooms to it. |
| 3.5 and closer | **Regions**: authority outlines, matched regions (dashed), striped countries, per-region count chips. Country fills are hidden. |

The legend ends with: "Zoomed out, each country shows its most severe alert.
Zoom in to see regions."

### A click selects a place

The visitor clicked one place and wants to know about that place.

At world zoom a country is one flat fill, so one click on it opens the whole
country: the place panel titled with the country, listing every alert in it
("507 active alerts, most severe first"), each row with the area its authority
names, and the map zooms to the country beside the panel. Zoomed in, a click
selects the region, outline or striped country under the pointer.

1. **Place panel**: the side panel (desktop, right, 380 px) or bottom sheet
   (phone, up to 58 % of the height). No floating popup. Its title is the place:
   **"Kyiv oblast, Ukraine"** (for an outline: the CAP area name and country; for
   a striped country: the country).
2. **Several alerts** (usually one to three): "3 active alerts, most severe
   first", then one row per alert: severity badge (colour, icon, word),
   hazard, "Until Sun 17:00 (in 17 h)". A striped country's rows also show the
   area the authority names ("Tatra mountains above 1,500 m"). Under the rows: a
   link per issuing authority, "Official alerts: <authority>", and the match note.
3. **One alert**: the panel opens straight on that alert.
4. **Alert for this place**: place title, "Alert 1 of 3", badge and hazard,
   headline, match note ("Matched by capF from the region code in the alert.
   The border is approximate."), Issued / Expires in the visitor's local time
   with "(2 h ago)", Urgency, Certainty, "What is happening", "What to do",
   Issued by, and the primary button "Official alert (original message)".
   With several alerts, "‹ All alerts in Kyiv oblast" goes back.
5. **The wider picture**: one quiet line at the end, "Also affects 15 other
   areas", collapsed by default. Selecting it expands a two-column list of the
   other area names (each selects that place) and fits the map to all of them.
6. The panel's foot always shows the trust line: "capF shows official alerts
   from national authorities. It is not an official warning service."

**On the map:** the selected place gets a 3 px outline in `--color-text`; the
other areas of the alert being read get a lighter highlight (light fill
`--map-related-fill-opacity` 0.16 and a 1.5 px grey border). The map fits the
selected place into the space the panel leaves free (desktop: right padding =
panel width + 80 px; phone: bottom padding = sheet height + 24 px), so the panel
never covers it. Max zoom 6.

**Hover (desktop):** a small label next to the pointer, "Lviv oblast ·
⚠ Severe" (place name, severity icon and word), and the region's fill rises to
`--map-region-fill-opacity-hover`.

### States

| State | Design | Mock-up view |
| --- | --- | --- |
| Nothing selected | Shaded regions, chips, legend; no panel | `country` |
| World view | Country fills by highest severity, counts | `world` |
| One alert | Place panel opens on the alert | `one` |
| Several alerts | Place panel with rows | `three` |
| Alert for a place | Detail with match note and "Also affects" | `detail` |
| Other areas expanded | List open, related areas highlighted, map fitted | `others` |
| No region match | Striped country, country panel with area texts | `striped` |
| Loading | The page's loading card; no shading until data is in | `loading` |
| Region lookup failed for all alerts of a country | Treated as no match (striped) | – |

### Keyboard

- The map controls get a **"Places with alerts in view"** button (map-pin
  icon). It opens the place panel as a list of every shaded place in view,
  most severe first; each is a button that selects the place. This is how
  regions are reached and selected without a mouse.
- In the panel: Tab moves through rows, "Also affects" and the area list;
  Enter selects; **Escape closes** the panel and returns focus.

## Filters

Order everywhere: Country, Hazard, Severity (where, then what, then how bad).

Desktop: a compact bar, "Country: All", "Hazard: All", "Severity: All". Each
button opens its own dropdown directly under it, `--filter-pop-width` wide,
with only that filter:

| Button | Dropdown |
|---|---|
| Country | Country select with counts (type a letter to jump) |
| Hazard | Hazard type select with counts |
| Severity | Severity chips with counts (several can be on; none on means all) |

A choice applies at once and the button shows it ("Country: Italy",
"Severity: Severe, Extreme"); an active button is accent-tinted. The dropdown
foot has "Clear" (clears only this filter) and "Show N alerts" (closes it).
One dropdown is open at a time; clicking the same button again, Escape or a
click on the map closes it. The legend hides while a dropdown is open, as it
did for the panel. Choosing a country zooms to it.

Phone: one "Filters" button with a badge for the number of active filters. It
opens one sheet with the three sections in the same order, the line "Showing
120 of 1,284 alerts in 9 countries", and "Clear filters" and "Show 120 alerts".

## Search for a place

One search field, "Search a place". Enter or the search button runs it:

1. If the words match a country in the data, the map zooms to its alerts.
2. Otherwise the place is looked up with Nominatim (OpenStreetMap, English
   names, one request per search, at most one per second, no autocomplete, as
   its usage policy asks) and the map zooms to it.
3. Nothing found: toast "No place found for “Springfeld”." Search down: toast
   "Place search is not available right now. Try again later."

After any move at zoom 4 or closer, if no alert is in view: toast
**"No active alerts in this area."**

## Locate me

The locate button asks the browser for the position; the browser shows its own
permission prompt first. On success the map flies to the visitor (zoom 8) and
shows a "you are here" dot. Denied: toast "Location was not shared. Search for
a place instead." The position is never sent anywhere.

## Alert detail panel

Superseded for map clicks by "A click selects a place" above; the order of the
facts stays the same. One clean panel, in this order:

1. Severity badge (colour, icon, word) and hazard type; language tag if the
   alert is not in English.
2. Headline (`--text-xl`).
3. Where: map-pin icon, area and country.
4. Facts box: Issued and Expires in the visitor's local time with time zone,
   plus "(3 h ago)" / "(in 14 h)"; Urgency; Certainty.
5. Issued by: building icon, authority name, country.
6. "What is happening" (description) and "What to do" (instruction).
7. Primary button "Official alert (original message)", then text links
   "Issuing authority website" and "Authority in the WMO register".

Close button and Escape close it; focus returns to what opened it.

### Language

The fetcher already keeps the English `<info>` block when the authority sends
one. Otherwise the original text is shown with a language tag (for example
"Spanish") and the note "Shown in the original language. capF does not
translate alerts." No silent machine translation. **Future feature:** an
optional, clearly labelled machine translation under the original.

## "Get alerts for my city"

A clearly visible secondary button (top-right on desktop, bottom bar on
phones). The feature does not exist yet, so it opens the "Coming soon" panel:

> COMING SOON
> **Alert subscriptions are not active yet.** This map does not send you
> warnings. For official alerts, follow your national authority.

Below it, a box with the official source for the visitor's country when we
know the country (the country filter, or the country of the last alert opened):
"Official alerts for Philippines: <authority> (entry in the WMO register of
alerting authorities)". Otherwise: "Find your national alerting authority in
the WMO register of alerting authorities."

No form fields. No email, phone number or location is collected. No wording
that could make someone think they are subscribed (never "Subscribe", "You're
in", "Notify me").

Future version: separate mock-up `mockups/subscribe-future.html`, labelled
"Future design · not live": 1 choose a city, 2 choose a channel (notification
on this device, email, feed), 3 choose a severity level.

## Trust

- Visible line on every screen: "capF shows official alerts from national
  authorities. It is not an official warning service." (bottom centre on
  desktop, in the brand card on phones) with a link to About and sources.
- Every alert names its issuing authority in the panel.
- About and sources page (`site/about.html`): where the data comes from, how
  often it updates, what the map cannot show (countries with no public feed,
  delays, failed feeds, language, areas without shape, no notifications), map
  and search credits, privacy, and the list of feeds with their status.

## States

| State | What the visitor sees | Mock-up |
|---|---|---|
| Loading | Card on the map: spinner (still with reduced motion), "Loading official alerts…", "Reading the latest alert file." Figures show "–". Filters disabled. | `?view=loading` |
| Success | Map with alerts, figures, freshness. | `?view=main` |
| Empty: filters | Card: search-x icon, "No alerts match these filters", "Try another severity, hazard type or country.", button "Clear filters". | (filters with no match) |
| Empty: area | Toast "No active alerts in this area." | `?view=empty-area` |
| Empty: world | Card "No active alerts right now" and when it was checked. | |
| Error | Card with critical icon: "Alerts could not be loaded", "The alert file may be updating. Try again in a minute.", primary button "Try again". Header shows "Not available" in critical colour. Raw error only in the console. | `?view=error` |
| Stale | Freshness turns warning colour with the triangle icon: "Data is 3 h old". | |
| No WebGL | Card: "The map cannot be shown in this browser" with advice. | |

## Keyboard and accessibility

- Skip link "Skip to place search". Tab order: brand, search, actions, filter
  bar, map, country pins, map controls, legend, trust line.
- Every control is a real button, link, input or select, 44 px or more, with
  hover, active, disabled and a visible focus ring (`--focus-ring`).
- The map canvas takes arrow keys and +/- when focused.
- Panels: focus moves into the panel on open; Escape closes; focus returns.
- Figures are an `aria-live="polite"` region. Severity is never colour alone.
