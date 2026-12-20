# Developer handoff: capF map page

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
- Country pins: `button.country-pin.sev-{Level}` as MapLibre markers.

## Map colours come from the tokens

Read them at runtime: `getComputedStyle(document.documentElement).getPropertyValue("--sev-extreme")`.
Line weights: `--map-line-{level}`; fill opacity: `--map-fill-opacity` and
`--map-fill-opacity-selected`.

## Must not be changed without the designer

1. No literal colours in `site/style.css`, `site/about.css` or `site/app.js`
   (a test checks this). No new colours anywhere except `site/tokens.css`.
2. The severity scale, its icons (Extreme octagon-alert, Severe
   triangle-alert, Moderate circle-alert, Minor info, Unknown circle-help) and
   its line weights. Severity is never shown by colour alone.
3. The trust line text: "capF shows official alerts from national
   authorities. It is not an official warning service."
4. The "Coming soon" text and the rule: no form fields, nothing collected, no
   wording that suggests a subscription.
5. Every alert shows its issuing authority and a link to the original.
6. Touch targets of at least 44 px (`--touch-target`); visible focus ring.
7. One family of icons (Lucide), no stock or AI images, no gradients or glows.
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
