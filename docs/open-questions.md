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

**Flight behaviour**

5. What should the terminal phase be? A plan that ends at zero height and speed has no tolerance
   for height error. Options: end above the surface with a slow constant descent, or replan late.
6. What is the safe action when a replan fails mid-flight? Needed before fault tests.
7. How much thrust reserve is enough? 5% was chosen, not derived. Dispersions should set it.
8. Attitude lag is ignored, and thrust direction can jump at a switch. How much does a rate limit
   cost?

**Architecture**

9. Does `SimulationBackend.advance` suit Basilisk, which runs its own scheduler? The spike ran
   fixed scenarios, not command-by-command stepping.
10. What do landing and rendezvous problems really share?
11. Bit-identical replay was seen on one machine. The tolerance for others (1e-6) is a guess.
12. Is a web node editor beside a Bevy viewer acceptable, or should they be one application?
