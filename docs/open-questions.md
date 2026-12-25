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
    one also tilts to line the craft up. Does that matter to anything we would ask?
16. Uniform gravity is set on MuJoCo's compiled model before every step, since a recompile discards
    it. Basilisk's own gravity module is the supported way; worth moving to if bodies ever need
    different gravity.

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
