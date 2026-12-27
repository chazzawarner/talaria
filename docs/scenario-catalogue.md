# Scenario catalogue

Talaria has four kinds of examples. These categories describe how the evidence should be interpreted; they do not imply different solvers, schemas, or levels of safety. No file has been moved, and the same CLI and desktop app can use the scenarios. This catalogue reflects the 28 YAML files under `scenarios/`; the separate developer tutorial is not included in that count.

**PASS** means a scenario is expected to meet its own checks; **FAIL** denotes an intentional negative example whose stated failure is expected. These are expectations from [the whole-scenario tests](../tests/test_examples.py), not a report of a fresh run. A negative example may be a successful regression test even though the scenario itself fails.

## 1. Copyable developer tutorial

Start with [Make Your Own](make-your-own.md). It contains the small [craft](../examples/small_lander.yaml), [scenario](../examples/crater_descent.yaml), [plugin package](../examples/least_effort/pyproject.toml) and [campaign](../examples/crater_campaign.yaml). The tutorial demonstrates configuration, plugin registration, validation and reading records, not fidelity to an actual mission. Its chosen inputs are pedagogical. Use the tutorial's own instructions; it also explains an intentional failed-plan check.

## 2. Synthetic demonstration and regression scenarios (10)

Small, controlled examples with chosen or idealised inputs. Use them to understand the model, compare runs, or inspect expected failure reporting. They are not claims about a flight-qualified vehicle.

| Runnable scenario | Purpose | Expected result | Evidence and sources |
|---|---|---|---|
| [mars_descent](../scenarios/mars_descent.yaml) | Nominal, fixed duration | PASS | [Read evidence](test-results.md#scenarios) |
| [mars_descent_min_fuel](../scenarios/mars_descent_min_fuel.yaml) | Nominal, duration selected | PASS | [Read evidence](test-results.md#scenarios) |
| [mars_descent_off_nominal](../scenarios/mars_descent_off_nominal.yaml) | Model mismatch example | PASS | [Read evidence](test-results.md#scenarios) |
| [mars_descent_infeasible](../scenarios/mars_descent_infeasible.yaml) | Deliberately infeasible example | FAIL — `guidance_failed` | [Read evidence](test-results.md#scenarios) |
| [mars_descent_replanned](../scenarios/mars_descent_replanned.yaml) | Replanning example | PASS | [Read evidence](test-results.md#landing-on-replanning-alone) |
| [mars_descent_noisy](../scenarios/mars_descent_noisy.yaml) | Navigation uncertainty example | PASS | [Read evidence](test-results.md#a-thousand-landings) |
| [mars_touchdown](../scenarios/mars_touchdown.yaml) | Synthetic contact example | PASS | [Read evidence](test-results.md#touchdown) |
| [mars_touchdown_tips_over](../scenarios/mars_touchdown_tips_over.yaml) | Deliberately unsuccessful contact | FAIL — `tipped_over` | [Read evidence](test-results.md#touchdown) |
| [docking](../scenarios/docking.yaml) | Synthetic docking example | PASS | [Read evidence](test-results.md#docking) |
| [docking_too_fast](../scenarios/docking_too_fast.yaml) | Deliberately unsuccessful docking | FAIL — `not_captured` | [Read evidence](test-results.md#docking) |

## 3. Published and academic benchmarks (5)

These cases compare outputs with literature. Measured agreement and caveats are in [Results](test-results.md); [Problems](problems.md) explains the acceptance evidence. Some paper parameters were inferred or scaled; agreement is not independent validation of every inferred value.

| Runnable scenario | Purpose | Expected result | Evidence and sources |
|---|---|---|---|
| [blackmore2010_case1](../scenarios/blackmore2010_case1.yaml) | Blackmore et al. (2010), case 1 | PASS | [Read evidence](test-results.md#scenarios) |
| [szmuk2018_in_plane](../scenarios/szmuk2018_in_plane.yaml) | Szmuk and Açıkmeşe (2018), first case | PASS | [Read evidence](test-results.md#landing-with-attitude) |
| [szmuk2018_out_of_plane](../scenarios/szmuk2018_out_of_plane.yaml) | Szmuk and Açıkmeşe (2018), second case | PASS | [Read evidence](test-results.md#landing-with-attitude) |
| [carter1991_case1](../scenarios/carter1991_case1.yaml) | Carter (1991), first case | PASS | [Read evidence](test-results.md#rendezvous) |
| [carter1991_case3](../scenarios/carter1991_case3.yaml) | Carter (1991), third case | PASS | [Read evidence](test-results.md#rendezvous) |

## 4. Civilian mission demonstrations (13)

These include seven baseline demonstrations and six negative variants. Flown missions are reconstructions using available public evidence, not the original flight software or a complete independent reproduction. Planned missions are concept demonstrations, **not flight data**. The mission pages record which inputs are published, measured, inferred or chosen, and remaining model limitations. Those provenance distinctions apply to all results, including expected failures.

| Runnable scenario | Purpose | Expected result | Evidence and sources |
|---|---|---|---|
| [blue_ghost_m1](../scenarios/blue_ghost_m1.yaml) | Blue Ghost M1; flown mission | PASS | [Read evidence](blue-ghost.md) |
| [crew_dragon_demo2](../scenarios/crew_dragon_demo2.yaml) | Crew Dragon Demo-2; flown mission | PASS | [Read evidence](crew-dragon.md) |
| [crew_dragon_off_centre](../scenarios/crew_dragon_off_centre.yaml) | Crew Dragon negative example | FAIL — `not_captured` | [Read evidence](crew-dragon.md) |
| [starship_flight15](../scenarios/starship_flight15.yaml) | Starship Flight 15; flown mission | PASS | [Read evidence](starship.md) |
| [starship_engine_out](../scenarios/starship_engine_out.yaml) | Starship negative example | FAIL — `missed_the_arms` | [Read evidence](starship.md) |
| [starship_refuelling](../scenarios/starship_refuelling.yaml) | Orbital refuelling; planned concept | PASS | [Read evidence](starship-refuelling.md) |
| [starship_refuelling_unsettled](../scenarios/starship_refuelling_unsettled.yaml) | Refuelling negative example | FAIL — `drew_gas` | [Read evidence](starship-refuelling.md) |
| [artemis_iii_docking](../scenarios/artemis_iii_docking.yaml) | Artemis III; planned concept | PASS | [Read evidence](artemis-iii.md) |
| [artemis_iii_orion_not_told](../scenarios/artemis_iii_orion_not_told.yaml) | Artemis III negative example | FAIL — `lost_attitude` | [Read evidence](artemis-iii.md) |
| [clearspace_1_proba_1](../scenarios/clearspace_1_proba_1.yaml) | ClearSpace-1; planned concept | PASS | [Read evidence](clearspace-1.md) |
| [clearspace_1_too_fast](../scenarios/clearspace_1_too_fast.yaml) | ClearSpace-1 negative example | FAIL — `held_askew` | [Read evidence](clearspace-1.md) |
| [perseverance](../scenarios/perseverance.yaml) | Perseverance sky crane; flown mission | PASS | [Read evidence](perseverance.md) |
| [perseverance_let_go_too_soon](../scenarios/perseverance_let_go_too_soon.yaml) | Perseverance negative example | FAIL — `dropped_the_rover` | [Read evidence](perseverance.md) |

## Using the catalogue

Use the [quick start](../README.md#quick-start) for the commands to validate, run, replay, export or verify a file. Start with a small synthetic scenario when developing a plugin. Select a benchmark to evaluate numerical agreement. Select a mission demonstration to explore its recorded assumptions and what the implemented model does or does not show.

For reported results, keep the input, software version, manifest, expected and observed outcomes, check status, and source links together. A skipped or unavailable check is not a pass. Consult [Verification](verification.md), [Results](test-results.md) and the mission page. A campaign's statistics depend on its chosen or measured input distributions. None of this evidence establishes readiness for flight.

## Fast CI vs full runs

- Ordinary pull requests and pushes to main run the [CI workflow](../.github/workflows/ci.yml). Its library test command uses default pytest settings (`-m 'not example'`, [configuration](../pyproject.toml)). The short scenario-validation test checks each file without flying it; focused tests use small cases under `tests/cases/`. Formal checks that are already part of CI remain separate.
- [Examples](../.github/workflows/examples.yml) is scheduled nightly or manually dispatched. It explicitly selects `pytest -m example`, collecting whole-scenario checks, published comparisons and campaign runs. It is not triggered per PR and is separate from routine coverage.
- Browser tests on PRs display recorded fixtures, not fresh full mission simulations. They can still cost time due to assets and rendering. The [hidden app smoke script](../ui/scripts/smoke.sh) is an explicit opt-in run, not the ordinary browser fixture tests.

When adding a scenario, give it a unique name, document its source and limitations, and add its expected outcome to the whole-scenario tests where needed. Keep full mission simulations in the example suite rather than requiring them on each pull request.
