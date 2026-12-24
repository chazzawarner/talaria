# Starship's Docking Port

What the lunar lander test article of Artemis III adds to `../starship/`: a passive docking port on a collar at
the tip of the nose.

| File | |
|---|---|
| `port.blend` | The model, textures packed inside |
| `build.py` | Builds it in Blender, after `../shapes.py` and `../docking_port.py` |

It uses `metal_base` and `metal_orm` of `../orion/textures.py`. Build it as described there. The app loads the GLB as
`ui/src/assets/artemis_iii/port.glb` and puts it on the ship's own model, whose axes it shares.

NASA's pictures of the mission (*07 06 26 Artemis3_composite*, July 2026) show an ordinary Starship of the third
version, flaps and tiles and all, with Orion at the tip of its nose on a small dark collar. That is all that is
published. **Guesses:** how long and wide the collar is, and so that the docking plane is 52.6 m above the skirt;
the ribs and bolts; and the inside of the port, which follows the public docking standard.

SpaceX and NASA have not endorsed this project.
