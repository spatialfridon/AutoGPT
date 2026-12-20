# Zarzari logo concepts

Three candidates for the mark of Zarzari (the product formerly called capF).
Open [preview.html](preview.html) to compare them. Nothing here is applied to
the site until the owner picks one; `docs/design/brand.md` still describes the
capF logo in use.

| Folder | Idea |
|---|---|
| `1-strike/` | The bell seen from below at the instant of the strike: a ring, and a point touching its inner edge. |
| `2-zari/` | The bell in profile as one open line, with the person (and clapper) under it. Georgian ზარი (zari) means bell. |
| `3-reach/` | Two rings opening towards a source point; a signal spreading one way. |

No concept uses the letter Z as a symbol: a lone Z is read today as the
Russian army marking.

## Construction

- Every symbol is drawn by hand in SVG on a 48 × 48 grid with a 4-unit safe
  margin (ink stays inside 4 to 44). No images, effects, gradients or glows.
- Colour rule shared by all three: the structure is `--color-text` `#e6e9ed`;
  the one point where the alert is (the strike, the person under the bell, the
  source) is the accent. In one colour everything is `currentColor`.
- The wordmark is drawn, not typed, with the same construction as the earlier
  capF wordmark: stroke 4, round caps, x-height 18 (y 19 to 37), cap height 28
  (y 9 to 37), bowls are circles of radius 9. The interface itself keeps the
  system font stack from `site/tokens.css`.
- Files per concept: `symbol.svg` (32 px and up), `symbol-small.svg` (16 to
  32 px: thicker strokes, same geometry), `symbol-mono.svg` and
  `symbol-small-mono.svg` (`currentColor`), `logo.svg` and `logo-mono.svg`
  (symbol + wordmark), `favicon.svg` (small symbol on a `--color-surface-1`
  rounded square, as the current favicon).

## Proposed accent token

`--color-brand: #b39cf5` (violet). The brief excludes the current teal accent,
any blue and the severity colours; the status colours carry meaning. Violet is
the one hue the palette does not use (hue 256°, 83° from the teal accent, 69°
from severity Extreme). Contrast: 8.1 : 1 on `--color-bg`, 7.5 : 1 on
surface-1, 6.8 : 1 on surface-2, 5.9 : 1 on surface-3, so it would also pass
AA for links and focus if the site accent later follows the logo. On white it
is 2.3 : 1, so on light backgrounds the logo is used in one colour, as the
brand guide already requires. The token is added to `site/tokens.css` only
after a concept is chosen.
