"""The scenarios people are given, flown whole. Nightly, or with `pytest -m example`.

They show that Talaria does what its documents say. What Talaria is made of is tested on the small
flights in tests/cases/, so a scenario may be as long as its mission.
"""

import numpy as np
import pytest
import yaml
from conftest import ROOT
from talaria_lab import cli
from talaria_lab.config import load
from talaria_lab.experiment import execute
from talaria_lab.problems import solve
from test_basilisk import compare

SCENARIOS = ROOT / "scenarios"
MEANT_TO_FAIL = {
    "mars_descent_infeasible": "guidance_failed",
    "mars_touchdown_tips_over": "tipped_over",
    "docking_too_fast": "not_captured",
    "crew_dragon_off_centre": "not_captured",
    "starship_engine_out": "missed_the_arms",
    "starship_refuelling_unsettled": "drew_gas",
    "artemis_iii_orion_not_told": "lost_attitude",
}
NAMES = sorted(p.stem for p in SCENARIOS.glob("*.yaml"))


def read(name):
    return yaml.safe_load((SCENARIOS / f"{name}.yaml").read_text())


@pytest.mark.parametrize("name", NAMES)
def test_it_is_still_a_valid_scenario(name):
    """Not flown, so quick enough for every push."""
    assert cli.main(["validate", str(SCENARIOS / f"{name}.yaml")]) == 0


@pytest.mark.example
@pytest.mark.parametrize("name", NAMES)
def test_it_ends_as_it_should(name):
    landing = read(name)["schema"] == "talaria.scenario/1"
    run = execute(*load(SCENARIOS / f"{name}.yaml")) if landing else solve(read(name))
    assert run.passed == (name not in MEANT_TO_FAIL), [c for c in run.checks if not c.passed]
    if not run.passed:
        assert run.outcome == MEANT_TO_FAIL[name]


@pytest.mark.example
def test_time_search_finds_the_published_optimum():
    """The feasible window with 400 kg is about 1 s wide inside a 40 s search range."""
    run = execute(*load(SCENARIOS / "blackmore2010_case1.yaml"))
    assert run.problem.final_time_s == pytest.approx(78.4, abs=1.0)


@pytest.mark.example
@pytest.mark.parametrize("name, cost", [("case1", 0.10610), ("case3", 0.29735)])
def test_rendezvous_costs_what_was_published(name, cost):
    record = solve(read(f"carter1991_{name}"))
    unit = 1000 * record.scenario.orbit.mean_motion_rad_s
    assert record.results["fuel_m_s"] / unit == pytest.approx(cost, abs=1e-5)


@pytest.mark.example
@pytest.mark.parametrize(
    "name",
    ["mars_descent", "mars_descent_min_fuel", "mars_descent_off_nominal", "blackmore2010_case1"],
)
def test_both_plants_agree_over_a_whole_descent(name):
    compare(*load(SCENARIOS / f"{name}.yaml"))


@pytest.mark.example
def test_filling_a_starship_costs_and_settles_as_plain_sums_say():
    """None of these are published. docs/starship-refuelling.md says what they are for."""
    record = solve(read("starship_refuelling"))
    r, log = record.results, {k: np.array(v) for k, v in record.telemetry.items()}
    t, stack = log["time_s"], record.scenario.stack
    # A push of mass times acceleration, at 70 s of impulse, by engines set 10 degrees off.
    kg = np.interp(r["transferring_starts_s"], t, log["chaser_propellant_kg"].sum(axis=1))
    kg += np.interp(r["transferring_starts_s"], t, log["target_propellant_kg"].sum(axis=1)) + 308e3
    lasts = r["finishing_starts_s"] - r["transferring_starts_s"]
    speed = 70 * 9.80665 * 0.985
    burnt = kg * (1 - np.exp(-stack.settling_m_s2 * lasts / speed))
    assert r["transferring_used_kg"] == pytest.approx(burnt, rel=0.02)
    # The way in settles the tanker. It climbs at 0.2 m/s and pushes forward so as not to fall
    # behind, by twice the orbit's rate times its climb. Its liquid is left behind.
    rate = (3.986004418e14 / 6.728e6**3) ** 0.5
    deep = log["chaser_propellant_kg"][:, 0] / (1141 * np.pi * 4.5**2)
    clear = log["chaser_liquid_m"][:, 0] - deep / 2 - 6
    landed = t[np.flatnonzero(clear < 0.05)[0]]
    climbs_from = r["approach_starts_s"] + 0.2 / 0.005 / 2  # half way through gathering speed
    assert landed - climbs_from == pytest.approx((2 * clear[0] / (2 * rate * 0.2)) ** 0.5, rel=0.05)


def solid(mass_kg, radius_m, length_m):
    across = mass_kg * (3 * radius_m**2 + length_m**2) / 12
    return mass_kg * radius_m**2 / 2, across


@pytest.mark.parametrize("name", ["docking", "docking_too_fast"])
def test_craft_are_drawn_at_a_size_that_fits_their_inertia(name):
    for craft in (read(name)["chaser"], read(name)["target"]):
        size = craft["visual"]
        along, across = solid(craft["mass_kg"], size["body_radius_m"], size["body_length_m"])
        np.testing.assert_allclose([along, across, across], craft["inertia_kg_m2"], rtol=0.05)


@pytest.mark.parametrize("name", ["szmuk2018_in_plane", "szmuk2018_out_of_plane"])
def test_the_lander_is_drawn_at_a_size_that_fits_its_inertia(name):
    lander = read(name)["lander"]
    size, mass = lander["visual"], lander["dry_mass_kg"] + lander["propellant_kg"]
    along, across = solid(mass, size["body_radius_m"], size["body_height_m"])
    np.testing.assert_allclose([across, across, along], lander["inertia_kg_m2"], rtol=0.05)
