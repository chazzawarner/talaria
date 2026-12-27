"""Truth from Basilisk's spacecraft dynamics, behind Talaria's `SimulationBackend`."""

from __future__ import annotations

import ctypes
import importlib.util
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
from talaria_contracts import (
    AdvanceResult,
    CommandRejected,
    PlantEvent,
    RigidTruth,
    ThrustCommand,
    TruthState,
)


def _load_mujoco() -> None:
    """The extension needs MuJoCo's library in memory first: it cannot find it for itself."""
    found = importlib.util.find_spec("mujoco")
    if found is None or not found.submodule_search_locations:
        raise ImportError("talaria_basilisk needs the mujoco package")
    folder = Path(found.submodule_search_locations[0])
    ctypes.CDLL(str(next(folder.glob("libmujoco.*3.17.0*"))), mode=ctypes.RTLD_GLOBAL)


_load_mujoco()

from ._native import (  # noqa: E402
    BASILISK_COMMIT,
    MAX_STEP_NS,
    Body,
    Craft,
    Lander,
    Rope,
    Scene,
    Totals,
)

__all__ = ["BASILISK_COMMIT", "BasiliskPlant", "Body", "RigidCraft", "Rope", "Scene", "Totals"]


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


class RigidCraft:
    """One spacecraft that turns, in uniform gravity or around a planet at the origin.

    Its inertia stays constant as propellant burns. It has no engine of its own: the caller says
    what pushes it, and how fast propellant leaves.
    """

    def __init__(
        self,
        start: RigidTruth,
        *,
        dry_mass_kg: float,
        inertia_kg_m2: Sequence[float],
        gravity_m_s2: Sequence[float] | None = None,
        planet_mu_m3_s2: float | None = None,
    ):
        w, *v = start.quaternion.tolist()
        if w < 0:  # the same attitude, without the singularity at a full turn
            w, v = -w, [-x for x in v]
        self.state = start
        self._craft = Craft(
            dry_mass_kg=dry_mass_kg,
            inertia_kg_m2=[float(x) for x in inertia_kg_m2],
            gravity_m_s2=None if gravity_m_s2 is None else [float(x) for x in gravity_m_s2],
            planet_mu_m3_s2=planet_mu_m3_s2,
            time_ns=start.time_ns,
            position_m=start.position_m.tolist(),
            velocity_m_s=start.velocity_m_s.tolist(),
            mass_kg=start.mass_kg,
            sigma=[x / (1 + w) for x in v],
            omega_rad_s=start.omega_rad_s.tolist(),
        )

    def step(
        self,
        until_ns: int,
        force_body_n: Sequence[float] = (0.0, 0.0, 0.0),
        torque_body_n_m: Sequence[float] = (0.0, 0.0, 0.0),
        flow_kg_s: float = 0.0,
    ) -> RigidTruth:
        """One fourth-order Runge-Kutta step under a steady push."""
        time_ns, r, v, mass, sigma, omega = self._craft.step(
            [float(x) for x in force_body_n],
            [float(x) for x in torque_body_n_m],
            flow_kg_s,
            until_ns,
        )
        s = np.array(sigma)
        q = np.array([1 - s @ s, *(2 * s)]) / (1 + s @ s)
        self.state = RigidTruth(
            time_ns, np.array(r), np.array(v), q, np.array(omega), mass, self.state.frame
        )
        return self.state
