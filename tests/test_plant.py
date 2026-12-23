"""Both truth plants against closed-form solutions."""

import numpy as np
import pytest
from conftest import plant_for
from talaria_contracts import CommandRejected, PlantEvent, ThrustCommand, TruthState
from talaria_lab.config import Vehicle

G = (0.0, 0.0, -3.711)
S = 1_000_000_000
VE = 300 * 9.80665


@pytest.fixture(params=["basilisk", "analytic"])
def backend(request):
    return request.param


@pytest.fixture
def make(backend, vehicle):
    return lambda **kw: plant_for(backend, vehicle, G, **kw)


@pytest.fixture
def fly(make):
    def fly(force, seconds, r=(0, 0, 5000), v=(0, 0, 0), m=1800.0, steps=1, **kw):
        plant = make(**kw)
        plant.reset(TruthState(0, r, v, m))
        for k in range(steps):
            a, b = round(k * seconds * S / steps), round((k + 1) * seconds * S / steps)
            result = plant.advance(ThrustCommand(force, a, b), b)
        return result

    return fly


@pytest.fixture
def vehicle(scenario):
    return scenario("mars_descent")[1]


def test_free_fall(fly):
    s = fly((0, 0, 0), 20, v=(3, -4, 10)).state
    np.testing.assert_allclose(s.position_m, [60, -80, 5000 + 200 - 0.5 * 3.711 * 400], atol=1e-8)
    np.testing.assert_allclose(s.velocity_m_s, [3, -4, 10 - 3.711 * 20], atol=1e-10)
    assert s.mass_kg == 1800


@pytest.mark.parametrize("steps", [1, 500])
def test_constant_force_matches_rocket_equation(fly, steps):
    force, tf, m0 = np.array([3000.0, -4000.0, 12000.0]), 40.0, 1800.0
    result = fly(force, tf, steps=steps)
    thrust = np.linalg.norm(force)
    flow = thrust / VE
    mf = m0 - flow * tf
    dv = VE * np.log(m0 / mf)
    dr = VE * (tf - mf / flow * np.log(m0 / mf))
    g = np.array(G)
    np.testing.assert_allclose(result.state.velocity_m_s, force / thrust * dv + g * tf, atol=1e-7)
    np.testing.assert_allclose(
        result.state.position_m, [0, 0, 5000] + force / thrust * dr + g * tf**2 / 2, atol=1e-6
    )
    assert result.state.mass_kg == pytest.approx(mf, abs=1e-9)


def test_ground_contact_time_and_speed(fly):
    result = fly((0, 0, 0), 100, r=(0, 0, 100))
    assert result.event is PlantEvent.GROUND_CONTACT
    assert result.state.time_ns / S == pytest.approx(np.sqrt(200 / 3.711), abs=1e-8)
    assert result.state.velocity_m_s[2] == pytest.approx(-np.sqrt(200 * 3.711), abs=1e-7)


def test_propellant_exhaustion_stops_the_engine(fly, make):
    result = fly((0, 0, 22000), 10, m=1010.0)
    assert result.event is PlantEvent.PROPELLANT_EXHAUSTED
    assert result.state.time_ns / S == pytest.approx(10 / (22000 / VE), abs=1e-8)
    assert result.state.mass_kg == pytest.approx(1000, abs=1e-9)
    dry = make()
    dry.reset(TruthState(0, (0, 0, 100), (0, 0, 0), 1000.0))
    after = dry.advance(ThrustCommand((0, 0, 22000), 0, S), S)
    assert not after.applied_force_n.any()
    assert after.state.position_m[2] == pytest.approx(100 - 3.711 / 2)  # and it falls


@pytest.mark.parametrize("asked, got", [(50_000.0, 22_000.0), (10.0, 1000.0), (0.0, 0.0)])
def test_plant_enforces_engine_limits(fly, asked, got):
    result = fly((0, 0, asked), 0.1)
    assert result.applied_force_n[2] == pytest.approx(got)
    assert result.saturated == (asked != got)


def test_thrust_scale_changes_force_not_flow(fly):
    nominal = fly((0, 0, 10000), 10)
    weak = fly((0, 0, 10000), 10, thrust_scale=0.9)
    assert weak.applied_force_n[2] == pytest.approx(9000)
    assert weak.state.mass_kg == pytest.approx(nominal.state.mass_kg, abs=1e-9)


def test_stale_and_future_commands_are_rejected(make):
    plant = make()
    plant.reset(TruthState(5 * S, (0, 0, 100), (0, 0, 0), 1800.0))
    for start, end in ((0, 5 * S), (6 * S, 9 * S), (5 * S, 5 * S + 1)):
        with pytest.raises(CommandRejected):
            plant.advance(ThrustCommand((0, 0, 9000), start, end), 6 * S)


@pytest.mark.parametrize("until", [0, 5 * S])
def test_time_must_move_forward(make, until):
    plant = make()
    plant.reset(TruthState(5 * S, (0, 0, 100), (0, 0, 0), 1800.0))
    with pytest.raises(ValueError, match="future"):
        plant.advance(ThrustCommand((0, 0, 9000), 0, 9 * S), until)


def test_unknown_vehicle_fields_are_refused(vehicle):
    data = vehicle.model_dump(by_alias=True) | {"max_thurst": 1}
    with pytest.raises(ValueError, match="max_thurst"):
        Vehicle.model_validate(data)
