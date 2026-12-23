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

5. "Infeasible" is taken on the solver's word: the one status we do not check. Clarabel returns a
   certificate with it. Can we check that ourselves, exponential cones included?

**Flight behaviour**

6. What should the terminal phase be? A plan that ends at zero height and speed has no tolerance
   for height error. Options: end above the surface with a slow constant descent, or replan late.
7. What is the safe action when a replan fails mid-flight? Needed before fault tests.
8. How much thrust reserve is enough? 5% was chosen, not derived. Dispersions should set it.
9. Attitude lag is ignored, and thrust direction can jump at a switch. How much does a rate limit
   cost?

**Architecture**

10. How should Basilisk's source reach the build: git submodule, a vendored subset, or a fetch at a
   pinned commit? The point-mass subset is 110 files, 1.1 MB.
11. What do landing and rendezvous problems really share?
12. Bit-identical replay was seen on one machine. The tolerance for others (1e-6) is a guess.
13. The Linux target is the owner's ThinkPad: x64, 8 CPU threads, 16 GB. Its distribution and GPU are
    not recorded, and nothing has been built on Linux. Deferred.
14. How should a Rust host call guidance written in Python?
15. Landing legs: what stiffness, damping and friction? MuJoCo's defaults gave a peak of 88 times
    weight in a 1.5 m drop, which is no real leg.
16. How should uniform gravity reach a MuJoCo scene? The spike sets it on the compiled model, which any
    recompile discards. Basilisk's own gravity module is the supported way.
