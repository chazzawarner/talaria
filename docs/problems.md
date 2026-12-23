# The first five problems

Proposed order. Each adds one capability the library lacks, and each has an answer we can check
against that we did not produce.

| # | Problem | New capability | Evidence from outside | Status |
|---|---|---|---|---|
| 1 | **Pinpoint Mars landing.** A point-mass lander flies to a target on least propellant | The base: guidance, plant, checks, records | Blackmore et al. 2010, two other solvers | Done |
| 2 | **Orbital rendezvous.** Meet a target in circular orbit on least fuel | A second problem type and an orbital frame | Carter 1991, two cases | Benchmark reproduced |
| 3 | **Touchdown.** The last metres: attitude, engine lag, legs on ground | Rotation and contact, through Basilisk and MuJoCo | Free fall, resting force, energy, static tipping angle | Contact runs from Rust |
| 4 | **Landing with attitude.** Position and attitude planned together | Non-convex guidance, solved by successive convexification | Szmuk and Açıkmeşe 2018, published parameters; two MIT implementations to assess | Not started |
| 5 | **Docking and capture.** Approach, touch and hold a free-floating target | Two moving bodies, joined during a run | Momentum conservation, hand-worked impacts | Not started |

**Why this order.** Rendezvous comes second because it is cheap, still a point mass, and tests the
architecture's main claim: that a new problem needs a new problem type, not a new framework.
Touchdown comes before landing with attitude because the simulator must be trusted before guidance is
judged in it. Docking reuses 2 and 3.

**Left out for now.** Booster recovery needs an aerodynamic model we cannot yet check.

## Done means

1. **Landing:** met; see [results](test-results.md). Replanning, noise and dispersions still to add.
2. **Rendezvous:** both published fuel costs within the paper's rounding; flown in Basilisk's two-body
   gravity, not the linear model that planned it, with the difference explained.
3. **Touchdown:** resting force equals weight within 0.1%; no energy gained in contact; results stable
   when the time step is halved; tips over on the right side of the static limit.
4. **Landing with attitude:** the same flight time from ten starting guesses, as the paper reports;
   every constraint holds between nodes when flown in Basilisk.
5. **Docking:** linear and angular momentum conserved through contact and latching; relative motion
   ends inside a stated capture limit.
