# Developer handoff: Zarzari map page

For the developer building AGPT-35, AGPT-39 and AGPT-40. Read
[capf-map.md](capf-map.md) first; the mock-ups in [mockups/](mockups/README.md)
run on the real stylesheets, so match them.

## Files

| File | Owner | What it is |
|---|---|---|
| `site/tokens.css` | Designer | Every colour, size, radius, shadow, motion and layout value |
| `site/style.css`, `site/about.css` | Designer | All component styles, only `var(--token)` |
| `site/assets/icons/sprite.svg` | Designer | Lucide icons, use as `<svg class="icon icon-sm"><use href="assets/icons/sprite.svg#i-NAME"></use></svg>` |
| `site/assets/brand/*`, `site/favicon.svg` | Designer | Logo files and social card |
| `site/index.html`, `site/about.html` | Developer | Markup, using the classes below |
| `site/app.js`, `site/about.js` | Developer | Behaviour |
| `site/vendor/maplibre/` | Developer | MapLibre GL JS 5 (BSD-3-Clause), unchanged copy |

## Components and their markup

Use these classes and ids; the stylesheet depends on them.

- Full-screen map: `#map.map`.
- `.topbar` holds `.brand-card.card`, `form.search.card#search`, `.top-actions`.
- Figures: `#s-alerts`, `#s-countries`, `#s-fresh` (`.is-fresh`, `.is-stale`, `.is-error`).
- Filter bar: `.filterbar.card` with three `.filter-btn[data-filter]`
  (`severity`, `event`, `country`); active ones get `.is-active`. Phone:
  `.phone-bar` with the Filters button (`#filter-count` badge) and the
  subscribe button.
- Panels: `aside.panel.card` with `.panel-left` (filters) or `.panel-right`
  (detail, coming soon), each with `.grabber`, `.panel-head`, `.panel-body`,
  optional `.panel-foot`. Open one at a time; set `body[data-panel]` to the
  open panel's id.
- Severity chips: `button.chip.sev-{Level}[aria-pressed]` with icon, `.chip-label`,
  `.count` and a `.check` icon.
- Detail: `.badge-row` (`.badge.sev-{Level}`, `.hazard`, `.lang-tag`),
  `.alert-title`, `.where`, `dl.facts`, `.issuer`, `.text-block`, `.note`, `.links`.
- Lists: `ul.alert-list > li > button.alert-row`.
- Legend: `section.legend.card#legend`; toggle `#legend-toggle[aria-pressed]`.
- States: `#state.state-card` (`.is-error`), `body[data-state]` =
  `loading | error | empty | ready`; toast `#toast.toast`.
- Country pins: `button.country-pin.sev-{Level}` as MapLibre markers. Replaced
  by region shading (AGPT-41): see "Data requirements for alert areas".
- Places (AGPT-41): `.place-title`, `.place-count`, `button.alert-row` with
  `.alert-row-top` and `.until`, `.place-alert`, `.match-note`, `.also` with
  `button.also-btn[aria-expanded]` and `ul.area-list`, `p.panel-trust` in the
  panel foot, `.hover-label`, `.count-chip`; legend `.legend-sub`,
  `.legend-area` with `.area-sample.outline|matched|striped`, `.legend-note`.
  Reference implementation: `docs/design/mockups/areas-mock.js`.

## Map colours come from the tokens

Read them at runtime: `getComputedStyle(document.documentElement).getPropertyValue("--sev-extreme")`.
Line weights: `--map-line-{level}`; fill opacity: `--map-fill-opacity` and
`--map-fill-opacity-selected`.

## Data requirements for alert areas

The place and region design (capf-map.md, "Alert areas") needs these changes
to the fetcher (Jira AGPT-42). Tests must not use the network.

1. **One feature per CAP area.** Stop merging the areas of an alert into one
   shape. Each feature has `alert_id` (shared by all areas of an alert),
   `area_name` (the CAP `areaDesc` of that area) and the alert's fields once
   in a separate `alerts` object keyed by `alert_id`, so the file does not grow
   by repeating texts.
2. **Keep the geocodes.** Store each area's `geocode` pairs as
   `[{"name": "<valueName>", "value": "<value>"}]`. They are discarded today.
3. **Match areas to first-level regions.** Add open admin-1 boundaries and
   match each area without its own polygon or circle by **code first**
   (ISO 3166-2, HASC or FIPS when the geocode's valueName says so, plus lookup
   tables for common CAP code systems such as EMMA_ID where an open table
   exists), **then by name** (case- and accent-insensitive, against the
   region's English, local and alternative names, within the alert's country).
   Record `match`: `outline` (authority's own shape), `code`, `name` or `none`,
   and `region_id` (ISO 3166-2) when matched.
4. **Summaries for the world view.** Publish `data/regions.json` with, per
   region, the highest severity and the alert count, and per country the
   highest severity, the alert count and the count and highest severity of
   alerts with `match: none` (for the striped fill). Regions' geometry ships as
   a static, simplified file (`site/data-static/admin1.geojson` or vector
   tiles), not rebuilt every 30 minutes.
5. **Licence and attribution.** Proposed source: Natural Earth 1:10m
   "Admin 1 – States, Provinces" (public domain, no attribution required). We
   still credit it: "Boundaries: Natural Earth" in the map attribution, the
   About page and the README. Simplify to keep the file small (target under
   3 MB gzipped). Natural Earth follows de facto boundaries in disputed areas;
   the About page says boundaries are approximate and not a statement about
   borders. If a richer source is chosen (for example geoBoundaries, CC BY 4.0),
   check its licence per country and add its required attribution.

Map layers, colours and sizes come from the tokens added for AGPT-41:
`--map-zoom-regions`, `--map-region-fill-opacity(-hover)`,
`--map-country-fill-opacity`, `--map-related-fill-opacity`,
`--map-stripe-opacity`, `--map-stripe-gap`, `--map-line-region`,
`--map-line-matched-dash`, `--map-line-place-selected`, `--map-line-related`.

## Must not be changed without the designer

1. No literal colours in `site/style.css`, `site/about.css` or `site/app.js`
   (a test checks this). No new colours anywhere except `site/tokens.css`.
2. The severity scale, its icons (Extreme octagon-alert, Severe
   triangle-alert, Moderate circle-alert, Minor info, Unknown circle-help) and
   its line weights. Severity is never shown by colour alone.
3. The trust line text: "Zarzari shows official alerts from national
   authorities. It is not an official warning service."
4. The "Coming soon" text and the rule: no form fields, nothing collected, no
   wording that suggests a subscription.
5. Every alert shows its issuing authority and a link to the original.
6. Touch targets of at least 44 px (`--touch-target`); visible focus ring.
7. One family of icons (Lucide), no stock or AI images, no gradients or glows.
   On the map: flat fills only, no blur, glow or heat effects; counts are
   neutral, colour is severity only; matched regions dashed, authority outlines
   solid, unplaced alerts striped.
8. Basemap labels in English (`name:en` first) and the attribution.
9. The logo files: use them as they are (see [brand.md](brand.md)).

## States to build

Loading, success, empty (filters, area, world), error with "Try again",
stale data, no WebGL, search not found, search unavailable, location denied.
Texts are in [capf-map.md](capf-map.md#states).

## How the design review will check the build

The designer agent renders `site/` in a headless browser at 390 × 844 and
1440 × 900 on the pull request, attaches the screenshots, and compares them
with these mock-ups and the standards in `.claude/skills/ui-ux-design/SKILL.md`.
