"""Rules that must hold for any input, tried on generated ones."""

import numpy as np
import pytest
from conftest import plant_for
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st
from talaria_contracts import (
    NS_PER_S,
    CommandRejected,
    NavigationState,
    PlantEvent,
    ThrustCommand,
    Trajectory,
    TruthState,
)
from talaria_lab.config import Control, Scenario, Vehicle, capability, descent_problem
from talaria_lab.control import Tracker, ideal_navigation

G = np.array([0.0, 0.0, -3.711])
VEHICLE = Vehicle.model_validate(
    {
        "schema": "talaria.vehicle/1",
        "id": "generated",
        "fidelity": "point_mass",
        "dry_mass_kg": 1000.0,
        "initial_propellant_kg": 800.0,
        "engine": {
            "type": "ideal_thrust_vector",
            "min_thrust_n": 1000.0,
            "max_thrust_n": 22000.0,
            "isp_s": 300.0,
        },
    }
)


BOTH = pytest.mark.parametrize("backend", ["basilisk", "analytic"])


def vectors(limit):
    return st.tuples(*[st.floats(-limit, limit)] * 3).map(np.array)


def plant_at(backend, time_ns, velocity=(0, 0, 0), height=5000.0, mass=1800.0):
    plant = plant_for(backend, VEHICLE, tuple(G))
    plant.reset(TruthState(time_ns, (0, 0, height), velocity, mass))
    return plant


@st.composite
def trajectories(draw):
    """Any thrust history, with the motion that follows from it exactly."""
    steps = np.array(draw(st.lists(st.floats(0.1, 20), min_size=1, max_size=5)))
    start = np.array([draw(vectors(10)) for _ in steps])
    end = np.array([draw(vectors(10)) for _ in steps])
    r, v = [draw(vectors(1000))], [draw(vectors(100))]
    for h, a0, a1 in zip(steps, start, end, strict=True):
        r.append(r[-1] + v[-1] * h + G * h**2 / 2 + (2 * a0 + a1) * h**2 / 6)
        v.append(v[-1] + G * h + (a0 + a1) * h / 2)
    time = np.concatenate([[0], np.cumsum(steps)])
    mass = np.linspace(1800, 1500, len(time))
    return Trajectory(0, time, np.array(r), np.array(v), mass, start, end, G)


@given(trajectories())
def test_sampling_hits_every_node(plan):
    for k, t in enumerate(plan.time_s):
        r, v, m, _ = plan.sample(t)
        np.testing.assert_allclose(r, plan.position_m[k], atol=1e-7)
        np.testing.assert_allclose(v, plan.velocity_m_s[k], atol=1e-9)
        assert abs(m - plan.mass_kg[k]) < 1e-9


@BOTH
@settings(deadline=None)
@given(vectors(12000), vectors(50), st.integers(1, 5 * NS_PER_S), st.integers(1, 5 * NS_PER_S))
def test_splitting_a_step_changes_nothing(backend, force, velocity, first, second):
    end = first + second
    command = ThrustCommand(force, 0, end)
    whole, split = plant_at(backend, 0, velocity), plant_at(backend, 0, velocity)
    a = whole.advance(command, end)
    split.advance(command, first)
    b = split.advance(command, end)
    assert a.state.time_ns == b.state.time_ns == end
    np.testing.assert_allclose(a.state.position_m, b.state.position_m, atol=1e-6)
    np.testing.assert_allclose(a.state.velocity_m_s, b.state.velocity_m_s, atol=1e-7)
    assert abs(a.state.mass_kg - b.state.mass_kg) < 1e-8


@BOTH
@settings(deadline=None)
@given(vectors(40000), st.floats(1000, 1800), st.floats(0.1, 200))
@example(np.array([0.0, 0.0, 2e-158]), 1001.0, 1.0)
@example(np.array([0, 0, 8.67440127e-159]), 1001.0, 1.0)  # its square loses digits
@example(np.array([5e-324, 5e-324, 0]), 1001.0, 1.0)  # the smallest numbers there are
def test_plant_stays_within_physical_limits(backend, force, mass, height):
    result = plant_at(backend, 0, height=height, mass=mass).advance(
        ThrustCommand(force, 0, NS_PER_S), NS_PER_S
    )
    applied = np.linalg.norm(result.applied_force_n)
    assert applied == 0 or 1000 * (1 - 1e-12) <= applied <= 22000 * (1 + 1e-12)
    assert 1000 - 1e-6 <= result.state.mass_kg <= mass
    assert result.state.position_m[2] >= -1e-6
    if result.event is PlantEvent.NONE:
        assert result.state.time_ns == NS_PER_S


@BOTH
@settings(deadline=None)
@given(st.integers(0, 100), st.integers(1, 100), st.integers(0, 100), st.integers(1, 100))
def test_a_command_flies_exactly_when_valid(backend, valid_from, length, now, step):
    command = ThrustCommand((0, 0, 9000), valid_from, valid_from + length)
    covered = valid_from <= now and now + step <= valid_from + length
    try:
        plant_at(backend, now).advance(command, now + step)
        flew = True
    except CommandRejected:
        flew = False
    assert flew == covered


@given(trajectories(), st.data())
def test_tracker_never_asks_for_more_than_the_engine_has(plan, data):
    end_ns = int(plan.duration_s * NS_PER_S)
    now = data.draw(st.integers(0, end_ns - 1))
    until = data.draw(st.integers(now + 1, end_ns))
    nav = NavigationState(now, data.draw(vectors(1e4)), data.draw(vectors(500)), 1500.0)
    limits = capability(VEHICLE, 0.0)
    command = Tracker(plan, limits, Control()).command(nav, until)
    size = np.linalg.norm(command.force_n)
    assume(size > 0)
    assert limits.min_thrust_n * (1 - 1e-12) <= size <= limits.max_thrust_n * (1 + 1e-12)
    assert (command.valid_from_ns, command.expires_ns) == (now, until)


@given(vectors(1e4), vectors(200), vectors(1e3), st.floats(0, 0.49), st.floats(1, 200))
def test_the_problem_posed_is_the_one_written(position, velocity, target, reserve, tf):
    scenario = Scenario.model_validate(
        {
            "schema": "talaria.scenario/1",
            "name": "generated",
            "frame": "mars_local_enu",
            "vehicle": "unused.yaml",
            "initial": {"position_m": position.tolist(), "velocity_m_s": velocity.tolist()},
            "target": {"position_m": target.tolist(), "velocity_m_s": [0, 0, 0]},
            "constraints": {"max_speed_m_s": 321.0, "max_tilt_deg": 45.0},
            "final_time": {"fixed_s": tf},
            "guidance": {
                "algorithm": "gfold",
                "gravity_m_s2": [0, 0, -3.7],
                "thrust_reserve_fraction": reserve,
            },
            "truth": {"gravity_m_s2": [0, 0, -9.0]},
        }
    )
    truth = TruthState(0, position, velocity, VEHICLE.wet_mass_kg)
    problem = descent_problem(scenario, VEHICLE, ideal_navigation(truth), tf)
    np.testing.assert_array_equal(problem.initial.position_m, position)
    np.testing.assert_array_equal(problem.initial.velocity_m_s, velocity)
    np.testing.assert_array_equal(problem.target_position_m, target)
    np.testing.assert_array_equal(problem.prediction.gravity_m_s2, [0, 0, -3.7])  # not the plant's
    assert problem.final_time_s == tf and problem.initial.mass_kg == 1800
    assert problem.constraints.max_speed_m_s == 321 and problem.constraints.max_tilt_deg == 45
    low, high = problem.capability.min_thrust_n, problem.capability.max_thrust_n
    np.testing.assert_allclose([low, high], [1000 + 21000 * reserve, 22000 - 21000 * reserve])
