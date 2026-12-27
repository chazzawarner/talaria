# PROBA-1

ESA's small satellite of 2001, which ClearSpace-1 is to catch and take down. It was not built to be caught.

| File | |
|---|---|
| `proba_1.blend` | The model, textures packed inside |
| `build.py` | Builds it in Blender, after `../shapes.py` |
| `textures.py` | Paints the textures, with `../paint.py` |

It is built like [the servicer](../clearspace_1/README.md). The app loads the GLB as `ui/src/assets/clearspace_1/proba_1.glb`.
The origin is the middle of the box, and x comes out of the end that is approached.

**Published:** 60 by 60 by 80.5 cm without its launch ring (OHB, July 2026).

**Judged by eye** from ESA's pictures: solar cells on the sides, bright edges, insulation, two cameras in one end.

**Guesses:** the launch ring's size, 34 cm across and 34 mm proud; the openings in the sides; which sides are which; the layout of
the cameras. The ring is drawn but the simulation knows nothing of it: there the craft is a plain box. It is approached from the ring's
end here. The mission may choose either end.

ESA's mark is left out, because it may not be used freely. ESA has not endorsed this project.
