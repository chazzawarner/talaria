"""Planning again in flight, with navigation that is wrong and guidance that misbehaves."""

from dataclasses import replace

import numpy as np
import pytest
from conftest import descent_case
from talaria_contracts import (
    GuidanceSolution,
    GuidanceStatus,
    InFlightGuidance,
    NavigationState,
    SolverDiagnostics,
)
from talaria_gfold import GFoldGuidance
from talaria_lab import experiment
from talaria_lab.config import Navigation, Scenario
from talaria_lab.control import Navigator
from talaria_lab.experiment import artefact, execute

REPLANNING = dict(replan_every_s=3, replan_lead_s=0.5, replan_min_to_go_s=4)
NOISE = dict(
    seed=3,
    noise=dict(position_m=0.1, velocity_m_s=0.02),
    bias=dict(position_m=0.3, velocity_m_s=0.01),
)
DESCENT = dict(height_m=2, speed_m_s=0.3)


def case(replan=None, **more):
    s, v = descent_case()
    d = s.model_dump(mode="json", by_alias=True) | more
    d["guidance"]["config"] |= replan or {}
    return Scenario.model_validate(d), v


def seen(run, what):
    return [e for e in run.replans if e["event"] == what]


@pytest.fixture(scope="module")
def flown():
    return execute(*case(REPLANNING, navigation=NOISE, final_descent=DESCENT))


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
    assert "plans" not in written
    assert not {"navigation", "final_descent"} & set(written["scenario"])


def test_the_record_holds_every_plan_flown(flown):
    plans = artefact(flown)["plans"]
    assert [p["start_s"] for p in plans] == [e["plan_start_s"] for e in seen(flown, "accepted")]
    log = flown.telemetry
    for plan in plans:
        # The reference being tracked is this plan, from the moment it starts.
        row = log["time_s"].index(plan["start_s"])
        assert log["reference_position_m"][row] == pytest.approx(plan["position_m"][0])


class Fickle:
    """Guidance that makes an ordinary first plan, then does something else at 3 s."""

    def __init__(self, real, then):
        self.real, self.then, self.asked = real, then, False

    def solve(self, problem):
        return self.real.solve(problem)

    def update(self, problem, plan):
        if self.asked or problem.initial.time_ns < 3_000_000_000:
            return None
        self.asked = True
        return self.then(self, problem, plan)


def crash(self, problem, plan):
    raise RuntimeError("no licence")


def give_up(self, problem, plan):
    return GuidanceSolution(
        GuidanceStatus.NUMERICAL_FAILURE, SolverDiagnostics("x", "x", 0, 0.0, {}, "gave up"), None
    )


def altered(**changes):
    def then(self, problem, plan):
        solution = self.solve(problem)
        t = solution.trajectory
        return replace(solution, trajectory=replace(t, **{k: f(t) for k, f in changes.items()}))

    return then


lie = altered(position_m=lambda t: t.position_m - [0, 0, 5.0])
start_in_the_past = altered(epoch_ns=lambda t: t.epoch_ns - 1)
start_too_late = altered(epoch_ns=lambda t: t.epoch_ns + 12_000_000_000)
stop_early = altered(time_s=lambda t: t.time_s * 0.999)


def fly_with(monkeypatch, then, **more):
    real = experiment.make_guidance
    monkeypatch.setattr(experiment, "make_guidance", lambda *a: Fickle(real(*a), then))
    return execute(*case(**more))


@pytest.mark.parametrize(
    "then, event",
    [
        (crash, "no_plan"),
        (give_up, "no_plan"),
        (lie, "refused"),
        (start_in_the_past, "refused"),
        (start_too_late, "refused"),
        (stop_early, "refused"),
    ],
)
def test_guidance_that_fails_in_flight_leaves_the_first_plan_flying(monkeypatch, then, event):
    run = fly_with(monkeypatch, then)
    (only,) = run.replans
    assert only["event"] == event and only["reason"] and not run.plans
    assert set(run.telemetry["plan_start_s"]) == {0.0}
    assert run.passed
    monkeypatch.undo()
    assert run.telemetry["position_m"] == execute(*case()).telemetry["position_m"]


@pytest.mark.parametrize("ahead_ns", [0, 510_000_000])
def test_a_plan_takes_over_at_the_first_tick_from_its_start(monkeypatch, ahead_ns):
    """Now, or later, even between two ticks. Nothing is said about when guidance may plan."""

    def then(self, problem, plan):
        start = problem.initial.time_ns + ahead_ns
        r, v, m, _ = plan.sample(start / 1e9)
        there = NavigationState(start, r, v, m)
        left = (plan.end_ns - start) / 1e9
        return self.solve(replace(problem, initial=there, final_time_s=left))

    run = fly_with(monkeypatch, then)
    accepted, started = run.replans
    assert (accepted["event"], started["event"]) == ("accepted", "started")
    assert accepted["time_s"] == 3.0 and 0 <= started["time_s"] - (3 + ahead_ns / 1e9) < 0.02
    assert run.passed


@pytest.mark.parametrize("change_s", [-0.5, 2.0])
def test_guidance_may_change_the_landing_time(monkeypatch, change_s):
    def then(self, problem, plan):
        return self.solve(replace(problem, final_time_s=problem.final_time_s + change_s))

    run = fly_with(monkeypatch, then)
    assert run.passed, (run.outcome, run.replans)
    assert run.telemetry["time_s"][-1] == pytest.approx(15 + change_s, abs=0.03)


def test_the_newest_plan_replaces_one_still_waiting(monkeypatch):
    def twice(self, problem, plan):
        self.waiting = not getattr(self, "waiting", False)
        self.asked = not self.waiting  # so that it is asked once more
        start = problem.initial.time_ns + 1_000_000_000
        r, v, m, _ = plan.sample(start / 1e9)
        left = (plan.end_ns - start) / 1e9
        there = NavigationState(start, r, v, m)
        return self.solve(replace(problem, initial=there, final_time_s=left))

    run = fly_with(monkeypatch, twice)
    assert [e["event"] for e in run.replans] == ["accepted", "accepted", "started"]
    assert run.replans[-1]["plan_start_s"] == run.replans[1]["plan_start_s"] == 4.02


# --- How the built-in guidance uses it ------------------------------------------------


def test_built_in_guidance_plans_again_only_if_asked_to():
    first = execute(*case())
    problem, plan = first.problem, first.solution.trajectory
    late = replace(problem, initial=replace(problem.initial, time_ns=5_000_000_000))
    guidance = GFoldGuidance(intervals=30)
    assert isinstance(guidance, InFlightGuidance) and guidance.update(late, plan) is None


def test_gfold_plans_from_where_the_craft_will_be():
    first, asked = execute(*case()), []
    posed, plan = first.problem, first.solution.trajectory

    class Listening(GFoldGuidance):
        def solve(self, problem):
            asked.append(problem)

    guidance = Listening(**REPLANNING)
    for tick in range(160):
        now = tick * 20_000_000
        r, v, m, _ = plan.sample(now / 1e9)
        # A metre east of the plan, and drifting further.
        nav = NavigationState(now, r + [1, 0, 0], v + [0.1, 0, 0], m)
        guidance.update(replace(posed, initial=nav), plan)
    (ask,) = asked
    r, v, m, _ = plan.sample(3.5)
    assert ask.initial.time_ns == 3_500_000_000
    assert ask.final_time_s == pytest.approx(plan.duration_s - 3.5)
    np.testing.assert_allclose(ask.initial.position_m, r + [1.05, 0, 0], atol=1e-9)
    np.testing.assert_allclose(ask.initial.velocity_m_s, v + [0.1, 0, 0], atol=1e-9)
    assert ask.initial.mass_kg == pytest.approx(m)


def test_gfold_makes_no_plan_for_the_last_moments():
    def ends(min_to_go_s):
        run = execute(*case(REPLANNING | dict(replan_min_to_go_s=min_to_go_s)))
        return [e["plan_end_s"] - e["plan_start_s"] for e in seen(run, "accepted")]

    assert ends(4) == pytest.approx([11.5, 8.5, 5.5])
    assert ends(6) == pytest.approx([11.5, 8.5])


def test_guidance_is_not_asked_once_its_plan_is_done():
    """The last metres straight down are not its to change."""
    assert execute(*case(final_descent=DESCENT)).replans == []


@pytest.mark.parametrize(
    "bad", [dict(replan_every_s=1, replan_lead_s=1), dict(replan_min_to_go_s=0)]
)
def test_gfold_refuses_timing_that_cannot_work(bad):
    with pytest.raises(ValueError, match="replan"):
        GFoldGuidance(**bad)


def test_planning_again_is_the_only_feedback_and_enough():
    """Pushed aside, with nothing holding it to a plan: what replanning alone is worth."""
    push = dict(
        truth=dict(gravity_m_s2=[0.2, 0.1, -3.711]),
        control=dict(bandwidth_rad_s=0),
        constraints=dict(glide_slope_half_angle_deg=80),
    )

    def fly(**config):
        s, v = case(**push)
        guidance = s.guidance.model_copy(update=dict(algorithm="polynomial", config=config))
        return execute(s.model_copy(update=dict(guidance=guidance)), v)

    def miss(run):
        return np.hypot(*run.telemetry["position_m"][-1][:2])

    once, again = fly(), fly(replan_every_s=2)
    assert miss(once) > 20 and once.outcome != "target_reached"
    assert miss(again) < 1 and len(seen(again, "started")) >= 6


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
