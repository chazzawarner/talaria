"""The scenarios people are given, flown whole. Nightly, or with `pytest -m example`.

They show that Talaria does what its documents say. What Talaria is made of is tested on the small
flights in tests/cases/, so a scenario may be as long as its mission.
"""

import numpy as np
import pytest
import yaml
from conftest import ROOT
from talaria_lab import campaign, cli
from talaria_lab.config import load
from talaria_lab.experiment import execute
from talaria_lab.problems import solve
from test_basilisk import compare

SCENARIOS = ROOT / "scenarios"
MEANT_TO_FAIL = {
    "mars_descent_infeasible": "guidance_failed",
    "mars_touchdown_tips_over": "tipped_over",
    "docking_too_fast": "not_captured",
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


@pytest.mark.example
@pytest.mark.parametrize("path", sorted((ROOT / "campaigns").glob("*.yaml")), ids=lambda p: p.stem)
def test_most_of_a_campaign_passes(path):
    plan, inputs = campaign.read(path)
    done = campaign.conduct(plan.model_copy(update={"runs": 60}), inputs, jobs=2)
    assert done["summary"]["pass_rate"]["low"] > 0.85, done["summary"]["failures"]
