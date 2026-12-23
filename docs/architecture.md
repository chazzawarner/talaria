# Architecture

**Proposed for approval, 2026-12-23.** "Now" is what runs today.

## One run

    scenario + vehicle files
            |
        [ problem ]                       what must be achieved, and the limits
            |
        [ guidance ] ---- plan ----> [ checks on the plan ]     a failed plan is not flown
                                              |
            +---------------------------------+
            v
        [ tracker ] -- thrust command --> [ physics ]
            ^                                 |
            +-------- [ navigation ] <-- true state
                                              |
                                      [ checks on the flight ]
                                              |
                                        [ run record ] ---> export, viewer, UI, replay

Three rules hold it together:

- Guidance sees the problem and its own prediction model, never the vehicle file or the physics.
- The true state reaches flight software only through navigation.
- Everything after a run reads the record. Nothing displays a value it computed itself.

## Now and next

| Part | Now | Next |
|---|---|---|
| Problem | `PoweredDescentProblem` | One type per problem. A shared base only once two exist |
| Guidance | G-FOLD, polynomial; Python plugins | Rust, checked against Python; Python plugins stay |
| Tracker, navigation | Point mass, ideal | Attitude (problem 3), seeded noise |
| Physics | Basilisk's C++ in Rust, point mass; our analytic plant as its cross-check | Rotation (problem 3), orbits (problem 2) |
| Contact | Spike only | Basilisk's MuJoCo layer |
| Checks | Built for landing | Common checks plus each problem's own: see [verification](verification.md) |
| Record | `run.json` and export zip | The same, with a type for each problem |
| UI | Bevy replay | [Tauri and React](adr/0008-workstation-frontend.md), reading records only |

## MuJoCo

We need the MuJoCo **library**, not a Rust crate for it. Basilisk's layer calls MuJoCo itself, and
two callers would mean two owners of one simulation. The library must be the version Basilisk pins,
3.17.0.

`mujoco-rs` 7.2.1 targets the same version, and would suit using MuJoCo without Basilisk. Its recent
releases add terms to the usual MIT or Apache licence, reserving text mining and AI training. Read
them before adopting it.
