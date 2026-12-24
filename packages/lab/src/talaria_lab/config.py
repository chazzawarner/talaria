"""Declarative vehicle and scenario files, and their projection onto the contracts."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal, Self

import numpy as np
import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator
from talaria_contracts import (
    MARS_LOCAL_ENU,
    Capability,
    FlatGravityPointMass,
    NavigationState,
    PathConstraints,
    PoweredDescentProblem,
    TruthState,
)

from .sources import Sourced, absent

Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]
NonNegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Finite = Annotated[float, Field(allow_inf_nan=False)]
Vec3 = tuple[Finite, Finite, Finite]


def _downward(g: Vec3) -> Vec3:
    if g[2] >= 0:
        raise ValueError("gravity must point down (-z)")
    return g


Gravity = Annotated[Vec3, AfterValidator(_downward)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Engine(_Model):
    """One engine producing thrust in any direction instantly. Not a real engine."""

    type: Literal["ideal_thrust_vector"]
    min_thrust_n: NonNegative  # it cannot burn below this, or be turned off
    max_thrust_n: Positive
    isp_s: Positive  # specific impulse

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.min_thrust_n >= self.max_thrust_n:
            raise ValueError("min_thrust_n must be below max_thrust_n")
        return self


class Visual(_Model):
    """Drawing hints. Nothing in the dynamics reads these."""

    body_radius_m: Positive = 1.5
    body_height_m: Positive = 2.0


class Vehicle(_Model, Sourced):
    schema_: Literal["talaria.vehicle/1"] = Field(alias="schema")
    id: str  # a name for it
    fidelity: Literal["point_mass"]  # only its mass and engine matter: it has no attitude
    dry_mass_kg: Positive
    initial_propellant_kg: Positive  # on board at the start
    engine: Engine
    visual: Visual = Visual()

    @property
    def wet_mass_kg(self) -> float:
        return self.dry_mass_kg + self.initial_propellant_kg


class Kinematics(_Model):
    position_m: Vec3
    velocity_m_s: Vec3


class Constraints(_Model):
    # stay inside a cone above the target, this far from vertical
    glide_slope_half_angle_deg: Annotated[float, Field(gt=0, lt=90)] | None = None
    max_speed_m_s: Positive | None = None  # in any direction
    # of the thrust, from straight up
    max_tilt_deg: Annotated[float, Field(gt=0, le=180)] | None = None


class FixedTime(_Model):
    fixed_s: Positive  # arrive exactly this long after the start


class SearchTime(_Model):
    # look between these for the time that needs least propellant
    search_s: tuple[Positive, Positive]

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.search_s[0] >= self.search_s[1]:
            raise ValueError("search_s must be [low, high] with low < high")
        return self


class Guidance(_Model):
    algorithm: str  # the name of an installed guidance algorithm
    config: dict[str, Any] = {}  # options for that algorithm, by name
    gravity_m_s2: Gravity  # what the prediction model believes, not what the plant does
    # Share of the engine's thrust range kept back from guidance at each end, for tracking.
    thrust_reserve_fraction: Annotated[float, Field(ge=0, lt=0.5)] = 0.0


class Control(_Model):
    period_ms: Annotated[int, Field(gt=0)] = 20  # time between commands
    # How hard tracking corrects; 0 disables feedback. Sized for ideal navigation and instant
    # thrust steering; attitude lag would forbid it.
    bandwidth_rad_s: NonNegative = 1.5


class Truth(_Model):
    # Which simulation flies it. `analytic` is our own small plant, kept to cross-check Basilisk.
    backend: Literal["basilisk", "analytic"] = "basilisk"
    gravity_m_s2: Gravity  # what really pulls; make it differ from guidance's to test robustness
    thrust_scale: Positive = 1.0  # what the engine really gives, as a share of what is asked


class Gates(_Model):
    terminal_position_m: Positive = 1.0  # largest miss that still passes
    terminal_speed_m_s: Positive = 0.5  # largest error in final velocity that still passes


class Spread(_Model):
    """One standard deviation along each axis, with a normal distribution."""

    position_m: NonNegative = 0.0
    velocity_m_s: NonNegative = 0.0


class Navigation(_Model):
    """How far flight software is from the truth. Left out, it knows the truth exactly."""

    seed: Annotated[int, Field(ge=0)] = 0  # the same seed gives the same errors
    noise: Spread = Spread()  # drawn afresh for every reading
    bias: Spread = Spread()  # drawn once, and kept for the whole flight


class Replanning(_Model):
    """Plan again in flight, from wherever navigation says the lander is."""

    every_s: Positive  # time between requests; a whole number of control periods
    # The new plan starts this long after it is asked for. A later answer is thrown away.
    lead_s: Positive = 0.5
    # How long the solver is taken to need. Stated, not measured, so that a run repeats.
    solve_s: NonNegative = 0.2
    min_to_go_s: Positive = 5.0  # ask for no new plan closer to the end than this


class FinalDescent(_Model):
    """Plan to a point above the target, then come straight down until the ground is met."""

    height_m: Positive  # of that point above the target
    speed_m_s: Positive  # downwards, from there to the ground


class Scenario(_Model, Sourced):
    schema_: Literal["talaria.scenario/1"] = Field(alias="schema")
    name: str = Field(pattern=r"^[a-z0-9_]+$")
    description: str = ""
    frame: Literal["mars_local_enu"]
    vehicle: str = Field(description="Path relative to the scenario file")
    initial: Kinematics  # where it starts, in the scenario's frame
    target: Kinematics  # where it should arrive, and how fast; usually zero
    constraints: Constraints = Constraints()  # limits on the path; one left out does not apply
    final_time: FixedTime | SearchTime  # one of the two
    guidance: Guidance  # who plans, and what they believe
    control: Control = Control()  # how the plan is followed
    truth: Truth  # what guidance is not told
    gates: Gates = Gates()  # what counts as success
    navigation: Navigation | None = Field(default=None, exclude_if=absent)
    replanning: Replanning | None = Field(default=None, exclude_if=absent)
    final_descent: FinalDescent | None = Field(default=None, exclude_if=absent)

    @model_validator(mode="after")
    def _answered_in_ticks(self) -> Self:
        if self.replanning:
            period = self.control.period_ms * 1_000_000
            for name in ("every_s", "lead_s"):
                if round(getattr(self.replanning, name) * 1e9) % period:
                    raise ValueError(f"replanning.{name} must be a whole number of control periods")
        return self


def load_yaml(path: Path) -> Any:
    with path.open() as stream:
        return yaml.safe_load(stream)


def load(path: Path) -> tuple[Scenario, Vehicle]:
    scenario = Scenario.model_validate(load_yaml(path))
    return scenario, Vehicle.model_validate(load_yaml(path.parent / scenario.vehicle))


def initial_truth(scenario: Scenario, vehicle: Vehicle) -> TruthState:
    return TruthState(
        0,
        np.array(scenario.initial.position_m),
        np.array(scenario.initial.velocity_m_s),
        vehicle.wet_mass_kg,
        MARS_LOCAL_ENU,
    )


def capability(vehicle: Vehicle, reserve_fraction: float) -> Capability:
    engine = vehicle.engine
    reserve = reserve_fraction * (engine.max_thrust_n - engine.min_thrust_n)
    return Capability(
        vehicle.dry_mass_kg,
        engine.min_thrust_n + reserve,
        engine.max_thrust_n - reserve,
        engine.isp_s,
    )


def descent_problem(
    scenario: Scenario, vehicle: Vehicle, navigation: NavigationState, final_time_s: float
) -> PoweredDescentProblem:
    position, velocity = scenario.target.position_m, scenario.target.velocity_m_s
    if last := scenario.final_descent:
        position = (*position[:2], position[2] + last.height_m)
        velocity = (0.0, 0.0, -last.speed_m_s)
    return PoweredDescentProblem(
        initial=navigation,
        target_position_m=np.array(position),
        target_velocity_m_s=np.array(velocity),
        final_time_s=final_time_s,
        capability=capability(vehicle, scenario.guidance.thrust_reserve_fraction),
        prediction=FlatGravityPointMass(np.array(scenario.guidance.gravity_m_s2)),
        constraints=PathConstraints(**scenario.constraints.model_dump()),
    )
