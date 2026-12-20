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
- Map controls bottom-right: zoom in, zoom out, then locate me and legend.
- Legend bottom-left, open by default; the layers button and its own close
  button hide and show it. Always reachable.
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

- No zoom buttons (pinch). Legend collapsed by default, opened from the layers
  button.
- Filters, alert details and "Coming soon" slide up from the bottom as sheets,
  at most 58 % of the screen high, with a grab handle. The map stays visible
  above them, and the selected alert area is moved into that visible part.
- Map attribution moves above the bottom buttons so it is never covered.

## Basemap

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

## Alert areas and markers

- Fill and outline in the severity colour; fill opacity 0.28; line weight by
  severity (Extreme 3 px down to Unknown 1 px). Drawn below the basemap's place
  labels. Least severe first, so Extreme is on top.
- Hover: line one pixel thicker, pointer cursor. Selected: fill 0.5, line +2 px.
- Overlapping areas: a click lists all alerts at that point, most severe first.
- Alerts without an area shape: one round pin per country at its centre, 36 px,
  dashed ring in the colour of its most severe alert, count inside. They are
  buttons (keyboard focusable).

## Filters

Compact bar on desktop: "Severity: All", "Hazard: All", "Country: All". Each
opens the Filters panel at its own field. Phone: one "Filters" button with a
badge for the number of active filters.

Panel: severity chips (several can be on; none on means all), hazard type and
country as selects with counts, the line "Showing 120 of 1,284 alerts in 9
countries", and two buttons: "Clear filters" and "Show 120 alerts". Choosing a
country zooms to it. Filters apply at once; the panel stays open on desktop.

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

One clean panel, in this order:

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
