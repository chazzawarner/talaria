# Open questions

**Mathematics**

1. Is the 27° engine cant the right reading of Blackmore et al.? The 2007 paper would settle it;
   we could not obtain the full text.
2. Losslessness is checked after each solve, not proved for the discretised problem with tilt,
   speed and glide-slope limits all active. Which combinations break it?
3. Fuel is assumed unimodal in final time. The papers observe this and do not prove it.
4. Near the edge of feasibility Clarabel can return `NumericalError` rather than a certificate
   (paper case, 40 intervals, 400 kg). It is reported as a numerical failure, which is safe but
   less informative.

5. Answered: "infeasible" comes with a certificate, and every run checks it, exponential cones included.

**Flight behaviour**

6. Answered: plan to a point above the ground, then come straight down at a steady speed. From 5 m at 0.7 m/s, a metre of error
   in height still touches down under 1 m/s.
7. Answered: keep flying the plan it has. What if that plan is itself no longer safe, after a real fault?
8. How much thrust reserve is enough? The 5% chosen covers an engine about 5% weak: in
   [1000 landings](test-results.md#a-thousand-landings) every failure had one at least 4.7% weak. How weak can a real one be?
9. Attitude lag is ignored, and thrust direction can jump at a switch. How much does a rate limit
   cost?

**Architecture**

10. Answered: [what five problems share](architecture.md#what-five-problems-share).
11. Bit-identical replay was seen on one machine. The tolerance for others (1e-6) is a guess.
12. The Linux target is the owner's ThinkPad: x64, 8 CPU threads, 16 GB. Its distribution and GPU are
    not recorded. Every test passes on GitHub's Ubuntu 24.04 (x64), but nobody has opened the app on Linux.
13. How should a Rust host call guidance written in Python?
14. Landing legs: what stiffness, damping and friction? `mars_touchdown` uses 40 kN/m and 4 kN s/m a leg,
    chosen to stop 1550 kg in about 0.1 m, not taken from a real leg.
15. The docking ring's 3 kN/m and 6.3 kN s/m are chosen to stop 10 t in 5 cm. It only slides: a real
    one also tilts to line the craft up. Does that matter to anything we would ask? The station docking's ring tilts;
    the older problem's does not.
16. Uniform gravity is set on MuJoCo's compiled model before every step, since a recompile discards
    it. Basilisk's own gravity module is the supported way; worth moving to if bodies ever need
    different gravity. In orbit they do, and there each body is given its own pull less that on the origin.

**Landing with attitude**

17. Nothing corrects the flight: there is no attitude tracker, so an engine 3% weak would miss. What
    should track a plan whose thrust and attitude are both at their limits?
18. The method takes two to five times the passes the paper reports. The paper marks its trust-region
    weight as changing from pass to pass, but prints one value. Is that the difference?
19. The 2% margin was chosen, not derived. It would be better to impose the limits between nodes.

**Rendezvous**

20. The plan misses by 2.8 m from 1 km, all of it from linear gravity. Guidance could plan on the next
    order, or correct on the way. Which is worth having depends on noise, which we do not model.
21. A burn is instant. How much would real burns of minutes cost?

**Exchange with other tools**

22. CCSDS orbit and attitude messages need calendar epochs and a time system. Runs count nanoseconds
    from zero. Worth adding when another tool needs to read a run, not before.

**Landing on the Moon**

23. Which way did Blue Ghost approach? West to east is assumed.
24. What does the published 40 m/s at 500 m describe? It cannot be the vertical speed.
25. What set the time to go? D'Souza's own rule does not fit the last pass.
26. Crush force, inertia, centre of mass and starting mass are chosen. Has Firefly published any?
27. Mass is held once the legs are in the model, about 0.7 kg of propellant. Worth fixing if the last metres
    are ever studied closely.
28. Blue Ghost slowed over its last metre. By command, by thrust reflected from the ground, or because a foot
    had touched? It is fitted here, not explained.
29. With other lengths for the last guided phase, 3 of 12 tried fail the check on energy after the engines stop,
    by up to 0.07 J, and one bounces 7 cm. The engines stopped while it was still settling. What bound is right
    then? The published flight's own settings pass.
30. After a gentle landing the legs crush only 3 to 6 mm, and halving the step then moves the deepest crush by
    about its limit of 1%, or 0.04 mm. In 24 short landings on different slopes and at different masses, 7 went
    over it, by up to 2.6 times. Should the limit have a floor in millimetres, or the contact step be shorter?

**Navigation and campaigns**

31. When is a node-graph editor worth building? When a scenario has parts to connect, not just values to set: a choice of sensors
    feeding a choice of estimators, or phases that lead to different phases. Two problems needing that would settle it.
32. The noise (0.2 m, 0.05 m/s), bias (1 m, 0.02 m/s) and spreads in `mars_descent_noisy` and its campaign are chosen. What would a real
    radar and inertial unit give? Every percentage a campaign reports depends on them.
33. Noise is independent from one reading to the next. Real sensors drift, and drop out.
34. Only descents can have navigation errors. The other problems see the truth.

**Changing the landing site**

35. How should guidance choose a new site in a Mars descent? A plan that ends anywhere but the target is refused today, so it cannot. The
    problem would have to say which sites are allowed, and the check would accept a plan ending at any of them. The app already shows a move.

**Docking with the station**

36. Crew Dragon's real ring swings for about 20 s after contact and ours does not. What are its stiffness and
    damping? None are published; the swing's period, 4 to 5 s, could be used to fit them.
37. Which way does each Draco fire? Directions are inferred from the shape of the hull.
38. What is a Draco's shortest pulse? 20 ms is chosen. It sets how finely the craft can be held.
39. Which sign convention do NASA's cross products of inertia for the station follow?
40. How should a craft back off after a missed capture? Needed before sensors or faults are added.
41. How often would it dock with real sensors? Nothing here has noise.

**Caught by a tower**

42. What does a returning Starship weigh? 175 t at ignition is inferred. Any published figure would test it.
43. How does the real ship steer across the arms while it falls? Ours cannot. Yaw is the likely answer.
44. How would guidance choose its own moment to light, and spare throttle for later? Most of what defeats this
    flight comes from a fixed timetable.
45. How do the real arms hold a ship still? Ours rocks on its pins by 3°, and is within 1° after 15 s.
46. How wrong is the air in mid-flip? Lift there is 25 to 45% below the one flow solution we have.
47. Which way does the pattern of engines face, belly or back? It sets how far the ship leans on its last one.

**Filling a Starship in orbit**

48. How will a real transfer compare? None has flown. When one does, its flow, push and time to settle test this.
49. How hard do 100 to 1,500 t of sideways slosh shake two joined ships? Nothing here says.
50. Where are Starship's thrusters, how strong are they, and what is their specific impulse? Settling's cost goes as one over it.
51. How can a 100 t depot settle at 1e-4 g on 100 lb of gas an hour, as published? It implies a specific impulse near 790 s.
52. How stiff are the probes, and what load can they take? Everything about them but their number and place is chosen.

**Orion docking with Starship**

53. How still will Starship hold itself? The docking standard's 0.2°/s is far too loose for a port 33 m from the middle. Is there a tighter agreement
    between NASA and SpaceX?
54. Where do Orion's six pods sit and which way does each nozzle point? It sets how well Orion could hold the pair if Starship could not.
55. Where exactly is the port on Starship's nose, and how much does the test article weigh?
56. How much does swinging of Orion's wings, or 20 t of slosh, disturb a pair held this gently? Neither is modelled.
57. Should Basilisk's gravity-gradient model be put on each craft? Alone, neither is turned by gravity here.

**Flight software**

58. Answered: no better, and Starship is not caught with Basilisk's. The [decision log](decision-log.md) says why ours stay. How should a craft cancel
    a steady torque it was not told of? Ours cannot; `mrpFeedback` can.

**ClearSpace-1 catching PROBA-1**

59. How does PROBA-1 turn, and how fast? No measurement was found. The line it turns about matters as much as the rate: at 5°/s some are caught and some not.
60. How hard may it be pressed, and where? OHB keeps to a limit that is not published. Ours, 200 N, is chosen.
61. Does the real servicer drift as ours does once its controls are off, and how does it allow for that? Closing more slowly is the simplest cure we found.
62. How often would it be caught? One tumble at each rate was flown, with perfect navigation.
63. Which end of PROBA-1 is approached, and does the launch ring there get in the way of the deck or the arms? Here contact ignores it.
64. Should MuJoCo hold each motor to its torque? The lab does it every 20 ms, by moving where the joint's spring rests.

**Landing Perseverance**

65. How often would it land with real navigation and wind? The sink, drift and swing are too good here. A campaign with errors in the radar's speeds is the next step.
66. How stiff are the bridles, and how well do they damp? Ours comes from a ringing at 4 to 5 Hz in a record made from the stage's own sensors.
67. What are the real moments of inertia, and exactly where are the engines? The first are chosen and the second scaled from a drawing.
68. How does the real allocation share a lift among engines, and where does the 3.6% more propellant here come from? Every phase but two uses more.
69. What did the exhaust do to the ground and the rover? It dug holes for Curiosity. Nothing here pushes back.
70. How hard is a stiff latch pulled on while a joined pair flies at 20 ms steps? Read there, the share that comes from turning is 4.5% low. At 10 ms it is right
    to 0.2%, and at 2.5 ms to 1 part in 100,000. What moves is not affected. Every peak we report is read at 10 ms or less, but for the locks in refuelling, which are softer.

**Accepting plugins**

71. Should a run refuse a landing plan that takes another time than was asked, or starts at another moment? `talaria verify --plugin` does. A run does
    not: plans 2 s too long, and begun 1 s too early, were both flown and passed, and one begun 1 s late stops the run with an error about time.
