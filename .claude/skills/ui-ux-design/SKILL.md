---
name: ui-ux-design
description: Design standards and checklists for every screen in this repository. Use for tickets labelled design, design reviews of pull requests labelled ui, and any change to what users see.
---

# UI/UX design standards

The design system is docs/design/system.md; the tokens the code uses are in site/tokens.css. Specs live in docs/design/. Brand: docs/design/brand.md.

## Standards (the owner's, do not weaken)

1. **Dark theme first.** It is the owner's preference and the default for everything we build. A light theme is optional and comes second.
2. **Dark done properly.** Deep neutral backgrounds, not pure black. Text is off-white, not pure white. Two or three surface levels show depth. One accent colour, used sparingly.
3. **Colour meaning is separate from the accent.** One colour each for good, warning and critical, readable on dark backgrounds and never the only signal: pair colour with an icon or a label.
4. **Contrast meets WCAG AA at minimum:** 4.5 to 1 for body text, 3 to 1 for large text and interface elements.
5. **Typography.** One clear type scale, at most two font families, generous line height, numbers aligned in tables (tabular figures).
6. **Layout.** A consistent spacing scale, clear visual hierarchy, nothing crowded. The most important thing on the screen is obvious within three seconds.
7. **States of controls.** Every interactive element has hover, focus, active and disabled states. Keyboard focus is always visible.
8. **Phone.** Touch targets at least 44 pixels, no sideways scrolling.
9. **Screen states.** Every screen has designed empty, loading and error states. No blank screens and no raw error text.
10. **Maps and charts** get the same care: a dark basemap, readable labels, a legend, colours that people with colour blindness can tell apart.
11. **Motion** is subtle and respects the reduced-motion setting.
12. **Plain language** in every label, button and message. A button says exactly what it does.
13. **Simple beats decorative.** No gradients, glows or effects without a purpose.
14. **Tokens only.** Developers build from the spec and the tokens. No hard-coded colours or sizes in components (`site/*.css` except tokens.css, `site/*.js`).
15. **Honest imagery.** No AI-generated images, fake screenshots or stock imagery. Icons come from one open icon set: Lucide (ISC), in site/assets/icons/sprite.svg. Real data or clearly labelled sample data only.
16. **Trust.** Nothing may suggest the product is an official warning authority. Every alert names its issuing authority and links to the original.

## Design spec checklist (job A)

A spec in docs/design/<TICKET-KEY>.md has:
- User goal in one or two sentences, and what must be obvious within three seconds.
- Layout on phone (390 px) and desktop (1440 px), with a simple sketch.
- Components, named as in system.md, with the tokens they use.
- States: empty, loading, error, success, plus any special ones.
- Behaviour: keyboard, focus, motion, what happens on small screens.
- Copy: every label, button and message, in plain words.
- New tokens, if any, added to site/tokens.css with their contrast checked.

## Design review checklist (job B)

Look at the phone and desktop screenshots first, then the code. For each point, pass or a fix:
1. Matches the spec: layout, components, copy.
2. Dark theme as above; one accent; status and severity colours never alone.
3. Contrast AA (tests/test_design_system.py checks the tokens; check anything new by eye and by value).
4. Hierarchy: the most important thing is obvious within three seconds.
5. Spacing from the scale; nothing crowded, nothing cut off, no sideways scrolling at 390 px.
6. Touch targets 44 px; visible focus; hover, active, disabled states exist in the CSS.
7. Empty, loading and error states exist and use designed cards, not raw text.
8. Maps: dark basemap, labels readable, legend present, attribution visible.
9. No literal colours or sizes in components; tokens used.
10. Motion subtle; `prefers-reduced-motion` respected.
11. No AI or stock imagery; icons from the one set.

Write fixes so a developer can act without asking: screen, component, file, what is wrong, what it must become.

## Screenshots

The design review workflow renders the page with `python scripts/design-screenshots.py site _site <dir>` (Playwright, Chromium) after `scripts/build-site.sh _site`, and publishes the images to the `design-screenshots` branch so they show in the pull request. Mock-ups render with `python scripts/design-screenshots.py mockups . docs/design/mockups/screenshots`.
