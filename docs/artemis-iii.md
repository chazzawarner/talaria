# Artemis III: Orion docks with Starship

**This has not been flown.** As of 24 December 2026, NASA plans it for 2027: a crewed test in low Earth orbit, not a
landing. Orion is to dock first with Blue Origin's lander, then with a test article of SpaceX's. This page is about
the second. `scenarios/artemis_iii_docking.yaml` flies it from 100 m apart to hooks closed. Starship then turns the pair by 15°.

    uv run talaria run scenarios/artemis_iii_docking.yaml

In `scenarios/artemis_iii_orion_not_told.yaml` Orion steers the pair, and its flight software still thinks that it flies alone.
It is meant to fail. It docks perfectly, then loses the pair's attitude.

**The plan, from NASA** ([October 2026](https://www.nasa.gov/missions/artemis/nasas-artemis-iii-mission-to-test-future-moon-lander-operations/)):
Starship waits 206 nautical miles up, with a docking port added to its nose. Orion comes to it and stays up to two hours.
The crew does not go in. SpaceX [has said](https://astronautical.org/2026/11/02/artemis-iii-practicing-in-earth-orbit-for-the-return-to-the-moon/)
that Starship holds still while Orion approaches, then steers the two. Plans have changed before, and other sources give other heights and times.

## The questions, and the answers

**What if the target does not hold still?** Its port is 33 m from its centre of mass, so a slow sway moves the port sideways. A pilot that
only corrects what it sees trails behind. Ours is told how fast the port moves. Without that it arrives 12 cm off, and 10 cm is allowed.

| Starship may turn at up to | Sideways at contact | |
|---|---|---|
| 0.01°/s, as in the scenario | 0.2 to 1.5 cm | Docks |
| 0.03°/s | 1.8 cm | Docks |
| 0.03°/s, port's motion not followed | 45 cm | Missed |
| 0.1°/s | 14 cm | Missed |
| 0.2°/s | 59 cm | Missed |

The docking standard lets a craft turn at 0.2°/s at contact. At the end of 33 m that is 0.115 m/s sideways, three times what
the same standard allows. So a craft this long must be held to about 0.07°/s, whatever its attitude control likes.
Only one start was flown at each rate, so the table shows the trend and not a limit.

**Who can hold the pair?** Either, if it knows what it holds:

| Who steers | Worst error | Turning at the end | Propellant, all told | |
|---|---|---|---|---|
| Starship | 2.16° | 0.001°/s | 51 kg of Starship's, 11 kg of Orion's | The scenario |
| Orion, told of the pair | 2.19° | Within 0.01°/s | 73 kg of Orion's | Passes |
| Orion, not told | 8.9° | 0.042°/s | 122 kg of Orion's | Meant to fail |

The pair is 490 times harder to turn than Orion. Orion's pulses, sized for itself, are that much too weak: the pair swings
with a period of about 12 minutes, hardly damped. The 2° at the start is not the pilot's doing. Both craft drift for the 259 s that the ring takes to draw in.

**Is the standard's capture gentle enough?** Yes, with room to spare. Orion is a ninth of the pair's mass, so the ring feels little more than
Orion. It sinks 11 cm of its 30, and its load stays under 1 kN against 3 kN. While Starship turns the two, the closed hooks carry at most
18% of what they may.

## What can be compared

No flight exists to compare with. These are the nearest things.

| | Others | Flown here | Is the match by construction? |
|---|---|---|---|
| Height | 206 nautical miles, NASA's plan | The same | Yes |
| Speeds: 0.1 m/s, then 0.075 m/s from 10 m after a 5 minute hold | [NASA's study of Orion at an asteroid](https://ntrs.nasa.gov/citations/20140003570) | The same | Yes |
| Speed at contact | 0.05 to 0.10 m/s, [docking standard](https://ntrs.nasa.gov/citations/20220011643) | 0.0749 m/s | Yes |
| Sideways at contact | 0.1 m and 0.04 m/s allowed, same | 0.002 m, 0.0001 m/s | No, but navigation is perfect |
| Load on the closed hooks | 5 kN along and across, 65.3 kN m bending, same | 0.14 kN, 0.90 kN, 4.5 kN m | No |
| How far the ring sinks | 0.1146 m: two masses, a spring and a damper, by hand | 0.1143 m | No |
| Worst error with an untold Orion | 8.93°: one equation, solved apart from the simulator | 8.93° | No |
| Turning the pair by 15° | Orion turns a captured asteroid so, [another NASA study](https://ntrs.nasa.gov/citations/20140003772) | 15.0° | Yes |

**Artemis II came close, but cannot be used.** In April 2026 its crew flew Orion by hand round a spent rocket stage for about 70 minutes. No table
of range and time was found.

## Where the numbers come from

| | |
|---|---|
| **Published** | Orbit; Orion's mass at its heaviest, 26,536 kg, and its size ([NASA](https://www.nasa.gov/wp-content/uploads/2026/01/orion-by-the-numbers-2026b.pdf)); 24 thrusters of 220 N in six pods ([ESA](https://www.esa.int/articles/about-us/directorates/human-and-robotic-exploration/moon/artemis/european-service-module-propulsion)), 12 [usually used](https://www.nasa.gov/reference/european-service-module/); [their](https://www.space-propulsion.com/spacecraft-propulsion/bipropellant-thrusters/220n-atv-thrusters.html) specific impulse 270 s and shortest pulse 28 ms; approach speeds and hold, from a study; capture limits and hook loads; how loosely a target may be held, ±1° and ±0.01°/s, from [a study of Orion's handling](https://ntrs.nasa.gov/citations/20110004381) |
| **Measured by us from published pictures** | Which way round the two dock, that the ship has flaps and tiles, roughly where the pods are |
| **Inferred** | Orion's 22,200 kg on arrival (the heaviest, less about 550 m/s of burns); its inertia and docking plane, between design cases of the standard; Starship's 154 t dry and its inertia, from [the landing](starship.md) |
| **Chosen** | Which way each thruster fires; Starship's 20 t of propellant, its thrusters (twelve of 2.5 kN at 70 s) and how it sways at the start; the port 52.6 m above the skirt; the ring's springs and dampers, as for [Crew Dragon](crew-dragon.md); the start at 100 m; pauses, turn rate and every control bandwidth |

**A guess that the pictures corrected.** A lunar Starship has no flaps or tiles, and we meant to leave them off. NASA's picture of this
mission shows an ordinary third-version ship with both, so ours has them.

## Limits, and why

Set before the results they judge, and not changed since.

| Check | Limit | Why | Flown |
|---|---|---|---|
| Capture: speeds, offset, angles | The docking standard's | A real mechanism is built to them | Within all |
| Load on the ring | 3 kN | The standard's, on one of its strikers | Under 1 kN |
| Loads on the hooks | The standard's, first case of mated loads | The same | At most 18% |
| Attitude of the pair | 5° | As for [refuelling](starship-refuelling.md) | 2.16° |
| Turning at the end | 0.01°/s | One turn in ten hours | 0.0013°/s |
| Hooks slip | 5 mm, 0.1° | They are one rigid joint | 1e-6 m, 2e-5° |
| Momentum unaccounted for | A millionth of what the thrusters gave | Rounding, with room | 0.6% of the limit |
| Half the step | Contact 0.05 s, final attitude 0.5° | A tenth of what the gates allow, or less | 1.7 ms, 0.015° |

The ring's load is a push of contact and flickers from step to step, so it is quoted as a bound. The hooks' loads are worked out from how
Starship moves, averaged over each row.

## Where Talaria falls short

**What it lacked, and what was added.**

| Added | Where | For the next scenario |
|---|---|---|
| A pilot that follows a port on a turning craft: `follows_port` | `packages/lab/src/talaria_lab/proximity.py` | ClearSpace-1, whose target tumbles |
| A target with its own thrusters, a loose hold and a starting sway | `Target` in `packages/lab/src/talaria_lab/problems/orbital_docking.py` | The same |
| Two joined craft turned as one, by either, told or not: `PairFlight`, `PairPilot` | `proximity.py` | The same, once it has caught its target |
| Loads through closed hooks, by Newton and Euler | `_Hooks` in `orbital_docking.py` | Anything joined |
| A docking port as a shared part, active and passive | `assets/vehicles/docking_port.py` | Any craft that docks |
| A craft with a ring drawn from the record: `WithRing` | `ui/src/panels/Dragon.tsx` | The same |
| New Run shows the parts that a scenario may leave out | `ui/src/settings.ts` | Any scenario |

**Against [the rule on physics](adr/0011-basilisk-boundary.md): no strain.** No force of our own was added. Basilisk moves everything, and
our sums only check it.

**What is still missing.**

- **Sensors.** Navigation is perfect. The real test is largely of lidar, reflectors and software from two companies agreeing.
- **Gravity that turns a body.** Each craft is pulled at its centre only. The joined pair feels most of it, through the two pulls. Starship alone feels
  none, and it is long.
- **Slosh.** Starship's 20 t lies still. It could disturb a pair that is held this gently.
- **Exhaust that pushes.** Orion's forward thrusters blow on Starship's nose as it brakes.
- **Arrays that bend.** Orion's wings are 7 m long and rigid here. Their swing could upset how it steers the pair.
- **Giving up, and undocking.** A missed capture is only a failure. NASA wants to learn about undocking too, and the run ends joined.
- **Petals and mass that falls.** Contact corrects no offset. Propellant is counted and not taken off: 0.05% of Orion.
- **Choices in New Run.** Numbers can be changed there. Who steers, and whether it is told, cannot, so they need a file.
- **One flight, not a thousand.** One sway at each rate says little about how often it would dock.

## What is drawn and not simulated

The legend says "Planned, Not Flown" and "Port Invented". [Orion](../assets/vehicles/orion/README.md) is drawn from photographs of earlier flights, and
[Starship's port](../assets/vehicles/starship_port/README.md) is a guess on the [ship that lands](../assets/vehicles/starship/README.md). Orion's
wings do not turn to the sun. Exhaust is drawn larger than life, and clouds and light are invented. The violet rings mark the latch and the hooks.
