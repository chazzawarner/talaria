"""Basilisk against our analytic plant, given the same commands and no feedback."""

import numpy as np
import pytest
from conftest import plant_for
from talaria_contracts import NS_PER_S, PlantEvent, ThrustCommand, TruthState
from talaria_lab.experiment import execute


@pytest.mark.parametrize(
    "name",
    ["mars_descent", "mars_descent_min_fuel", "mars_descent_off_nominal", "blackmore2010_case1"],
)
def test_same_commands_same_flight(scenario, name):
    """The plan asks for 1 mm and 1 mm/s. They agree to 1e-11, so hold them to 1e-9."""
    s, vehicle = scenario(name)
    log = execute(s, vehicle).telemetry
    plants = [
        plant_for(b, vehicle, s.truth.gravity_m_s2, s.truth.thrust_scale)
        for b in ("basilisk", "analytic")
    ]
    start = TruthState(0, log["position_m"][0], log["velocity_m_s"][0], log["mass_kg"][0])
    for plant in plants:
        plant.reset(start)
    times = [round(t * NS_PER_S) for t in log["time_s"]]
    worst = np.zeros(3)
    # The last command may end at the ground, whose exact moment is compared below instead.
    for now, until, force in zip(times[:-2], times[1:-1], log["commanded_force_n"], strict=False):
        ours, theirs = (p.advance(ThrustCommand(force, now, until), until) for p in plants)
        assert ours.event is theirs.event is PlantEvent.NONE
        a, b = ours.state, theirs.state
        difference = (
            np.linalg.norm(a.position_m - b.position_m),
            np.linalg.norm(a.velocity_m_s - b.velocity_m_s),
            abs(a.mass_kg - b.mass_kg),
        )
        worst = np.maximum(worst, difference)
    assert np.all(worst < 1e-9), worst  # m, m/s, kg


@pytest.mark.parametrize("force", [(0, 0, 0), (900, -300, 3000), (0, 0, 6500)])
def test_both_reach_the_ground_together(scenario, force):
    _, vehicle = scenario("mars_descent")
    ends = []
    for backend in ("basilisk", "analytic"):
        plant = plant_for(backend, vehicle, (0, 0, -3.711))
        plant.reset(TruthState(0, (0, 0, 400), (5, 0, -20), 1800.0))
        ends.append(plant.advance(ThrustCommand(force, 0, 60 * NS_PER_S), 60 * NS_PER_S))
    a, b = ends
    assert a.event is b.event is PlantEvent.GROUND_CONTACT
    assert abs(a.state.time_ns - b.state.time_ns) <= 2
    np.testing.assert_allclose(a.state.velocity_m_s, b.state.velocity_m_s, atol=1e-7)


def test_scenarios_use_basilisk_unless_told_otherwise(scenario):
    s, v = scenario("mars_descent")
    assert execute(s, v).backend["backend"] == "basilisk"
