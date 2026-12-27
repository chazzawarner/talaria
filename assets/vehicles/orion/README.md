# Orion

NASA's crewed capsule with its European service module, as it would dock on Artemis III.

| File | |
|---|---|
| `orion.blend` | The model, textures packed inside |
| `build.py` | Builds it in Blender, after `../shapes.py` and `../docking_port.py` |
| `textures.py` | Paints the textures, with `../paint.py` |
| `marks/` | Artwork on the hull, see below |

    uv run --no-project --with numpy,scipy,pillow,resvg-py python textures.py OUT_DIR

Then, in one Blender session (5.x) with `TEX_DIR` defined, run `../shapes.py`, `../docking_port.py`,
`build.py` and `save(BLEND, GLB)`. The app loads the GLB as `ui/src/assets/artemis_iii/orion.glb`. Before
committing the `.blend`, clean it with `../scrub.py`: Blender writes your folder names into it.

**Published:** the capsule is 5 m wide and 3.35 m high, the craft 7.9 m long without its docking port, and the wings
18.9 m from tip to tip, each of three panels 2 m square (NASA). The service module's body is 4.1 m across, with
24 thrusters in six pods, eight larger ones and one main engine (ESA).

**Judged by eye** from photographs that cameras on the wings took on Artemis I and II, and from NASA's pictures
of Artemis III: everything else. No CAD was available.

**Guesses:** where the pods sit along the body and which way each nozzle points, which are those of
`scenarios/artemis_iii_docking.yaml`; the docking port, copied from Crew Dragon's because both follow one standard;
the sensors beside it; the back of the wings; and the pattern of tape on the tiles, which is random. Artemis II
carried no docking port, so no photograph shows one in space.

Moving parts and their joints are listed in `build.py`. The app does not turn the wings: nothing in the run says how
they would point.

## Marks

The real craft carries NASA's insignia and logotype, and ESA's. None may be used freely, so Talaria's own logo,
copied from `ui/brand/`, stands where the insignia was, and the rest are left out. The flag is from Wikimedia
Commons and is in the public domain.

NASA, ESA, Lockheed Martin and Airbus have not endorsed this project.
