# Decision log

Records: [1 Python first](adr/0001-python-first.md) · [2 Contracts](adr/0002-contracts.md) ·
[3 Analytic truth first](adr/0003-analytic-truth-first.md) ·
[4 Bracketed convexification](adr/0004-bracketed-convexification.md) ·
[5 Verification](adr/0005-verification.md) · [6 Bevy viewer](adr/0006-bevy-viewer.md) ·
[7 Entry points](adr/0007-entry-points.md) ·
[8 Workstation frontend](adr/0008-workstation-frontend.md) ·
[9 Rust host, Basilisk worker](adr/0009-rust-host-basilisk-worker.md) ·
[10 Library first](adr/0010-library-first.md)

Superseded: 1 by 9, 6 by 8, 9 by 10. ADR 8 is narrowed by 10 to showing recorded runs.

Smaller decisions, all 2026-12-23:

| Decision | Reason |
|---|---|
| Command is `talaria`, not `spacecraft-lab` | Matches the repository |
| Tracker gained integral action | PD held a steady offset and crashed the off-nominal case at 5.3 m/s |
| Tracker bandwidth 1.5 rad/s | At 0.8 the off-nominal case still failed, at 0.61 m/s. From 1.5 up, all six thrust and gravity cases tried pass. Valid only with ideal navigation and no attitude lag |
| Commands hold force, sized for mid-interval mass | Holding force while mass falls otherwise biases acceleration |
| Guidance may be denied part of the thrust range | An optimal plan runs at the limits and leaves the tracker nothing |
| Final time is searched on propellant *needed*, with the dry-mass floor lowered | The published case is feasible for only a second or so; searching on feasibility missed it |
| Time search lives in the lab, not in G-FOLD | It works for any algorithm |
| One outcome, `target_reached`, whether or not the ground event fired | On target, contact falls microns either side of the end; two labels flipped on noise |
| Target macOS and Linux; no Windows work | Owner's choice |
| Keep Basilisk as the main physics backend | Owner's choice, confirmed by the stepping and native spikes |
| Exports are zips of Markdown, YAML, CSV, JSON and PNG | Readable without this project installed |
| Basilisk's source is vendored, not a submodule or a download | A checkout builds offline and pins the version. We need 90 files; the repository is 360 MB |
| `basilisk` is the default backend, `analytic` a choice | Set by `truth.backend`. Records without the field replay on `analytic`, which flew them |
| Ground contact is bisected to the nanosecond by restarting Basilisk | Basilisk integrates in whole steps and does not stop at events. Costs under a millisecond, once |
| Uniform gravity from a planet 1e30 m away | The lander's position vanishes in rounding, so gravity is exactly uniform |
| No Rust MuJoCo crate | Basilisk's layer already calls MuJoCo. See [architecture](architecture.md#mujoco) |
| Linux deferred; UI built alongside the problems | Owner's choice |
| Exports never overwrite | An export may be the only copy of a result |
| `run.json` rather than Parquet | One small file both languages read. Revisit for Monte Carlo |
| Exponential-cone and CVXPY internals pinned by exact version | Residuals come from below CVXPY's public API |
| Touchdown, docking, attitude landing, then rendezvous if at all | Owner's choice of all four, doubting rendezvous |
| Problems after landing share one record, `talaria.record/1`, and one registry keyed by the scenario's schema | Landing keeps `talaria.run/1` untouched, since the UI reads it |
| One file per scenario, craft included, for those problems | Two files bought landing nothing that these need |
| MuJoCo comes from its own Python package, pinned to 3.17.0 | It holds the library and the headers. Vendoring would add 12 MB of binary per platform |
| Tipping is judged on the worst lean from square to the ground | One lander rolled down its slope and ended upright |
| Work done by the engine is taken out of the energy check | Otherwise the check could only start once thrust had died away, after the impact it is about |
| Docking craft and the attitude lander record the size they are drawn at, with no default | A viewer had to guess. Neither source gives a size, so each is the even cylinder that has about the recorded mass and inertia |
| Talaria is under the MIT licence (2026-12-24) | A library should be easy to build on. The vendored Basilisk (ISC) and Eigen (mostly MPL 2.0) allow it and keep their own licences |
| Every push is tested on Linux; a Mac runs the same tests each night (2026-12-24) | GitHub is short of Macs: jobs were cancelled after 15 minutes without one. Only Linux decides whether a push is good. No Mac result is waited for, so check the nightly run before a release |
| Tests fly small cases, not the scenarios (2026-12-24) | Scenarios are examples, and grow as long as their missions. Flown whole each night instead, outside the coverage |
| The Bevy viewer and `talaria view` are gone (2026-12-24) | The app shows all it did, for every problem. Its three tests took 25 minutes to build on GitHub. Saving a picture of the 3D view without a window went with it; the plots in each run still need no window |
| A latch grips the two craft as they lie | Pulling them into line at once would be a jolt no mechanism gives. MuJoCo's weld can do it without a recompile |
| How two craft met is read one step before contact | The first step of contact has already slowed them |
| `contracts` is several files, one per subject | Attitude guidance needed its own problem and trajectory types; imports are unchanged |
| Attitude guidance has its own entry-point group | It answers a different question from point-mass guidance; one protocol for both would be mostly optional fields |
| Successive passes are held closer together when two settle nothing | Not in the paper. Without it some starts alternate between two answers for ever. It moves the path taken, not the test for being finished |
| Attitude plans keep 2% inside every limit | The limits are imposed at nodes only. Without it the turn-rate limit is passed between them and the plan is refused |
| Szmuk's minimum thrust is 1.0, not the 0.30 of the paper's table | Its own figure plots 1.0 |
| Szmuk's mass-flow constant is 0.05 and its second case starts at speed 4, to the north-west | Neither is printed. Inferred from the flight times and peaks the figures show |
| Landing with attitude is flown open loop | Any miss is then the plan's or the model's |
| Frames use the registered SANA name where there is one, and are otherwise defined in [frames](frames.md) | `free_space` said neither where its origin was nor whether it moved with the target. It is now `target_start_inertial` |
| Rendezvous was built, not dropped | The benchmark already matched, and Basilisk's planet gravity was already there |
| Rendezvous plans carry a costate | From any costate the lab works out a fuel no plan can beat. Fuel is proved least without trusting the solver |
| Rendezvous flies the plan open loop and accounts for the miss | The plan is linear and gravity is not. Adding the next order must explain 99% of the difference, or the run fails |
| Guidance of every kind is loaded by one function | Three copies had appeared |
| MuJoCo's solver runs to 1e-14, not its default 1e-8 | At the default, an uncaught bounce changed angular momentum by 2 parts in a million |
| The Moon landing follows a real flight, not a paper | Blue Ghost's is the best recorded of recent ones. [What is measured, inferred and chosen](blue-ghost.md) is written down |
| D'Souza guidance is its own package, without a protocol for plugins | It is one formula called each pulse. A protocol can wait for a second law to swap in |
| Far flight is one rigid body; legs join for the last metres | Contact needs steps of microseconds, and eleven minutes of them would be wasted |
| Real and flown clocks are matched at 9.8 m, not at touchdown | The real touchdown signal came an unknown time after contact |
| Crushed legs are friction, not springs | Honeycomb takes a steady force and does not spring back |
| The app may draw a real place, and says what it invented | Ground, dust and stones are not in the record. The legend is labelled |
| The Moon landing's half-step check repeats the first flight's pulses | Its flight software rounds pulses to whole ticks, so a hair's difference made it another flight, 28 mm away |
| Diagrams are draw.io files in `docs/diagrams`, drawn by `export.sh` into light and dark SVGs (2026-12-24) | Owner's choice. Anyone can edit them, and GitHub shows the SVGs without a plugin |
| Mathematics is LaTeX, as GitHub renders it (2026-12-24) | Owner's choice. It works in the repository and the wiki |
| The wiki and the README leave out the plan, open questions and decision records (2026-12-24) | Owner's choice. They are for people working on Talaria, and stay in `docs/` |
| Formal checks run on any scenario, not one proof for each (2026-12-24) | Owner's choice. The model assumes nothing about guidance, and a proved checker reads each plan. What does not apply says "not run" |
| When to plan again belongs to guidance, not to the scenario or Talaria (2026-12-24) | Owner's choice. Talaria used to ask on a timer set in the scenario, and to predict where the lander would be. Guidance now offers plans when it likes (`InFlightGuidance`), and Talaria checks, records and flies them. The noisy descent flew bit for bit the same after the move |
| A campaign's tubes count only the spread across the path, at one time (2026-12-24) | Being early is not being off the path. So 95% is the chance at any one moment, not of staying inside all the way |
| The Lean checker is proved sound and works in exact fractions | A plan it accepts is safe at every instant. Proving G-FOLD itself would say nothing about a plan from anything else |
| Lean's proofs need Mathlib, several GB, so they are built at night; the checker does not | Anyone can run `verify` after a 700 MB download |
| A new plan starts at a set moment, a little after it is asked for, and a late one is thrown away | A plan is right only for the state it starts from |
| When a new plan fails, the lander keeps the one it has | That one was checked, and is valid to its own end. There is always something safe to fly |
| How long the solver takes is stated in the scenario, not measured | A run must repeat on another machine |
| A descent may end above the ground and come straight down | A plan ending at zero height and speed has no room for an error in height |
| Campaigns give Wilson's interval on a pass rate, and intervals from order alone on quantiles | Both hold for few runs, and the second for any distribution |
| Landing zones are wider than the spread of the runs | They say where the **next** should land, so they allow for estimating the spread. The share of runs inside is shown beside, to test the normal shape |
| A campaign's run depends only on the seed and its own number | Any one can be flown again alone, and in any order |
| Files say where their numbers came from, in `sources`, which runs ignore | It was in comments, which nothing could show. Explaining a number must not make it a new experiment, so it is left out of the run's name |
| Problems describe themselves in the library, and the app shows that | One place to write it, and it works without a window |
| The Problem page is the standard form: minimise, over, subject to, and what is given (2026-12-24) | Owner's choice, and how papers state such problems. A limit the scenario leaves unset is left out. Problems that only fly and judge have "succeeds if" and no cost |
| The Problem page shows no flight results | Owner's choice. It says what was asked; Checks and Signals say what happened |
| The Craft page is a tree of parts tied to the model, moved by the flight or by hand | Owner's choice. Sliders stop at the scenario's limits, and only what is recorded is marked. Where a number came from is in its hover and in `describe` |
| The app shows names and numbers, not sentences | Owner's choice. Goals and evidence are printed by `describe` |
| Legends do not change during a flight | Owner's choice. A legend that changes has to be read again |
| The docking corridor is the scenario's to set | It was fixed in the code, so nobody could see or change it. The old values are the defaults, and the flight is the same bit for bit |
| A change of landing site is marked on the timeline and in the picture, with the distance | Owner's choice. The app compares the sites recorded; guidance need not announce it. Only Moon landings can change it: a Mars plan that ends anywhere but the target is refused |
| The app draws equations as MathML | WebKit and Chromium lay it out themselves, so no fonts are shipped |
| The list of input fields is written from the code, and a test compares them | A hand-written one would be wrong within a week |
| No node-graph editor yet | A scenario is a flat file with about 20 values. Worth it when people must choose how parts connect: see [open question 31](open-questions.md) |

## Mistakes worth remembering

- ADR 5 said a plan that fails its checks is not flown. The code flew it. The run was still marked
  failed, so no result was wrong, and every test passed because G-FOLD checks itself and never
  returned a bad plan. Found by giving Talaria guidance that lies. A rule in a document needs a test.
- A lander with no propellant hung in mid-air: the "tank empty" event fired again at once and time
  never advanced. Runs end when the tank empties, so no result was affected. Generated inputs found it.
- Viewer screenshots came out black. Hidden windows and shader warm-up were both blamed and both
  wrong for the headless case. Bevy matches a screenshot to a camera by the whole render target,
  scale factor included, and ours differed. The two now share one value.
- `gfold` appeared to disagree with us by 0.2%. Both converge at first order from opposite sides;
  the extrapolated limits agree.
- The first Basilisk comparison looked good to 14 nm because it was closed loop: feedback hid a
  gravity error. Replaying fixed commands showed 0.1 mm. The spike imitates uniform gravity with a
  distant planet, and the planet was too close. Compare plants open loop.
- The first energy check on touchdown read exactly zero. It waited for the engine to stop, 1.6 s after
  the impact it was meant to judge. A check that reads zero has probably not run.
- Basilisk loaded from Python on one build and not the next. Rust strips release libraries, which can
  leave the symbol table misaligned, and macOS 27 refuses those. We no longer strip.
- Docked craft kept a relative speed of 39 micrometres a second. It passed its check, but two joined
  bodies should have none. MuJoCo's velocity for a "body" is that of its centre of mass, and we had
  taken it for the origin, 2 cm away. Touchdown had the same error and had been committed. A small
  residual with no explanation is worth an hour.
- One planted bug in contact was written off as having no measurable effect. It made impact forces 6%
  wrong. We had only looked at bodies at rest. "No effect" needs a reason, not a failed search.
- Docking recorded a contact force of 491 N between two craft at rest. No test read that signal; it was
  seen in the app. Every recorded signal needs a test against something else, even one no check uses.
- The Moon lander flew 0.1 m/s too slow and drifted high. Pulses fired at the start of each window, and
  navigation read the speed at its end, always the lowest of the cycle. Pulses now sit mid-window.
- A landing that hit the ground before its last phase crashed the report instead of failing. A planted bug
  found it: every test until then had reached the end.
- The Moon lander touched down at twice the real speed with every check green. The height check averaged 48 m
  of descent, and the last 6 m of readings had been left out. A check must cover the moment that matters.
- Landing softly, it then bounced, and no two time steps agreed on where it stopped. The tolerances were
  right: its switches were read too seldom, and its engines held a speed while standing on the ground.
- About one descent in 25 was refused for no reason. Clarabel stopped a hair short of its 1e-9 tolerance, depending on
  rounding. The first fix seemed to work because it was tried only on starts already known to fail; on fresh ones it failed as
  often, elsewhere. Judge a fix on cases that did not suggest it. A stalled solve is now repeated with other settings, at the same
  tolerance. One scenario flown once had hidden this: a campaign found it in a minute.
- A plan answering for another moment passed every check, because the checks judged it against the question it answered and not
  the one asked. The lander would have flown it. Found by guidance written to answer the wrong question.
- Asked for 1e-158 N, both plants gave 13 micronewtons less than the engine's least thrust: the square of so small a number loses
  its digits. No flight asks for that. Random inputs found it two days after the test was written, so its inputs are now fixed cases.
- The script that plants bugs reported every one missed. The test runner stops with another exit code when run in parallel, and only
  one code was counted as "caught". A harness needs a bug it is known to catch.
