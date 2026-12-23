# Results

Measured 2026-12-23. Apple M5 Pro, macOS 27.2 arm64, Python 3.13.13, CVXPY 1.10.0, Clarabel 0.11.1
(tolerances 1e-9), SciPy 1.18.1, NumPy 2.5.4. Solve times are single samples, not benchmarks.

    uv run pytest                      79 passed
    (cd viewer && cargo test)          3 passed
    uv run ruff check . ; uv run mypy packages      clean

## Scenarios

| Scenario | Guidance | tf (s) | Propellant (kg) | Terminal error | Outcome |
|---|---|---|---|---|---|
| `mars_descent` | gfold | 50.0 (fixed) | 147.10 | under 1 mm, 1 cm/s | pass |
| `mars_descent_min_fuel` | gfold | 23.37 | 92.79 | under 1 mm, 1 cm/s | pass |
| `mars_descent_min_fuel` | polynomial | 25.90 | 97.73 | under 1 mm, 1 cm/s | pass |
| `blackmore2010_case1` | gfold | 78.31 | 399.72 | under 1 mm, 1 cm/s | pass |
| `mars_descent_off_nominal` | gfold | 50.0 | 152.44 | 0.06 mm, 0.10 m/s | pass |
| `mars_descent_infeasible` | gfold | 15.0 | | | refused, as intended |

Closed-loop errors this small reflect ideal navigation, an instant engine and matching models. They
show that the software is consistent, not that a lander would do this. The off-nominal row is the
only one with a model mismatch.

## Independent checks

| Check | Result |
|---|---|
| Free fall and constant force against closed form | within 1e-6 m, 1e-7 m/s, 1e-9 kg |
| Plan flown open loop through the plant equations | within 2 µm for G-FOLD, 1.3 mm for the polynomial |
| Published figures (2010 paper) | four of four, with an [inferred constant](math/pdg.md#the-published-benchmark) |
| Upstream Rust `gfold`, extrapolated to zero step | within 0.02%, two cases |
| Non-convex transcription, CasADi 3.8.2 with IPOPT | within 0.2%, one case |
| Fuel bracket, upper minus lower | 0.010 kg minimum-fuel case, 0.011 kg paper case |

The polynomial's 1.3 mm comes from interpolating log-mass linearly, which is exact only for held
controls.

## Mesh convergence, paper case at 78.4 s with 1490 kg dry mass

| Intervals | 50 | 100 | 200 | 400 | 800 |
|---|---|---|---|---|---|
| Propellant (kg) | 399.807 | 399.291 | 399.046 | 398.926 | 398.868 |

## Tracker bandwidth

Touchdown speed in m/s, limit 0.5. The two mismatches are 3% thrust and 1% gravity.

| Bandwidth (rad/s) | 0.8 | 1.5 | 2.5 |
|---|---|---|---|
| Weak engine, 50 s | **0.611** | 0.100 | 0.043 |
| Strong engine, 23.4 s | 0.107 | 0.096 | 0.047 |

## Not tested

Noise, dispersions, replanning, attitude, contact, other machines, real-time execution.
Viewer images were inspected by eye; no test compares pixels. Its keyboard and mouse controls have
not been exercised.
