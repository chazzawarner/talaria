"""Planning again in flight, with navigation that is wrong and guidance that misbehaves."""

from dataclasses import replace

import numpy as np
import pytest
from conftest import descent_case
from talaria_contracts import GuidanceSolution, GuidanceStatus, NavigationState, SolverDiagnostics
from talaria_lab import experiment
from talaria_lab.config import Navigation, Replanning, Scenario
from talaria_lab.control import Navigator
from talaria_lab.executive import Executive
from talaria_lab.experiment import artefact, execute

REPLANNING = dict(every_s=3, lead_s=0.5, solve_s=0.2, min_to_go_s=4)
NOISE = dict(
    seed=3,
    noise=dict(position_m=0.1, velocity_m_s=0.02),
    bias=dict(position_m=0.3, velocity_m_s=0.01),
)
DESCENT = dict(height_m=2, speed_m_s=0.3)


def case(**more):
    s, v = descent_case()
    return Scenario.model_validate(s.model_dump(mode="json", by_alias=True) | more), v


def seen(run, what):
    return [e for e in run.replans if e["event"] == what]


@pytest.fixture(scope="module")
def flown():
    return execute(*case(replanning=REPLANNING, navigation=NOISE, final_descent=DESCENT))


def test_it_lands_with_noise_on_plans_made_in_flight(flown):
    assert flown.passed, (flown.outcome, [c for c in flown.checks if not c.passed])
    assert len(seen(flown, "started")) >= 2
    log = flown.telemetry
    # Between the first plan and the last descent.
    assert sorted(set(log["plan_start_s"]))[1:-1] == [
        e["plan_start_s"] for e in seen(flown, "started")
    ]
    assert log["velocity_m_s"][-1][2] == pytest.approx(-DESCENT["speed_m_s"], abs=0.1)


def test_the_record_says_what_navigation_believed(flown):
    log = flown.telemetry
    # Up to the last reading: contact falls between ticks.
    off = (np.array(log["navigated_position_m"]) - np.array(log["position_m"]))[:-1]
    assert np.abs(off.mean(axis=0)).max() < 4 * NOISE["bias"]["position_m"]
    assert off.std(axis=0) == pytest.approx([0.1] * 3, rel=0.25)


def test_the_same_seed_flies_the_same_flight_and_another_does_not():
    def sha(seed):
        return execute(*case(navigation=NOISE | {"seed": seed})).telemetry_sha256

    assert sha(3) == sha(3) != sha(4)


def test_a_scenario_that_uses_none_of_this_has_the_record_it_always_had():
    s, v = descent_case()
    run = execute(s, v)
    written = artefact(run)
    assert "replans" not in written and "plan_start_s" not in written["telemetry"]
    assert "navigated_position_m" not in written["telemetry"]
    assert not {"navigation", "replanning", "final_descent"} & set(written["scenario"])


class Fickle:
    """Guidance that answers once, then does something else."""

    def __init__(self, real, then):
        self.real, self.then, self.calls = real, then, 0

    def solve(self, problem):
        self.calls += 1
        solution = self.real.solve(problem)
        return solution if self.calls == 1 else self.then(problem, solution)


def crash(problem, solution):
    raise RuntimeError("no licence")


def give_up(problem, solution):
    return GuidanceSolution(
        GuidanceStatus.NUMERICAL_FAILURE, SolverDiagnostics("x", "x", 0, 0.0, {}, "gave up"), None
    )


def lie(problem, solution):
    plan = solution.trajectory
    return replace(solution, trajectory=replace(plan, position_m=plan.position_m - [0, 0, 5.0]))


def answer_the_wrong_question(problem, solution):
    plan = solution.trajectory
    return replace(solution, trajectory=replace(plan, epoch_ns=plan.epoch_ns + 1_000_000_000))


def stop_early(problem, solution):
    plan = solution.trajectory
    return replace(solution, trajectory=replace(plan, time_s=plan.time_s * 0.999))


@pytest.mark.parametrize("then", [crash, give_up, lie, answer_the_wrong_question, stop_early])
def test_guidance_that_fails_in_flight_leaves_the_first_plan_flying(monkeypatch, then):
    real = experiment.make_guidance
    monkeypatch.setattr(experiment, "make_guidance", lambda *a: Fickle(real(*a), then))
    run = execute(*case(replanning=REPLANNING))
    refused = seen(run, "refused")
    assert refused and all(e["reason"] for e in refused) and not seen(run, "started")
    assert set(run.telemetry["plan_start_s"]) == {0.0}
    assert run.passed
    plain = execute(*case())
    assert run.telemetry["position_m"] == plain.telemetry["position_m"]


@pytest.fixture(scope="module")
def plan():
    return execute(*case()).solution.trajectory


def drive(plan, settings, planner, ticks=280):
    """The executive alone, 50 ms a tick, with navigation exactly on the plan it follows."""
    end = round(plan.duration_s * 1e9)
    boss, flown = Executive(plan, settings, planner, end), []
    for tick in range(ticks):
        now, on = tick * 50_000_000, boss.active
        r, v, m, _ = on.sample((now - on.epoch_ns) / 1e9)
        flown.append((now, boss.tick(NavigationState(now, r, v, m))))
    return boss, flown


def same_plan_from(plan):
    """Pretends to plan: moves the start of the same plan."""

    def planner(state, left):
        return replace(
            plan, epoch_ns=state.time_ns, time_s=plan.time_s * left / plan.duration_s
        ), ""

    return planner


def test_a_late_answer_is_never_flown(plan):
    slow = Replanning(every_s=3, lead_s=0.5, solve_s=2.0, min_to_go_s=4)
    boss, flown = drive(plan, slow, same_plan_from(plan))
    assert {p.epoch_ns for _, p in flown} == {0}
    assert {e["event"] for e in boss.events} == {"asked", "late"}
    assert (
        len([e for e in boss.events if e["event"] == "asked"]) > 2
    )  # one lost answer is not the end


def test_no_plan_is_flown_before_it_starts(plan):
    quick = Replanning(every_s=3, lead_s=0.5, solve_s=0, min_to_go_s=4)
    boss, flown = drive(plan, quick, same_plan_from(plan))
    assert len({p.epoch_ns for _, p in flown}) > 2
    assert all(p.epoch_ns <= now for now, p in flown)
    starts = [e for e in boss.events if e["event"] == "started"]
    assert all(e["time_s"] == e["plan_start_s"] for e in starts)


@pytest.mark.parametrize("late_s, short_s", [(1, 1), (0, 1), (-0.05, -0.05)])
def test_a_plan_for_another_moment_is_refused(plan, late_s, short_s):
    """By itself it may be a perfect plan, so only its times show it is the wrong one."""

    def planner(state, left):
        start = state.time_ns + round(late_s * 1e9)
        return replace(
            plan, epoch_ns=start, time_s=plan.time_s * (left - short_s) / plan.duration_s
        ), ""

    boss, flown = drive(plan, Replanning(**REPLANNING), planner)
    assert {p.epoch_ns for _, p in flown} == {0}
    assert {e["event"] for e in boss.events} == {"asked", "refused"}


def test_the_new_plan_is_asked_for_from_where_the_lander_will_be(plan):
    asked = []

    def planner(state, left):
        asked.append((state, left))
        return None, "only listening"

    drive(plan, Replanning(**REPLANNING), planner)
    state, left = asked[0]
    r, v, m, _ = plan.sample(3.5)
    assert state.time_ns == 3_500_000_000 and left == pytest.approx(plan.duration_s - 3.5)
    np.testing.assert_allclose(state.position_m, r, atol=1e-9)
    np.testing.assert_allclose(state.velocity_m_s, v, atol=1e-9)
    assert state.mass_kg == pytest.approx(m)


def test_a_replan_must_fit_the_control_clock():
    with pytest.raises(ValueError, match="whole number of control periods"):
        case(replanning=REPLANNING | {"lead_s": 0.51})


def test_navigation_errors_have_the_size_asked_for():
    exact = NavigationState(0, np.zeros(3), np.zeros(3), 1.0)
    assert Navigator(None).read(exact) is exact
    noise = Navigator(Navigation(noise=dict(position_m=2.0, velocity_m_s=0.5)))
    reads = [noise.read(exact) for _ in range(4000)]
    assert np.std([n.position_m for n in reads]) == pytest.approx(2.0, rel=0.03)
    assert np.std([n.velocity_m_s for n in reads]) == pytest.approx(0.5, rel=0.03)
    biased = [Navigator(Navigation(seed=i, bias=dict(position_m=2.0))) for i in range(1500)]
    first, second = ([n.read(exact).position_m for n in biased] for _ in range(2))
    np.testing.assert_array_equal(first, second)  # a bias stays put
    assert np.std(first) == pytest.approx(2.0, rel=0.05)


@pytest.mark.parametrize("bias", [-1.0, 1.0])
def test_height_error_does_not_change_how_fast_it_touches_down(monkeypatch, bias):
    """A metre too high or too low: what the slow last descent is for."""
    monkeypatch.setattr(
        Navigator, "_draw", lambda self, p, v: (np.array([0, 0, bias * p]), np.zeros(3))
    )
    s = dict(navigation=dict(bias=dict(position_m=1.0)), final_descent=DESCENT)
    run = execute(*case(**s))
    assert run.passed, [c for c in run.checks if not c.passed]
    assert run.telemetry["velocity_m_s"][-1][2] == pytest.approx(-0.3, abs=0.05)
