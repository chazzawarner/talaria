# Blue Ghost Mission 1

Firefly's lander set down in Mare Crisium on 2 March 2025 at 08:34 UTC. `scenarios/blue_ghost_m1.yaml`
flies its last eleven minutes again. Firefly has not published its guidance, its trajectory or most of
the lander's properties, so this page says where each number comes from.

    uv run talaria run scenarios/blue_ghost_m1.yaml

## The landing

| Before touchdown | What happens | Published | Flown here |
|---|---|---|---|
| About 11 min | Main engine and thrusters light, 20 km up at 1.7 km/s | 11 min | 11.5 min |
| 157 s | Pitches over, slowing to a vertical fall | Main engine on for 9 min, or 10 by the live log's times | Main engine on for 9.9 min |
| 100 s | Main engine off, 500 m up. Eight pulsed thrusters carry it from here | 100 s | 97 s |
| | Two moves away from hazards | Two | At 400 m and 220 m |
| 11 s | Steady descent at 1 m/s from about 10 m | 11 s | 11 s |
| 0 | Foot sensors: engines stop once three of four feet touch | Three of four | 1.65 s after contact |

Published: [Firefly's mission page](https://fireflyspace.com/missions/blue-ghost-mission-1/),
[its live updates](https://fireflyspace.com/news/blue-ghost-mission-1-live-updates/), and the papers from
NASA's cameras under the lander, SCALPSS ([AIAA 2026-1401](https://arc.aiaa.org/doi/10.2514/6.2026-1401),
[LPSC 2026](https://www.hou.usra.edu/meetings/lpsc2026/pdf/1958.pdf),
[LEAG 2025](https://www.hou.usra.edu/meetings/leag2025/pdf/5033.pdf)).

## The guidance, inferred

Firefly names D'Souza guidance. That law (AIAA 97-3709) gives the least squared thrust acceleration to
reach a place and velocity; its path is a cubic in time. `packages/dsouza` has it, with a velocity on
arrival that need not be zero.

**Evidence that the last pass is one such cubic.** A cubic fitted to the SCALPSS altimeter curve, which
is used here from 48 m down to 6 m, was carried back up. It passes 500 m at 100.3 s before the touchdown signal
(98 to 103 s when the readings are resampled), falling at 12.35 m/s. Firefly gives 500 m at 100 s. A
quadratic gives 114.7 s and a quartic 82.7 s.

**What it does not show.** The scenario takes its speeds at 500 m and 9.8 m from that same fit. The flown
height agreeing with the altimeter, 0.23 m rms, is therefore consistency and not a prediction.
Nor did D'Souza's own rule for the time to go set the timing: it would need a negative price on time. The
time was probably scheduled, and is here.

## Where it does not match

- **It touches down about twice as fast as the real one.** From NASA's altimeter, Blue Ghost
  [took 1.1 s over its last 0.5 m](https://arc.aiaa.org/doi/10.2514/6.2026-1401), about 0.5 m/s. Here it holds
  1 m/s to the ground and touches at 1.05 m/s, with four times the energy. The real legs probably crushed
  much less than the 30 mm shown.
- **No check covers this.** The height readings in the scenario stop 6 m up, so the 0.23 m rms says nothing
  about touchdown.
- The real engines ran for about 2.2 s after contact; here, 1.65 s.
- The real lander took about 4 s to level on its feet after the engines stopped. That is not compared.
- The start is 11.5 min before touchdown against a published 11.

Everything above 49 m rests on a few published times, heights and speeds. No flight path, attitude, thrust
or propellant record has been found to compare with.

## What is measured, inferred and chosen

| | |
|---|---|
| **Published** | Landing place, start height and speed, dry mass 469 kg, engine types and thrusts, pulsing at 4 Hz, contact sensors |
| **Measured by us from published data** | Ground slope and radius (orbiter heights), the height curve, leg and engine positions (scaled from Firefly's drawings) |
| **Inferred** | The law, the speeds at 500 m and 9.8 m, the time to go |
| **Chosen** | Approach from the west, mass at the start (1060 kg), inertia, centre of mass, specific impulses, where the two avoidance moves went, crush force 1500 N |

One published figure is left out: 40 m/s at 500 m. Falling that fast, thrusters alone could not stop the
lander in 500 m and still take 100 s, so it is probably not a vertical speed.

## The lander's moving parts

- **Engines do not swivel.** The main engine and the eight thrusters are fixed. The lander leans to push
  sideways, and turns by firing some thrusters for longer than others. What moves is the pulsing.
- **Legs crush.** Each piston slides up its strut against a steady force, as aluminium honeycomb does, and
  does not spring back. Pads tilt on ball joints. MuJoCo computes both; the deepest crush is 30.5 mm of 110.
- **Antenna and LEXI telescope** have two-axis gimbals in the model. Nothing moves them in this run.

## What is drawn and not simulated

Exhaust, dust, stones, and ground detail finer than the orbiter's images are invented. The legend says so.
Exhaust in a vacuum can hardly be seen. The ground far from the site comes from a mosaic lit from the
west, where the real sun stood 8° up in the east.
