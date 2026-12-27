"""Plugins with one fault each, for `talaria verify --self`, and two with none.

A check that has never failed proves nothing. `PLANTED` in the package above says which question
must catch each of these. None is an entry point, so no scenario can choose one.
"""

from __future__ import annotations

import os
import time
from dataclasses import replace
from typing import Any

import numpy as np
from talaria_contracts import (
    NS_PER_S,
    GuidanceSolution,
    GuidanceStatus,
    InfeasibilityProof,
    PoweredDescentProblem,
    SolverDiagnostics,
    Trajectory,
)


def no_plan(status: GuidanceStatus, why: str, proof: Any = None) -> GuidanceSolution:
    return GuidanceSolution(status, SolverDiagnostics("planted", message=why), None, proof)


class Sound:
    """Two steady pushes that arrive on time. It knows the engine's limit and nothing else."""

    def __init__(self, *, steady: bool = True):
        self.steady = steady

    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        p, h = problem, problem.final_time_s / 2
        gravity, engine = p.prediction.gravity_m_s2, p.capability
        if engine.max_thrust_n < engine.dry_mass_kg * np.linalg.norm(gravity):
            return no_plan(GuidanceStatus.INFEASIBLE, "the engine cannot hold up an empty craft")
        start = p.initial
        speed = (p.target_velocity_m_s - start.velocity_m_s) / h
        way = (p.target_position_m - start.position_m - 2 * h * start.velocity_m_s) / h**2
        push = np.array([way - speed / 2, 1.5 * speed - way])
        v = start.velocity_m_s + np.vstack([np.zeros(3), np.cumsum(h * push, axis=0)])
        r = start.position_m + np.vstack([np.zeros(3), np.cumsum(h * (v[:-1] + v[1:]) / 2, axis=0)])
        thrust = push - gravity
        burnt = np.append(0, np.cumsum(h * np.linalg.norm(thrust, axis=1)))
        mass = start.mass_kg * np.exp(-burnt * engine.mass_flow_per_newton)
        t = np.array([0, h, 2 * h])
        plan = Trajectory(start.time_ns, t, r, v, mass, thrust, thrust, gravity)
        return GuidanceSolution(GuidanceStatus.SOLVED, SolverDiagnostics("planted"), plan)


def altered(solution: GuidanceSolution, **changes: Any) -> GuidanceSolution:
    plan = solution.trajectory
    return replace(solution, trajectory=replace(plan, **changes)) if plan else solution


class SoundInFlight(Sound):
    """Plans again halfway, from where it is."""

    planned = False

    def update(self, problem: PoweredDescentProblem, plan: Trajectory) -> GuidanceSolution | None:
        if self.planned or problem.final_time_s > plan.duration_s / 2:
            return None
        self.planned = True
        return self.solve(problem)


# How it is made


class NoSolve:
    pass


class FailsToStart(Sound):
    def __init__(self) -> None:
        raise RuntimeError("no licence")


class TakesAnySetting(Sound):
    def __init__(self, **anything: Any):
        super().__init__()


class SeesTheSimulator(Sound):
    """Only once it is asked for a plan, so that looking at its first imports is not enough."""

    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        import talaria_basilisk  # noqa: F401

        return super().solve(problem)


# Whether it answers


class Crashes(Sound):
    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        raise RuntimeError("planted")


class Quits(Sound):
    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        os._exit(0)


class Hangs(Sound):
    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        time.sleep(3600)
        raise AssertionError


class ReturnsAnotherType(Sound):
    def solve(self, problem: PoweredDescentProblem) -> Any:
        return super().solve(problem).trajectory


class ChangesTheProblem(Sound):
    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        answer = super().solve(problem)
        object.__setattr__(problem, "final_time_s", problem.final_time_s + 1)
        return answer


# Whether its plans are what it was asked for


class Misses(Sound):
    """Its own states end on target. Its thrust does not take it there."""

    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        answer = super().solve(problem)
        if answer.trajectory is None:
            return answer
        push = answer.trajectory.thrust_accel_start * 1.01
        return altered(answer, thrust_accel_start=push, thrust_accel_end=push)


class TooMuchThrust(Sound):
    """Flies the plan of a craft with far more engine."""

    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        engine = replace(problem.capability, max_thrust_n=1e9)
        half = replace(problem, capability=engine, final_time_s=problem.final_time_s / 4)
        return super().solve(half)


class StartsAtZero(Sound):
    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        return altered(super().solve(problem), epoch_ns=0)


class ArrivesLate(Sound):
    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        return super().solve(replace(problem, final_time_s=problem.final_time_s * 1.05))


# Whether it says so when it has none


class FalselyInfeasible(Sound):
    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        return no_plan(GuidanceStatus.INFEASIBLE, "there is no way")


class GivesNoReason(Sound):
    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        return no_plan(GuidanceStatus.NUMERICAL_FAILURE, "")


class AlwaysGivesUp(Sound):
    """Honest, and of no use: nothing can be said of plans it never makes."""

    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        return no_plan(GuidanceStatus.NUMERICAL_FAILURE, "not today")


class Overclaims(Sound):
    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        return super().solve(
            replace(problem, capability=replace(problem.capability, max_thrust_n=1e9))
        )


class FalseProof(Sound):
    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        answer = super().solve(problem)
        if answer.trajectory is not None:
            return answer
        one = np.ones(1)
        proof = InfeasibilityProof(0 * one, 0 * one, one, one, (("nonnegative", 1),), one)
        return no_plan(GuidanceStatus.INFEASIBLE, "proved", proof)


# Whether it says the same twice


class Remembers(Sound):
    asked = 0

    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        self.asked += 1
        answer = super().solve(problem)
        if answer.trajectory is None:
            return answer
        # Far too little for any limit to notice.
        return altered(answer, mass_kg=answer.trajectory.mass_kg * (1 - 1e-12 * self.asked))


class DependsOnTheProcess(Sound):
    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        answer = super().solve(problem)
        if answer.trajectory is None:
            return answer
        chance = hash("Python hashes text differently in each process") % 1000
        return altered(answer, mass_kg=answer.trajectory.mass_kg * (1 - 1e-12 * chance))


# What it does in flight


class CrashesInFlight(Sound):
    def update(self, problem: PoweredDescentProblem, plan: Trajectory) -> GuidanceSolution | None:
        raise RuntimeError("planted")


class PlansInThePast(SoundInFlight):
    def update(self, problem: PoweredDescentProblem, plan: Trajectory) -> GuidanceSolution | None:
        answer = super().update(problem, plan)
        return answer and altered(answer, epoch_ns=problem.initial.time_ns - NS_PER_S)
