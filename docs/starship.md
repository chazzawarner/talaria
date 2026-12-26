# Starship Flight 15

SpaceX's Ship 42 fell belly first towards Starbase, Texas, on 14 November 2026, flipped upright on three
engines, and came to rest on the arms of the launch tower at about 21:20 UTC. SpaceX's own
[mission page](https://www.spacex.com/launches/starship-flight-15) says it was caught, and so does the
[next flight's](https://www.spacex.com/launches/starship-flight-16) of Ship 43 on 22 December.
`scenarios/starship_flight15.yaml` flies Ship 42's last 35 seconds again, from 2.6 km above the arms to rest.

    uv run talaria run scenarios/starship_flight15.yaml

`scenarios/starship_engine_out.yaml` is the same flight with an engine that never lights, which its software is
not told. It is meant to fail: it misses the arms.

## The catch

Real times are before the last engine stopped, read from the webcast frame by frame, to about 0.1 s.

| | Real | Flown here | Is the match by construction? |
|---|---|---|---|
| Speed of the steady fall | 97 to 99 m/s, from the altitude shown | 98.6 m/s | Partly: the drag is worked out, but the mass was inferred |
| First engine lit | 18.6 s before | 19.2 s before | Yes: spacing and phase lengths are the real ones |
| Three engines to two | 7.6 s before | 8.2 s before | Yes |
| Two engines to one | 1.3 s before | 1.9 s before | Mostly: it follows from when the pins touch |
| Altitude, 18 readings from 1950 m to 150 m | [Listed in the scenario](../scenarios/starship_flight15.yaml) | 13 m rms, 22 m at worst | Partly: ignition height, times, and the display's zero and delay are fitted |
| Leans back past upright | 15 to 25°, judged by eye | 21° | Yes: ordered |
| Last engine stops after touching | Yes | 1.3 s after | Yes |
| Touch, from the middle of the catch | Not published | 0.77 m along the arms, 0.04 m to one side | |

The altitude shown has an unknown zero and an unknown delay. The comparison finds both, 159 m and 1.0 s, and what is
left is the shape of the curve. That still fails a flight 2 s or a tenth of the speed out, but not a finer error: one
lit 117 m lower passed it, by 0.2 m, and failed on the length of its burn.

## Where the numbers come from

| | |
|---|---|
| **Published** (SpaceX) | The catch and its approximate times, length 52.1 m, diameter 9 m, six engines of which three swivel, that the last engine stops after the arms are touched |
| **Measured by us from the webcast** | Altitudes and engine changes above, how far it leans |
| **Measured by others from photographs** | Flaps, hinges, catch pins and tile line, in [open measurements of Starship](https://github.com/spacecraft-models/starship); drift, approach along 153° and where the arms hold it, in an [independent reconstruction](https://ship-42-catch.netlify.app/); the tower's outline, in OpenStreetMap |
| **Reported, not confirmed** | Thrust 250 t and specific impulse 333 s of each engine, throttle down to 40%, swivel 15° |
| **From papers** | [Jorgensen's method for slender bodies](https://ntrs.nasa.gov/citations/19770026166) (NASA TR R-474) for the hull, and its figures for flat plates for the flaps; inertia scaled from [Chen et al.](https://arxiv.org/abs/2508.06520) |
| **Inferred** | Mass 175 t when the burn begins, from three engines near their least throttle; centre of mass 20.8 m up |
| **Chosen** | 21 t of propellant to land with, flap and engine rates 30°/s, throttle rate, where the engines stand and which way their pattern faces, the arms' springs, dampers and 0.5 m of give, friction 0.3, cold gas for roll, every bandwidth, still air |

Masses matter most and are least certain: SpaceX has published none for a ship that lands. The fall speed supports
the pair of mass and drag, not either alone.

## The air

The hull is 40 slices. Each feels crossflow drag, and a potential-flow push where the hull narrows. Each flap is a flat
plate that turns about its hinge. Basilisk applies it, and the lab adds it up again as a check. Nothing is fitted.

Drag coefficient, over the hull's cross-section, against Chen et al.'s flow solver:

| Angle of attack | Solver | Ours |
|---|---|---|
| 80° | 5.20 | 4.61, 11% low |
| 90° | 4.60 | 4.58 |
| 100° | 4.55 | 4.39 |

From 30 to 70° ours gives 25 to 45% too little lift and drag, and about half the turning moment.

So it can be trusted near broadside, where the ship falls, and not in the middle of the flip. A test doubles the
part that is weak, tells the flight software nothing, and the ship is still caught: engines dominate there. It knows
nothing of Mach number, so it must not be used above about Mach 0.4, nor of exhaust blowing against the flow.

## Guidance and control, not SpaceX's

SpaceX has not said how it does this. Flaps hold the belly to the air and tilt it a little to steer along the
arms. The flip follows a smooth turn, worked out beforehand, with the engines swivelled to match. Then each phase is
planned once, when it starts: D'Souza's law upwards, and least jerk along the ground, because a
50 m ship cannot change its lean at once. On its last engine it comes down at 0.9 m/s until it touches,
then stands up straight for 1.25 s before the engine stops.

Both plans are checked against solvers that know nothing of the formulas.

## Limits, and why

Set before the results they judge, and not changed since.

| Check | Limit | Why |
|---|---|---|
| Steady fall: push of the air over weight | 2% from what thinning air asks for | Else the flip starts from a fall still changing |
| End of the flip | 10° from orders | Beyond it the lean planned next starts wrong |
| Peak turn rate | 60°/s | The nose, 31 m out, would feel over 3 g |
| Sink rate at the touch | 1.5 m/s | The arms can stop it within their 0.5 m |
| Drift at the touch | 0.5 m/s | A pin slides 0.3 s before friction holds it |
| Along the arms | 2 m | Pads are 16 m long. Also about where the real one was held |
| Across the arms | 0.2 m | Pins stand 0.34 m out from the hull, with 0.05 m to spare each side |
| Lean | 5° | Standing on one engine off the middle takes 3.5° |
| Twist | 3° | Turns a pin 0.25 m along its pad |
| Load on the arms | 3 weights | Chosen |
| Rest | 5 mm/s, both pins on, arms' springs within 0.2% of weight | |
| Air, twice | 1e-6 of weight | Two programs, one method |
| Speed not accounted for | 0.1 m/s in 100 | |
| Half the step | First touch moves under 5 cm | A quarter of the tightest gate |
| Altitude, rms | 20 m | The display shows steps of 100 m |
| Length of the burn | 1 s | Published times are whole seconds |

## Where it does not match, or cannot be compared

- **Sideways speed.** The reconstruction gives about 50 m/s of drift after the flip and a stop 200 m up beside the
  arms, then a slide in. Ours reaches 43 m/s and comes in on one curve.
- **It rocks a little.** Ours swings from its pins by up to 3° when the engine stops, is within 1° after 15 s and
  still after 25 s. The real one looks steadier. How its arms hold the hull is not published. Holding the engine
  longer would steady ours more, but its burn is already 0.6 s longer than the real one.
- **The arms do not close.** They wait shut. The real ones swung in at the end.
- **Weather.** It was cloudy, and the wind is not known. Ours flies in still air.
- **Propellant, loads and turn rates** have no published record. 15.3 t burned here is unconfirmed.

## Where Talaria falls short

**What it lacked, and what was added.** No problem had an atmosphere, a flap, or anything to land on but ground.

| Added | Where | For the next scenario |
|---|---|---|
| Air on a slender body with hinged plates, in Basilisk | `packages/basilisk/cpp/air.h`, `Scene::fly_in` | Anything that falls through air below Mach 0.4 |
| The same air for flight software and checks | `packages/lab/src/talaria_lab/air.py` | Mars 2020 needs other coefficients, by Mach number |
| Mass that falls as propellant burns, in a scene | `packages/basilisk/src/scene.rs` | Refuelling |
| Engines that swivel, sharing force and torque | `packages/lab/src/talaria_lab/gimbal.py` | Any craft with a cluster |
| Fall, flip, phases and capture | `packages/lab/src/talaria_lab/flip_flight.py` | A Starship on the Moon can use the phases |
| A ship whose parts come off | `assets/vehicles/starship/` | Tanker and lunar lander: leave out `tiles` and `flap_*` |
| A daytime sky, ground from images, exhaust in air | `Starbase.tsx` and `Flame.tsx` in `ui/src/panels/` | Any launch site |

**What it still cannot do.** Each was tried by changing one thing the flight software is not told, or cannot use:

- **Any crosswind.** 3 m/s across the arms is a miss. In the fall a round hull banked is the same round hull, so the
  flaps steer only along it. It would have to yaw. Wind along the arms is survived at 3 m/s and not always at 5.
- **Any engine lost.** Whichever of the three fails to light, it misses. The real ship can choose others.
- **Air that is not as believed.** 5% thicker is caught within every limit. 5% thinner lands 0.22 m to one side, past
  the 0.2 m gate. At 10% either way it touches twisted, hangs by one pin, and fails.
- **Room to spare.** Three engines at 42% are near their least throttle, 40%, so there is little to give back. Lighting
  100 m late, or starting with 8 t less propellant, runs the tank dry.
- **Replanning.** Phases keep to a timetable. A guidance that searches for its own ignition height would mend several
  of these. D'Souza's law alone could not fly it: it knows nothing of how slowly a long ship turns.

**What is not modelled:** sensors, propellant that sloshes, a centre of mass that moves, exhaust meeting the air,
Mach number, hull or arms touching anything but the pins, arms that move, the Earth's turning, heat.

## What is drawn and not simulated

Exhaust, haze and light are invented. The ground is [real images](../assets/sites/starbase/README.md) from 2023 and
2024, before the launch mount was finished. The sun is where it was for the aerial photograph; on the
day it was cloudy. The [ship](../assets/vehicles/starship/README.md) and
[tower](../assets/sites/starbase/README.md) say which parts are guesses. The legend says so too.
