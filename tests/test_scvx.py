"""Successive convexification against the paper, a different solver, and its own equations."""

from dataclasses import replace

import casadi as ca
import numpy as np
import pytest
from talaria_contracts import (
    STANDARD_GRAVITY_M_S2,
    AttitudeConstraints,
    AttitudeDescentProblem,
    GuidanceStatus,
    RigidCapability,
    RigidNavigation,
)
from talaria_scvx import ScvxGuidance
from talaria_scvx.dynamics import NU, NX, Dynamics

UPRIGHT = (1, 0, 0, 0)
# The paper gives 4 to the west for the first case and nothing for the second. The same speed to the
# north-west reproduces its figures.
IN_PLANE, OUT_OF_PLANE = (-4, 0, 0), (-(8**0.5), 8**0.5, 0)


def paper(velocity=IN_PLANE, length=1.0, seconds=1.0, mass=1.0, **changes):
    """Szmuk and Acikmese 2018, tables 1 and 2, in units of our choosing.

    Minimum thrust 1.0 is from the figures; the table says 0.3. The mass flow is not given: 0.05
    makes the first case take the time plotted.
    """
    speed = length / seconds
    force = mass * speed / seconds
    fields = dict(
        initial=RigidNavigation(
            0, np.multiply(length, (4, 0, 4)), np.multiply(speed, velocity), UPRIGHT, (0, 0, 0),
            2 * mass,
        ),
        attitude_free=True,
        target_position_m=(0, 0, 0),
        target_velocity_m_s=(0, 0, -0.1 * speed),
        gravity_m_s2=(0, 0, -speed / seconds),
        capability=RigidCapability(
            dry_mass_kg=mass,
            min_thrust_n=force,
            max_thrust_n=5 * force,
            isp_s=speed / (0.05 * STANDARD_GRAVITY_M_S2),
            max_gimbal_deg=20,
            inertia_kg_m2=np.full(3, 0.01 * mass * length**2),
            engine_m=(0, 0, -0.01 * length),
        ),
        constraints=AttitudeConstraints(70, 90, 60 / seconds),
    )  # fmt: skip
    return AttitudeDescentProblem(**fields | changes)


def dynamics():
    return Dynamics(np.array([0.1, 0, -1.0]), np.array([0.01, 0.02, 0.03]),
                    np.array([0.003, -0.002, -0.01]), 0.05)  # fmt: skip


def some_states(count):
    rng = np.random.default_rng(1)
    x, u = rng.normal(size=(count, NX)), rng.normal(size=(count, NU))
    x[:, 0] = 1.5 + 0.2 * rng.random(count)
    return x, u + [0, 0, 3]


def test_derivatives_against_finite_differences():
    d, (x, u), h = dynamics(), some_states(5), 1e-6
    by_x, by_u = d.derivatives(x, u)
    for i in range(NX):
        e = h * np.eye(NX)[i]
        slope = (d.rate(x + e, u) - d.rate(x - e, u)) / (2 * h)
        np.testing.assert_allclose(by_x[..., i], slope, atol=1e-7)
    for i in range(NU):
        e = h * np.eye(NU)[i]
        slope = (d.rate(x, u + e) - d.rate(x, u - e)) / (2 * h)
        np.testing.assert_allclose(by_u[..., i], slope, atol=1e-7)


def test_a_steps_derivatives_against_finite_differences():
    d, (x, u0), h = dynamics(), some_states(3), 1e-5
    u1 = u0[::-1]
    x[:, 11:] *= 0.1

    def end(z):
        a, b, c, total = z[:, :NX], z[:, NX : NX + NU], z[:, NX + NU : -1], z[0, -1]
        return d.linearise(a, b, c, total, 0.1, 5)[0]

    z = np.hstack([x, u0, u1, np.full((3, 1), 2.0)])
    _, slopes = d.linearise(x, u0, u1, 2.0, 0.1, 5)
    for i in range(z.shape[1]):
        e = h * np.eye(z.shape[1])[i]
        np.testing.assert_allclose(slopes[..., i], (end(z + e) - end(z - e)) / (2 * h), atol=2e-6)


def rest(*values):
    """More of the same, kept for the nightly run."""
    return [pytest.param(*v, marks=pytest.mark.example) for v in values]


FIRST, SECOND = (IN_PLANE, 3.191, 3.19), (OUT_OF_PLANE, 3.972, 3.98)


@pytest.mark.parametrize(
    "velocity, ours, plotted, guess",
    [(*FIRST, 1), (*FIRST, 10), (*SECOND, 10)]
    + rest(*((*FIRST, g) for g in range(2, 10)), *((*SECOND, g) for g in range(1, 10))),
)
def test_ten_guesses_reach_the_papers_flight_time(velocity, ours, plotted, guess):
    """The paper's claim is that ten guesses end within 0.01 of each other, so each is held to half
    of that either side of one number. That number is held to what its figure 2 shows."""
    assert ours == pytest.approx(plotted, abs=0.02)
    solution = ScvxGuidance(final_time_guess_s=guess).solve(paper(velocity))
    assert solution.status is GuidanceStatus.SOLVED
    assert solution.trajectory.duration_s == pytest.approx(ours, abs=0.005)


def test_the_papers_in_plane_figure():
    """Figure 1: tilt holds at 90 degrees for the first third, then thrust dips to its minimum."""
    t = ScvxGuidance().solve(paper()).trajectory
    tilt = 2 * np.degrees(np.arcsin(np.linalg.norm(t.quaternion[:, 1:3], axis=1)))
    np.testing.assert_allclose(tilt[t.time_s < 1.0], 90, atol=0.1)
    assert tilt[t.time_s > 1.5].max() < 85
    thrust = np.linalg.norm(t.thrust_n, axis=1)
    np.testing.assert_allclose(thrust[(t.time_s > 1.7) & (t.time_s < 1.95)], 1, atol=0.01)
    np.testing.assert_allclose(thrust[(t.time_s > 0.5) & (t.time_s < 1.4)], 5, atol=0.05)
    assert t.position_m[:, 0].min() == pytest.approx(-0.27, abs=0.03)


def flight_time_by_ipopt(p, nodes, substeps):
    """The same transcription as one nonlinear programme: no linearising, no trust region.

    Written apart from our dynamics, with a rotation matrix and angular momentum balance.
    """
    c, limits = p.capability, p.constraints
    flow, gravity = c.mass_flow_per_newton, ca.DM(p.gravity_m_s2)
    inertia, arm = ca.diag(ca.DM(c.inertia_kg_m2)), ca.DM(c.engine_m)
    x, u, dt = ca.SX.sym("x", 14), ca.SX.sym("u", 3), ca.SX.sym("dt")
    after = ca.SX.sym("after", 3)
    w, i, j, k = (x[n] for n in range(7, 11))
    turn = ca.vertcat(
        ca.horzcat(1 - 2 * (j**2 + k**2), 2 * (i * j - w * k), 2 * (i * k + w * j)),
        ca.horzcat(2 * (i * j + w * k), 1 - 2 * (i**2 + k**2), 2 * (j * k - w * i)),
        ca.horzcat(2 * (i * k - w * j), 2 * (j * k + w * i), 1 - 2 * (i**2 + j**2)),
    )
    a, b, g = x[11], x[12], x[13]
    rate = ca.Function("rate", [x, u], [ca.vertcat(
        -flow * ca.norm_2(u), x[4:7], turn @ u / x[0] + gravity,
        (-i * a - j * b - k * g) / 2, (w * a + j * g - k * b) / 2,
        (w * b + k * a - i * g) / 2, (w * g + i * b - j * a) / 2,
        ca.inv(inertia) @ (ca.cross(arm, u) - ca.cross(x[11:14], inertia @ x[11:14])),
    )])  # fmt: skip
    y, h = x, dt / substeps
    for n in range(substeps):
        u0, um, u1 = (u + (after - u) * (n + f) / substeps for f in (0, 0.5, 1))
        k1 = rate(y, u0)
        k2 = rate(y + h / 2 * k1, um)
        k3 = rate(y + h / 2 * k2, um)
        y = y + h / 6 * (k1 + 2 * k2 + 2 * k3 + rate(y + h * k3, u1))
    step = ca.Function("step", [x, u, after, dt], [y]).map(nodes - 1)

    opti = ca.Opti()
    xs, us, total = opti.variable(14, nodes), opti.variable(3, nodes), opti.variable()
    opti.minimize(total)
    each = ca.repmat(total / (nodes - 1), 1, nodes - 1)
    opti.subject_to(xs[:, 1:] == step(xs[:, :-1], us[:, :-1], us[:, 1:], each))
    start = p.initial
    opti.subject_to(xs[:7, 0] == ca.vertcat(start.mass_kg, start.position_m, start.velocity_m_s))
    opti.subject_to(xs[11:, 0] == 0)
    opti.subject_to(ca.sumsqr(xs[7:11, 0]) == 1)
    opti.subject_to(xs[1:4, -1] == 0)
    opti.subject_to(xs[4:7, -1] == p.target_velocity_m_s)
    opti.subject_to(xs[8:, -1] == 0)  # upright either way round, and not turning
    opti.subject_to(us[:2, -1] == 0)
    slope = np.tan(np.radians(limits.glide_slope_half_angle_deg))
    swing = np.tan(np.radians(c.max_gimbal_deg))
    lean = (1 - np.cos(np.radians(limits.max_tilt_deg))) / 2
    for n in range(nodes):
        opti.subject_to(ca.sumsqr(xs[1:3, n]) <= (slope * xs[3, n]) ** 2)
        opti.subject_to(xs[3, n] >= 0)
        opti.subject_to(ca.sumsqr(xs[8:10, n]) <= lean)
        opti.subject_to(ca.sumsqr(xs[11:, n]) <= np.radians(limits.max_rate_deg_s) ** 2)
        size = ca.sumsqr(us[:, n])
        opti.subject_to(opti.bounded(c.min_thrust_n**2, size, c.max_thrust_n**2))
        opti.subject_to(ca.sumsqr(us[:2, n]) <= (swing * us[2, n]) ** 2)
        opti.subject_to(us[2, n] >= 0)
        opti.subject_to(xs[0, n] >= c.dry_mass_kg)
        f = n / (nodes - 1)
        opti.set_initial(xs[0, n], start.mass_kg * (1 - f / 3))
        opti.set_initial(xs[1:4, n], start.position_m * (1 - f))
        opti.set_initial(xs[4:7, n], start.velocity_m_s * (1 - f))
        opti.set_initial(xs[7, n], 1)
        opti.set_initial(us[2, n], 2 * c.dry_mass_kg)
    opti.set_initial(total, 5)
    opti.subject_to(total >= 0.5)
    opti.solver("ipopt", {"print_time": False}, {"print_level": 0, "max_iter": 2000})
    return float(opti.solve().value(total))


@pytest.mark.parametrize("velocity", [OUT_OF_PLANE, *rest((IN_PLANE,))])
def test_against_a_general_nonlinear_solver(velocity):
    ours = ScvxGuidance(nodes=30).solve(paper(velocity)).trajectory.duration_s
    # Ten steps change the time by 1e-7 s, and took Ipopt 677 iterations on Linux in place of 68.
    assert ours == pytest.approx(flight_time_by_ipopt(paper(velocity), 30, 5), abs=2e-3)


def test_units_do_not_matter():
    plain = ScvxGuidance(final_time_guess_s=4).solve(paper()).trajectory
    p = paper(length=250.0, seconds=8.0, mass=3000.0)
    large = ScvxGuidance(final_time_guess_s=32).solve(p).trajectory
    assert large.duration_s / 8 == pytest.approx(plain.duration_s, abs=2e-3)
    np.testing.assert_allclose(large.position_m / 250, plain.position_m, atol=2e-2)


def test_a_given_attitude_and_turn_are_started_from_and_cost_time():
    free = ScvxGuidance().solve(paper()).trajectory
    tilted = (np.cos(0.2), 0, np.sin(0.2), 0)
    start = replace(paper().initial, quaternion=tilted, omega_rad_s=(0, 0.3, 0))
    fixed = ScvxGuidance().solve(paper(initial=start, attitude_free=False)).trajectory
    np.testing.assert_allclose(fixed.quaternion[0], tilted, atol=1e-7)
    np.testing.assert_allclose(fixed.omega_rad_s[0], (0, 0.3, 0), atol=1e-7)
    assert fixed.duration_s > free.duration_s + 0.05


def test_margin_keeps_the_limits_inside_themselves():
    t = ScvxGuidance(margin=0.05).solve(paper()).trajectory
    assert np.degrees(np.linalg.norm(t.omega_rad_s, axis=1)).max() == pytest.approx(57, abs=0.01)
    thrust = np.linalg.norm(t.thrust_n, axis=1)
    assert thrust.max() == pytest.approx(4.8, abs=1e-3)
    assert thrust.min() == pytest.approx(1.2, abs=1e-2)


def test_the_target_can_be_anywhere():
    plain = ScvxGuidance(nodes=20).solve(paper()).trajectory
    target = np.array([30.0, -20.0, 5.0])
    start = replace(paper().initial, position_m=target + (4, 0, 4))
    moved = ScvxGuidance(nodes=20).solve(paper(initial=start, target_position_m=target)).trajectory
    np.testing.assert_allclose(moved.position_m - target, plain.position_m, atol=1e-6)


def test_glide_slope_and_dry_mass_bind_when_they_are_tight():
    free = ScvxGuidance(nodes=20).solve(paper()).trajectory
    assert free.mass_kg[-1] < 1.38
    slope = replace(paper().constraints, glide_slope_half_angle_deg=21)
    start = replace(paper().initial, position_m=(1, 0, 4), velocity_m_s=(1.5, 0, 0))
    wide = ScvxGuidance(nodes=20).solve(paper(initial=start)).trajectory
    narrow = ScvxGuidance(nodes=20).solve(paper(initial=start, constraints=slope)).trajectory

    def furthest_out(t):
        reach = np.hypot(t.position_m[:, 0], t.position_m[:, 1])
        return (reach - np.tan(np.radians(21)) * t.position_m[:, 2]).max()

    assert furthest_out(wide) > 0.01 and furthest_out(narrow) < 1e-6
    heavy = replace(paper().capability, dry_mass_kg=1.39)
    frugal = ScvxGuidance(nodes=20).solve(paper(capability=heavy)).trajectory
    assert frugal.mass_kg[-1] == pytest.approx(1.39, abs=1e-3)
    assert frugal.duration_s > free.duration_s


def test_a_start_that_used_to_alternate_for_ever_settles():
    solution = ScvxGuidance(final_time_guess_s=4).solve(paper((-3, 3, 0)))
    assert solution.trajectory.duration_s == pytest.approx(4.222, abs=0.005)


@pytest.mark.parametrize("guess", [1, 10])
def test_stopping_early_is_not_solving(guess):
    solution = ScvxGuidance(final_time_guess_s=guess, max_passes=2).solve(paper())
    assert solution.trajectory is None


@pytest.mark.parametrize("waived", ["virtual_tolerance", "change_tolerance"])
def test_each_test_of_convergence_can_refuse_alone(waived):
    """After one pass from a poor guess neither holds, so waiving one leaves the other to say no."""
    options = {"final_time_guess_s": 1, "max_passes": 1, waived: 1e9}
    assert ScvxGuidance(**options).solve(paper()).trajectory is None
    both = {"virtual_tolerance": 1e9, "change_tolerance": 1e9}
    assert ScvxGuidance(**options | both).solve(paper()).trajectory is not None


def test_no_plan_when_there_is_none():
    p = paper()
    feeble = replace(p.capability, max_thrust_n=1.2, min_thrust_n=0.3)
    solution = ScvxGuidance(max_passes=15).solve(replace(p, capability=feeble))
    assert solution.trajectory is None
    assert solution.status is GuidanceStatus.CONSTRAINT_VIOLATION
    assert "converge" in solution.diagnostics.message


@pytest.mark.parametrize(
    "bad",
    [{"nodes": 2}, {"final_time_guess_s": 0}, {"margin": 0.5}, {"max_passes": 0}, {"substeps": 0}],
)
def test_nonsense_is_refused(bad):
    with pytest.raises(ValueError):
        ScvxGuidance(**bad)
