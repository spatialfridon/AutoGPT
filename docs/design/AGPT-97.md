# AGPT-97: the finished Zarzari screen

One spec for the whole screen: cards, map, sources panel, place view, share,
phone. Later build tickets follow it. Standards: `.claude/skills/ui-ux-design/SKILL.md`.
Tokens: `site/tokens.css`. Components: `site/style.css`, section "Finished
screen (AGPT-97)". Mock-ups: [mockups/AGPT-97/](mockups/AGPT-97/).

Product sentence (owner brief, 21 Dec 2026), used word for word:

> Zarzari combines official warnings with automatic and model-based signals. Every item shows its source.

It replaces every "official alerts" claim on the page, in the page title and
meta tags, on the About page and in the social card (list under "Copy").

## User goal

"How many vulnerable people live where a severe hazard is active right now,
which hazards, where, and who says so?"

Obvious within 3 to 5 seconds, in this order: **the one number** and what it
counts, **which hazards** make it up, **where** (countries and the map),
and that **every item has a source** (sources panel, type labels).

## Order of importance

1. Cards (main card, hazard cards, countries line)
2. Map
3. Sources panel (also the legend)
4. Details on demand (place view, countries list)

## Layout

### Desktop (1440 x 900)

```
+--------------------------------------------------------------------------------------+
| +----------+ +----------------------------+ +---------------------------------------+ |
| | zarzari  | | [People in need|Food|Disp.]| | How many of them live where each ...  | |
| | Updated  | | PEOPLE IN NEED             | | [Flood ] [Storm ] [Cold  ] [Fire  ]   | |
| | [Share]  | | about 4.2 million          | | 2.1 M    1.6 M    900,000  310,000    | |
| | About    | | live in a region with ...  | | (i) A region can have more than ...   | |
| +----------+ | of about 300 M ... 5 of 7  | +---------------------------------------+ |
|              | Source: HDX HAPI · 18 Dec  |                                          |
|              +----------------------------+                                          |
| ( Mostly in: Ukraine 1.4 M  Sudan 0.9 M  Myanmar ... and 9 more )                    |
| +-------------+                                                  +----------------+ |
| | Sources   x |                                                  | Place view     | |
| | Hazards 5/7 |                 MAP                              | (when a place  | |
| | [x] CAP  ...|     people = soft blue fill                      |  is clicked)   | |
| | [x] GDACS   |     hazards = outlines + symbols                 |                | |
| | ...         |                                                  |                | |
| | People 3/3  |                                                  |                | |
| +-------------+      ( Zarzari combines official warnings ... )  +----------------+ |
+--------------------------------------------------------------------------------------+
```

- `.screen-top` (absolute, `--space-4` from the edges) holds `.card-row` and
  the `.countries-line` under it.
- `.card-row`: `.brand-col.card` (logo, freshness, Share, About) then
  `.main-card.card` (`--main-card-width`) then `.hazard-strip.card`
  (cards of `--hazard-card-width`, up to 5, then a "+N more" card).
- `.sources-panel` (left, `--sources-panel-width`) and the place view
  (`.panel-right.place-view`, `--place-width`) start under `.screen-top`.
  app.js measures the bottom of `.screen-top` and sets `--sources-top` and
  `--panel-top` (same pattern as `--attrib-height`).
- Map controls bottom right, trust line bottom centre, attribution bottom right.
- The old legend card (`#legend`), the filter bar and the search card are
  removed from this screen: the sources panel is the legend and the hazard
  cards are the filter. Search can come back as its own ticket.

### Phone (390 x 844, below 768 px)

```
+--------------------------------+      +--------------------------------+
| zarzari  Updated 14:05  [<] [^]|      | zarzari  Updated 14:05     [<] |
| [People in need|Food|Displaced]|      | about 4.2 M people in need ... |
| about 4.2 million              |      |                 [Show figures v]|
| live in a region with an ...   |      |                                |
| of about 300 M ... 5 of 7 ...  |      |              MAP               |
| Source: HDX HAPI · 18 Dec      |      |                                |
| [Flood  2.1 M] [Storm  1.6 M]  |      |                                |
| [Cold   900k ] [Fire   310k ]  |      | +----------------------------+ |
| (i) A region can have more ... |      | | sheet: Sources or Place    | |
| Mostly in: Ukraine Sudan ...   |      | |                            | |
|              MAP               |      | |                            | |
| [ Sources · 5 of 7 hazard ... ]|      | +----------------------------+ |
+--------------------------------+      +--------------------------------+
        expanded (first load)                 collapsed, sheet open
```

- Everything stacks in one column, full width, `--space-2` from the edges.
- Header row: logo, freshness, Share (icon button, label "Share this view"
  for screen readers), "Hide figures" (chevron-up, `.collapse-btn`).
- Main card: no kicker (the switch says the group); same lines otherwise.
- Hazard cards: 2-column grid, one row each (icon, name, number); the
  "live where..." line is hidden (the note explains it). At most 4, then
  "+N more" as the 5th grid cell, which expands the grid in place.
- Countries line: top 3, then "and N more".
- **Collapse:** the stack collapses to `.cards-summary` ("about 4.2 million
  people in need · 5 of 7 sources", button "Show figures") when the user
  drags or zooms the map, opens a sheet, or presses "Hide figures". It
  never collapses on its own while the user reads. "Show figures" expands it.
- Bottom bar (`.phone-sources-bar`): one button "Sources · 5 of 7 hazard
  sources" opens the sources sheet.
- Sheets (sources, place, countries list) use `.panel` bottom-sheet rules:
  place view up to `--sheet-max-height` (58dvh), sources and countries list
  up to `--dialog-max-height` (85dvh). Grabber on top; drag down or the
  close button closes; the map stays visible above.
- No sideways scrolling at 320 px; every tap target at least 44 px.

## Cards

All three card types share: tabular figures, the source and data period on
screen, and the four states loading, zero, no data and error. Mock-up:
[cards.html](mockups/AGPT-97/cards.html).

### Numbers

Rounded, with "about" in front (never for 0):

| Value | Shown |
|---|---|
| 0 | `0` |
| 1 to 999 | rounded to 10: "about 740"; under 10: "fewer than 10" |
| 1,000 to 999,999 | two significant figures: "about 12,000", "about 310,000" |
| 1 million and more | one decimal: "about 4.2 million"; 10 million and more: "about 16 million" |

Countries line uses the short form "1.4 M", "310 k" next to the name
(`.country-link .num`), because "about" is already said in the card.

### 1. Main card (`.main-card`)

Reads top to bottom:

1. `.group-switch` (role `radiogroup`, label "People group"), three
   `.group-opt` buttons (role `radio`): "People in need" / "Food crisis" /
   "Displaced". Exactly these three; never add groups. Picked = accent
   border, semibold, `--color-surface-1`. Arrow keys move between options.
   Default: People in need.
2. `.main-kicker` (desktop only): the full group name: "People in need" /
   "Food crisis (IPC Phase 3 or worse)" / "Displaced in the last 180 days".
3. `.main-num` (`--text-3xl`, bold): "about" (muted, `--text-lg`) + number.
4. `.main-line`: "live in a region with an active severe hazard"
5. `.main-sub` (muted): "of about {total} {group noun} in {N} countries with
   data · based on {k} of 7 hazard sources". Group nouns: "people in need",
   "people in food crisis", "people displaced in the last 180 days".
   {k} = ticked hazard sources that have data in this build; 7 = all
   hazard sources in the panel. First visit in this build: "5 of 7".
6. `.main-source` (`--text-xs`, muted): "Source: {source}, {period}" and
   "Updated {date}". Sources: "HDX HAPI, humanitarian needs, 2026";
   "IPC via HDX HAPI, Oct 2026"; "IDMC, preliminary estimates, Jun to Dec 2026".

The number counts people of the selected group who live in a region with at
least one active severe hazard from a ticked hazard source. Each region is
counted once. A place whose group figure is missing adds nothing and is never
counted as 0.

States:

| State | Number | Text | Notes |
|---|---|---|---|
| Loading | `.skeleton.is-num` | "Loading figures…" | Switch usable; skeleton pulse stops with reduced motion. `aria-busy="true"`. |
| Success | "about 4.2 million" | lines 4 to 6 | |
| Zero | `0` (muted, `.is-zero`) | "No overlap with the selected sources right now" | Sub line and source stay. The cards are never hidden. |
| No hazard source ticked | `0` (muted) | "No hazard source is ticked" | Button "Tick all sources" (`.btn-secondary`). |
| No people data | "no data" (`.is-nodata`, `--text-2xl`, muted) | "There are no {group} figures in this update, so we cannot count. This is not zero." | Info icon. Never show 0. Source line: "Last tried {time}". |
| Error | none | **"The figures could not be loaded."** "The map still works. Try again in a moment." | `.card-state.is-error`, octagon-alert in `--color-critical`, button "Try again" (rotate-ccw). Switch disabled. |

### 2. Hazard cards (`.hazard-strip` > `.hazard-cards` > `button.hazard-card`)

- Heading (desktop): "How many of them live where each hazard is active".
- One card per hazard type **above zero**, largest first. Types, icons and
  card text:

  | Type | Icon (Lucide) | Name | Line |
  |---|---|---|---|
  | flood | `waves` | Flood | live where a flood hazard is active |
  | storm | `cloud-lightning` | Storm | live where a storm hazard is active |
  | fire | `flame` | Fire | live where a fire hazard is active |
  | earthquake | `activity` | Earthquake | live where an earthquake hazard is active |
  | heat | `thermometer-sun` | Heat | live where a heat hazard is active |
  | cold | `snowflake` | Cold | live where a cold hazard is active |
  | volcano | `volcano` | Volcano | live where a volcano hazard is active |
  | other | `circle-dot` | Other | live where another hazard is active |

  Volcanoes have their own type and icon (`volcano`). Droughts, tsunamis and any type we cannot place go to "other".
- Number = people of the selected group living in regions where that hazard
  type is active (same rounding).
- Note under the cards, always visible when there is at least one card:
  "A region can have more than one hazard, so these do not add up to the total."
- Cards are neutral (`--color-surface-2`, icon in `--color-text`): hazard
  types are not severity levels, so no severity colour.
- **Click** = show only that hazard type on the map (`aria-pressed="true"`,
  2 px accent border, check icon; the other cards drop to 60 % opacity).
  The line "Map shows flood only." with "Show all hazards" appears under the
  cards. Clicking the same card again, or "Show all hazards", clears it. Only
  one type at a time. The main number does not change (it is about the ticked
  sources, not the map view).
- More than 5 types (desktop) or 4 (phone): "+N more" card expands the row.

| State | Shown |
|---|---|
| Loading | Three skeleton cards |
| Zero | "No hazard type overlaps this group right now." |
| No people data | "no data: there are no figures for this group in this update." |
| Error | "Not available while the figures cannot be loaded." |

### 3. Countries line (`.countries-line`)

- "Mostly in:" then the top countries by the main number (5 on desktop, 3 on
  phone), each a `button.country-link` with its short number, then "and N
  more" (`aria-haspopup="dialog"`). With 5 (3) or fewer countries, no "and".
- Country click: zoom the map to that country (fit bounds with
  `--map-fit-gap`); nothing else changes.
- "N more" opens the full list (`.countries-pop`): desktop as a right panel,
  phone as a sheet. Title "All {N} countries", table "Country" / "{group
  name}" with rounded numbers, largest first; each country is a button that
  zooms and closes the list.
- States: loading "Loading countries…"; zero "Mostly in: no country right
  now"; no data and error "Countries: no data".

## Sources panel (`.sources-panel`)

Every source, one tick box each, in two `fieldset.source-group`s. It is also
the map legend: each row ends with its map style sample (`.style-sample`).
Mock-up: [screen.html?view=desktop](mockups/AGPT-97/screen.html) and
`?view=phone-sources` at 390 px.

First line of the panel (`.hidden-note.sources-lead`): the product sentence.
On phones this sheet and the place sheet are where the sentence is shown,
because the trust line is hidden there.

Row (`label.source-row`): tick box, name, `.source-meta` (type label + last
update), style sample. Whole row is the click target (44 px).

| Group | Name on screen | Type label | Last update text | In this build |
|---|---|---|---|---|
| Hazards | CAP alerts | Official | Updated {time} | yes |
| Hazards | GDACS | Automatic | Updated {time} | yes |
| Hazards | Earthquakes (USGS) | Automatic | Updated {time} | yes |
| Hazards | Storms and volcanoes (NASA EONET) | Automatic | Updated {time} · not counted | yes |
| Hazards | River floods (Open-Meteo) | Model | Model run {time} | yes |
| Hazards | Fires | Automatic | Not available yet | no |
| Hazards | Forecast signals | Model | Not available yet | no |
| People | People in need (HDX HAPI) | Official | Data {year} · updated {date} | yes |
| People | Food insecurity (IPC) | Official | Data {month year} · updated {date} | yes |
| People | Displaced (IDMC) | Preliminary estimate | Updated {date} | yes |

- Legend line of each group: "Hazards" / "People" and "{k} of {n} ticked".
- **Not available:** `.is-unavailable`, tick box disabled and unticked,
  row at 45 % opacity, text "Not available yet". A source is available when
  its block in `status.json` exists; nothing is hard-coded per source.
- **Stale or failed** (source exists but its last update failed or is over
  the source's normal interval): `.is-stale` "Updated 2 days ago" in
  `--color-warning`, or `.is-failed` "Could not update; showing {date}" in
  `--color-critical`. Text always says it; colour is never alone.
- First visit: every available source ticked. Ticks are kept in
  `localStorage` and in the share link.
- People ticks: the map fills regions with the group picked in the main
  card, if its source is ticked. Ticked people sources also show their
  figures in the place view. Unticking the picked group's source removes the
  fill and the main card says "no data" (it cannot count without it).
- Under the People in need row (the picked group's row): the people scale
  `.people-scale`, four steps: "under 10,000", "10,000 to 100,000",
  "100,000 to 1 million", "over 1 million". The scale moves to the row of the
  picked group.
- Note at the bottom: "The map fills regions with the group picked in the
  card. Hazards are drawn on top: circle and solid line official, diamond and
  dashed line automatic, square and dotted line model."
- Under the Hazards group, one more tick box (`label.source-row.less-severe-row`, no type label): "Show less severe items (not counted)", **ticked by default**, kept in `localStorage` and the share link. Unticked: only counted hazards are drawn.
- Foot: "Tick all sources" (`.btn-secondary`, disabled when all are ticked).
  On the phone sheet also "About and sources".
- Desktop: open on first visit; the close button turns it into a "Sources"
  button (`.btn-secondary`, layers icon) at the same place. Phone: closed,
  opened from the bottom bar.
- Type label `.type-tag`: pill, `--text-xs` semibold, border in
  `--color-border-strong` whose **style follows the map line**: solid
  (Official), dashed (Automatic), dotted (Model). The word is always there.

## Map layers

Every ticked source is its own MapLibre layer (or layer pair). Order from
bottom to top: basemap, people fill, region edges, hazard outlines, basemap
place labels, hazard symbols, selected place outline.

### People: soft fill

- Fill of the picked group per region, four classes (fixed bins, the same
  for every group): `--people-fill-1` to `--people-fill-4` at
  `--map-people-fill-opacity` (0.6). One blue hue in four lightness steps:
  not the accent, not a severity colour, readable with colour blindness
  because it is ordered by lightness.
- No figure: no fill (the basemap shows). Never a fill for 0 by default.
- Region edge: `--map-people-line` (0.5 px) in `--color-border`.

### Hazards: outlines and symbols

| Source type | Line | Symbol | Label |
|---|---|---|---|
| Official | solid (`--map-dash-official`) | circle | "Official" |
| Automatic | dashed (`--map-dash-automatic`, 3 2) | diamond | "Automatic" |
| Model | dotted (`--map-dash-model`, 0.1 2, round caps) | rounded square | "Model" |

- Line and symbol outline colour = severity (`--sev-severe`, `--sev-extreme`);
  line width = the existing severity weights (`--map-line-severe` 2.5,
  `--map-line-extreme` 3). Dash values are in line-width units
  (MapLibre `line-dasharray`).
- Symbol: `--map-symbol-size` (28 px), fill `--color-surface-1`, outline
  `--map-symbol-stroke` (2 px) in the severity colour with the type's dash,
  hazard-type icon (table above) in `--color-text` inside. So each symbol
  carries three signals: shape (source type), icon (hazard type), colour plus
  line weight (severity).
- Area hazards (CAP areas, GDACS polygons): outline of the area or matched
  region, symbol at its centre. Point hazards (earthquakes, EONET, river
  points, fires): symbol at the point; the region that contains it gets the
  outline, because that is the region the count uses.
- **Several hazards in one region:** one outline, in the style of the
  strongest source type (official over automatic over model) and the highest
  severity; the symbols sit side by side at the centre (4 px apart). Zoomed
  out (below `--map-zoom-regions`), symbols in one country cluster into the
  existing `.count-chip` with the number.
- **Counted vs not counted (owner decision, 21 Dec 2026):** counted hazards
  (active and severe, see the table below) keep the strong style above.
  Less severe items (CAP Minor and Moderate, GDACS Green, earthquakes below
  the counting level, river points above p90 but below the flood threshold)
  are drawn by default in a **thin, muted style**: line `--map-line-muted`
  (1 px) in `--color-text-muted`, symbol at `--map-symbol-size-muted` (20 px)
  with `--map-muted-opacity` (0.55), same shape and dash for the source type.
  They are never counted; hover label ends with "· not counted". The tick box
  "Show less severe items (not counted)" hides them.
- **CAP alerts (owner decision):** circle symbol and solid line in the
  severity colour. No filled shading for hazards, because the people fill
  sits underneath.
- **NASA EONET (owner decision):** EONET has no severity levels, so its
  events are never counted. Each event is the Automatic symbol (diamond,
  dashed outline) in a neutral colour (`--color-text-muted` outline,
  `--color-surface-1` fill) with the hazard icon inside: `cloud-lightning`
  for storms, `volcano` for volcanoes. Hover label: "{Storm|Volcano} ·
  Automatic · NASA EONET · not counted". No region outline is drawn for
  EONET events.
- Hover (desktop): `.hover-label` with "{hazard} · {Type label} · {source}".
- Hazard filter (a hazard card pressed): other hazard types are hidden, not
  dimmed; people fill stays.
- Legend: the sources panel. The existing attribution stays visible and adds
  each ticked source's credit (for example "Open-Meteo, GloFAS (Copernicus
  Emergency Management Service), CC BY 4.0").

### What counts as an active severe hazard (for the build tickets)

These are data rules, proposed so the design can be drawn; the data ticket
confirms them:

| Source | Counts when | Map colour |
|---|---|---|
| CAP alerts | severity Severe or Extreme, in force now | `--sev-severe` / `--sev-extreme` |
| GDACS | alert level Orange or Red | Severe / Extreme |
| Earthquakes (USGS) | PAGER orange or red; without PAGER, magnitude 6.0 or more | Severe / Extreme (red, or M 7.0+) |
| River floods (Open-Meteo) | forecast peak passes the "high" level (p99) | Severe |

## Place view (`.panel-right.place-view`)

Clicking a region (or a symbol) shows **only that place**: the map dims
everything else to `--map-dim-opacity`, draws the place outline in
`--color-text` at `--map-line-place-selected`, labels it, and opens the panel.
Mock-up: `screen.html?view=place` (desktop and phone).

- Head: `.place-kicker` country, `h2` region name, close button "Close place".
- "People here": `dl.people-figs`, one row per ticked people source:
  "People in need" / "Food crisis (IPC Phase 3 or worse)" / "Displaced in
  the last 180 days", the rounded number or "no data", and under it the
  source and period (`.fig-src`), for example "HDX HAPI, humanitarian needs,
  2026"; "No IPC figure for this region"; "IDMC, preliminary estimate, Jun
  to Dec 2026".
- "Hazards here ({n})": `ul.hazard-list`, one `.hazard-item.sev-*` per hazard
  from a ticked source, official first, then automatic, then model:
  - top row: hazard icon, title, `.type-tag`;
  - meta: severity word, issuer and source ("Severe · issued by {authority}
    (CAP alerts)", "Storms and volcanoes (NASA EONET)");
  - time: "From {start} until {end} UTC" (CAP), "Open since {date}"
    (EONET, GDACS), "{time} UTC, magnitude {m}" (USGS), "Peak expected
    {date} · model run {time} UTC" (model);
  - link with external-link icon: "Open the original alert" (CAP),
    "Open the event at {source}" (automatic), "Open the forecast at
    Open-Meteo" (model).
- When unticked sources have hazards here: `.hidden-note` "{n} more from
  sources you have unticked." with button "Show them" (ticks those sources).
- No hazard from ticked sources: "No active severe hazard here from the
  ticked sources." (people figures still shown).
- Foot (`.panel-trust`): the product sentence.
- Desktop: right panel under the cards. Phone: bottom sheet; the cards
  collapse to the summary.
- Esc or the close button closes it and restores the map; focus goes back to
  where it was.

## Share button

- Desktop: "Share this view" (`.btn-secondary`, `share-2` icon) in the brand
  card. Phone: icon button with the same accessible name.
- The link holds the view: group, ticked sources, pressed hazard card,
  selected place and map position, in the URL hash (no server, nothing
  stored). Opening the link restores it; unknown or unavailable sources in a
  link are ignored.
- Phone with the Web Share API: opens the system share sheet with the title
  "Zarzari" and the text "{number line}. {product sentence}". Otherwise the
  link is copied and the toast says "Link copied. It opens the map as you see
  it now." (`link` icon, 6 s). If copying fails: a small panel "Copy this
  link" with the link selected in a read-only field and a "Close" button.

## Screen states

- First load: cards in loading state, map shows the basemap, sources panel
  rows show their names with "Checking…" in place of the time.
- Figures error: main card error state (above); map and sources panel keep
  working with what loaded.
- Map error (basemap cannot load): the existing fallback (capf-map.md,
  "Basemap"); the cards still show.
- Nothing ticked at all: the map shows the basemap only, cards show their
  "No hazard source is ticked" state.

## Behaviour

- Keyboard order: skip link, brand (Share, About), group switch, hazard
  cards, countries line, sources panel, map, map controls. Focus is always
  visible (`--focus-ring`).
- Group switch: arrow keys; hazard cards: buttons with `aria-pressed`;
  countries list and place view: dialogs that trap nothing on desktop
  (non-modal panels) and return focus on close.
- Numbers change with `aria-live="polite"` on the main card only.
- Motion: panels and sheets `--motion-base`; card press `--motion-fast`;
  skeleton pulse `--motion-skeleton`. All 0 with reduced motion.
- Hover, active, disabled states exist for `.group-opt`, `.hazard-card`,
  `.country-link`, `.source-row` (see style.css).

## Copy

Exact on-screen texts. "Because of", "due to" and "affected by" are never used.

| Where | Text |
|---|---|
| Page title | Zarzari: hazards and vulnerable people, worldwide |
| Meta and social description, trust line, place view foot, About lead | Zarzari combines official warnings with automatic and model-based signals. Every item shows its source. |
| Group switch | People in need · Food crisis · Displaced |
| Group full names | People in need · Food crisis (IPC Phase 3 or worse) · Displaced in the last 180 days |
| Main line | live in a region with an active severe hazard |
| Sub line | of about {total} {group noun} in {N} countries with data · based on {k} of 7 hazard sources |
| Zero | No overlap with the selected sources right now |
| No hazard source ticked | No hazard source is ticked · Tick all sources |
| No people data | no data · There are no {group} figures in this update, so we cannot count. This is not zero. |
| Error | The figures could not be loaded. The map still works. Try again in a moment. · Try again |
| Loading | Loading figures… · Loading countries… · Checking… |
| Hazard heading | How many of them live where each hazard is active |
| Hazard card line | live where a {type} hazard is active |
| Hazard note | A region can have more than one hazard, so these do not add up to the total. |
| Hazard filter | Map shows {type} only. · Show all hazards |
| Hazard zero | No hazard type overlaps this group right now. |
| Countries | Mostly in: {countries} and {N} more · Mostly in: no country right now · All {N} countries |
| Sources panel | Sources · Hazards · People · {k} of {n} ticked · Not available yet · Tick all sources · Close sources |
| Type labels | Official · Automatic · Model |
| Phone bar | Sources · {k} of 7 hazard sources |
| Phone summary | about {number} {group noun} · {k} of 7 sources · Show figures · Hide figures |
| Place view | People here · Hazards here ({n}) · no data · {n} more from sources you have unticked. · Show them · No active severe hazard here from the ticked sources. · Close place |
| Share | Share this view · Link copied. It opens the map as you see it now. · Copy this link |

Replace the old claims in `site/index.html` (title, meta, og, `.brand-tag`,
trust lines, state card) and `site/about.html` lead, and the CAP-only texts
in app.js ("Loading official alerts…", "No official alert…"). The About page
keeps its source list and the line that Zarzari is not a warning service.

## Tokens and components

New tokens (all in `site/tokens.css`, listed in [system.md](system.md)):
`--people-fill-1..4`, `--map-people-fill-opacity`, `--map-people-line`,
`--map-dim-opacity`, `--map-dash-official|automatic|model`,
`--map-symbol-size`, `--map-symbol-stroke`, `--tag-border-official|automatic|model`,
`--color-skeleton`, `--text-3xl`, `--main-card-width`, `--hazard-card-width`,
`--hazard-card-min-height`, `--sources-panel-width`, `--place-width`,
`--countries-pop-width`, `--skeleton-line`, `--motion-skeleton`.

New components (`site/style.css`): `.screen-top`, `.card-row`, `.brand-col`,
`.main-card`, `.group-switch`/`.group-opt`, `.hazard-strip`, `.hazard-card`,
`.hazard-note`, `.filter-note`, `.countries-line`, `.country-link`,
`.countries-pop`/`.country-table`, `.skeleton`, `.card-state`, `.type-tag`,
`.sources-panel`, `.source-group`, `.source-row`, `.style-sample`,
`.people-scale`, `.place-section`, `.people-figs`, `.hazard-list`,
`.hazard-item`, `.cards-summary`, `.collapse-btn`, `.phone-sources-bar`.
Reused: `.card`, `.panel`, `.btn-*`, `.icon-btn`, `.toast`, `.map-controls`,
`.trust-line`, `.panel-trust`, `.hover-label`, `.count-chip`.

New icons in the sprite (Lucide): `waves`, `cloud-lightning`, `flame`,
`activity`, `thermometer-sun`, `snowflake`, `circle-dot`, `radar`,
`chart-spline`, `users`, `share-2`, `link`, `chevron-right`, `chevron-up`.

## Mock-ups

[mockups/AGPT-97/](mockups/AGPT-97/), sample data only, offline SVG map from
the Natural Earth sample boundaries (not the real basemap). Open
`screen.html` at 1440 px for desktop and at 390 px for phone.

| Page | Shows |
|---|---|
| `screen.html?view=desktop` | Desktop full screen: cards, countries line, sources panel, map |
| `screen.html?view=hazard` | Flood card pressed: map shows flood only |
| `screen.html?view=countries` | "9 more" opened: full country list |
| `screen.html?view=place` | Place selected (Kherson oblast, sample): place view, map dimmed |
| `screen.html?view=share` | Share toast |
| `screen.html?view=loading` | Loading |
| `screen.html` at 390 px | Phone, cards expanded |
| `screen.html?view=phone-collapsed` at 390 px | Phone, cards collapsed |
| `screen.html?view=phone-sources` at 390 px | Phone, sources sheet |
| `screen.html?view=place` at 390 px | Phone, place sheet |
| `cards.html` | Every state of the three card types, and the type labels |

## Owner decisions (21 Dec 2026, replace the open points)

1. People layers: one group at a time. The map fills regions with the group
   picked on the main card. Ticks on people sources decide which groups are
   available in the switch and which figures appear in the place view; they
   never add extra fills. "Every ticked source is its own layer" applies to
   hazard sources only.
2. Type labels: People in need = Official, Food insecurity (IPC) = Official,
   Displaced (IDMC) = "Preliminary estimate" (dashed style).
3. River floods are Model (`signal_type` / situation type `model` in the data).
4. Less severe items are on the map by default in a thin, muted style, never
   counted, with the tick box "Show less severe items (not counted)" (see
   Map layers).
5. EONET: neutral Automatic diamond with storm or volcano icon, never
   counted, "not counted" in hover and in its panel row; not in the
   "what counts" table.
6. CAP: circle and solid line in the severity colour, no filled shading.
7. Where this spec and the owner's brief disagree, the spec wins unless it
   changes a number.
