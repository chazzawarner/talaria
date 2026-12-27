# The problems

Each adds one capability the library lacks, and each has an answer we can check against that we did
not produce.

| # | Problem | New capability | Evidence from outside | Status |
|---|---|---|---|---|
| 1 | **Pinpoint Mars landing.** A point-mass lander flies to a target on least propellant | The base: guidance, plant, checks, records | Blackmore et al. 2010, two other solvers | Done |
| 2 | **Touchdown.** The last metres: attitude, engine lag, legs on ground | Rotation and contact, through Basilisk and MuJoCo | Resting force, energy, static tipping angle, tripping speed | Done |
| 3 | **Docking and capture.** Approach, touch and hold a free-floating target | Two moving bodies, joined during a run | Momentum conservation, hand-worked impacts | Done |
| 4 | **Landing with attitude.** Position and attitude planned together | Non-convex guidance, solved by successive convexification | Szmuk and Açıkmeşe 2018, published parameters | Done |
| 5 | **Orbital rendezvous.** Meet a target in circular orbit on least fuel | An orbital frame | Carter 1991, two cases | Done |
| 6 | **Landing on the Moon.** Blue Ghost Mission 1, from 20 km to rest on crushed legs | Real flight, pulsed engines, phases, a turning Moon | NASA's altimeter curve and Firefly's published times | Done |
| 7 | **Docking with the station.** Crew Dragon Demo-2, from 400 m below to hooks closed | Contact in orbit, control through pulsed thrusters in any layout, a ring that is drawn in | Ranges read from NASA's video, the docking standard's limits | Done |
| 8 | **Caught by a tower.** Starship flight 15, from a belly-first fall to rest on the arms | Air on a body with flaps, engines that swivel and go out in turn, a flip | Altitudes and engine changes read from SpaceX's webcast, a published flow solution | Done |
| 9 | **Filling a Starship in orbit.** One meets another, docks, settles and moves 100 t across | Liquid that moves in and between craft, two craft flown as one | None has flown. Euler's turbine equation, Centaur's settling times, loosely | Done |
| 10 | **Artemis III.** Orion docks with a Starship that sways, and one of them turns the pair | A target that does not hold still, one craft steering both, loads through closed hooks | None has flown. NASA's plan and studies, the docking standard's limits, sums by hand | Done |
| 11 | **Catching PROBA-1.** ClearSpace-1 matches a tumble, closes four arms and stops the pair | A target that tumbles freely, jointed arms, a grip without a latch | None has flown. The 3°/s it is designed for, Euler's equations, sums by hand | Done |
| 12 | **Landing Perseverance.** Mars 2020's descent stage diverts, lowers the rover on bridles, feels it touch, lets go and flies away | Ropes that are paid out and cut, two craft flown as one and then apart, a landing sensed from thrust alone | The real landing: NAIF's reconstructed path, JPL's fuel, times and distances | Done |

**Why this order.** Touchdown brings in contact, which docking reuses. Both make the simulator trusted
before new guidance is judged in it. Rendezvous comes last because it adds least. The owner
doubted it; it was built because by then it needed only one new solver and one new problem file, and it
tests the design on something that is not a landing.

**Left out for now.** Booster recovery: its grid fins and supersonic air need a model we cannot yet check.

## Done means

For every problem: `run`, `replay` and `export` work, bugs planted in it are caught, and landing's
records do not change.

1. **Landing:** met; see [results](test-results.md). Replanning, noise and
   dispersions too; see [a thousand landings](test-results.md#a-thousand-landings).
2. **Touchdown:** resting force equals weight within 0.1%; no energy gained in contact; results stable
   when the time step is halved; tips over on the right side of the static limit.
   **Met**; see [results](test-results.md#touchdown).
3. **Docking:** linear and angular momentum conserved through contact and latching; relative motion
   ends inside a stated capture limit. **Met**; see [results](test-results.md#docking).
4. **Landing with attitude:** the same flight time from ten starting guesses, as the paper reports;
   every constraint holds between nodes when flown in Basilisk.
   **Met**, with three of the paper's numbers inferred and more passes than it needs; see
   [results](test-results.md#landing-with-attitude).
5. **Rendezvous:** both published fuel costs within the paper's rounding; flown in Basilisk's two-body
   gravity, not the linear model that planned it, with the difference explained. **Met**; see
   [results](test-results.md#rendezvous).
6. **Landing on the Moon:** lands within its gates; height within 0.5 m rms of the real altimeter's
   and the last half metre within 0.25 s. **Met**, partly by construction; see [Blue Ghost](blue-ghost.md).
7. **Docking with the station:** captures inside the docking standard's limits and stays joined; range within 5 m
   rms of the real one beyond 10 m and 0.5 m inside it. **Met**, mostly by construction; see
   [Crew Dragon](crew-dragon.md).
8. **Caught by a tower:** comes to rest on the arms inside every gate; altitude within 20 m rms of the webcast's and
   the burn within 1 s; the air near broadside within 12% of a flow solver's. **Met**, partly by construction, and
   only in still air; see [Starship](starship.md).
9. **Filling a Starship:** docks, settles before any valve opens, moves the planned amount within 0.5%, holds its
   attitude within 5°, and accounts for every newton-second, the moving liquid's included. **Met**, with nothing real to compare
   with; see [Starship refuelling](starship-refuelling.md).
10. **Artemis III:** a pilot follows the port of a swaying craft into the docking standard's limits; either craft then turns the
    pair within 5° and ends still; every push is accounted for; a pilot that is not told of the pair loses it, by as much as one
    equation says. **Met**, with nothing real to compare with; see [Artemis III](artemis-iii.md).
11. **Catching PROBA-1:** the servicer meets a 3°/s tumble inside every gate, touches nothing until the target is caged, holds it without a latch
    or a slip, and stops the pair; a faster tumble is lost, for the reason a sum by hand gives. **Met**, with nothing real to compare with; see
    [ClearSpace-1](clearspace-1.md).
12. **Landing Perseverance:** the rover is put down on its wheels at the ordered speed, the stage notices from its thrust alone, cuts slack
    bridles and falls clear; path, propellant, time to notice and distance flown are near the real ones; a watch that listens too soon
    drops the rover. **Met**, partly by construction, with perfect navigation and no wind; see [Perseverance](perseverance.md).
