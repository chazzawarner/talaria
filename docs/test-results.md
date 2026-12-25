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
time was the Moon, drawn without a graphics card, so on Linux only WebKit draws it now.

**Cheaper flights and plans, 2026-12-24.** Successive convexification set its problem up more slowly than
it needed to: six of the paper's cases took 12.5 s of processor time and now take 8.9 s, with flight times
within 5e-6 s. Docking and touchdown took 14.1 s over six scenarios and now take 7.5 s, with every
telemetry value the same. Two gaps found on the way are now tested: the work done by the engine, and
refusing an attitude that is not of unit length.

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

## Not tested

Noise, dispersions and replanning for anything but descent; sensors that drift or drop out; real solver delays; other machines;
real-time execution.
