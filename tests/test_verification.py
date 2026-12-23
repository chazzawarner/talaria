"""Every check must be able to fail, and for its own reason only."""

from dataclasses import replace

import numpy as np
import pytest
from conftest import descent
from talaria_gfold import GFoldGuidance
from talaria_lab.experiment import execute
from talaria_lab.verification import Check, constraint_checks, propagation_checks

LIMITS = dict(glide_slope_half_angle_deg=80.0, max_speed_m_s=90.0, max_tilt_deg=80.0)


@pytest.fixture(scope="module")
def solved():
    problem = descent(**LIMITS)
    return problem, GFoldGuidance().solve(problem).trajectory


def failures(checks):
    return [c.name for c in checks if not c.passed]


def with_capability(problem, **change):
    return replace(problem, capability=replace(problem.capability, **change))


def with_limit(problem, **change):
    return replace(problem, constraints=replace(problem.constraints, **change))


@pytest.mark.parametrize(
    "stricter, name",
    [
        (lambda p: with_capability(p, max_thrust_n=20_000.0), "plan: thrust above maximum"),
        (lambda p: with_capability(p, min_thrust_n=2_000.0), "plan: thrust below minimum"),
        (lambda p: with_capability(p, dry_mass_kg=1_750.0), "plan: dry mass shortfall"),
        (lambda p: with_limit(p, glide_slope_half_angle_deg=5.0), "plan: outside glide slope"),
        (lambda p: with_limit(p, max_speed_m_s=40.0), "plan: overspeed"),
        (lambda p: with_limit(p, max_tilt_deg=2.0), "plan: excess tilt"),
        (
            lambda p: replace(p, target_velocity_m_s=np.array([0, 0, -1.0])),
            "plan: terminal velocity error",
        ),
    ],
)
def test_a_good_plan_fails_only_the_limit_that_was_tightened(solved, stricter, name):
    problem, plan = solved
    assert failures(constraint_checks(problem, plan)) == []
    assert failures(constraint_checks(stricter(problem), plan)) == [name]


def test_propagation_catches_a_plan_that_lies_about_mass(solved):
    problem, plan = solved
    mass = plan.mass_kg.copy()
    mass[1:-1] += 0.5
    assert "propagated: worst mass departure from plan" in failures(
        propagation_checks(problem, replace(plan, mass_kg=mass))
    )


def test_not_a_number_never_passes():
    assert not Check("x", float("nan"), 1.0, "m").passed
    assert Check("x", 1.0, 1.0, "m").passed


def test_a_run_passes_only_if_every_check_does(scenario):
    run = execute(*scenario("mars_descent"))
    assert run.passed
    run.checks.append(Check("made up", 2.0, 1.0, "m"))
    assert run.outcome == "target_reached" and not run.passed
