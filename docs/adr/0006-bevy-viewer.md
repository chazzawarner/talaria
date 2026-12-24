# 6. A Bevy viewer that only replays

**Superseded by [ADR 8](0008-workstation-frontend.md), 2026-12-23.** A Bevy scene does not embed
cleanly in a web-based interface. The viewer was deleted on 2026-12-24, once the app matched it. The
rules below on replaying only recorded data carry over.

Replaced the handoff's suggestion of Rerun.

Visualisation was missing from the slice, and seeing a trajectory against its constraints is worth
having early. Bevy gives a scene we control, builds natively on macOS, and can grow into the
mission view.

The risk is the one the handoff names: a convincing picture standing in for evidence. So:

- The viewer reads `run.json` and nothing else. It has no dynamics and no link to the solver.
- It shows whether the run passed its checks, and refuses files whose schema it does not know.
- It says on screen that attitude is illustrative. A point mass has none; the body is drawn along
  the thrust.
- Numbers come from the matplotlib report. The viewer has no charts.
- `--screenshot` renders headless, so pictures can be made in tests and on servers.

Bevy is pinned to 0.19.1. It breaks its API every release, so the crate stays outside the Python
workspace and small. 0.20 needs Rust 1.97.1.

Not decided: the node editor. A web UI is still the better bet for that; Bevy has no mature graph
widget. Live streaming is also left out until something needs it.
