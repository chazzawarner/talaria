"""Fixed thrusters that are fully on or off, pointing any way: which to fire, and for how long.

For any craft steered by pulses. It is told the push and turn wanted over the next window and
answers in whole ticks. Burning the least propellant is a linear programme; this gets there by least
squares with a faint price on firing, which is quick enough to ask every window.
"""

from __future__ import annotations

from typing import Annotated, Any, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.optimize import nnls
from talaria_contracts import STANDARD_GRAVITY_M_S2

from .config import Positive, Vec3

Vector = NDArray[np.float64]
PRICE = 1e-3  # of firing, against missing what was asked. Small enough not to be noticed


class Thruster(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    position_m: Vec3  # in body axes, from the centre of mass
    exhaust: Vec3  # which way its exhaust leaves; any length


class Thrusters(BaseModel):
    """All of one kind."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    thrust_n: Positive
    isp_s: Positive
    window_ms: Annotated[int, Field(gt=0)]  # each fires at most once in this long
    tick_ms: Annotated[int, Field(gt=0)]  # and for a whole number of these: its shortest pulse
    layout: tuple[Thruster, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _whole(self) -> Self:
        if self.window_ms % self.tick_ms:
            raise ValueError("window_ms must be a whole number of ticks")
        if any(not np.any(t.exhaust) for t in self.layout):
            raise ValueError("a thruster's exhaust must point somewhere")
        wrenches = self.wrenches / self.thrust_n
        # They only push, so each way has to be tried, not each axis.
        if max(nnls(wrenches, way)[1] for way in (*np.eye(6), *-np.eye(6))) > 1e-6:
            raise ValueError("the thrusters cannot push and turn every way")
        return self

    @property
    def ticks(self) -> int:
        return self.window_ms // self.tick_ms

    @property
    def flow_kg_s(self) -> float:
        """From one that is on."""
        return self.thrust_n / (self.isp_s * STANDARD_GRAVITY_M_S2)

    @property
    def wrenches(self) -> Vector:
        """A column for each: its force, then its torque about the centre of mass, in body axes."""
        out = []
        for t in self.layout:
            push = -np.array(t.exhaust) / np.linalg.norm(t.exhaust) * self.thrust_n
            out.append(np.concatenate([push, np.cross(t.position_m, push)]))
        return np.array(out).T


class Allocator:
    def __init__(self, thrusters: Thrusters):
        self._n, self._tick_s = thrusters.ticks, thrusters.tick_ms / 1000
        self._thrust_n, self._wrenches = thrusters.thrust_n, thrusters.wrenches
        self._owed = np.zeros(self._wrenches.shape[1])
        self._weigh(self._wrenches)

    def _weigh(self, wrenches: Vector) -> None:
        # Put torques on the footing of forces, by a typical lever arm.
        arm = np.linalg.norm(wrenches[3:]) / np.linalg.norm(wrenches[:3])
        self._scale = np.array([1.0] * 3 + [1 / arm] * 3) / self._thrust_n
        self._a = np.vstack([wrenches * self._scale[:, None], np.full(wrenches.shape[1], PRICE)])

    def balance_about(self, centre_m: Vector) -> None:
        """From now on torques are about this point, on the axes that thrusters are placed in: where
        the centre of mass has moved to. What is owed from before is kept."""
        shifted = self._wrenches.copy()
        shifted[3:] -= np.cross(centre_m, self._wrenches[:3].T).T
        self._weigh(shifted)

    def seconds(self, impulse_n_s: Vector, twist_n_m_s: Vector) -> Vector:
        """How long to fire each, before rounding, and however long that is."""
        asked = np.concatenate([impulse_n_s, twist_n_m_s]) * self._scale
        times: Any = nnls(self._a, np.append(asked, 0.0))[0]
        return np.asarray(times, dtype=float)

    def ticks(self, impulse_n_s: Vector, twist_n_m_s: Vector) -> tuple[int, ...]:
        """Whole ticks for one window. What rounding leaves out is carried to the next, up to half a
        tick, so a small steady need is met by a pulse now and then."""
        wanted = self.seconds(impulse_n_s, twist_n_m_s) / self._tick_s
        if wanted.max() > self._n:
            wanted *= self._n / wanted.max()  # do less of it, but in the same direction
        wanted += self._owed
        whole = np.clip(np.round(wanted), 0, self._n)
        self._owed = np.clip(wanted - whole, -0.5, 0.5)
        return tuple(int(v) for v in whole)
