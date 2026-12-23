from pathlib import Path

import pytest
from talaria_contracts import (
    Capability,
    FlatGravityPointMass,
    NavigationState,
    PathConstraints,
    PoweredDescentProblem,
)
from talaria_lab.config import Truth, load
from talaria_lab.experiment import make_plant

ROOT = Path(__file__).parent.parent


def descent(
    r=(300, -150, 1500),
    v=(-10, 5, -65),
    wet=1800.0,
    dry=1000.0,
    thrust=(1000.0, 22000.0),
    isp=300.0,
    tf=25.0,
    g=(0, 0, -3.711),
    **constraints,
):
    return PoweredDescentProblem(
        NavigationState(0, r, v, wet),
        (0, 0, 0),
        (0, 0, 0),
        tf,
        Capability(dry, *thrust, isp),
        FlatGravityPointMass(g),
        PathConstraints(**constraints),
    )


def blackmore(crossrange_speed=0.0, tf=78.4, dry=1505.0, isp=200.476):
    """Blackmore, Acikmese & Scharf 2010, Eq. 72-75, with the canted-engine Isp."""
    return descent(
        r=(2000, 500, 1500), v=(100, crossrange_speed, -75), wet=1905.0, dry=dry,
        thrust=(4972.0, 13260.0), isp=isp, tf=tf, g=(0, 0, -3.7114),
        glide_slope_half_angle_deg=86,
    )  # fmt: skip


def plant_for(backend, vehicle, gravity, thrust_scale=1.0):
    scenario, _ = load(ROOT / "scenarios/mars_descent.yaml")
    truth = Truth(backend=backend, gravity_m_s2=gravity, thrust_scale=thrust_scale)
    return make_plant(scenario.model_copy(update={"truth": truth}), vehicle)


@pytest.fixture
def scenario():
    return lambda name: load(ROOT / "scenarios" / f"{name}.yaml")
