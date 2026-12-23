"""Truth from Basilisk's spacecraft dynamics, behind Talaria's `SimulationBackend`."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
from talaria_contracts import (
    AdvanceResult,
    CommandRejected,
    PlantEvent,
    ThrustCommand,
    TruthState,
)

from ._native import BASILISK_COMMIT, MAX_STEP_NS, Lander

__all__ = ["BasiliskPlant"]


class BasiliskPlant:
    def __init__(
        self,
        *,
        dry_mass_kg: float,
        min_thrust_n: float,
        max_thrust_n: float,
        isp_s: float,
        gravity_m_s2: Sequence[float],
        thrust_scale: float = 1.0,
    ):
        self._vehicle = dict(
            dry_mass_kg=float(dry_mass_kg),
            min_thrust_n=float(min_thrust_n),
            max_thrust_n=float(max_thrust_n),
            isp_s=float(isp_s),
        )
        self._gravity = [float(g) for g in gravity_m_s2]
        self._scale = float(thrust_scale)
        self._state: TruthState | None = None
        self._lander: Lander | None = None

    def describe(self) -> dict[str, Any]:
        return dict(
            backend="basilisk",
            commit=BASILISK_COMMIT,
            integrator="Basilisk svIntegratorRK4",
            max_step_ns=MAX_STEP_NS,
            equations=["r' = v", "v' = g + F/m", "m' = -|F_commanded| / (Isp g0)"],
            gravity_m_s2=self._gravity,
            thrust_scale=self._scale,
            assumptions=[
                "point mass: a rigid body that is never turned; no slosh",
                "flat, non-rotating ground; constant gravity; no atmosphere",
                "thrust takes any direction and any allowed magnitude instantly",
                "ground contact ends the run; touchdown forces are not modelled",
            ],
        )

    def reset(self, state: TruthState) -> None:
        self._lander = Lander(
            **self._vehicle,
            thrust_scale=self._scale,
            gravity_m_s2=self._gravity,
            time_ns=state.time_ns,
            position_m=state.position_m.tolist(),
            velocity_m_s=state.velocity_m_s.tolist(),
            mass_kg=float(state.mass_kg),
        )
        self._state = state

    def advance(self, command: ThrustCommand, until_ns: int) -> AdvanceResult:
        if self._state is None or self._lander is None:
            raise RuntimeError("reset() the plant before advancing it")
        now = self._state.time_ns
        if until_ns <= now:
            raise ValueError("until_ns must be in the future")
        if command.valid_from_ns > now or until_ns > command.expires_ns:
            raise CommandRejected(
                f"command valid over [{command.valid_from_ns}, {command.expires_ns}) ns cannot "
                f"cover [{now}, {until_ns}) ns"
            )
        time_ns, r, v, mass, applied, saturated, event = self._lander.advance(
            command.force_n.tolist(), until_ns
        )
        self._state = TruthState(time_ns, np.array(r), np.array(v), mass, self._state.frame)
        return AdvanceResult(self._state, np.array(applied), saturated, PlantEvent(event))
