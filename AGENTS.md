# Working on Talaria

- Check: `uv run ruff check . && uv run mypy packages && uv run pytest`, and `cargo test` in
  `packages/basilisk/`.
- A bug fix starts with a failing test. Try new checks against a planted bug (`docs/verification.md`).
- Do not open windows from tests.
- Tests fly small cases of their own (`tests/cases/`), as short as still shows the thing tested, never
  `scenarios/`. Whole scenarios and long benchmarks go in the nightly run: mark them `example`, and
  check them with `uv run pytest -m example`.
- `contracts` imports only numpy. `gfold`, `scvx` and `hcw` never import `lab` or a simulator. Tests enforce both.
- Truth reaches flight software only through `ideal_navigation`.
- Basilisk moves things; Talaria says what they are, flies them and checks them. A force Basilisk has no fitting
  model of may be ours, by the rules in ADR 11. Never a second integrator that flies a scenario.
- Before writing a standard controller, look at Basilisk's flight software (ADR 11).
- `packages/basilisk/vendor/` is unmodified upstream source. Change it only with `vendor.sh`.
- The library is the product; every feature works without a window (ADR 10).
- Compare plants open loop. Feedback hides model errors.
- SI units; frames as defined in `docs/frames.md`, registered names first; integer nanoseconds for
  simulation time. No extrapolated trajectories.
- A solver status is not evidence. New guidance must pass `verification.py` and an independent oracle.
- Do not loosen a tolerance to make a test pass; find out why it fails and write that down.
- Record decisions in `docs/decision-log.md` (an ADR if hard to reverse), measured results in
  `docs/test-results.md`, and unknowns in `docs/open-questions.md`.
- Do not copy code from `jonnyhyman/G-FOLD-Python` (GPL-3.0) or `rocket_hover_land_sim` (no licence).

`docs/handoff/` is the original brief, kept unedited. Where it disagrees with an ADR, the ADR wins.
