# Starbase, Pad 2

25.99705° N, 97.15807° W, in Texas. The origin is on the ground under the middle of the tower.

| File | |
|---|---|
| `ground.py` | Cuts the images below into `near`, `mid` and `wide.webp` in `ui/src/assets/starship_flight15/` |
| `build.py`, `starbase.blend` | The tower, its arms and the launch mount, built as [the ship is](../../vehicles/starship/README.md) into `starbase.glb`. It has no textures |

| Image | Source | Rights |
|---|---|---|
| 1 km and 7 km wide | National Agriculture Imagery Program, 14 October 2024, 0.6 m a pixel. USDA | Public domain |
| 120 km wide | Landsat 9, 18 December 2023, 30 m a pixel. USGS | Public domain |

`ground.py` fetches both from Microsoft's Planetary Computer, without an account. The satellite image is recoloured
to match the aerial one, and its shallow sea made bluer.

**The tower.** Height, outline and which way it stands are from OpenStreetMap (© OpenStreetMap contributors, ODbL);
arms, pads and cladding were judged from SpaceX's webcast of flight 15. The arms' length, trusses, truck and the
launch mount are guesses, and so is everything on the ground that stands up in life and lies flat here.
Pad 1's tower is a second copy without arms.

SpaceX, USDA and USGS have not endorsed this project.
