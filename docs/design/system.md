# Design system: Zarzari

One design system for everything this project ships (product name: Zarzari). The designer agent owns it
(`.claude/agents/designer.md`), following the standards in
`.claude/skills/ui-ux-design/SKILL.md`.

- Tokens file the code uses: [`site/tokens.css`](../../site/tokens.css). Every
  colour, size, radius, shadow and motion value lives there as a CSS custom
  property.
- Components (`site/style.css`, `site/app.js`) use only `var(--token)`. A literal
  colour (hex, `rgb()`, `hsl()`) in them is a bug; `tests/test_design_system.py`
  checks it.
- Dark theme first. A light theme is optional and comes second: it would be a
  second block of the same token names under `:root[data-theme="light"]`, with
  no component changes.

## Colour

### Surfaces and text

| Token | Value | Use |
|---|---|---|
| `--color-bg` | `#0e1116` | Page background, behind the map |
| `--color-surface-1` | `#151a21` | Header, side panel, detail panel |
| `--color-surface-2` | `#1c222b` | Cards on the map (legend, states), inputs |
| `--color-surface-3` | `#262d38` | Hover and pressed backgrounds, chips |
| `--color-border` | `#313a47` | Dividers between surfaces |
| `--color-border-strong` | `#6b7685` | Borders of inputs and buttons (3:1 on surfaces) |
| `--color-text` | `#e6e9ed` | Body text, headings (off-white, not pure white) |
| `--color-text-muted` | `#aab3c0` | Secondary text, labels |
| `--color-overlay` | `rgba(8,10,14,0.6)` | Scrim behind bottom sheets on phones |

Depth comes from the three surface levels, not from shadows. Shadows are kept
for surfaces that float over the map.

### Accent

One interface accent, teal: `--color-accent` `#3ccfbf` (hover `#74ddd0`). The logo has its own token, `--color-brand` `#b39cf5` (violet), used for nothing but the point under the bell in the logo and the share image; see [brand.md](brand.md).
Used only for links, the one primary action on a screen, the keyboard
focus ring and the selected state. Never for meaning (good, bad, severity).
Teal was chosen because it is calm, readable on dark, far from every severity
colour, and unlike the blues of the UN and WMO or the red of the Red Cross and
Red Crescent: Zarzari must never look like an official warning authority.

### Status

Separate from the accent. Never the only signal: always with an icon or a word.

| Token | Value | Icon | Use |
|---|---|---|---|
| `--color-good` | `#9bd35a` | check / clock | Feed worked, data fresh |
| `--color-warning` | `#f0b429` | triangle-alert | Data older than 2 hours, some feeds failed |
| `--color-critical` | `#ff7070` | octagon-alert | Data could not be loaded, feed failed |

### Alert severity (CAP `severity`)

| Level | Token | Value | Icon | Map line weight |
|---|---|---|---|---|
| Extreme | `--sev-extreme` | `#e05aa8` | octagon-alert | 3 px |
| Severe | `--sev-severe` | `#f26a45` | triangle-alert | 2.5 px |
| Moderate | `--sev-moderate` | `#f5a524` | circle-alert | 2 px |
| Minor | `--sev-minor` | `#e8d44d` | info | 1.5 px |
| Unknown | `--sev-unknown` | `#8d97a6` | circle-help | 1 px |

Why these colours: on a dark map the strongest warnings must stand out most. The
scale runs from yellow (Minor, lightest) through orange and red-orange to
magenta (Extreme). Neighbouring levels differ in lightness as well as hue, so
people with red-green colour blindness can still order them, and Extreme
(magenta) does not collapse into Severe. On the map each level also has its
own line weight; in lists and the detail panel each level has its icon and
its name. Text on a severity badge uses `--color-text-on-severity` (dark).

### Contrast (WCAG 2.1)

Measured with the WCAG relative-luminance formula. `tests/test_design_system.py`
recomputes these from `site/tokens.css`, so a token change that breaks AA fails
the tests.

| Foreground | on bg | on surface-1 | on surface-2 | on surface-3 | Needs |
|---|---|---|---|---|---|
| text | 15.5 | 14.4 | 13.1 | 11.4 | 4.5 |
| text-muted | 8.9 | 8.3 | 7.6 | 6.6 | 4.5 |
| accent (links) | 9.8 | 9.1 | 8.3 | 7.2 | 4.5 |
| good | 10.7 | 9.9 | 9.1 | 7.8 | 3 |
| warning | 10.2 | 9.4 | 8.6 | 7.4 | 3 |
| critical | 7.0 | 6.5 | 5.9 | 5.2 | 3 |
| severity Extreme | 5.6 | 5.2 | 4.7 | 4.1 | 3 |
| severity Severe | 6.2 | 5.8 | 5.3 | 4.6 | 3 |
| severity Moderate | 9.3 | 8.6 | 7.8 | 6.8 | 3 |
| severity Minor | 12.6 | 11.6 | 10.6 | 9.2 | 3 |
| severity Unknown | 6.4 | 5.9 | 5.4 | 4.7 | 3 |
| border-strong | 4.3 | 4.0 | 3.7 | 3.2 | 3 |

Dark text on each severity badge is at least 5.5 to 1.

## Typography

One family: the operating system's interface font (`--font-sans`, `system-ui`
first). No web fonts to download, nothing from a third-party server. Numbers
use tabular figures (`font-variant-numeric: tabular-nums`) wherever they are
compared: header counts, filter counts, times.

| Token | Size | Line height | Use |
|---|---|---|---|
| `--text-2xl` | 28px | 1.25 | Key numbers in the header (desktop) |
| `--text-xl` | 22px | 1.25 | Alert headline in the detail panel |
| `--text-lg` | 18px | 1.25 | Page title, panel titles |
| `--text-md` | 16px | 1.5 | Body text, controls (16px stops phones zooming into inputs) |
| `--text-sm` | 14px | 1.5 | Labels, secondary text |
| `--text-xs` | 12px | 1.5 | Map attribution, the smallest captions only |

Weights: 400 regular, 600 semibold (labels, titles), 700 bold (key numbers).

## Components

Built in `site/style.css` from the tokens; the mock-ups in `mockups/` show
each one. Names are the CSS classes the code uses.

| Component | Class | Notes |
|---|---|---|
| Floating card | `.card` | surface-1, border, `--radius-lg`, `--shadow-2`. Everything over the map sits on one. |
| Brand card | `.brand-card` | Logo, tag line, the three key figures, freshness. |
| Search | `.search` | Pill, 44 px, search icon, submit button. |
| Filter bar | `.filterbar` + `.filter-btn` | "Severity: All", "Hazard: All", "Country: All"; active value in accent. Phone: one "Filters" button with a count badge. |
| Button | `.btn-primary`, `.btn-secondary`, `.btn-text`, `.icon-btn` | One primary per view. Pill shape. |
| Severity chip | `.chip.sev-*` | Icon in severity colour, name, count; pressed = ring in severity colour + check mark + semibold. |
| Severity badge | `.badge.sev-*` | Severity colour, dark text, icon + word. |
| Panel / sheet | `.panel` (`.panel-left`, `.panel-right`) | Desktop: floating card. Phone: bottom sheet, max 58 % of the screen, map visible above. |
| Legend | `.legend` | Line sample (colour + weight), icon, word. Hide/show from the layers button. |
| Map controls | `.map-controls` | Zoom (desktop), locate me, legend. 44 px. |
| State card | `.state-card` | Loading, error, empty. Icon, title, one sentence, one action. |
| Toast | `.toast` | Short notices such as "No active alerts in this area." Disappears after 6 s. |
| Country pin | `.country-pin.sev-*` | Dashed ring in the colour of the most severe alert, count inside. |
| Language tag | `.lang-tag` | Languages icon + language name, for alerts not in English. |

## Spacing, radius, borders, shadows

- Spacing scale (4px base): 4, 8, 12, 16, 24, 32, 48 px
  (`--space-1` to `--space-7`). Nothing in between.
- Radius: 6 px small controls, 10 px cards and inputs, 14 px sheets and panels,
  pill for chips and badges.
- Borders: 1 px dividers, 2 px for the selected state.
- Shadows: `--shadow-1` for small floating controls, `--shadow-2` for cards and
  sheets over the map. No glows.

## Interaction

- Every interactive element has hover, focus, active and disabled states.
  Hover lightens the surface one level; active uses `--color-surface-3`;
  disabled drops to 45 % opacity and `cursor: not-allowed`.
- Keyboard focus is always visible: `--focus-ring` (2 px gap, 2 px accent ring)
  on `:focus-visible`.
- Touch targets at least 44 × 44 px (`--touch-target`).
- Phone layout below 768 px wide. No sideways scrolling at any width down to
  320 px.

## Motion

- `--motion-fast` 120 ms for hover and press, `--motion-base` 200 ms for panels
  and sheets, `--ease-standard`. Only opacity and transform are animated.
- `prefers-reduced-motion: reduce` sets every duration to 0. The loading
  spinner then stops turning and the text says what is happening.

## Icons and imagery

- One open icon set: [Lucide](https://lucide.dev) (ISC licence), stroke 2, at
  16, 20 or 32 px. The icons used are in `site/assets/icons/sprite.svg` with the
  licence next to it. Add an icon by copying its symbol from `lucide-static`.
- No AI-generated images, no stock imagery, no fake screenshots. Screens show
  real data, or sample data that says it is sample data.

## Maps and charts

- Dark basemap: OpenFreeMap "dark" vector style, place labels switched to
  English (`name:en`, then Latin script). No API key. Fallback when it cannot
  load: OpenStreetMap raster tiles, inverted and desaturated in the map engine.
  Attribution stays visible. Details and costs: [capf-map.md](capf-map.md#basemap).
- Alert areas are drawn under the basemap's place labels, so labels stay
  readable on top of them. Fill opacity 0.28 so the basemap labels stay readable under alert
  areas; the selected area goes to 0.5 with a thicker line.
- Every map has a legend that explains colour, icon and line weight.
- Map sizes are tokens too (`site/tokens.css`, read in `app.js` with `num()`),
  never literals in the code:

  | Token | Value | Use |
  |---|---|---|
  | `--map-stripe-width` | 3 | Stripe line in the striped fill (alert somewhere in this country) |
  | `--map-chip-radius` | 12 | Neutral count chip on a place |
  | `--map-chip-border` | 1 | Chip border, in `--color-border-strong` |
  | `--map-chip-text-size` | 12 | Alert count in the chip |
  | `--map-line-country` | 1 | Country border at world zoom |
  | `--map-water` | #262a31 | Ocean and lakes of the basemap, lighter than land |

- A striped country gets the `count-chip-pin` chip: the Lucide map-pin glyph
  before the count, so "somewhere in this country" reads differently from a
  matched region's plain `count-chip`, even with one alert.
- Long CAP area text: the place title is shortened to "First part and N more,
  Country" and clamped to 2 lines (`.place-title-long`, over 60 characters,
  `--text-lg`); the full text is shown once in the alert as a
  muted `.where` line with the map-pin icon, after the badge, headline and expiry.

## Writing

Plain words. A button says what it does ("Clear filters", "Try again",
"Show all sources"). Error messages say what happened and what to do, never raw
error text.
