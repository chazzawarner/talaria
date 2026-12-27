# Starship

The upper stage, third version, as flown on flights 12 to 16.

| File | |
|---|---|
| `starship.blend` | The model, textures packed inside |
| `build.py` | Builds it in Blender, after `../shapes.py` |
| `textures.py` | Paints the textures, with `../paint.py` |

    uv run --no-project --with numpy,scipy,pillow,resvg-py python textures.py OUT_DIR

Then, in one Blender session (5.x) with `TEX_DIR` defined, run `../shapes.py`, `build.py` and
`save(BLEND, GLB)`. The app loads the GLB as `ui/src/assets/starship_flight15/starship.glb`. Before
committing the `.blend`, clean it with `../scrub.py`: Blender writes your folder names into it.

SpaceX publishes 52.1 m by 9 m. Other sizes are measurements from photographs, taken as facts from
[spacecraft-models/starship](https://github.com/spacecraft-models/starship); none of its models, text or images
is used here. The result was compared with SpaceX's webcast of flight 15. No CAD was available.

**Parts** are listed in `build.py`, each with its origin at its joint. For a tanker or a lunar lander, leave out
`tiles` and `flap_0` to `flap_3`: `hull` is a whole steel ship without them.

**Guesses:** which way the pattern of engines faces, everything above the nozzles, inside the skirt, the hinges, the
cameras, and where heat has coloured the steel. Tiles are 0.25 m across flats; real ones are cut to fit at
the edges, and ours are not. Static wicks and small vents are left out.

## Marks

The real ship carries SpaceX's X and its own number. Neither is here.

SpaceX has not endorsed this project.
