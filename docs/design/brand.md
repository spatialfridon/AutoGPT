# Zarzari brand: logo usage (one page)

Name: **Zarzari**. Logo sheet: [brand/logo-sheet.png](brand/logo-sheet.png)
(source [brand/logo-sheet.html](brand/logo-sheet.html)). The three concepts
the owner chose from are kept in [brand/zarzari/](brand/zarzari/preview.html).

## The mark

A bell in profile, drawn as one open line: shoulders, a slight waist, flared
feet. Under the open rim stands a single point, which is the clapper and, at
the same time, a person under the bell. Zarzari is a map of the people under
the alerts, and the mark puts one of them there. In Georgian, ზარი (zari) is a
bell. Drawn in code as SVG on a 48-unit grid; no AI-generated images, no
effects, no gradients.

| File | Use |
|---|---|
| `site/assets/brand/zarzari-logo.svg` | Primary: symbol + wordmark, for dark backgrounds (viewBox 203 × 48) |
| `site/assets/brand/zarzari-logo-mono.svg` | One colour (`currentColor`): light backgrounds, print, single-colour use |
| `site/assets/brand/zarzari-symbol.svg` | Symbol only, 32 px and larger |
| `site/assets/brand/zarzari-symbol-mono.svg` | Symbol only, one colour |
| `site/assets/brand/zarzari-symbol-small.svg` | Symbol for 16 to 32 px (thicker line, larger point, same geometry) |
| `site/favicon.svg` | Browser tab icon: the small symbol on a `--color-surface-1` rounded square |
| `site/assets/brand/social-card.png` | Share image, 1200 × 630 (source: `brand/social-card.html`) |

The wordmark is drawn, not typed: stroke 4, round caps, x-height 18, cap
height 28, bowls are circles of radius 9, on the same grid as the symbol. The
interface keeps the system font stack; the wordmark is never rebuilt in a font.

## Colours

- On dark: the bell and the word in `--color-text` `#e6e9ed`, the point in
  `--color-brand` `#b39cf5` (violet). The brand token exists for the logo and
  the share image only. It is not the interface accent (`--color-accent`,
  teal, stays for links, the primary action, focus and selection) and never
  means anything on the map.
- Why violet: it is the one hue the palette does not use. It is 69° from
  severity Extreme (magenta) and 83° from the teal accent, far from the warm
  severity band, and no national weather service or emergency emblem uses it.
  Contrast on dark surfaces: 8.1 : 1 on `--color-bg`, 7.5 : 1 on surface-1,
  6.8 : 1 on surface-2, 5.9 : 1 on surface-3.
- One colour: everything in one colour, for example `#0e1116` on white, or
  `#e6e9ed` on dark, or `#0e1116` on the brand violet.
- Never put the colour logo on a light background (the violet point is
  2.3 : 1 on white). Use the mono file.

## Clear space and size

- Clear space on every side: half the height of the symbol (24 units of its
  48-unit box). Nothing else, no text or icon, inside it.
- Minimum size: full logo 22 px high (phone header); symbol 24 px; from 16 to
  32 px use `zarzari-symbol-small.svg` or the favicon. Below 16 px, nothing.
- In the map header: 28 px high on desktop (118 × 28), 22 px on phones.
- The symbol sits on the 48-unit grid with a 4-unit margin; keep that margin
  when placing it in a tile or an app icon.

## Do not

- Do not use or imitate the red cross, red crescent or red crystal emblems,
  or the logos and colours of IFRC, WMO, the UN or any government agency.
- Do not add words such as "official", "warning service", "authority" or a
  government crest next to the logo. Zarzari is not an alerting authority.
- Do not recolour the mark in severity colours (yellow, orange, red, magenta)
  or in the interface accent: severity colours mean danger levels on the map,
  and the accent means "interactive".
- Do not close the rim of the bell, fill the bell, move or remove the point,
  or add a clapper inside the bell: that turns it into the generic
  notification icon.
- Do not use a lone letter Z as a symbol for Zarzari. A single Z is read
  today as the Russian army marking.
- Do not stretch, rotate, outline, add shadows, glows or gradients.
- Do not rebuild the wordmark in another font, or set the name in another
  spelling or case ("ZarZari", "ZARZARI").

## Name

Zarzari comes from Georgian ზარი (zari), bell; the repeated form says the
ringing goes on. The dictionary also lists zari as a funeral lament, worth
knowing when the name is used in Georgian. A web search on 20 December 2026
found no logo or trademark under the exact spelling; near spellings with live
US marks are ZARZAR (swimwear, modelling) and ZAZARI (vehicle alarms). This
was a web search, not a trademark clearance.
