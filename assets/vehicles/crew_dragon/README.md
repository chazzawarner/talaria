# Crew Dragon

| File | |
|---|---|
| `crew_dragon.blend` | The model, textures packed inside |
| `build.py` | Builds it in Blender, after `../shapes.py` and `../docking_port.py` |
| `textures.py` | Paints the textures, with `../paint.py` |
| `marks/` | Artwork on the hull, see below |

    uv run --no-project --with numpy,scipy,pillow,resvg-py python textures.py OUT_DIR

Then, in one Blender session (5.x) with `TEX_DIR` defined, run `../shapes.py`,
`../docking_port.py`, `build.py` and `save(BLEND, GLB)`. The app loads the GLB as `ui/src/assets/crew_dragon_demo2/dragon.glb`. Before
committing the `.blend`, clean it with `../scrub.py`: Blender writes your folder names into it.

The capsule is 4 m wide, and 8.1 m long with its trunk and the nose cone shut, as SpaceX publishes. The rest was
scaled from NASA photographs of the real craft at the station (iss063e021563, iss064e027440,
iss058e027796, iss063e026772) and compared with them. No CAD was available. The insides of the thruster
ports and of the nose cone, and the back of the trunk, are guesses. Moving parts and their joints are
listed in `build.py`.

## Marks

The real capsule carries the NASA insignia, and SpaceX's and Dragon's names. None may be used freely, so
Talaria's own logo, copied from `ui/brand/`, stands where the insignia was, and the names are left out.
The flag is from Wikimedia Commons and is in the public domain.

SpaceX and NASA have not endorsed this project.
