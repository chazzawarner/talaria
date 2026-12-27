# Results

Measured 2026-12-23. Apple M5 Pro, macOS 27.2 arm64, Python 3.13.13, CVXPY 1.10.0, Clarabel 0.11.1
(tolerances 1e-9), SciPy 1.18.1, NumPy 2.5.4. Solve times are single samples, not benchmarks.

    uv run pytest                      133 passed
    (cd packages/basilisk && cargo test)      7 passed
    uv run ruff check . ; uv run mypy packages      clean

On Linux, 2026-12-24, GitHub's Ubuntu 24.04 x64: 309 Python, 33 Rust, 43 app unit and 60 browser tests
passed with no change to the code or to any tolerance. The browser tests drew 3D in software.

**Lighter tests, 2026-12-24.** Moving whole scenarios to the nightly run cut the tests from 256 s of
processor time to 94 s. Coverage stayed at 99%, and all of 14 newly planted bugs were caught: in docking,
touchdown, landing with attitude, polynomial and attitude guidance, and replay.

On GitHub one test still took 130 s of about 235 s: Ipopt, our outside check on successive convexification,
needed 677 iterations there against 64 on a Mac, for the same flight time to 1e-10 s. With 5 integration
steps in place of 10 it needs 68 on both, and the time moves by 1e-7 s against a tolerance of 2e-3 s.

**Shorter CI, 2026-12-24.** The app's checks and its browser tests ran one after another in one job of 5 min
14 s. They now run in three jobs side by side, and compiled C++ is kept between runs. The app's
slowest job took 1 min 44 s to 2 min 25 s in three runs with the cache, and the library's 1 min 43 s to
3 min 24 s: GitHub's machines vary by about two to one. Half of Chromium's
time was the Moon, drawn without a graphics card, so on Linux only WebKit drew it, until Mesa (below).

**Cheaper flights and plans, 2026-12-24.** Successive convexification set its problem up more slowly than
it needed to: six of the paper's cases took 12.5 s of processor time and now take 8.9 s, with flight times
within 5e-6 s. Docking and touchdown took 14.1 s over six scenarios and now take 7.5 s, with every
telemetry value the same. Two gaps found on the way are now tested: the work done by the engine, and
refusing an attitude that is not of unit length.

**CI with the new scenarios, 2026-12-24.** The new scenarios had taken CI to 8 min 28 s. It now takes 2 min
41 s, with 533 Python tests rather than 491: the library's job went from 504 s to 157 s and Chromium's from
272 s to 46 s. Single vectors are turned without SciPy, tests that share a flight fly it once, and on Linux
only WebKit drew the new scenes, until Mesa (below). All 16 flights compared
kept their verdicts, and their telemetry changed in the last digits at most. Single runs, on machines that vary by two to one.

One test then failed on Linux alone. It asked that the hooks' twist pass 10 N m, and there it reached 9.0.
The check it guarded was the real fault: it allowed 50 N m s, while the twist only adds up to 44, so no error
in the twist could fail it. Each axis is now held to 2% of its own size, and never to more than before. A
twist that is missing, reversed or 5% too large is caught.

**Mesa in Chromium on Linux, 2026-12-25.** Chromium had drawn with SwiftShader, so the heavy 3D scenes were
skipped there. Asked for Mesa (`--use-angle=gl-egl`), it quietly stayed on SwiftShader until the machine had
Mesa's EGL (`libegl1`, `libegl-mesa0`); a test now checks which one draws. With nothing skipped, the 68 tests
of that day passed on GitHub in 2.4 min with Mesa against 6.0 min with SwiftShader, one run of each. A test
opening a heavy problem took 19 to 36 s against 52 s to 1.9 min, of a limit of 3 min. With the heavy ones
skipped the job's tests had taken 53 s.

**Planted bugs.** 27 deliberate bugs, one at a time, across the plant, tracker, checks, run logic and
schemas. A suite of 92 tests, covering about 94% of the code, caught 16. It now catches all 27. The
bugs were chosen by hand, so this shows those gaps are closed, not that none remain.

## Scenarios

| Scenario | Guidance | tf (s) | Propellant (kg) | Terminal error | Outcome |
|---|---|---|---|---|---|
| `mars_descent` | gfold | 50.0 (fixed) | 147.10 | under 1 mm, 1 cm/s | pass |
| `mars_descent_min_fuel` | gfold | 23.37 | 92.79 | under 1 mm, 1 cm/s | pass |
| `mars_descent_min_fuel` | polynomial | 25.90 | 97.73 | under 1 mm, 1 cm/s | pass |
| `blackmore2010_case1` | gfold | 78.31 | 399.72 | under 1 mm, 1 cm/s | pass |
| `mars_descent_off_nominal` | gfold | 50.0 | 152.44 | 0.06 mm, 0.10 m/s | pass |
| `mars_descent_infeasible` | gfold | 15.0 | | | refused, as intended |

Closed-loop errors this small reflect ideal navigation, an instant engine and matching models. They
show that the software is consistent, not that a lander would do this. The off-nominal row is the
only one with a model mismatch.

## Independent checks

| Check | Result |
|---|---|
| Free fall and constant force against closed form | within 1e-6 m, 1e-7 m/s, 1e-9 kg |
| Plan flown open loop through the plant equations | within 2 µm for G-FOLD, 1.3 mm for the polynomial |
| Published figures (2010 paper) | four of four, with an [inferred constant](math/pdg.md#the-published-benchmark) |
| Upstream Rust `gfold`, extrapolated to zero step | within 0.02%, two cases |
| Non-convex transcription, CasADi 3.8.2 with IPOPT | within 0.2%, one case |
| Fuel bracket, upper minus lower | 0.010 kg minimum-fuel case, 0.011 kg paper case |

The polynomial's 1.3 mm comes from interpolating log-mass linearly, which is exact only for held
controls.

## Basilisk

**The backend, open loop.** Each scenario's commands replayed through Basilisk and the analytic plant,
largest difference at any tick (`tests/test_basilisk.py`):

| Scenario | Ticks | Position | Velocity | Mass |
|---|---|---|---|---|
| `mars_descent` | 2499 | 8.8e-12 m | 7.2e-13 m/s | 1.1e-11 kg |
| `mars_descent_min_fuel` | 1168 | 1.1e-12 m | 1.7e-13 m/s | 4.8e-12 kg |
| `mars_descent_off_nominal` | 2499 | 2.8e-12 m | 1.5e-13 m/s | 4.3e-12 kg |
| `blackmore2010_case1` | 3915 | 1.3e-12 m | 2.7e-13 m/s | 4.3e-12 kg |

The hand-calculation and generated-input tests run on both. Nine planted bugs in the Rust and C++ were
tried; eight were caught, and a test was added for the ninth. A fresh copy builds and passes.

**First spike, open loop.** Recorded forces replayed through Basilisk's C++ and compared with the
analytic plant at every tick, using [the native spike](../spikes/basilisk-native):

| Run | Ticks | Position | Velocity | Mass |
|---|---|---|---|---|
| `mars_descent` | 2499 | 1.1e-7 m | 3.4e-9 m/s | 1.0e-11 kg |
| `blackmore2010_case1` | 3915 | 2.9e-7 m | 5.9e-9 m/s | 5.9e-12 kg |

About 2 µs per tick; 0.83 MB program linking only system libraries.

**Stepped from Python, closed loop.**
`uv run --with bsk==2.13.0 python spikes/basilisk/step_through.py`: 1.3e-11 m at most on both
`mars_descent` and its off-nominal version; touchdown speeds 0.0006 and 0.0992 m/s, against 0.0006 and
0.0995 analytic. One pipe round trip: median 64 µs, 99th percentile 103 µs.

The closed-loop figure was first 1.4e-8 m. The spike makes uniform gravity from a distant planet, and
moving that planet from 1e11 to 1e14 m removed most of the difference. Closed-loop agreement is weak
evidence, because feedback corrects model errors.

Both ran on macOS only.

**Contact, from Rust.** A 1000 kg lander dropped 1.5 m onto four feet through Basilisk's MuJoCo layer,
in the same spike (`--features contact --bin contact`, 1 ms steps, Mars gravity):

| Quantity | Simulated | By hand |
|---|---|---|
| Height during free fall | | within 6.2e-15 m |
| First contact | 0.900 s | 0.899 s |
| Force at rest | 3711.0000 N | 3711 N |
| Speed after 10 s | 2.7e-14 m/s | 0 |

About 13 µs per step. The peak force, 88 times weight, reflects MuJoCo's default contact settings.

## Rendezvous

`carter1991_case1` and `carter1991_case3`: from 1 km ahead to a target 400 km up, in one orbit. Cases
from Carter (1991) as restated in [arXiv:1110.3674](https://arxiv.org/abs/1110.3674), examples 7 and 8.
Fuel is the sum of absolute components, in the paper's units:

| Case | Ours | Paper |
|---|---|---|
| 1 | 0.10610, equal to 1/(3π) | 0.1061 |
| 3 | 0.29735 | 0.2964 by the paper's first method, 0.2972 by its second |

In case 3 the paper prints the burns, not their sum. Ours, on the same 50 times, are the same four:
0.0392, 0.1095, 0.1095, 0.0392 against 0.0392, 0.109, 0.109, 0.0392. Three-figure rounding allows
0.001 either way on the sum, and we differ by 0.00095. The second method approaches the answer from
below and stops 0.05% under ours. **Our figure is the least possible to 1 part in a million**: the
lab computes a bound no plan can beat, and the plan meets it. HiGHS, a different solver, agrees.

Flown in Basilisk under two-body gravity, which the plan's linear equations only approximate:

| | Case 1 | Case 3 | Limit |
|---|---|---|---|
| Misses the target by | 2.813 m | 2.821 m | 10 m |
| Speed error | 0.009 mm/s | 0.047 mm/s | 10 mm/s |
| Left unexplained | 1.2 mm | 2.6 mm | 29 mm |
| Target leaves its circle by | 0.0004 mm | 0.0003 mm | 1 mm |
| Arrival moves, step halved | 0.0004 mm | 0.0012 mm | 1 mm |

**The difference, explained.** The plan's equations keep only the first term of gravity's expansion
about the target. Adding the second accounts for 99.9% of the miss. The error grows as the square of
the distance and what is left as the cube, as dropped second and third terms should. Basilisk agrees
with SciPy integrating exact two-body gravity in the turning frame within 0.1 mm.

Of 39 bugs planted, the first tests missed 4. All are now caught.

## Touchdown

A 1550 kg lander on four sprung legs, Mars gravity, Basilisk's MuJoCo layer. `mars_touchdown` lands at
1.5 m/s, drifting 0.36 m/s, on a 5 degree slope:

| Check | Measured | Limit |
|---|---|---|
| Force at rest minus weight | 1e-7 N of 5752 N | 0.1% |
| Speed at rest | 0.19 mm/s, see below | 1 mm/s |
| Energy gained in contact | 0.14 J of 1847 J | 0.1% |
| Resting place, step halved | 0.13 mm | 5 mm |
| Peak leg stroke, step halved | 0.07% | 1% |

Against hand calculations, with legs made 50 times stiffer to match the rigid ones assumed:

| | Tips at | By hand |
|---|---|---|
| Slope, two legs downhill | 37.8° | 38.2° |
| Slope, one leg downhill | 47.2° | 48.0° |
| Sideways speed, two legs leading | 2.79 m/s | 2.64 m/s |
| Sideways speed, one leg leading | 4.42 m/s | 4.09 m/s |

With the scenario's own legs the slopes fall to 36.4° and 43.7°: they give, and the lander leans. The
hand value for speed assumes the feet stop dead and nothing gives, so real legs should do better, and
do. Tests check 1.5° and 15% either side.

- The lander creeps downhill at 0.19 mm/s. MuJoCo's friction is slightly soft and never quite holds.
- Energy "gained" is what the ground's cushion takes and returns; it does not shrink with the step.
  When a hull hits the ground, as in `mars_touchdown_tips_over`, it reaches 1% and fails the check.

Of 23 bugs planted in the Python, the first tests missed 9; of 13 in the Rust and C++, 6. One of those
showed that a line did nothing, and it went. Tests were added for the rest and all are now caught.

The last to be caught was skipping the extra evaluation that makes contact forces belong to the end of
a step. We first wrote that it changed nothing measurable. It does: in mid-impact, with 5 ms steps, the
force reads 6174 N where that state gives 6552 N. Resting contact and small steps had hidden it.

## Docking

`docking`: a 10 t craft closes on a free 20 t one that turns at 0.11 deg/s, from 5 m, aimed 5 cm and
2 degrees wrong on purpose. Masses, inertias and capture limits come from the
[IDSS Interface Definition Document](https://ntrs.nasa.gov/citations/20220011643), revision F, tables
3.3.1.1-2 and 3.3.1.2-1.

| At contact | Measured | Capture limit |
|---|---|---|
| Closing speed | 0.0750 m/s | 0.05 to 0.10 |
| Lateral offset | 5.2 cm | 10 cm |
| Pitch and yaw | 1.80° | 4° |
| Roll | 1.00° | 4° |
| Lateral speed, turn rates | under 0.3% of the limits | 0.04 m/s, 0.2 deg/s |

| After contact | Measured | Limit |
|---|---|---|
| Momentum drift | 6e-9 N s of 500 exchanged | 1e-6 of it |
| Angular momentum drift | 7.6e-4 N m s | 4.1e-3, a millionth of momentum times distance |
| Latch slip | 0.35 mm | 5 mm |
| Relative speed after 60 s | 6e-12 m/s | 0.1 mm/s |
| Turn rate, against momentum alone | 9e-10 rad/s | 3e-5 |
| Energy, against momentum alone | 5e-7 J of 18.7 | 0.1% |

Head on with nothing turning, the final speed, the energy absorbed and the ring's peak stroke match an
inelastic impact and a damped spring worked by hand, the last within 1% (it ignores the ring's 50 kg).
`docking_too_fast` arrives at 0.30 m/s, is not caught, and drifts off with its momentum intact. Moving
any one limit just inside what was measured also prevents capture.

The force recorded between the craft is that of contact and latch together, and matches the rate at
which the target gains momentum within 0.1 N of 390 while the ring gives. Contact alone, recorded at
first, read 867 N there and 491 N at rest: the latch grips two crooked faces that go on pressing, and
cancels it. At rest 0.23 N is left, from the two turning together.

The angular drift is the latch's own: it holds two points up to 0.35 mm apart, and equal forces at
two points make a small torque. It does not shrink with the step. Without the latch it is 9e-8.

Of 27 bugs planted in the Python, the first tests missed 9. Of 4 in the latch, 1. All are now caught.

## Landing with attitude

`talaria-scvx`, after [Szmuk and Açıkmeşe 2018](https://arxiv.org/abs/1802.03827), whose problem is in
units of its own. Three of its numbers had to be settled first: the table's minimum thrust (0.30)
contradicts its figure (1.0, used here); the mass-flow constant (0.05) and the second case's starting
velocity are not printed and were inferred from the figures. **So a matching flight time is partly by
construction.** The rest of the figures were not used to choose them:

| | Ours | Read from the paper |
|---|---|---|
| First case, flight time | 3.191 | 3.19, used to infer the mass flow |
| Second case, flight time | 3.972 | 3.98, used to infer the speed |
| Second case, furthest north | 1.56 | about 1.58 |
| Second case, starting tilt | 85.1° | about 86° |

| Ten starting guesses, flight time 1 to 10 | First case | Second case |
|---|---|---|
| Spread of the answers | 0.0004 | none seen |
| Spread in the paper | 0.01 | 0.01 |
| Passes needed | 14 to 28 | 17 to 37 |
| Passes in the paper | 6 | 9 |

The answers agree; the speed does not. We take two to five times the paper's passes, often past its limit of 15.

**Independent solver.** IPOPT, given the dynamics written separately and no convexification, finds the
same flight times within 2e-3.

**Flown.** Scaled to 2000 kg and 40 m on Mars, 2% inside every limit, thrust replayed open loop in
Basilisk at 1 ms:

| | `szmuk2018_in_plane` | `szmuk2018_out_of_plane` | Limit |
|---|---|---|---|
| Flight time | 5.358 s | 6.655 s | |
| Propellant | 624.5 kg | 757.9 kg | |
| Misses the target by | 0.025 mm | 0.15 mm | 100 mm |
| Final tilt | 0.0001° | 0.0001° | 0.5° |
| Closest to the turn-rate limit | 0.52°/s inside | 0.70°/s inside | |
| Outside the glide slope | 0.07 mm | 0.05 mm | 1 mm |

Every limit was checked at each millisecond. The glide slope is a cone with its point on the target,
so a landing a hair to one side is a hair outside it; the 1 mm tolerance is the one landing uses.

**Without the 2% margin** the turn rate passes its limit between nodes, the plan fails its check and
is not flown.

Of 16 bugs planted in the problem, the first tests missed 4; of 20 in the guidance, 7. All are now
caught.

## Landing on the Moon

`blue_ghost_m1`, Basilisk at 10 ms, then MuJoCo for the last metres. 14 of 14 checks pass.

| | Flown | Limit or real value |
|---|---|---|
| Height against the real altimeter, from 48 m, rms | 0.22 m, worst 0.44 m | 0.5 m rms |
| Time over the last half metre | 1.03 s | 1.1 s, within 0.25 s |
| Main engine off before contact | 98 s | 100 s, published |
| Sink rate at contact | 0.24 m/s | 1.5 m/s |
| Drift at contact | 0.03 m/s | 0.3 m/s |
| Rests from its target | 0.03 m, with perfect navigation | 3 m |
| Tilt at rest | 1.6°, on ground sloping 1.6° | 6° |
| Deepest leg crush | 3.9 mm | 110 mm |
| Propellant used | 524 kg, 67 kg left | |
| Resting place moves at half the step | 0.9 mm | 5 mm |

The height match is partly by construction: [Blue Ghost](blue-ghost.md#the-guidance-inferred).

**Independent checks.** The guidance law's cost and first acceleration agree with a quadratic program solved
by Clarabel, and its best time with a search over such programs. Thirty seconds of free fall, begun at the real flight's height
and speed, agrees to 1 mm with SciPy integrating the turning frame's own equations.

**Energy after the engines stop** rises by 0.05 J. Halving the time step does not remove it. It follows the
square of the time MuJoCo's ground settles over (0.008, 0.059 and 0.20 J at 5, 10 and 20 ms), so it is energy
the springy ground gives back. The check allows what the ground holds under the resting craft, 0.07 J.

**Planted bugs caught:** a law 3% weak, no slowing before touchdown, one dead thruster, a last phase 12 s
short, and a law 20% weak.

**The short case.** Every push flies 29 s of landing (`tests/cases/lunar_landing.yaml`) in place of this one; the
comparisons with the real flight run each night. Of 12 more bugs planted in the lunar code, the short tests caught
11 and missed engines that stop on one foot, not three. A test of the computer alone now catches it.

## Docking with the station

`crew_dragon_demo2`, Basilisk over MuJoCo in a scene that falls round the Earth. 28 of 28 checks pass.

| | Flown | Limit or real value |
|---|---|---|
| Range against the real one beyond 10 m, rms | 1.9 m, worst 2.8 m | 5 m |
| Range over the last 10 m, rms | 0.17 m | 0.5 m |
| Time over the last 10 m | 121.2 s | 120.8 s, within 10 s |
| Closing speed at contact | 0.079 m/s | 0.05 to 0.10 m/s |
| Lateral offset at contact | 0.1 mm, with perfect navigation | 100 mm |
| Peak load on the ring | 567 N | 3500 N |
| Ring pushed in by | 8.5 cm | 30 cm |
| Momentum not explained by gravity | 5e-8 N s | 1e-3 N s |
| Resting place moves at half the step | 0.08 mm | 5 mm |
| Propellant used | 38.6 kg | |

The match is mostly by construction, and one real-flight check failed first: [Crew Dragon](crew-dragon.md#contact-and-a-check-that-failed).

**Meant to fail:** `crew_dragon_off_centre` believes the port to be 15 cm to one side, touches 14.9 cm off against
a limit of 10 cm, and is not caught.

**Independent checks.** Sharing among thrusters costs no more than 0.2% above the least that SciPy's
linear program finds. The transfer arrives when two bodies are flown round a point mass by SciPy. The whole scene, given the same pulses,
moves as two separate Basilisk spacecraft do.

**Planted bugs caught:** all 10 tried in guidance, thrusters and ring: signs of the tide and of attitude feedback, a
transfer from the wrong place, 1% too much speed, a port 10 cm off, a thruster's arm reversed, small pushes forgotten,
the ring's inertia counted twice, a latch that lets go, and a load without its lever arm.

**A bug found on the way,** older than this work: asked for next to nothing, a powered lander could be told to thrust
at less than its engine's least. A generated input found it; there is now a test.

## Caught by a tower

`starship_flight15`, Basilisk over MuJoCo with air. 19 of 19 checks pass.

| | Flown | Limit or real value |
|---|---|---|
| Speed of the steady fall | 98.6 m/s | 97 to 99 m/s |
| Altitude against the webcast's, rms | 13.3 m, worst 22 m | 20 m |
| First engine lit to last out | 19.20 s | 18.56 s, within 1 s |
| Fastest turn in the flip | 43.8°/s | 60°/s |
| Sink rate at the touch | 1.26 m/s | 1.5 m/s |
| Drift at the touch | 0.35 m/s | 0.5 m/s |
| Off the middle, along and across the arms | 0.77 m, 0.04 m | 2 m, 0.2 m |
| Lean at the touch | 3.3° | 5° |
| Peak load on the arms | 1.57 weights | 3 |
| Arms pushed down | 0.27 m | 0.5 m |
| First touch moves at half the step | 0.4 mm | 5 cm |
| Speed not accounted for | 0.03 mm/s | 0.1 m/s |
| Propellant used | 15.3 t of 21 t | |
| Swing after the engine stops | 3.0°, and under 1° after 15 s | |

The match is partly by construction. [Starship](starship.md) says where, and lists what defeats it: any crosswind, any
engine lost, and air more than about 5% from what it expects.

**Meant to fail:** `starship_engine_out` never lights its second engine, and misses the arms.

**Independent checks.** The air is summed by two programs, which agree to 2e-9 of the ship's weight. Near broadside it is within 12% of
a published flow solution, with nothing fitted. Both plans match solvers that do not know their formulas. What the
arms gave equals what weight, engines and motion need.

**Planted bugs caught:** each check has one that fails it, kept as a test. Among them: a push from nowhere, different air
in Basilisk, an answer that depends on the step, a ship held up by something other than the arms, one pin off,
a tower that is not where it is believed to be, and arms too soft or too stiff.

**Found on the way.** The planted twist passed at first: the check took the arms' direction from the flight software's
belief, not from the tower.

## Filling a Starship in orbit

`starship_refuelling`, Basilisk over MuJoCo in a scene that falls round the Earth. 29 of 29 checks pass. No such flight has been
made, so the last column holds limits, not real values.

| | Flown | Limit |
|---|---|---|
| Contact | 1,025 s, 0.050 m/s, 1.2 mm to one side | 0.02 to 0.10 m/s, 0.2 m |
| Peak load on probes, and on locks | 5.5 kN, 7.3 kN | 20 kN |
| Moved | 100,000 kg from 1,325 to 2,335 s | within 0.5% |
| Outlets uncovered while valves are open | 0 s | 0 s |
| Worst attitude error while joined | 0.74° | 5° |
| Propellant used | 8,123 kg: 1,166 to settle, 6,488 while it flows | |
| Mass not accounted for | 1e-8 kg | 1e-3 kg |
| Momentum not accounted for | 0.09 N s | 5.6 N s |
| Angular momentum not accounted for | 7.2 N m s | 27 N m s |
| At half the step: contact, final attitude | 2.5 ms, 0.004° | 50 ms, 0.5° |

[Starship refuelling](starship-refuelling.md) has the cost of other pushes and flows.

**Meant to fail:** `starship_refuelling_unsettled` pushes at 8e-5 g for 10 s. An outlet is uncovered for 61 s with its valve open,
and 5.2 t too little arrives.

**Independent checks.** Mass, momentum and angular momentum are summed apart from the simulation in every run, with what the
moving liquid carries. The pipe's push matches Euler's turbine equation within 0.2%. Propellant used matches the rocket equation within
2%, and the time for the climb to settle the tanker matches free fall within 5%.

**Planted bugs caught:** propellant lost on the way, a push and a turn from nowhere, sums that leave out what the moving liquid carries,
a lock that gives, valves that never open, a pilot blind to the moving centre, steps too long, latches that forget their grip. Each of the 28 recorded signals was set to zero in turn, and a
test failed each time.

**Found on the way.** Docked ships jumped when one burned propellant: MuJoCo resets a latch's grip when a mass changes. No earlier
scenario ran long enough after docking to show it.

## Orion docking with Starship

`artemis_iii_docking`, Basilisk over MuJoCo in a scene that falls round the Earth. 29 of 29 checks pass. No such flight has been made, so the last
column holds limits, not real values.

| | Flown | Limit |
|---|---|---|
| Contact | 1,418 s, 0.0749 m/s, 2.0 mm to one side | 0.05 to 0.10 m/s, 0.1 m |
| Load on the ring | Under 1 kN | 3 kN |
| Ring pushed in | 114 mm | 300 mm |
| Hooks: along, across | 0.14 kN, 0.90 kN | 5 kN |
| Hooks: twist, bending | 0.27 kN m, 4.5 kN m | 15 kN m, 65.3 kN m |
| Worst attitude error of the pair, and at the end | 2.16°, 0.06° | 5° |
| Turning at the end | 0.0013°/s | 0.01°/s |
| Propellant used | 10.9 kg by Orion, 51.2 kg by Starship | |
| Momentum not accounted for | 0.00014 N s | 0.025 N s |
| At half the step: contact, final attitude | 1.7 ms, 0.015° | 50 ms, 0.5° |

[Artemis III](artemis-iii.md) has other sways, and Orion steering.

**Meant to fail:** in `artemis_iii_orion_not_told` Orion steers with the pushes that suit it alone. The pair swings 8.9° from where it should
be and is still turning at 0.042°/s at the end.

**Independent checks.** The ring's stroke matches a spring and a damper between two masses within 0.3%. The untold pair's swing matches one equation
of motion, 8.93° against 8.93°, and 0.06° rms throughout. That equation needs the orbit's pull on the pair: without it the match is 9.30°. In small cases the pair's turning matches one solid
craft flown apart, given the same pulses, and the hooks' loads match what swings the other craft.

**Planted bugs caught:** a pilot blind to the port's motion, a pilot not told of the pair, thrusters left out of the books, navigation that leans,
hooks carrying too much, a pair that ends elsewhere at half the step. Each signal recorded about the pair was set to zero in turn. Three results went unnoticed,
and now have a test.

**Earlier runs** of Crew Dragon and of refuelling give the same telemetry, results and checks, to the last bit.

## ClearSpace-1 catching PROBA-1

`clearspace_1_proba_1`, Basilisk over MuJoCo in a scene that falls round the Earth. 21 of 21 checks pass. No such flight has been made, so the last
column holds limits, not real values.

| | Flown | Limit |
|---|---|---|
| Arms start to close | 157 s, 1 mm and 0.06° off, 0.017°/s unmatched | 5 cm, 3°, 0.3°/s |
| Caged, then first touched | 160.7 s, 164.4 s | In that order |
| Hardest push of an arm | 138 N | 200 N |
| Slip while the pair is stopped | 0.13 mm, 0.008° | 5 mm, 0.5° |
| Worst attitude error of the pair | 0.35° | 5° |
| Turning, from and at the end | 3.41°/s, 0.013°/s | 0.05°/s |
| Propellant used | 0.24 kg | |
| Momentum not accounted for | 0.000019 N s | 0.000047 N s |
| At half the step: first touch, place in the grip, final attitude | 1 ms, 0.02 mm, 0.004° | 50 ms, 5 mm, 0.5° |

[ClearSpace-1](clearspace-1.md) has other tumbles, and two cures for a fast one.

**Meant to fail:** in `clearspace_1_too_fast` the target tumbles at 5°/s, slides sideways after the controls go off, and jams with one hook beside it, not behind.

**Independent checks.** The push on the way in matches Newton's law in turning axes within 1%. The slide after the controls go off matches straight lines
within 15%; the sum leaves out the swing of the arms. The tumble matches Euler's equations, and the servicer's path a second plant given the same pulses.

**Contact step.** The momentum left over falls fourfold each time the contact step is halved, so it is the integration and not a leak. A target that jams needs
0.5 ms for the books to close, and one held at 4°/s needs 1 ms. The scenario's 2 ms is enough at 3°/s.

**Planted bugs caught:** about 40 in all, four of them in the new C++. Each recorded signal was set to zero in turn.
A review planted 23 more. Five got past, and each now has a test: a hook's load 30% too small, a hook beside the target counted as
behind it, the speed and the turning left between the two never read, and an order to turn that forgot the orbit.

**The everyday tests** take 41.9 s, and 37.2 s without the new ones, on one Mac.

**Earlier runs** of the station, Artemis III, refuelling and Blue Ghost give the telemetry of the app's stored records to the last bit. Starship's catch and
`szmuk2018_out_of_plane` give that of the branch this one started from.

## Landing Perseverance

`perseverance`, Basilisk over MuJoCo. 24 of 24 checks pass. [Perseverance](perseverance.md) has the full comparison, other flights and what is by construction.

| | Flown here | Real | Limit |
|---|---|---|---|
| Path, separation to touchdown | 8.5 m rms, 19 m at worst | NAIF's track | 20 m rms |
| Propellant, separation to cut | 302.3 kg | 291.8 kg | 5% |
| Sink, drift at touch | 0.750, 0.0005 m/s | 0.766, 0.038 m/s | 0.65 to 0.85, 0.3 m/s |
| First contact to knowing it | 0.78 s | 0.81 s | 0.3 s apart |
| Left in the bridles when cut | 0 N | | 50 N |
| Box on the way down | 0.25 m | 0.30 m or less | 0.30 m |
| How far the stage flew | 634 m | 669 m | 10% |
| Greatest pull of a bridle | 6.1 kN | | |
| Stage at first touch, at half the step | 0.3 mm | | 50 mm |

**Meant to fail:** in `perseverance_let_go_too_soon` a quick watch takes the start of the lowering for a landing. The stage lets go with 4,400 N in the bridles and
the rover falls 17 m. 16 of 20 checks pass.

**Independent checks.** Momentum, spin and propellant are summed apart from the simulator. The pull of each bridle is worked out again from where the two craft are,
and what the three gave the rover is compared with how it moved. A weight on a rope swings and bounces at the period worked out by hand. G-FOLD's plans for the same divert, both passed by
`verification.py`, need 160 kg in the same time and 149 kg in their own, against 173: the flight does not beat the least.

**Planted bugs caught:** 70, twelve of them in `cpp/ropes.h` and `scene.cpp`. Each recorded signal was set to zero in turn. Ten got past at first, and each now has a
test. The last: with two ropes being paid out, cutting one set the other back to its length at time zero.

**The everyday tests** take 53 s, against 57 s for the branch this one was merged with, on one Mac. The wall time varies by more than the new tests add; their
processor time is 22 s more, spread over the cores (312 s against 290).

**Reviewed.** 39 more bugs were planted, two of them in the ropes, and each signal zeroed again. Eight got past: a phase that ends a period late, friction not read, legs not down at the touch,
half-step timing, where propellant is counted from, the rover's speed at rest, and two of the books never seen to fail. Each has a test now. One bug changed nothing,
because the line it removed did nothing.

**A latch in orbit** is now read with the planet where it is. Two craft held 40 m apart for half an hour pull with what the tide and their turning give by hand, to 0.1%.
Before, that reading was 5 to 34% low. The eight orbit scenarios keep their outcomes and paths. The largest change is in the locks of the unsettled refuelling, 7,016 N
at most and not 6,993, against 20,000 allowed.

**Earlier runs** of the other 18 scenarios give the same results and telemetry, to the last bit, as the branch this one was merged with.

## Our controllers against Basilisk's

2026-12-25. Four modules of Basilisk's flight software, compiled unmodified from the commit we vendor, flown in place of ours. The harness was a
throwaway one, and is not in the repository.

**Attitude.** `mrpPD`, and `mrpFeedback` without its integral term, give our torque to 2 parts in 10,000 for an even body and small errors.
On an uneven body they differ, as each has one gain for all three axes. It was set from the largest inertia, then from the smallest.

| Scenario | Ours | Theirs, largest | Theirs, smallest |
|---|---|---|---|
| Blue Ghost, propellant (kg) | 524.09 | 524.10 | 524.09 |
| Crew Dragon (kg) | 38.6 | 38.6 | 37.4, **2 checks fail** |
| Refuelling (kg) | 8,123 | 8,123 | 8,141 |
| Artemis III, Orion and Starship (kg) | 10.9, 51.5 | 11.2, 76.8 | 10.7, 45.0 |
| ClearSpace-1 (kg) | 0.244 | 0.244 | 0.244 |
| Perseverance, powered flight (kg) | 302.37 | 302.36 | 302.37 |
| Starship | caught | **not at rest**, 9.2° of lean at contact | **misses the arms** |

Unless marked, every check passes. Starship also rolls more slowly than it pitches by choice, which one gain cannot do. Artemis III was flown before a stray
pulse was taken out of it (below), which has since made Starship's 51.5 kg into 51.2 kg.

**Thrusters.** Ours finds nearly the least propellant. Theirs takes the smallest thrusts, then adds the same to all until none is negative.

| Propellant (kg) | Ours | `forceTorqueThrForceMapping` and `thrFiringRemainder` | Ours with `thrFiringRemainder` |
|---|---|---|---|
| Crew Dragon | 38.6 | 60.5 | 39.7 |
| Refuelling | 8,123 | 23,050 | 8,160 |
| Artemis III, Orion and Starship | 10.9, 51.5 | 18.3, 90.8 | 11.4, 54.4 |
| ClearSpace-1 | 0.244 | 0.403 | 0.243 |

All of these pass. Blue Ghost's engines all push up, and there the mapping fails: asked for 600 N and a small turn, it gives the turn and 35 N.

**A fault in the mapping.** Take two thrusters on the x axis, both pushing along z, which can turn a craft about y but not about x. Asked to turn about y it
does nothing. Asked to turn about x it turns about y. It drops the rows of its matrix that are all zero, but not the matching parts of the request.

## How often engines and flaps are stepped

2026-12-25. The lab moves throttles, swivels and flaps towards what was ordered, every 10 ms, in a control period of 20 ms.

| Starship, stepped every | 10 ms | 5 ms | 2 ms |
|---|---|---|---|
| Along the arms from the catch (m) | 0.769 | 0.758 | 0.755 |
| Sink rate at contact (m/s) | 1.263 | 1.270 | 1.274 |
| Peak load on the arms, in weights | 1.570 | 1.618 | 1.614 |
| Propellant (kg) | 15,261 | 15,255 | 15,256 |
| Engine out: angle left after the flip | 15.2° | 15.3° | 15.3° |

Outcomes and failed checks are the same. The physics is stepped as often, so this bounds the two together. For Perseverance, 2 or 4 times as often changes
the propellant by 4 g. Other craft have engines that are only on or off.

## What a second reviewer found

2026-12-26. CodeRabbit read the code of the six new scenarios and reported 26 possible faults, then 4 more on 2026-12-27 once those were dealt with. Each was tried. Nearly all were real, and most
could only show in a scenario nobody has written yet. Of the flights compared before and after, only Artemis III changed.

- **A stray pulse.** When the hooks closed within a thruster window, what was left of the target's last pulse was fired and not counted.
  It made the peak twist on the hooks 397 N m. It is 266 N m.
- **A way in was looked at every half second**, so a very short one could pass through its target unseen. How near it comes, and its
  hardest push, are now found exactly. And nothing compared what was
  flown with the keep-out sphere. A check now does: 2.10 m, where 1.9 m is allowed. It first measured from
  the target's centre of mass, 2.7 cm from the middle of the box the sphere is about, and gave 2.08 m.
- **Pumped flow could overshoot** in a step that crossed the end of its ramp. Steps now stop there.
- **A test had stopped testing.** The shortcut that leaves out the second flight of most tests had been given to one that is about it.
- **Scenarios that would have crashed or flown wrongly are refused**, such as two phases of one name, or stages shorter than a window.

One was wrong: a tower catch out of propellant at ignition does end in a record.

## A thousand landings

2026-12-24. `talaria campaign campaigns/mars_descent.yaml --runs 1000`: the nominal descent with noisy navigation, a new plan
every 5 s, and the last 5 m straight down. Start, speed, engine and gravity vary, and so do the errors. All spreads are
[chosen](open-questions.md), so these percentages describe this made-up case and no real lander.

| | Value | 95% interval |
|---|---|---|
| Passed | 988 of 1000, 98.8% | 97.9% to 99.3% |
| Miss, median | 1.17 m | 1.12 to 1.22 m |
| Miss, 95% of runs below | 2.41 m | 2.26 to 2.54 m |
| Touchdown speed, 95% of runs below | 0.83 m/s | 0.83 to 0.85 m/s |

| Zone | Size | Runs inside |
|---|---|---|
| 50% | 2.39 by 2.25 m | 49.4% |
| 95% | 4.98 by 4.68 m | 95.5% |
| 99% | 6.18 by 5.81 m | 98.8% |

The runs fill the zones about as they should, so misses are close to normally distributed.

**Every failure is a weak engine.** All 12 hit the ground too fast, at 1.1 to 6.3 m/s against a limit of 1.

| Engine's strength | Runs | Failed |
|---|---|---|
| Below 95% | 23 | 10 |
| 95 to 95.5% | 54 | 2 |
| Above 95.5% | 923 | 0 |

Guidance keeps back 5% of the thrust range. A weaker engine uses all of that and the lander falls behind its plan. More
reserve would cost propellant; [how much is right](open-questions.md) needs a real engine's spread.

**Height error.** With 1 cm, 10 cm or 1 m of steady error in height, either way, it touches down at 0.70 m/s.

**Guidance failing in flight.** Guidance that crashes, gives up, lies, or offers a plan for the past or too late leaves the first plan
flying, and the lander arrives. TLC checked any plan offered at any time, in flights 7 ticks long. Six bugs planted in the
model were caught, and 16 of 17 planted in the code around it and in the tubes. The other led to a new test that catches it.

**Tubes.** From 10 made-up flights with a known spread, the next lay inside the 50% and 95% tubes that often, within 4 points, over 800 tries.
Being early or late by 30 m did not widen them.

## Landing on replanning alone

2026-12-24. `mars_descent_replanned`: 0.34 m/s² to the side that guidance is not told of, and no tracking. Guidance plans again every 4 s.

| | Plans | Miss | Furthest from the first plan |
|---|---|---|---|
| Planning again | 11 | 1.0 m | 39 m |
| One plan | 1 | 303 m | |

## Mesh convergence, paper case at 78.4 s with 1490 kg dry mass

| Intervals | 50 | 100 | 200 | 400 | 800 |
|---|---|---|---|---|---|
| Propellant (kg) | 399.807 | 399.291 | 399.046 | 398.926 | 398.868 |

## Tracker bandwidth

Touchdown speed in m/s, limit 0.5. The two mismatches are 3% thrust and 1% gravity.

| Bandwidth (rad/s) | 0.8 | 1.5 | 2.5 |
|---|---|---|---|
| Weak engine, 50 s | **0.611** | 0.100 | 0.043 |
| Strong engine, 23.4 s | 0.107 | 0.096 | 0.047 |

## Accepting plugins

Measured 2026-12-27 with `talaria verify --self` and `--plugin`, on the same machine. All 25 planted plugins were judged as they should be, in 4 s.

| Plugin | Settings | Verdict | Why |
|---|---|---|---|
| `gfold` | defaults | accepted | Its proof of infeasibility holds. With `replan_every_s: 3`, its 4 plans in flight were good too |
| `hcw` | defaults | accepted | |
| `scvx` | `margin: 0.02` | accepted | |
| `scvx` | defaults | rejected | Thrust dips 1.2% of the maximum below its minimum between the plan's points |
| `polynomial` | defaults | rejected | It imports the lab, being part of it. Nothing else is wrong |
| `least_effort`, the guide's | `segments: 60` | accepted, with a warning | It says "solved" of a problem with no answer |

## Not tested

Noise, dispersions and replanning for anything but descent; sensors that drift or drop out; real solver delays; other machines;
real-time execution.
