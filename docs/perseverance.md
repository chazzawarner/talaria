# Landing Perseverance

**This was flown**, on 18 February 2021. `scenarios/perseverance.yaml` flies it again, from the moment the craft lets go of its parachute 2.2 km
up: a sideways divert, a steady sink, the rover lowered on bridles, a touchdown felt only through the thrust it takes to keep sinking, the
bridles cut, and the descent stage flown away to crash at a distance.

    uv run talaria run scenarios/perseverance.yaml

In `scenarios/perseverance_let_go_too_soon.yaml` the watch for the ground starts while the rover is still being lowered, and averages over
0.25 s, not 1.5. It is meant to fail. The bridles going slack for a moment look like a landing, and the rover is dropped from 17 m.

**The real landing** is in three papers and one data set, all from JPL and NASA:

- [The path and attitude](https://naif.jpl.nasa.gov/pub/naif/MARS2020/kernels/) (`m2020_edl_v01.bsp` and `.bc`), rebuilt from the flight and kept by NAIF
- [What it did when](https://ntrs.nasa.gov/citations/20210024480): times, heights and speeds of each phase
- [How it is flown](https://hdl.handle.net/2014/55198): guidance, control and fuel (AAS 21-591)
- [The as-flown report](https://doi.org/10.48577/jpl.16MNYF): masses, the trigger, the touchdown and where the stage fell

## Simulated against flown

| | Flown | Here | Is the match by construction? |
|---|---|---|---|
| Path from separation to touchdown | NAIF | 8.5 m off rms, 19 m at worst | Partly: it starts at the real state, and ends each phase at the real height and speed. The way between is ours |
| Lean at its greatest | 38.9° | 37.8° | No |
| Propellant, separation to cut | 291.8 kg | 302.3 kg, 3.6% more | No |
| – powered approach | 167.5 kg | 173.3 kg | No |
| – constant velocity | 13.4 kg | 14.5 kg | No |
| – constant deceleration | 45.6 kg | 47.2 kg | No |
| – throttle down | 7.8 kg | 8.6 kg | No |
| – lowering the rover | 28.3 kg | 30.4 kg | No |
| – sinking to the ground, and feeling it | 22.5 kg | 22.1 kg | No |
| – stopping | 1.02 kg | 0.97 kg | No |
| Sink at touchdown | 0.766 m/s | 0.750 m/s | Yes: 0.75 is the order |
| Drift at touchdown | 0.038 m/s | 0.0005 m/s | No, and too good: navigation is perfect and there is no wind |
| **From first contact to knowing it** | 0.81 s | 0.78 s | No. The window and thresholds are the real ones |
| **How far the stage flew** | 669 m | 634 m, 5% less | Partly: the thrust is tuned to fly NASA's 568 m before landing. The 95 N an engine more than ordered is published |
| – the same, in NASA's simulation after landing | 641 m | 634 m | Partly, as above |
| Rover at rest | leans 1.2° | 1.2° | Yes: the slope is taken from it |

"Propellant" is from letting go of the parachute until the bridles are cut. Lighting the engines and turning are in the total and not in the rows below it.

**What cannot be compared.** The load in the bridles, the rover's swing, each engine's thrust and the wheels' motion were measured or
estimated, but we found no record open to all. The height of the first contact is 0.15 to 0.2 m lower in the record than here. That is within what the record itself can say.

## The questions, and the answers

**What stops the rover being dropped early?** The average, not the moment the watch starts. While the bridles are paid out the rover
falls freely for an instant, and the stage needs little thrust, just as on the ground.

| Watch for the ground | Outcome |
|---|---|
| Starts when the rover hangs still, 1.5 s window: as flown | Lands |
| Starts as the rover is let down, 1.5 s | Lands |
| The same, 0.5 s or 0.25 s | Dropped from 17 m, hits at over 10 m/s |

**Would Curiosity's thresholds have done?** Yes: 1200 kg and 600 kg, not 1300 and 800. It would have taken 0.14 s longer to notice.

**How steep may the ground be?** The limit in the design is 10°. Here it takes a little longer to notice, and 20° still lands. At 30° the watch is
fooled: it lets go with three wheels in the air and 2,400 N still in the bridles, and the rover ends past its tilt limit.

| Slope | Time to notice | Outcome |
|---|---|---|
| 1.2°, the scenario | 0.78 s | Lands |
| 10° | 1.12 s | Lands |
| 20° | 1.47 s | Lands, 2 cm outside the box |
| 30° | 1.76 s | Cut too soon, tips past 30° |

**What did the engines' extra thrust do?** Each gave about 95 N more than ordered. The stage weighed too little to its own software, so it noticed
the ground sooner (0.78 s, not 0.91) and flew 73 m further.

**What would the least propellant be?** G-FOLD flies the same divert in the same time on 160 kg, against 173. Free to choose its time, it needs 149. The real
path trades that for a long steady sink, which its landing radar wants. Both plans pass the independent checks.

**Do throttles need to react within a control period?** No. Stepping them 2 or 4 times as often leaves the time to notice the ground the same, the
propellant within 4 g and the stage's flight within 0.8 m. Slowed to a quarter of the speed, it is one control period in one and 1.2 m in the other.

All of these are single flights.

## Where the numbers come from

**Published.** Masses, propellant, the trigger's window and thresholds, the extra 95 N, the phases and their speeds, 64 orders a second, the height of the
lowering, the outer engines' lean of 22.5°, the box of 30 cm and the limits on tilt and sink. Where Mars 2020's own is not published, Curiosity's stands in: they share a design.

**Measured by us.** From NAIF's record: the state at separation, the path, the ground's slope (from how the rover came to stand), how fast the throttles must
move (17 kN/s at least), and how stiff the bridles are. That last is from a ringing at 4 to 5 Hz and is a weak basis. From drawings: the engines' places, to about 5 cm,
and their specific impulse. From HiRISE heights: the ground is 4 m higher where this stage falls. Where the real one fell it is 8 m higher.

**Inferred.** How far the engines throttle down when idle (1% of full), and the control gains, from published crossover frequencies: for a critically damped
loop that is 2.06 times its natural frequency. The friction, 0.7, is the middle of the range in NASA's tests.

**Chosen.** Moments of inertia. The least thrust of an engine in use, 330 N. The mass, springs and dampers of the rover's legs. How much the bridles damp. How the winch gathers speed.

**Not known.** The wind on the day. How the real engines shared a lift, and how fast they followed orders.

## Limits, and why

| | Limit | Why |
|---|---|---|
| Sink at touch, from the order | 0.1 m/s | Published: the requirement |
| Drift at touch | 0.3 m/s | The same |
| Box on the way straight down | 0.3 m | Published: it is to keep within 30 cm by 30 cm |
| Swing | 1° | Published for Curiosity |
| Tilt of the rover | 30° | Published |
| Left in the bridles when cut | 50 N | A hundredth of the rover's weight |
| Rover moved once let go | 0.1 m | Chosen |
| How far the stage must fly | 150 m | Published for Curiosity: clear of its debris |
| Path from the real one, rms | 20 m | Chosen, against a divert of 760 m |
| Propellant, sensing, stage's flight | 5%, 0.3 s, 10% | Chosen |

**One limit was changed after the first flights.** The box was first checked as 0.15 m each way from the target, and failed. The paper gives the
box's width, not where it is centred, so the check now measures the width: 0.25 m of the 0.30 allowed. All of that is the drift left over from the divert.

Every run also checks momentum, spin, propellant and the pull of the bridles by a second sum. It flies again at half the step.

## Where Talaria falls short

Added for this scenario:

| Missing | Now |
|---|---|
| Ropes | A Basilisk model, `cpp/ropes.h`: they pull and never push, can be paid out, and can be cut. MuJoCo's own rope drags when slack and has no winch |
| Two craft that become one, then two | One file holds both. The stage alone, on bridles, and flown away are one run |
| Sharing a lift and a torque among engines that cannot be turned off | `Share`, least squares within limits |
| Joints that lock at the end of their travel | The rover's legs latch as they come down |

**Against [ADR 11](adr/0011-basilisk-boundary.md):**

- Ropes are a force of ours. They keep the rules, and a second sum checks each run.
- Throttles are stepped in Python, as in the other scenarios. [Measured](test-results.md#how-often-engines-and-flaps-are-stepped), and it does not matter here.
- The winch and the latches are ordered by the lab once a period. A winch with a motor and a brake of its own would belong in Basilisk.

**Still missing:**

- **The plan cannot choose another landing site in flight.** On the day that choice was made just before this scenario starts, by comparing pictures with a map. Here the target is fixed.
- **Navigation is perfect.** The real one was up to 0.7 m off in position. So the swing (0.008°) and drift here are too good.
- **No wind.** By hand, 10 m/s on the hanging rover moves it by 0.04°. On the stage alone it has not been worked out.
- **No air at all.** Just after separation it slows the craft by 0.15 m/s², 4% of its weight. Leaving it out costs at most about 1 kg.
- **The ground is one flat slope.** It has no stones or sand, and the exhaust neither digs nor pushes the rover.
- **A touchdown is flown once.** No campaign of many has been flown.
- **The propellant does not slosh**, and the stage's inertia only shrinks with its mass.

## What is drawn and not simulated

The two craft are drawn by us from published sizes and pictures, and carry no marks. The exhaust and the dust are drawn for show. The
bridles are drawn straight until they are cut. What then hangs from the stage, and the cable for power and data, are not simulated. The
ground is NASA and USGS's pictures and heights of the real place, laid over the flat slope that the rover lands on. A label in the app says so. The Sun is where it was, 39.5° up in the west-south-west.
[The craft](../assets/vehicles/perseverance/README.md) and [the ground](../assets/sites/jezero/README.md) say how they were made.
