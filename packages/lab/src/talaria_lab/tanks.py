"""Craft with liquid in two tanks, one above the other: what they weigh and where, and flight
software for two of them joined side by side while propellant moves from one to the other.

Stations are heights along a craft's long axis, which is z, out of its nose. Each craft's body axes
start at the centre of mass of its structure, a fixed point, and x is the side that docks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.spatial.transform import Rotation
from talaria_contracts import NS_PER_S, RigidNavigation

from .config import NonNegative, Positive
from .control import lvlh
from .thrusters import Allocator, Thrusters

Vector = NDArray[np.float64]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Tank(_Model):
    """An upright cylinder with flat ends."""

    bottom_m: NonNegative  # stations
    top_m: Positive
    radius_m: Positive
    density_kg_m3: Positive

    @model_validator(mode="after")
    def _upright(self) -> Self:
        if self.top_m <= self.bottom_m:
            raise ValueError("top_m must be above bottom_m")
        return self

    @property
    def kg_per_m(self) -> float:
        return self.density_kg_m3 * np.pi * self.radius_m**2

    @property
    def holds_kg(self) -> float:
        return self.kg_per_m * (self.top_m - self.bottom_m)

    def turning(self, mass_kg: float) -> Vector:
        """Moments of inertia of a layer of that mass about its own middle, as if it were solid."""
        r, depth = self.radius_m, mass_kg / self.kg_per_m
        across = mass_kg * (3 * r**2 + depth**2) / 12
        return np.array([across, across, mass_kg * r**2 / 2])


class Tanker(_Model):
    """Everything but the liquid is one solid body."""

    dry_mass_kg: Positive
    inertia_kg_m2: tuple[Positive, Positive, Positive]  # dry, about the centre of mass
    centre_of_mass_m: Positive  # dry: its station
    oxygen: Tank
    methane: Tank
    mixture_ratio: Positive  # oxygen to methane, by mass
    thrusters: Thrusters  # which burn from the same tanks, in the same mixture

    def holds(self, propellant_kg: float) -> bool:
        shares = zip(self.tanks, self.split(propellant_kg), strict=True)
        return all(0 < kg < tank.holds_kg for tank, kg in shares)

    @property
    def tanks(self) -> tuple[Tank, Tank]:
        return self.oxygen, self.methane

    def split(self, propellant_kg: float) -> tuple[float, float]:
        methane = propellant_kg / (1 + self.mixture_ratio)
        return propellant_kg - methane, methane

    def settled(self, propellant_kg: float) -> tuple[float, Vector, Vector]:
        """Mass, centre of mass in body axes, and inertia about it, with the liquid lying at the
        bottom of its tanks."""
        parts = [(self.dry_mass_kg, 0.0, np.array(self.inertia_kg_m2))]
        for tank, kg in zip(self.tanks, self.split(propellant_kg), strict=True):
            middle = tank.bottom_m + kg / tank.kg_per_m / 2 - self.centre_of_mass_m
            parts.append((kg, middle, tank.turning(kg)))
        return joined([(m, np.array([0.0, 0.0, z]), np.diag(own)) for m, z, own in parts])


def joined(parts: list[tuple[float, Vector, Vector]]) -> tuple[float, Vector, Vector]:
    """Mass, centre of mass and inertia about it of solid parts, each given the same way."""
    mass = sum(m for m, _, _ in parts)
    centre = sum((m * r for m, r, _ in parts), np.zeros(3)) / mass
    inertia = np.zeros((3, 3))
    for m, r, own in parts:
        d = r - centre
        inertia += own + m * (d @ d * np.eye(3) - np.outer(d, d))
    return mass, centre, inertia


class StackFlight(_Model):
    """What the two do once joined, one after another."""

    rest_s: Positive  # hold still
    settling_m_s2: NonNegative  # then push along the long axis, so that liquid lies at the bottom
    settle_s: Positive  # for this long before the valves open
    moved_kg: Positive
    flow_kg_s: Positive  # both propellants together
    ramp_s: Annotated[float, Field(gt=0, multiple_of=0.5)]  # for a valve to open or to close
    after_s: Positive  # hold still again
    bandwidth_rad_s: Positive

    @model_validator(mode="after")
    def _valves_have_time(self) -> Self:
        if self.open_s <= self.ramp_s:
            raise ValueError("moved_kg would have gone before the valves were open")
        return self

    @property
    def open_s(self) -> float:
        """From the order to open the valves to the order to close them."""
        return self.moved_kg / self.flow_kg_s


STAGES = ("resting", "settling", "transferring", "finishing")


@dataclass(frozen=True)
class StackOrders:
    chaser: tuple[int, ...]  # ticks for each thruster
    target: tuple[int, ...]
    valves_open: bool


class StackPilot:
    """Flies two joined craft as one, one call per window.

    It holds the attitude they should have among the target's LVLH axes, and pushes along their long
    axes while propellant settles and flows. The centre of mass moves as they do this. It works out
    where that is from what each craft weighs, taking the liquid to lie at the bottom of its tanks,
    and shares the push among both craft's thrusters so that it goes through there.
    """

    def __init__(
        self,
        config: StackFlight,
        chaser: Tanker,
        target: Tanker,
        attitude: Rotation,
        joined_s: float,
    ):
        """`attitude` is the target's, from body to LVLH axes. The chaser faces it."""
        self._config, self._crafts, self._attitude = config, (chaser, target), attitude
        c = config
        ends = (c.rest_s, c.settle_s, c.open_s + c.ramp_s)
        self.starts = dict(zip(STAGES, joined_s + np.cumsum([0.0, *ends]), strict=True))
        self.ends_s = float(self.starts["finishing"]) + c.after_s
        self._shut_s = float(self.starts["transferring"]) + c.open_s
        self._window_s = chaser.thrusters.window_ms / 1000
        self._allocator: Allocator | None = None

    def stage(self, t: float) -> int:
        return sum(t >= at - 1e-6 for at in self.starts.values()) - 1

    def balance(self, own: RigidNavigation, other: RigidNavigation) -> tuple[float, Vector, Vector]:
        """The pair's mass, centre of mass and inertia, in the chaser's axes."""
        parts = []
        back = _attitude(own).inv()
        for craft, seen in zip(self._crafts, (own, other), strict=True):
            mass, centre, inertia = craft.settled(seen.mass_kg - craft.dry_mass_kg)
            turn = back * _attitude(seen)
            at = back.apply(seen.position_m - own.position_m) + turn.apply(centre)
            m = turn.as_matrix()
            parts.append((mass, at, m @ inertia @ m.T))
        return joined(parts)

    def command(self, own: RigidNavigation, other: RigidNavigation) -> StackOrders:
        """`own` is the chaser."""
        t, c = own.time_ns / NS_PER_S, self._config
        body = _attitude(own)
        if self._allocator is None:
            self._allocator = Allocator(self._together(own, other))
        mass, centre, inertia = self.balance(own, other)
        self._allocator.balance_about(centre)

        axes, turning = lvlh(other.position_m, other.velocity_m_s)
        facing = Rotation.from_matrix(axes.T) * self._attitude * FACING
        error, spin = (body.inv() * facing).as_rotvec(), own.omega_rad_s
        w = c.bandwidth_rad_s
        angular = w**2 * error + 2 * w * (body.inv().apply(turning) - spin)
        torque = inertia @ angular + np.cross(spin, inertia @ spin)
        pushing = STAGES[self.stage(t)] in ("settling", "transferring")
        force = np.array([0.0, 0.0, mass * c.settling_m_s2 if pushing else 0.0])
        ticks = self._allocator.ticks(self._window_s * force, self._window_s * torque)
        n = len(self._crafts[0].thrusters.layout)
        opened = self.starts["transferring"] - 1e-6 <= t < self._shut_s - 1e-6
        return StackOrders(ticks[:n], ticks[n:], bool(opened))

    def _together(self, own: RigidNavigation, other: RigidNavigation) -> Thrusters:
        """Both craft's thrusters, as one set on the chaser."""
        back = _attitude(own).inv()
        turn, at = back * _attitude(other), back.apply(other.position_m - own.position_m)
        mine, theirs = (c.thrusters for c in self._crafts)
        moved: list[dict[str, Any]] = [
            dict(
                position_m=tuple(at + turn.apply(t.position_m)),
                exhaust=tuple(turn.apply(t.exhaust)),
            )
            for t in theirs.layout
        ]
        layout = [t.model_dump() for t in mine.layout] + moved
        return Thrusters.model_validate(mine.model_dump() | dict(layout=layout))


FACING = Rotation.from_euler("z", 180, degrees=True)  # docked: side to side, noses the same way


def _attitude(state: RigidNavigation) -> Rotation:
    return Rotation.from_quat(state.quaternion, scalar_first=True)
