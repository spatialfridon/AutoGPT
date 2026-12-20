# Zarzari brand: logo usage (one page)

Name: **Zarzari** (renamed from capF on 21 Dec 2026). The wordmark now reads "zarzari" in the same monoline letters, with the dot of the i in the accent colour. The ripple symbol stays until the owner picks a new logo (concepts: `docs/design/brand/zarzari-concepts.html`). File names keep the `capf-` prefix so links do not break. Logo sheet:
[brand/logo-sheet.png](brand/logo-sheet.png) (source
[brand/logo-sheet.html](brand/logo-sheet.html)).

## The mark

A ring (the world) with an alert spreading out from one point inside it. It
says "alerts, somewhere in the world" without a map pin, a shield, a siren or a
cross. Drawn in code as SVG; no AI-generated images.

| File | Use |
|---|---|
| `site/assets/brand/capf-logo.svg` | Primary: symbol + wordmark, for dark backgrounds |
| `site/assets/brand/capf-logo-mono.svg` | One colour (`currentColor`): light backgrounds, print, single-colour use |
| `site/assets/brand/capf-symbol.svg` | Symbol only, 32 px and larger |
| `site/assets/brand/capf-symbol-mono.svg` | Symbol only, one colour |
| `site/assets/brand/capf-symbol-small.svg` | Symbol simplified for 16 to 32 px (one ripple, thicker strokes) |
| `site/favicon.svg` | Browser tab icon (small symbol on a surface-1 rounded square) |
| `site/assets/brand/social-card.png` | Social preview, 1200 × 630 (source: `brand/social-card.html`) |

## Colours

- On dark: ring and "cap" in `--color-text` `#e6e9ed`, ripple and "F" in the
  accent `--color-accent` `#3ccfbf`.
- One colour: everything in one colour, for example `#0e1116` on white, or
  white on the accent.
- Never put the colour logo on a light background; use the mono file.

## Clear space and size

- Clear space on every side: half the height of the symbol.
- Minimum size: full logo 22 px high (phone header); symbol 24 px; below
  24 px use `capf-symbol-small.svg` or the favicon.
- In the map header: 28 px high on desktop, 22 px on phones.

## Do not

- Do not use or imitate the red cross, red crescent or red crystal emblems,
  or the logos and colours of IFRC, WMO, the UN or any government agency.
- Do not add words such as "official", "warning service", "authority" or a
  government crest next to the logo. capF is not an alerting authority.
- Do not recolour the mark in severity colours (yellow, orange, red, magenta):
  those colours mean danger levels on the map.
- Do not stretch, rotate, outline, add shadows, glows or gradients.
- Do not rebuild the wordmark in another font.

## Name

"capF" is provisional. Three alternatives, none checked for trademarks yet:

1. **Alertscope**: says what it is (a wide view across alerts) and does not
   sound like an authority.
2. **Warnmap**: plain and memorable; a first-time visitor knows it is a map of
   warnings.
3. **CAP Atlas**: keeps the link to the CAP standard for experts, and "atlas"
   says world map.
