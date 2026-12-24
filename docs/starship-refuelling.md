# Starship refuelling

**No ship has filled another in orbit.** SpaceX and NASA plan it for early 2027, so this page has no flight to compare
with. `scenarios/starship_refuelling.yaml` flies what they have described: a tanker comes up from 100 m below another
Starship, docks back to back, pushes gently to settle the propellant, and moves 100 t of it across.

    uv run talaria run scenarios/starship_refuelling.yaml

`scenarios/starship_refuelling_unsettled.yaml` pushes twelve times more gently, and for 10 s instead of 180. It is
meant to fail: the valves open before the liquid has reached the outlets.

## The questions, and the answers

**Can the pair hold its attitude while the propellant moves?** Yes, easily. The worst error is 0.74°, just after contact, before anything
flows. The pair's centre of mass moves 2.2 m along the ships. A pilot who is not told so still holds 1.9°.

**What does settling cost?** It depends far more on how hard and how long they push than on anything else:

| Push | Flow | Used to settle | Used while it flows | |
|---|---|---|---|---|
| 1e-3 g | 100 kg/s | 1,166 kg | 6,488 kg | The scenario |
| 1e-3 g | 1,000 kg/s | 1,166 kg | 711 kg | |
| 1e-4 g | 100 kg/s | 117 kg | 655 kg | |
| 1e-4 g | 1,000 kg/s | 117 kg | 91 kg | |
| 1e-5 g | 100 kg/s | 12 kg | 70 kg | Fails: 180 s is too short to settle |

At a milli-g, the most often quoted figure, 7.7 t is spent to deliver 100 t. That is with cold gas at a specific impulse of 70 s,
which is chosen. The cost goes as one over it.

**Climbing settles the tanker's own propellant.** Not expected, and simple once seen. To climb straight up at 0.2 m/s in orbit
the tanker must push along its length at 2nv, or 4.6e-4 m/s², against the Coriolis effect. That gathers its liquid at the outlets
before it docks. The first scenario meant to fail passed because of this, and had to start from closer.

## What can be compared

| | Others | Flown here | Is the match by construction? |
|---|---|---|---|
| Push while it flows | "Milli-g", SpaceX | 1.0e-3 g | Yes |
| Amount | 100 t or more, SpaceX | 100 t | Yes |
| Ships back to back, noses the same way, four probes, tanker below | SpaceX's animation | The same | Yes |
| Rate | About 53 kg/s: 5 t in about 95 s inside one ship, Starship flight 3 | 100 kg/s | No match: chosen faster |
| Time to settle | 20 to 40 s at 1.2e-3 g, Titan-Centaur | 39 s at 1.0e-3 g, for the receiver's liquid to fall 7.6 m | No, but only the order of magnitude means anything |
| Smallest push that settles | Centaur has coasted settled at 8e-5 g and been controlled at 1e-5 g | Settled at 8e-5 g, if given time | No, but weak evidence |
| Push of liquid through a turning pipe | Euler's turbine equation, from any textbook | Within 0.2% | No |
| Propellant used by the push | Rocket equation, by hand | Within 2% | No |
| Time for the climb to settle the tanker | Free fall at 2nv, by hand | Within 5% | No |

**The Centaur comparison is loose.** Most of its liquid had stayed at the bottom, so its 40 s was not a fall
through a whole tank, and the tank's length was not found.

**A disagreement not resolved.** [Kutter and others](https://doi.org/10.2514/6.2006-4436) say that a 100 t depot settles at 1e-4 g on 100 lb of gas an hour. That needs a
specific impulse near 790 s, which no warm gas has. Ours would need about eleven times more.

## Where the numbers come from

- **SpaceX**, [version 3](https://www.spacex.com/updates/#starship-v3) and [To the Moon and Beyond](https://www.spacex.com/updates/#moon-and-beyond):
  four drogues and feed connections on the lee side, probes on tankers, about 5 t moved on flight 3.
- **[NASA on flight 3](https://ntrs.nasa.gov/citations/20250003325)**: times of that transfer, and oxygen at 1,141 kg/m³.
- **[Low-gravity settling, collected by NASA](https://ntrs.nasa.gov/citations/20060023343)** and
  **[Titan-Centaur's flight data](https://ntrs.nasa.gov/citations/19760006067)**: pushes and settling times.
- **[Measurements of Starship by enthusiasts](https://github.com/spacecraft-models/starship)**: where the drogues and domes are. Facts only; no model was taken.
- **[NASA's Inspector General](https://oig.nasa.gov/audits/)**, report IG-26-004 of March 2026: this has "never been done vehicle-to-vehicle". A few websites
  say that it was done in May 2026. They name ships that flew in 2024 and never reached orbit.

| | |
|---|---|
| **Published** | Number of drogues and their side, milli-g push, 100 t payload, oxygen density, flight 3's transfer |
| **Measured by us from published pictures** | Gap between the hulls, 0.7 m, give or take 0.3 m |
| **Measured by others** | Stations of drogues, propellant plate and domes, propellant mixture 3.6 |
| **Inferred** | Dry mass 154 t and inertia, from [the landing](starship.md) |
| **Chosen** | Orbit 350 km up, 120 t and 20 t aboard, 100 kg/s, every thruster (twelve of 2.5 kN), specific impulse 70 s, the probes' mass, springs and strength, capture limits, holds and speeds, settling for 180 s, each control bandwidth |

## Liquid, and the pipe

Each tank's liquid is a flat layer that can slide along the tank, and gets thinner as it drains. It may float free, fall to the outlet when pushed, and
rest there. It slides as one body without friction, and stops dead at the end.

Liquid in a pipe weighs nothing here, but carries momentum. It pushes on the ships when it starts, stops and turns. Leaving
that out of the sums makes them fail, as a planted bug shows.

This holds for liquid that is settled, or falling along the tank, and for a pipe that holds little: 100 kg/s
through 30 m of pipe at 1 m/s is 3 t, against 450 t for the pair. It says nothing about liquid moving sideways.

**Left out:** sloshing, boil-off, pressure, bubbles, domes, splashing back from the outlet, heat, and the exhaust of one ship blowing on the other.
Boil-off and pressure may matter more to the real thing than all that is modelled here.

## Limits, and why

Set before the results they judge, and not changed since.

| Check | Limit | Why | Flown |
|---|---|---|---|
| Sideways at contact | 0.2 m | A probe must land in a drogue 0.6 m wide | 1.2 mm |
| Closing speed | 0.02 to 0.10 m/s | The upper end is the docking standard's. The lower is chosen | 0.050 m/s |
| Load on probes and locks | 20 kN | Chosen | 5.5 and 7.3 kN |
| Probes pushed in | 0.3 m | Their travel | 37 mm |
| Attitude while joined | 5° | Chosen: keeps antennas and arrays pointed | 0.74° |
| Turning at the end | 0.01°/s | One turn in ten hours | 8e-5°/s |
| Valves open with an outlet uncovered | Never | Pumps would draw gas | 0 s |
| Amount moved | 0.5% | A gauge no better than that | Exact, as the pump is |
| Mass unaccounted for | 1 g | Rounding | 1e-5 g |
| Momentum unaccounted for | A millionth of all that the thrusters gave | Rounding, with room | 1.6% of the limit |
| Angular momentum unaccounted for | The same | The same | 27% of the limit |
| Half the step | Contact 0.05 s, attitude 0.5°, amount 0.1% | A tenth, or a fifth, of what the gates allow | 2.5 ms, 0.004°, 0 |

Contact was 1.2 mm off because navigation is perfect. It shows nothing about a real tanker.

**A design that failed first.** The probes began with a 2,000 kg frame, which broke the 20 kN limit. The limit stayed and the
frame became 1,000 kg. Later the load's sign turned out to be wrong, so the first design may have been acceptable.

## Where Talaria falls short

**What it lacked, and what was added.**

| Added | Where | For the next scenario |
|---|---|---|
| Liquid in tanks, pipes and pumps, in Basilisk | `packages/basilisk/cpp/plumbing.h`; `hold_in_tank`, `pipe`, `pump` in `packages/basilisk/src/scene.rs` | Any craft with much propellant |
| Latches that keep their grip while masses change | `Grips` in `packages/basilisk/cpp/scene.cpp` | Anything that docks and then burns |
| Two joined craft flown as one, sharing the push | `packages/lab/src/talaria_lab/tanks.py` | Artemis III, after Orion docks |
| Thrusters balanced about a moving centre of mass | `packages/lab/src/talaria_lab/thrusters.py` | The same |
| Starship in orbit, with tanks seen through the hull | `ui/src/panels/StarshipInOrbit.tsx`, `starship_in_orbit` in `ui/src/scene.ts` | Artemis III; other docking gear hangs on the same ship |
| Docking probes and propellant lines, as parts | `assets/vehicles/starship_docking/` | Another Starship meeting a Starship |

**Against [the rule on physics](adr/0011-basilisk-boundary.md).** The pipe's push keeps all five rules. Three things do not fit neatly:

- **Tanks return no force.** They move a joint's stops, inside MuJoCo's own model, each step. Basilisk still does all the
  moving, but the rule speaks only of a push and a turn. It should either allow this or forbid it.
- **`Grips` mends MuJoCo's data** each step, because changing a mass resets it. It adds no physics, but the rule has no word for it.
- **The liquid's fall has no published comparison** that is close. It is checked against free fall by hand, and loosely against Centaur.

**What is still missing.**

- **Sloshing.** The largest gap. Hundreds of tonnes moving sideways could shake a pair of ships far more than anything here.
- **Boil-off and pressure**, which decide whether real propellant flows at all.
- **Thrusters that need settled gas.** Ours always work, wherever the liquid is.
- **Gravity that turns a body.** For 450 t that is 50 m long it is not negligible in general, though flying level it is near zero.
- **Cones that guide the probes in.** Ours are flat, so contact corrects no offset.
- **Sensors, faults and giving up.** Navigation is perfect. A leak, a stuck valve or a missed capture is not handled.
- **Undocking.** The run ends with the ships still joined.

## What is drawn and not simulated

The legend says "Planned, Not Flown". The [ship](../assets/vehicles/starship/README.md) is drawn from photographs and the
[probes and lines](../assets/vehicles/starship_docking/README.md) from an animation, with guessed sizes. Coloured discs show the recorded depth
and height of each liquid, seen through the hull; lines show the flow. Exhaust is drawn larger than life. Clouds and light
are invented.
