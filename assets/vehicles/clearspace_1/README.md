# ClearSpace-1

The servicer that is to catch PROBA-1 with four arms and take it down. **Planned for 2030, not flown and not yet built.**

| File | |
|---|---|
| `clearspace_1.blend` | The model, textures packed inside |
| `build.py` | Builds it in Blender, after `../shapes.py` |
| `textures.py` | Paints the textures, with `../paint.py` |

    uv run --no-project --with numpy,scipy,pillow,resvg-py python textures.py OUT_DIR

Then, in one Blender session (5.x) with `TEX_DIR` defined, run `../shapes.py`, `build.py` and
`save(BLEND, GLB)`. The app loads the GLB as `ui/src/assets/clearspace_1/servicer.glb`. Before
committing the `.blend`, clean it with `../scrub.py`: Blender writes your folder names into it.

Its axes are the simulation's: x out of the deck, y towards the first capture arm, the origin at the centre of mass.
The arms are separate parts: `capture_0`, `capture_1`, `capture_2` and `blocker_0`. Each has its joint at its origin, runs along its
own x, turns about its own z and opens towards +y. One of each is stored, and drawn twice.

**Published:** 3.9 by 3.9 by 2.5 m with everything out, two capture arms and two blockers of one link each
(OHB, July 2026); a six-sided body with six panels of about 1 m² (Woicke et al., April 2025).

**Judged by eye** from ESA's three pictures of November 2026, which are drawings and not photographs: the foil, the
crown of panels, the white deck with its cut corners and pads, the shape of the arms' links and joints, the boom with its camera.

**Guesses:** the arms' lengths, joints and places, and where the thrusters are and which way they point, which are those of
`scenarios/clearspace_1_proba_1.yaml`; the plates and sensors on the deck; the back, which no picture shows.

## Marks

ESA's pictures show flags and the marks of ESA, ClearSpace and OHB. None of the marks may be used freely, so all are left out.
No picture or model of theirs is in this folder.

ESA, ClearSpace and OHB have not endorsed this project.
