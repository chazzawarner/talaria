# Blue Ghost Mission 1

Firefly's lander set down in Mare Crisium on 2 March 2025 at 08:34 UTC. `scenarios/blue_ghost_m1.yaml`
flies its last eleven minutes again. Firefly has not published its guidance, its trajectory or most of
the lander's properties, so this page says where each number comes from.

    uv run talaria run scenarios/blue_ghost_m1.yaml

## The landing

| Before touchdown | What happens | Published | Flown here |
|---|---|---|---|
| About 11 min | Main engine and thrusters light, 20 km up at 1.7 km/s | 11 min | 11.6 min |
| 158 s | Pitches over, slowing to a vertical fall | Main engine on for 9 min, or 10 by the live log's times | Main engine on for 9.9 min |
| 100 s | Main engine off, 500 m up. Eight pulsed thrusters carry it from here | 100 s | 98 s |
| | Two moves away from hazards | Two | At 400 m and 220 m |
| 11 s | Steady descent at 1 m/s from about 10 m | 11 s | 11 s |
| 0 | Foot sensors: engines stop once three of four feet touch | Three of four | 1.8 s after contact |

Published: [Firefly's mission page](https://fireflyspace.com/missions/blue-ghost-mission-1/),
[its live updates](https://fireflyspace.com/news/blue-ghost-mission-1-live-updates/), and the papers from
NASA's cameras under the lander, SCALPSS ([AIAA 2026-1311](https://arc.aiaa.org/doi/10.2514/6.2026-1311),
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
height agreeing with the altimeter, 0.22 m rms, is therefore consistency and not a prediction.
Nor did D'Souza's own rule for the time to go set the timing: it would need a negative price on time. The
time was probably scheduled, and is here.

## The last metre

NASA's cameras print the altimeter's reading on each frame. The lander fell at about 1 m/s until roughly a
metre up, then slowed, taking [1.1 s over the last half metre](https://arc.aiaa.org/doi/10.2514/6.2026-1311).
The first version of this scenario held 1 m/s to the ground and touched at twice the real speed. The height
check passed all the same, being an average over 48 m, so there is now a check on that last half metre.

| | Real | Flown here |
|---|---|---|
| Last half metre | 1.1 s | 1.03 s |
| Last engine firing after contact | About 1.4 s | 1.7 s |
| Speed at contact | Not published | 0.24 m/s |

Why it slowed is not published. Here the speed falls in step with height from 1 m up. The height and the final
speed were fitted to the readings above, so this too is agreement by construction.

Three rules are chosen: a foot's switch stays set once pressed; from the third foot on, the engines hold up a
quarter of the weight; and they stop 1.4 s later. Without the first two the lander bounced for three seconds.

## Where it does not match, or cannot be compared

- One reading is off: at 6.6 s before the signal the real lander was 0.44 m lower than here.
- The start is 11.6 min before touchdown against a published 11.
- The real lander took about 4 s to level on its feet after the engines stopped. That is not compared.
- Everything above 49 m rests on a few published times, heights and speeds. No flight path, attitude, thrust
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
  does not spring back. Pads tilt on ball joints. MuJoCo computes both; the deepest crush
  is 3.9 mm of 110. How stiff the real honeycomb is has not been published.
- **Antenna and LEXI telescope** have two-axis gimbals in the model. Nothing moves them in this run.

## What is drawn and not simulated

Exhaust, dust, stones, and ground detail finer than the orbiter's images are invented. The legend says so.
Exhaust in a vacuum can hardly be seen. The ground far from the site comes from a mosaic lit from the
west, where the real sun stood 8° up in the east.
