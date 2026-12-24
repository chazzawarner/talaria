"""Truth: a point mass in physical variables (r, v, m), integrated adaptively.

Shares no code with guidance. The plant, not the controller, has the last word on what the
engine can do: it clips thrust magnitude, applies thrust-scale error and stops the engine
when propellant runs out.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.integrate import solve_ivp
from talaria_contracts import (
    NS_PER_S,
    STANDARD_GRAVITY_M_S2,
    AdvanceResult,
    CommandRejected,
    PlantEvent,
    ThrustCommand,
    TruthState,
)

from .config import Vehicle

RTOL, ATOL = 1e-10, 1e-10


def derivative(
    state: NDArray[np.float64],
    force: NDArray[np.float64],
    gravity: NDArray[np.float64],
    isp_s: float,
) -> NDArray[np.float64]:
    """state = [x y z vx vy vz m]; force in newtons."""
    m_dot = -np.linalg.norm(force) / (isp_s * STANDARD_GRAVITY_M_S2)
    return np.concatenate([state[3:6], gravity + force / state[6], [m_dot]])


class PointMassPlant:
    def __init__(
        self, vehicle: Vehicle, gravity_m_s2: tuple[float, float, float], thrust_scale: float = 1.0
    ):
        self._vehicle, self._scale = vehicle, thrust_scale
        self._gravity = np.array(gravity_m_s2, dtype=float)
        self._state: TruthState | None = None

    def describe(self) -> dict[str, Any]:
        return dict(
            backend="analytic_point_mass",
            integrator="scipy DOP853",
            rtol=RTOL,
            atol=ATOL,
            equations=["r' = v", "v' = g + F/m", "m' = -|F_commanded| / (Isp g0)"],
            gravity_m_s2=self._gravity.tolist(),
            thrust_scale=self._scale,
            assumptions=[
                "point mass: no attitude, no rotation, no slosh",
                "flat, non-rotating ground; constant gravity; no atmosphere",
                "thrust takes any direction and any allowed magnitude instantly",
                "ground contact ends the run; touchdown forces are not modelled",
            ],
        )

    def reset(self, state: TruthState) -> None:
        self._state = state

    def _achievable(self, command: NDArray[np.float64], mass: float) -> NDArray[np.float64]:
        magnitude = float(np.linalg.norm(command))
        if magnitude == 0 or mass <= self._vehicle.dry_mass_kg:
            return np.zeros(3)
        if magnitude < 1e-100:  # its squares have run out of digits
            command = command / np.abs(command).max()
            magnitude = float(np.linalg.norm(command))
            return np.asarray(command / magnitude * self._vehicle.engine.min_thrust_n)
        engine = self._vehicle.engine
        allowed = float(np.clip(magnitude, engine.min_thrust_n, engine.max_thrust_n))
        return command / magnitude * allowed

    def advance(self, command: ThrustCommand, until_ns: int) -> AdvanceResult:
        if self._state is None:
            raise RuntimeError("reset() the plant before advancing it")
        start = self._state
        if until_ns <= start.time_ns:
            raise ValueError("until_ns must be in the future")
        if not (command.valid_from_ns <= start.time_ns and until_ns <= command.expires_ns):
            raise CommandRejected(
                f"command valid over [{command.valid_from_ns}, {command.expires_ns}) ns cannot "
                f"cover [{start.time_ns}, {until_ns}) ns"
            )
        clipped = self._achievable(command.force_n, start.mass_kg)
        force = clipped * self._scale
        isp = self._vehicle.engine.isp_s * self._scale  # flow follows the command, thrust does not

        def ground(_t: float, y: NDArray[np.float64]) -> float:
            return float(y[2])

        def empty(_t: float, y: NDArray[np.float64]) -> float:
            return float(y[6] - self._vehicle.dry_mass_kg)

        ground.terminal, ground.direction = True, -1  # type: ignore[attr-defined]
        empty.terminal, empty.direction = True, -1  # type: ignore[attr-defined]
        y0 = np.concatenate([start.position_m, start.velocity_m_s, [start.mass_kg]])
        result = solve_ivp(
            lambda _t, y: derivative(y, force, self._gravity, isp),
            (0.0, (until_ns - start.time_ns) / NS_PER_S),
            y0,
            method="DOP853",
            rtol=RTOL,
            atol=ATOL,
            # With the engine off nothing can run out, and a dry vehicle must still fall.
            events=(ground, empty) if force.any() else (ground,),
        )
        if not result.success:
            raise RuntimeError(f"plant integration failed: {result.message}")
        event, end_ns = PlantEvent.NONE, until_ns
        if result.status == 1:
            hit_ground = len(result.t_events[0]) > 0
            event = PlantEvent.GROUND_CONTACT if hit_ground else PlantEvent.PROPELLANT_EXHAUSTED
            end_ns = start.time_ns + round(float(result.t[-1]) * NS_PER_S)
        y = result.y[:, -1]
        self._state = TruthState(end_ns, y[:3], y[3:6], float(y[6]), start.frame)
        saturated = not np.allclose(clipped, command.force_n, rtol=1e-9, atol=1e-6)
        return AdvanceResult(self._state, force, saturated, event)
