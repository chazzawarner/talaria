# Crew Dragon Demo-2

SpaceX's Crew Dragon docked with the International Space Station on 31 May 2020 at 14:16 UTC, at the
forward port of Harmony. `scenarios/crew_dragon_demo2.yaml` flies its last 42 minutes again, from 400 m
below the station to hooks closed. Its flight software, its trajectory and most of its docking ring's
properties are not published, so this page says where each number comes from.

    uv run talaria run scenarios/crew_dragon_demo2.yaml

`scenarios/crew_dragon_off_centre.yaml` starts 20 m out and believes the port to be 15 cm to one side. It is
meant to fail: it arrives outside the capture limits, is not caught, and drifts away.

## The docking

| | Real | Flown here | Is the match by construction? |
|---|---|---|---|
| Waypoints | 400 m below, 220 m ahead, 20 m ahead | The same | Yes |
| Speed from 176 m to 20 m | 0.3 m/s, spoken | 0.30 m/s | Yes |
| Hold at 20 m | About 129 s | 129 s | Yes |
| Speed near contact | 0.08 m/s, displayed | 0.079 m/s | Yes |
| Last 10 m | 120.8 s | 121.2 s | Mostly: it follows from the speed |
| Range, 140 m to 20 m, at 7 times | [Listed in the scenario](../scenarios/crew_dragon_demo2.yaml) | 1.9 m rms, 2.8 m at worst | Mostly: speed and hold are the real ones |
| Range, last 10 m, at 8 times | Listed there too | 0.17 m rms | Mostly |
| Contact to ring drawn in | 259 s | 259 s | Yes |
| Ring to hooks closed | About 6 minutes more | At once | Does not match |

Capture came inside every limit of the docking standard: 0.1 mm to one side against 100 mm allowed, and 0.014°
against 4°. The real figures were not published. Such accuracy shows perfect navigation, not a better craft.

## Where the numbers come from

Published by the space agencies and SpaceX:

- **[NASA's video of the docking](https://archive.org/details/jsc2020m000166_DM-2_Docking)** and
  **[NASA TV as broadcast](https://archive.org/details/CSPAN_20200531_135900_NASA_SpaceX_Crew_Dragon_Docks_with_International_Space_Station)**:
  ranges drawn on the picture, on a flight controller's display, or called out. Orbital speed 7.664 km/s.
- **[International Docking System Standard, Revision F](https://ntrs.nasa.gov/citations/20220011643)**: capture
  limits, peak loads, the ring's size, and where the port lies from the station's centre of mass.
- **[NASA's check cases for flight simulators](https://nescacademy.nasa.gov/flightsim/2015/bodies)**: the station's inertia.
- **[SpaceX's page on Dragon](https://www.spacex.com/vehicles/dragon/)**: its size and engines.

| | |
|---|---|
| **Published** | Waypoints, 200 m keep-out sphere, masses (12,519 kg and 419,725 kg), Draco thrust 400 N and specific impulse 300 s, capture limits, the station's inertia at 400 t, 0.08 m/s near the end |
| **Measured by us from published video** | The 15 ranges and their times, contact 3.2 s before soft capture was called, thruster positions (scaled from photographs) |
| **Inferred** | Which way each thruster fires, Dragon's inertia and docking plane (between design cases of the standard), orbit radius (from the speed) |
| **Chosen** | Transfer of 1200 s, two holds of 60 s and one of 120 s, acceleration 0.01 m/s², control bandwidths, shortest pulse 20 ms every 500 ms, the ring's springs, dampers and 0.3 m reach, how the station holds its attitude and that this is exactly level, the 10° corridor |

The signs of the station's cross products of inertia are taken as printed; which convention they follow was not
confirmed. They matter little: in this flight the station hardly turns.

## Contact, and a check that failed

The first clock was set by the words "soft capture". The check on the last 10 m then failed, 0.512 m rms against
a limit of 0.5 m. The limit was left alone. Tracking the picture in NASA's video showed that the two craft had
met 3.2 s before the call, so the clock now starts there. A controller's display in the same video also gave the
closing speed, 0.08 m/s, where the scenario had a guess. With both, the error is 0.17 m.

That makes the last 10 m a comparison corrected after it was seen, and not a prediction.

## Guidance and control, not SpaceX's

SpaceX has not said what Dragon flies, so none of this claims to be it. A two-burn transfer from linear orbit
equations goes from below to in front. Straight lines at set speeds follow. Feedback holds the path and the
attitude, and a least-squares choice shares each 500 ms of push among twelve thrusters, on or off in 20 ms ticks.
What is too small to fire is carried over to the next half second. When the ring touches, thrusting stops.

## Where it does not match, or cannot be compared

- **The ring is too well damped.** After contact the real picture swings back and forth every 4 to 5 s for about
  20 s. Ours sinks in 8.5 cm and settles once. It was not tuned to look right.
- **Hooks close too soon.** Half of the real twelve were closed about six minutes after the ring was in. Here one
  joint stands for all, and closes as soon as the ring is in and still.
- **Nothing before 140 m is compared.** No ranges with times were found for the transfer, and the crew's manual
  flying became a plain hold.
- **Attitude, thruster firings and propellant** have no published record. 38.6 kg used here is unconfirmed.

## Where Talaria falls short

**What it lacked, and what was added.** Docking flew two boxes in empty space, pushed by one ideal force. It could
not have done this.

| Added | Where | For the next scenario |
|---|---|---|
| Contact in orbit: a MuJoCo scene that falls round a planet with its craft | `Scene::in_orbit` in `packages/basilisk/src/scene.rs` | Any two craft that meet in orbit |
| Motors on a scene's joints, and a step that can change on the way | The same file | Rings, arms, clamps |
| Pulsed thrusters in any layout, shared by least squares | `packages/lab/src/talaria_lab/thrusters.py` | Any craft with thrusters |
| Phases (hold, transfer, straight line), and control of position and attitude | `packages/lab/src/talaria_lab/proximity.py` | Any close approach |
| Tools for modelling and painting craft | `assets/vehicles/shapes.py`, `paint.py` | Any model |
| Plumes, sky and an Earth to fly over | `Plume.tsx`, `Sky.tsx` and `Earth.tsx` in `ui/src/panels/` | Any craft in orbit |

**What is still missing.**

- **Sensors.** Navigation is perfect. Real docking is mostly a matter of what lidar and cameras see and when they
  are believed. Nothing here tests that.
- **Giving up.** A real craft backs off after a missed capture or outside its corridor. Ours only fails.
- **Flexible bodies.** Arrays and truss are rigid, so docking cannot shake them.
- **Exhaust that pushes.** Dragon's thrusters blow on the station, which limits how it may fly. Not modelled.
- **Mass that falls as propellant burns.** It is counted, not taken off: 0.3% here, but refuelling will need it.
- **Petals.** Real rings have three that guide each other in. Ours are flat plates, so it corrects no offset.
- **A calendar.** Runs have no date, so there is no real sun, shadow or ground track.
- **Gravity that turns a body, drag, and an uneven Earth.** Small over 42 minutes, but not over days.
- **One flight, not a thousand.** Nothing varies the inputs to ask how often it docks.

## What is drawn and not simulated

The ground is [NASA's Blue Marble](../assets/sites/earth/README.md). Clouds, exhaust, the way over the ground and
the light are invented: at the real docking the sun was low. How the station's arrays stood that day is not known.
The violet rings that mark the latch are not part of the craft. The legend says so. The models are
[described](../assets/vehicles/crew_dragon/README.md) [apart](../assets/vehicles/iss/README.md), with the marks
they leave out.
