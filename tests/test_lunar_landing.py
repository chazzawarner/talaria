"""The Moon landing: its frames, its engines and its legs, on a short flight. The real flight that
`blue_ghost_m1` copies is compared with it at the end, each night."""

import math

import numpy as np
import pytest
import yaml
from conftest import ROOT, document, fly_once
from pydantic import ValidationError
from scipy.integrate import solve_ivp
from talaria_contracts import MOON_SITE_ENU, RigidTruth
from talaria_lab import lunar_flight
from talaria_lab.control import ideal_rigid_navigation
from talaria_lab.lunar_flight import Allocator, Computer, Pulsed
from talaria_lab.moon import SPIN_RAD_S, Site
from talaria_lab.problems import lunar_landing as ll
from talaria_lab.problems import pose, solve

SITE = Site(18.5623, 1733750.1, 4.9028001e12)


def case(**changes):
    return document("lunar_landing", **changes)


@pytest.fixture(autouse=True)
def _once(request, monkeypatch):
    fly_once(request, monkeypatch, ll._Descent)


@pytest.fixture(scope="module")
def landed():
    return solve(case())


def check(record, name):
    return next(c for c in record.checks if c.name == name)


# Frames


def coast(p, v, t, site=SITE):
    """Free fall written out in the site's own turning axes, by another integrator."""
    phi = math.radians(site.latitude_deg)
    w = SPIN_RAD_S * np.array([0.0, math.cos(phi), math.sin(phi)])

    def rate(_, y):
        out = y[:3] + [0, 0, site.radius_m]
        pull = -site.mu_m3_s2 * out / np.linalg.norm(out) ** 3
        return np.r_[y[3:], pull - 2 * np.cross(w, y[3:]) - np.cross(w, np.cross(w, out))]

    return solve_ivp(rate, (0, t), np.r_[p, v], rtol=1e-12, atol=1e-9).y[:, -1]


def test_free_fall_agrees_with_the_turning_frame():
    """Basilisk flies in ICRF. Seen from the site it must show Coriolis and the rest."""
    fast = dict(downrange_m=505_000, altitude_m=20_000, speed_m_s=1695)
    dead = pose(case(initial=fast, truth={"give_up_s": 30}))[1]

    class Coasting(ll._Descent):
        def _fire(self, orders, tick, tick_ns):
            return np.zeros(8), False

        def _torque(self, on, orders):
            return np.zeros(3)

    log = Coasting(dead).log
    p, v = np.array(log["position_m"][0]), np.array(log["velocity_m_s"][0])
    site = dead.place.site
    expected = coast(p, v, log["time_s"][-1], site)
    assert log["time_s"][-1] > 29
    np.testing.assert_allclose(log["position_m"][-1], expected[:3], atol=1e-3)
    np.testing.assert_allclose(log["velocity_m_s"][-1], expected[3:], atol=1e-5)
    # The turning itself is worth far more than that.
    assert 0.5 * 2 * SPIN_RAD_S * 1695 * 29**2 > 3


def test_the_map_is_consistent_with_itself():
    p, v = np.array([-3e5, 8e4, -1e4]), np.array([1500.0, 120.0, -60.0])
    ends = [coast(p, v, t) for t in (1.0, 2.0)]
    maps = [SITE.on_map(p, v), *(SITE.on_map(y[:3], y[3:]) for y in ends)]
    rate = (maps[2].position_m - maps[0].position_m) / 2
    drift = (maps[2].velocity_m_s - maps[0].velocity_m_s) / 2
    np.testing.assert_allclose(maps[1].velocity_m_s, rate, atol=1e-4)
    np.testing.assert_allclose(maps[1].drift_m_s2, drift, atol=1e-6)


# Engines


def rcs():
    return Pulsed.model_validate(case()["lander"]["rcs"])


def test_pulses_add_up_to_what_was_asked():
    engines = rcs()
    share, n = Allocator(engines), 400
    ticks = np.array([share.ticks(873.0, 21.0, -13.0) for _ in range(n)])
    force = ticks.mean(0) / 25 * engines.thrust_n
    x, y = np.array(engines.positions_m).T
    assert force.sum() == pytest.approx(873, abs=0.5)
    assert force @ y == pytest.approx(21, abs=0.2)
    assert -force @ x == pytest.approx(-13, abs=0.2)


def test_turning_comes_before_pushing():
    engines = rcs()
    ticks = np.array(Allocator(engines).ticks(1e6, 100.0, 0.0))
    force = ticks / 25 * engines.thrust_n
    assert ticks.max() == 25 and force @ np.array(engines.positions_m)[:, 1] > 80
    assert max(Allocator(engines).ticks(0.0, 100.0, 0.0)) > 0


# The landing


def test_the_main_engine_fires_only_in_its_own_phase(landed):
    log = landed.telemetry
    t, main = np.array(log["time_s"]), np.array(log["main_share"])
    off = landed.results["terminal_guidance_starts_s"]
    assert main[t > off + 1e-6].max() == 0 and main[(t > 0) & (t < off)].min() == 1


def test_propellant_follows_the_rocket_equation(landed):
    s, log = landed.scenario.lander, landed.telemetry
    mass, g0 = np.array(log["mass_kg"]), 9.80665
    main = np.array(log["main_share"]) * s.main.thrust_n / s.main.isp_s
    rcs = np.array(log["rcs_share"]).sum(1) * s.rcs.thrust_n / s.rcs.isp_s
    burnt = np.cumsum((main + rcs) / g0 * np.diff(log["time_s"], prepend=0))
    # Mass is held once the legs are in the model, for the last two metres.
    flying = np.array(log["altitude_m"]) > landed.scenario.truth.contact_from_m
    assert burnt[flying].max() > 5
    np.testing.assert_allclose(mass[0] - mass[flying], burnt[flying], atol=1e-6)


def test_crushed_honeycomb_stays_crushed(landed):
    stroke = np.array(landed.telemetry["stroke_m"])
    assert stroke[-1].min() > 0.001
    assert np.diff(stroke, axis=0).min() > -1e-4
    # At most, the fall's energy and the weight's work went into it.
    s = landed.scenario
    m, v = landed.telemetry["mass_kg"][-1], landed.results["contact_sink_rate_m_s"]
    work = s.lander.legs.crush_force_n * stroke[-1].sum()
    # It bounces once, about this high, before its weight is let down.
    hop = np.array(landed.telemetry["altitude_m"])
    hop = hop[np.array(landed.telemetry["time_s"]) > landed.results["contact_time_s"]].max()
    assert work < 0.5 * m * v**2 + m * SITE.gravity_m_s2 * (stroke[-1].max() + hop)


def test_crush_force_sets_the_stroke(landed):
    """Half the force, more stroke: the legs are what stops it."""
    d = case()
    d["lander"]["legs"]["crush_force_n"] /= 2
    soft = solve(d)
    assert soft.results["peak_stroke_m"] > 1.4 * landed.results["peak_stroke_m"]


def test_running_dry_is_not_a_landing():
    record = solve(case(initial={"mass_kg": 471}))
    assert record.outcome == "out_of_propellant" and not record.passed


def test_the_speed_and_its_slowing_agree():
    c = pose(case())[1].flight.landing
    for h in (0.9, 0.5, 0.1):
        (v, a), dt = c.sink(h), 1e-5
        assert (v - c.sink(h - v * dt)[0]) / dt == pytest.approx(a, rel=1e-6)
    assert c.sink(5) == (c.descent_speed_m_s, 0) and c.sink(-0.1) == (c.touchdown_speed_m_s, 0)


def test_engines_stop_a_set_time_after_enough_feet_have_touched():
    """Asked of the computer alone: in a flight the feet come down too close together to tell."""
    s = pose(case())[1]
    lander, c = s.lander, s.flight.landing
    computer = Computer(
        s.flight, lander.rcs, lander.main, lander.yaw_torque_n_m,
        np.array(lander.inertia_kg_m2), s.place.site, lander.centre_of_mass_height_m,
    )  # fmt: skip

    def at(t, feet):
        still = RigidTruth(
            round(t * 1e9), (0, 0, 1), (0, 0, 0), (1, 0, 0, 0), (0, 0, 0), 600, MOON_SITE_ENU
        )
        computer.command(ideal_rigid_navigation(still), [k < feet for k in range(4)])
        return computer.phase

    at(0, 0)
    assert at(100, 0) == "terminal_guidance" and at(200, 0) == "landing"
    assert at(210, c.feet_to_stop - 1) == at(220, c.feet_to_stop - 1) == "landing"
    assert at(230, c.feet_to_stop) == at(230 + c.confirm_s - 0.01, 4) == "landing"
    assert at(230 + c.confirm_s, 4) == "shut_down"


# Planted bugs: each must be caught by the check that is there for it.


def weaken(monkeypatch, by, flight):
    right = lunar_flight.acceleration
    monkeypatch.setattr(lunar_flight, "acceleration", lambda *a: right(*a) * by)
    return solve(flight)


def test_a_wrong_law_misses_its_plan(monkeypatch):
    assert not check(weaken(monkeypatch, 0.97, case()), "guidance: height off its plan").passed


def test_not_slowing_down_is_seen_in_the_last_half_metre():
    d = case()
    d["flight"]["landing"]["touchdown_speed_m_s"] = d["flight"]["landing"]["descent_speed_m_s"]
    assert not check(solve(d), "real flight: last half metre, time difference").passed


def test_one_dead_engine_is_noticed(monkeypatch):
    fire = ll._Descent._fire

    def without_one(self, orders, tick, tick_ns):
        on, main = fire(self, orders, tick, tick_ns)
        on[3] = 0
        return on, main

    monkeypatch.setattr(ll._Descent, "_fire", without_one)
    assert not solve(case()).passed


@pytest.mark.parametrize(
    "path, value, message",
    [
        (("initial", "mass_kg"), 400, "no propellant"),
        (("lander", "rcs", "window_ms"), 255, "whole number of ticks"),
        (("lander", "rcs", "positions_m"), [[1, 0], [0, 1], [1, 1]], "evenly"),
        (("flight", "phases", 0, "duration_s"), 10, "either"),
    ],
)
def test_nonsense_is_refused(path, value, message):
    d = case()
    at = d
    for key in path[:-1]:
        at = at[key]
    at[path[-1]] = value
    with pytest.raises(ValidationError, match=message):
        pose(d)


# The real flight, against the whole of `blue_ghost_m1`.


def whole():
    return yaml.safe_load((ROOT / "scenarios" / "blue_ghost_m1.yaml").read_text())


@pytest.fixture(scope="module")
def blue_ghost():
    return solve(whole())


@pytest.mark.example
def test_the_first_and_last_moments_are_the_real_ones(blue_ghost):
    log, starts = blue_ghost.telemetry, blue_ghost.results
    touch = starts["contact_time_s"]
    assert log["altitude_m"][0] == pytest.approx(20_000, abs=0.01)
    assert np.linalg.norm(log["velocity_m_s"][0]) == pytest.approx(1695, abs=0.01)
    # Published: engines lit about 11 minutes out, main engine off 100 s out at 500 m, 10 m at 11 s.
    assert touch == pytest.approx(660, abs=45)
    assert touch - starts["terminal_guidance_starts_s"] == pytest.approx(100, abs=5)
    assert touch - starts["landing_starts_s"] == pytest.approx(11, abs=2)
    k = np.searchsorted(log["time_s"], starts["terminal_guidance_starts_s"])
    assert log["altitude_m"][k] == pytest.approx(500, abs=10)


@pytest.mark.example
def test_touches_down_as_gently_as_the_real_one(blue_ghost):
    r = blue_ghost.results
    # AIAA 2026-1311: 1.1 s over the last half metre.
    assert r["real_last_half_metre_s"] == pytest.approx(1.1)
    assert r["last_half_metre_s"] == pytest.approx(1.1, abs=0.15)
    assert r["contact_sink_rate_m_s"] < 0.6
    # The last firing was about 0.8 s before the touchdown signal, which is 1.4 s after contact.
    log = blue_ghost.telemetry
    fired = np.array(log["time_s"])[np.array(log["rcs_share"]).max(1) > 0]
    assert fired.max() - r["contact_time_s"] == pytest.approx(1.4, abs=0.35)


@pytest.mark.example
@pytest.mark.half_step
def test_a_different_time_to_go_misses_the_real_curve():
    d = whole()
    d["flight"]["phases"][2]["duration_s"] = 75
    record = solve(d)
    assert not check(record, "real flight: height, rms difference").passed
    # Half steps once rounded a pulse differently here, and came down 28 mm away.
    assert check(record, "half step: resting place moves").passed
    assert check(record, "half step: peak stroke changes").passed


@pytest.mark.example
def test_hitting_the_ground_early_fails_and_does_not_break_the_report(monkeypatch):
    """A short flight cannot show it: its clock runs out the last phase while it lies there."""
    record = weaken(monkeypatch, 0.8, whole())
    assert not record.passed
    assert not check(record, "guidance: phases never reached").passed
