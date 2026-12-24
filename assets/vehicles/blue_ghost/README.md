# Blue Ghost Mission 1 lander

| File | |
|---|---|
| `blue_ghost.blend` | The model, textures packed inside |
| `build.py` | Builds it in Blender. Expects `TEX_DIR` to be defined |
| `textures.py` | Paints the textures |
| `export.py` | Saves the `.blend` and the app's `lander.glb`. Expects `BLEND` and `GLB` |
| `marks/` | Official artwork, see below |

    uv run --no-project --with numpy,scipy,pillow,resvg-py python textures.py OUT_DIR

Then run `build.py` and `export.py` in one Blender session (5.x), with those names defined first.

Shape and proportions were scaled from Firefly's published renders and drawings, and compared with
clean-room photographs. No CAD was available. Moving parts and their joints are listed in `build.py`.

## Marks

The NASA insignia and the flag are from Wikimedia Commons, and the Firefly emblem is from Firefly's own
site. They show what the real lander carried. **They are not covered by this repository's licence.**
NASA [restricts use of its insignia](https://www.nasa.gov/nasa-brand-center/brand-guidelines/), and
Firefly's emblem is its trademark. Neither organisation has endorsed this project.
