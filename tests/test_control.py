"""The tracker on its own, without a plant."""

import numpy as np
import pytest
from talaria_contracts import NS_PER_S, NavigationState, Trajectory
from talaria_lab.config import Control, capability
from talaria_lab.control import Tracker

G = np.array([0.0, 0.0, -3.711])


@pytest.fixture
def limits(scenario):
    return capability(scenario("mars_descent")[1], 0.0)


def hover():
    """Ten seconds still at 100 m, thrust balancing gravity."""
    r, v, a = np.tile([0.0, 0, 100], (2, 1)), np.zeros((2, 3)), -G[None]
    return Trajectory(0, np.array([0.0, 10]), r, v, np.array([1800.0, 1800]), a, a, G)


def at(seconds, height):
    return NavigationState(round(seconds * NS_PER_S), (0, 0, height), (0, 0, 0), 1800.0)


def test_force_suits_the_mass_halfway_through_the_command(limits):
    """Over a long command, using the starting mass would push too hard."""
    force = Tracker(hover(), limits, Control()).command(at(0, 100), 4 * NS_PER_S).force_n[2]
    burnt_by_halfway = 1800 * 3.711 * limits.mass_flow_per_newton * 2
    assert force == pytest.approx(3.711 * (1800 - burnt_by_halfway), rel=1e-12)


def test_error_met_while_saturated_is_not_remembered(limits):
    """Otherwise the lander overshoots after any spell at full thrust."""
    tracker = Tracker(hover(), limits, Control())
    fresh = Tracker(hover(), limits, Control()).command(at(2, 100), 3 * NS_PER_S)
    pinned = tracker.command(at(0, 20), 1 * NS_PER_S)
    assert np.linalg.norm(pinned.force_n) == pytest.approx(limits.max_thrust_n)
    np.testing.assert_array_equal(tracker.command(at(2, 100), 3 * NS_PER_S).force_n, fresh.force_n)


def test_steady_error_is_remembered(limits):
    tracker = Tracker(hover(), limits, Control())
    first = tracker.command(at(0, 99.9), 1 * NS_PER_S).force_n[2]
    assert tracker.command(at(1, 99.9), 2 * NS_PER_S).force_n[2] > first + 10
