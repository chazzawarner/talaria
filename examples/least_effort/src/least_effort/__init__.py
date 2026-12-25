"""Example guidance: the gentlest acceleration that arrives on time, held steady over each segment.

It knows nothing of the engine's limits or the glide slope. Talaria checks every plan before
flying it, so a plan that breaks one is refused and reported, not flown.
"""

import time

import numpy as np
from talaria_contracts import (
    GuidanceSolution,
    GuidanceStatus,
    PoweredDescentProblem,
    SolverDiagnostics,
    Trajectory,
)


class LeastEffort:
    def __init__(self, segments: int = 50):  # `guidance.config` in a scenario fills these in
        self.segments = segments

    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        started = time.perf_counter()
        start, gravity = problem.initial, problem.prediction.gravity_m_s2
        t = np.linspace(0, problem.final_time_s, self.segments + 1)
        h = t[1]

        # What one m/s² during each segment adds to the final velocity, and to the final position.
        effect = np.stack([np.full(self.segments, h), h * (t[-1] - t[:-1] - h / 2)])
        needed = np.stack(
            [
                problem.target_velocity_m_s - start.velocity_m_s,
                problem.target_position_m - start.position_m - start.velocity_m_s * t[-1],
            ]
        )
        # Of the many accelerations that arrive, this returns the smallest.
        acceleration = np.linalg.lstsq(effect, needed)[0]

        origin = np.zeros((1, 3))
        velocity = start.velocity_m_s + np.vstack([origin, np.cumsum(h * acceleration, axis=0)])
        step = h * (velocity[:-1] + velocity[1:]) / 2
        position = start.position_m + np.vstack([origin, np.cumsum(step, axis=0)])
        thrust = acceleration - gravity
        delta_v = np.append(0, np.cumsum(h * np.linalg.norm(thrust, axis=1)))
        mass = start.mass_kg * np.exp(-delta_v * problem.capability.mass_flow_per_newton)

        trajectory = Trajectory(
            epoch_ns=start.time_ns,
            time_s=t,
            position_m=position,
            velocity_m_s=velocity,
            mass_kg=mass,
            thrust_accel_start=thrust,  # the same at both ends of a segment: held steady
            thrust_accel_end=thrust,
            gravity_m_s2=gravity,
        )
        diagnostics = SolverDiagnostics("numpy", solve_time_s=time.perf_counter() - started)
        return GuidanceSolution(GuidanceStatus.SOLVED, diagnostics, trajectory)
