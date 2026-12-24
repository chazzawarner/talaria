# 8. A Tauri and React workstation

**A visualiser for recorded runs since [ADR 10](0010-library-first.md), 2026-12-23.** The library is the
product and the interface only shows its runs. It is built alongside the first problems.

Accepted with amendments the same day. Supersedes [ADR 6](0006-bevy-viewer.md). Condenses the
"Native Engineering Simulation Workstation" direction supplied by the project owner.

## Decision

A Tauri v2 shell, React and
TypeScript frontend, dockable panels, for macOS and Linux.

Adopted from the direction as written:

- The engine never depends on Tauri, React or Three.js, and never runs on the render loop.
- Any scenario runs identically from the desktop app and the command line.
- The node editor draws a model that is defined, validated and executed elsewhere.
- One typed API between frontend and Rust, with TypeScript types generated from the Rust ones.
- Physical state is double precision. Rendering uses a local origin.
- Semantic design tokens; dense, restrained interface; dark and light; keyboard operable.

## Amendments

1. **Load recorded runs whole.** The longest run so far is 3917 rows, 1.6 MB, and simulates in
   seconds. Streaming, backpressure, downsampling and pause/resume wait for a run that needs them.
2. **Start with four specialist libraries:** Dockview, React Three Fiber (with Three.js), uPlot and
   React Flow, the last only when there is a graph to edit. Plotly (98 MB unpacked), Monaco (80 MB)
   and TanStack wait for a need. All are MIT.
3. **WebGL, not WebGPU.** Tauri documents WebKitGTK rendering faults on Linux, most often with
   NVIDIA drivers. Linux graphics is the largest risk here; it is tested once macOS works, by the
   owner's choice.
4. **Failed checks cannot be missed.** Every view of a run shows whether it passed.
5. **Interface tests run headless,** in a browser against a mocked API, plus a few through Tauri's
   WebDriver support, which covers macOS and Linux.

## Consequences

The Bevy viewer stays until the new viewport shows the same things, then it is deleted (done
2026-12-24). Two 3D stacks will not be maintained. React must stay within React Three Fiber's peer range
(19 up to, not including, 19.4 for version 9.8.2).

To prove before relying on it, from section 12 of the direction: node editor extensibility, dockable
workspace behaviour, high-volume plotting, packaging on both systems, and plugin interfaces.
Numerical reproducibility and headless execution belong to the library. Bevy, GPUI or a hybrid
renderer needs a measured limitation of this stack first.
