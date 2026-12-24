# Starship docking gear

What a tanker needs on top of [Starship](../starship/): four docking probes and two propellant lines. The ship that
is filled needs nothing extra, as its drogues and plates are part of `starship/`.

| File | |
|---|---|
| `docking.blend` | The model, textures packed inside |
| `build.py` | Builds it in Blender, after `../shapes.py` |
| `textures.py` | Paints the textures, with `../paint.py` |

Build it as [Starship](../starship/README.md) is built. The app loads the GLB as
`ui/src/assets/starship_refuelling/docking.glb` and hangs it on the same `starship.glb` that lands, so there is no
second copy of the ship.

**Parts** are listed in `build.py`, each with its origin at its joint.

**Known:** SpaceX says that the third version has four docking drogues and propellant connections on its lee side, and that
tankers add probes. Its [animation](https://www.spacex.com/updates/#moon-and-beyond) shows two ships back to back, noses the same
way, on four slim tripods. The renders were compared with it by eye.

**Guesses:** every size, how the probes fold and give, the housings, the heads, and that propellant crosses through the
plates that the ground uses.

There are no marks on it. SpaceX has not endorsed this project.
