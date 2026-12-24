# Icons

**Origin:** solid, chosen over outline and duotone because it matches the Play button, the logo and
reads best at 16 px. Rounding follows the buttons.

**Rules, in viewBox units**

| Trait | 16 grid | 12 grid |
| --- | --- | --- |
| Used for | buttons | `tick` and `cross`, beside text |
| Live area | 12 to 14 | 9 to 10 |
| Lines and bars | 2 thick, round ends (`pause` bars are 3) | 2.2 thick, round ends |
| Corners | 1 on small shapes, 3 on containers | |
| Smallest gap | 1.5 | |

One tone, `currentColor`, straight on. Detail is made with gaps, never inner lines. No modifiers yet.
Arrowheads are solid right-angled triangles with 0.7 to 1 rounding.

**Sizes:** draw at 16 or 12, unscaled. The 12 grid was chosen for slots that were 11 px, so that edges
land on pixels.

**Decisions**

- Pass and fail differ by shape as well as colour.
- Buttons whose words are already clear stay as words.
- `arrow-loop` is for resetting one setting.

**Neighbours to draw beside:** `sidebar`, `step-forward`, `arrow-loop`.

# Logo

`brand/talaria.svg`, at every size. `brand/talaria-white.svg` is the same drawing in white, for places that
show it as an image on a dark background, such as the T3 Code sidebar. A lander braking along its path, heading right. The plume is a
teardrop, and the dashes after it are the path ahead.

- Drawn after the lander in the 3D view: stepped body, splayed legs, flat foot pads.
- One line thickness for legs, feet and dashes. The teardrop is twice that at the engine and narrows to
  exactly that at its round tip. Body corners have a radius of half of it.
- One gap, two thirds of the line thickness: body to teardrop, teardrop to dash, dash to dash.
- The teardrop and dashes follow one curve. It leaves straight out of the engine, on the lander's
  centreline, and bends right all the way along.
- On the 64 canvas the artwork fits a circle of radius 29, moved 1.5 down and right of centre because the
  lander is heavier than the tail. It stays inside the canvas circle, so it can be cropped round.
- Exact centring was tried and looked high and left.

**Colour:** `brand/talaria-colour-on-dark.svg` (white lander) and `brand/talaria-colour-on-light.svg` (black
lander) are the main logo. One gradient runs from the engine to the last dash, #ffc400 to #ff6a00 at 45% to
#e8212b: exhaust cooling along the path. The single-colour files are for places that allow only one colour.
The red end is the one exception to red meaning failure in the app; it stays inside the logo. The gradient has
an id, so do not inline the same file twice on a page; use an `<img>`.

**Wordmark:** `brand/talaria-wordmark-on-light.svg` and `-on-dark.svg`, the coloured logo beside the name in
lower case. The letters are outlines of Inter Display, weight 600, set 2.5% tight, so no font is needed. It was
designed in the Mac's system font, San Francisco, whose licence does not cover logos; Inter (SIL Open Font
License) is its closest free equivalent. The logo is 48 high to 44 of type, 12 apart.
