# Blue Ghost Mission 1 lander

| File | |
|---|---|
| `blue_ghost.blend` | The model, textures packed inside |
| `build.py` | Builds it in Blender. Expects `TEX_DIR` to be defined |
| `textures.py` | Paints the textures |
| `export.py` | Saves the `.blend` and the app's `lander.glb`. Expects `BLEND` and `GLB` |
| `marks/` | Artwork on the foil, see below |

    uv run --no-project --with numpy,scipy,pillow,resvg-py python textures.py OUT_DIR

Then run `build.py` and `export.py` in one Blender session (5.x), with those names defined first.

Shape and proportions were scaled from Firefly's published renders and drawings, and compared with
clean-room photographs. No CAD was available. Moving parts and their joints are listed in `build.py`.

## Marks

The real lander carries the NASA insignia and Firefly's emblem. Neither may be used freely, so this one has
stand-ins in the same places: Talaria's own logo, copied from `ui/brand/`, and a tracking target. The flag
is from Wikimedia Commons and is in the public domain.

Firefly and NASA have not endorsed this project.
