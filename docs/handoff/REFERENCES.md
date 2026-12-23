# Reference shortlist and verification tasks

These are starting links from the design discussion and established projects; current releases, repository availability, licences and APIs have not been freshly verified for this pack. Codex should check them before adoption and record commit/tag, licence and relevant example paths. Do not treat README claims as validation.

## Dynamics and contact
- Basilisk: https://github.com/AVSLab/basilisk ; docs https://avslab.github.io/basilisk/ ; examples https://avslab.github.io/basilisk/examples/index.html — inspect Spacecraft, StateEffector, DynamicEffector, SysModel, SimulationBaseClass, message payloads, Monte Carlo and any MuJoCo/Rust integration in pinned release. Prior discussion identified docking, asteroid landing and grappling examples; verify availability rather than assuming.
- MuJoCo: https://github.com/google-deepmind/mujoco ; https://mujoco.readthedocs.io/ — MJCF, free joints, contact, actuator models, solver settings.
- Project Chrono: https://projectchrono.org/ — alternative engineering multibody/contact backend.
- Drake: https://drake.mit.edu/ — multibody, hydroelastic contact and optimisation.
- NASA Trick https://github.com/nasa/trick ; JEOD https://github.com/nasa/jeod ; 42 https://github.com/ericstoneking/42 — architectural comparisons.
- ANISE https://github.com/nyx-space/anise ; SPICE https://naif.jpl.nasa.gov/naif/ — frames, time, ephemerides. Use only when needed by local-frame POC.

## Guidance research and implementations
- B. Açıkmeşe and S. R. Ploen, “Convex Programming Approach to Powered Descent Guidance for Mars Landing”, Journal of Guidance, Control, and Dynamics (2007), DOI https://doi.org/10.2514/1.27553 — foundational formulation.
- Search NASA/JPL publications for “G-FOLD: A Real-Time Implementable Fuel Optimal Large Divert Guidance Algorithm for Planetary Pinpoint Landing” and flight-test reports; extract assumptions, constraints and benchmark parameters.
- M. Szmuk and B. Açıkmeşe, “Successive Convexification for 6-DoF Mars Rocket Powered Landing with Free-Final-Time”, https://arxiv.org/abs/1802.03827 — next-stage nonlinear guidance.
- https://github.com/EmbersArc/SCvx — reference Python SCvx implementation.
- https://github.com/samutoljamo/g-fold — candidate Rust G-FOLD implementation from earlier discussion; verify repository and formulation before reuse.
- https://github.com/lzyang2000/rocket_hover_land_sim — candidate MuJoCo landing demo from earlier discussion; verify availability and licence.
- CVXPY https://www.cvxpy.org/ ; Clarabel https://clarabel.org/ ; Rust implementation https://github.com/oxfordcontrol/Clarabel.rs — initial conic stack.
- CasADi https://web.casadi.org/ ; acados https://docs.acados.org/ ; IPOPT https://coin-or.github.io/Ipopt/ — nonlinear optimisation alternatives.

## Software
- Pydantic https://docs.pydantic.dev/ ; SciPy https://scipy.org/ ; uv https://docs.astral.sh/uv/ ; pytest https://docs.pytest.org/ ; Hypothesis https://hypothesis.readthedocs.io/.
- Rust: https://nalgebra.org/ ; https://pyo3.rs/ ; https://www.maturin.rs/ ; https://serde.rs/.
- Node UI: https://reactflow.dev/ ; local API https://fastapi.tiangolo.com/ ; telemetry https://rerun.io/ ; columnar data https://arrow.apache.org/ ; desktop wrapper later https://tauri.app/.

Prefer upstream documentation and primary papers over demos. Record exact source locations and distinguish reused code from independently implemented mathematics. Check licence compatibility before copying code.
