# Perseverance and its descent stage

The two craft of Mars 2020 as they were on 18 February 2021, and the bridles between them. Both are in one
file, so that they share their textures.

| File | |
|---|---|
| `perseverance.blend` | The models, textures packed inside |
| `build.py` | Builds them in Blender, after `../shapes.py` |
| `textures.py` | Paints the textures, with `../paint.py` |

    uv run --no-project --with numpy,scipy,pillow,resvg-py python textures.py OUT_DIR

Then, in one Blender session (5.x) with `TEX_DIR` defined, run `../shapes.py`, `build.py` and
`save(BLEND, GLB)`. The app loads the GLB as `ui/src/assets/perseverance/perseverance.glb`. Before
committing the `.blend`, clean it with `../scrub.py`: Blender writes your folder names into it.

The axes are the simulation's: x forward, y left, z up. The parts, each with its joint at its origin:

| Part | Origin |
|---|---|
| `stage` | Its centre of mass, where the bridles meet |
| `bridle` | One end; one metre long along x, to be stretched |
| `body` | The rover's recorded point, 0.85 m above the ground it stands on |
| `rocker_left`, `rocker_right` | On the body; each carries its `front_*` and `rear_*` |
| `front_*`, `rear_*` | The hinges that fold; `rear_*` carries `bogie_*` |
| `bogie_*` | Between the middle and rear wheels |

The legs are built down. One `wheel` mesh is shared by all six.

**Published:** the wheels' places and size (NTRS 20140003460 for Curiosity's, 52.5 cm across for this rover);
the outer engines' lean (22.5°) and the inner ones' (5°); a rover about 3 m long, 2.7 m wide and 2.2 m tall.

**Measured:** where the engines are, from Figure 2 of Sell et al., AAS 13-424, a drawing of Curiosity's stage.

**Judged by eye** from NASA's photographs of both craft before launch, from a drawing of the landing, and from the
picture the stage took of the rover on its bridles: the shape of the stage's frame, tanks and foil, the rover's
body, deck, mast, arm, power source, legs and wheels.

**Guesses:** the boxes, pipes and brackets on the stage, the shape of its radar antennas, how the mast and arm are
folded, the wheels' spokes, and how far the legs fold (35°). The real front wheels are stowed turned inwards;
these are not.

## Marks

Photographs show the marks of NASA and JPL, a flag, name plates and other logos. None of the marks may be used
freely, so all are left out. No picture or model of theirs is in this folder.

NASA and JPL have not endorsed this project.
