# Frames

Use the registered name where the [SANA registry](https://sanaregistry.org/r/orbit_relative_reference_frames/)
has one ([celestial frames](https://sanaregistry.org/r/celestial_body_reference_frames/) are listed
apart). Otherwise write down here the origin, the axes, whether it rotates, and how to reach the
nearest registered frame.

| Name | Registered | Origin | Axes | Rotates |
|---|---|---|---|---|
| `mars_local_enu` | No | The ground datum of the scenario, usually the landing target | x east, y north, z up | No |
| `LVLH_ROTATING` | Yes | The target | Z towards the planet; Y against the orbit's axis; X = Y x Z, along the path for a circle | With the target's orbit |
| `ICRF` | Yes | The planet the scenario names | Fixed to distant sources | No |
| `moon_site_enu` | No | The ground at the landing site, at the site's radius | x east, y north, z up, as they are at the site | With the Moon |
| `earth_site_enu` | No | The ground under the middle of the launch tower | x east, y north, z up | No: the Earth's turning is left out |
| `target_start_inertial` | No | The target's centre of mass when the run starts | The target's body axes at that moment; x along its docking axis, the way the chaser flies | No |

**`mars_local_enu`** is flat and not tied to a real place: "east" is a name for x. The nearest
registered frame is `SEZ_ROTATING`: S = -y, E = x, Z = z. That one turns with the planet and ours does
not, so the conversion holds only while the planet's turning can be ignored.

**`LVLH_ROTATING`** holds rendezvous states relative to the target. Velocities are those seen from the
turning frame. Published equations often use these axes without the name. Beware `RSW_ROTATING`, whose
first axis points away from the planet.

**`ICRF`** is where both craft are flown. The orbit's plane is taken as ICRF's X-Y plane: with a point
mass for a planet, no direction differs from another.

**Docking with the station** uses both. Rows are in `LVLH_ROTATING` about the station's centre of mass, and its
position is in `ICRF`. Each craft's body axes have x out of its docking port, and z towards the Earth when level.
Contact is computed among axes that fall round the planet with the station's starting state but do not turn. They
are used only inside the run and are never recorded.

**Filling a Starship** does the same, about the receiving ship's dry centre of mass as it flies on. Each ship's body axes start at its
dry centre of mass, with x out of the back, where it docks, and z out of the nose. Heights of liquid are measured from the skirt.

**Artemis III** does the same about Starship. Here its port is on its nose, so its body axes have x out of the nose and z out of the belly, which faces
the Earth when level. Loads through the hooks are on Orion, about the port, along Starship's axes.

**ClearSpace-1** does the same about PROBA-1's centre of mass, which is not the middle of its box. The servicer's body axes start at its
centre of mass, with x out of the deck and y towards its first arm. PROBA-1's have x out of the end that is approached, along the box's edges. When they meet, the
z axes agree and the x axes are opposed. The force on PROBA-1 is along its own axes.

**Perseverance** lands in `mars_local_enu`, flat, with its origin where the rover is to touch the ground. The ground slopes through that point. Both
craft's body axes have x ahead, y to the left and z up, and are parallel while the rover is latched to the stage. Positions of the stage are of its
centre of mass; so are those of the rover. The axes do not turn with Mars: at the 85 m/s it starts with, that leaves out 0.012 m/s² at most.

**`moon_site_enu`** is flat: far from the site its x runs above the curved ground. Velocities are those
seen from the turning Moon. Its nearest registered frame is `SEZ_ROTATING`, with S = -y, E = x, Z = z. To
reach `ICRF`, the run takes the Moon's pole as ICRF's Z axis, and the site's meridian as X when the run
starts. The real pole is about 24° away; with a point mass for a Moon it makes no difference.

**`earth_site_enu`** is flat, for flights of a few kilometres and minutes. Its nearest registered frame is
`SEZ_ROTATING`, with S = -y, E = x, Z = z. Things about the tower are measured along its arms (the way they point, at
the scenario's bearing from north), across them (to their left) and up. A ship's body axes have z out of its nose
and x out of its belly.

**`target_start_inertial`** stays put when the target moves off. There is no planet, so it has no
orientation in the sky and nothing registered to convert to.

## Attitude

Quaternions are scalar first and take body axes to world axes. CCSDS attitude messages
([504.0-B-2](https://ccsds.org/Pubs/504x0b2.pdf)) put the scalar last and name the two frames, from
`REF_FRAME_A` to `REF_FRAME_B`. An export would have to get the direction right as well as the order.
Talaria does not write CCSDS messages; [open question 22](open-questions.md).
