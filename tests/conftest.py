from pathlib import Path
from typing import Any

import pytest
import yaml
from talaria_contracts import (
    Capability,
    FlatGravityPointMass,
    NavigationState,
    PathConstraints,
    PoweredDescentProblem,
)
from talaria_lab.config import Scenario, Truth, Vehicle
from talaria_lab.experiment import make_plant

ROOT = Path(__file__).parent.parent
CASES = ROOT / "tests" / "cases"  # small flights made for the tests; scenarios/ is for people


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items):
    """Tests that share a flight run in one worker, so that it is flown once and not in each."""
    for item in items:
        fixtures = item._fixtureinfo.name2fixturedefs.values()
        if any(f.scope == "module" for defs in fixtures for f in defs):
            item.add_marker(pytest.mark.xdist_group(item.module.__name__))


def fly_once(request, monkeypatch, flown):
    """Leaves out the second flight, at half the step, which most faults have nothing to do with.
    The first stands in for it. A test about that flight is marked `half_step`, and flights that
    tests share are flown in full."""
    if request.node.get_closest_marker("half_step"):
        return
    fly = flown.__init__

    def once(self, s, finer=1, repeat=None):
        if repeat is None:
            fly(self, s)
        else:
            self.__dict__.update(repeat.__dict__)

    monkeypatch.setattr(flown, "__init__", once)


def document(name: str, **changes: dict[str, Any]) -> dict[str, Any]:
    """A case with some of its sections updated."""
    d = yaml.safe_load((CASES / f"{name}.yaml").read_text())
    for section, values in changes.items():
        d[section] = d.get(section, {}) | values
    return d


VARIANTS = {
    "nominal": {},
    "least_fuel": {"final_time": {"search_s": [8, 25]}},
    "off_nominal": {"truth": {"gravity_m_s2": [0, 0, -3.748], "thrust_scale": 0.97}},
    "infeasible": {"final_time": {"fixed_s": 4}},
}


def descent_case(variant: str = "nominal") -> tuple[Scenario, Vehicle]:
    d = document("descent") | VARIANTS[variant]
    vehicle = yaml.safe_load((CASES / d["vehicle"]).read_text())
    return Scenario.model_validate(d), Vehicle.model_validate(vehicle)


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
    scenario, _ = descent_case()
    truth = Truth(backend=backend, gravity_m_s2=gravity, thrust_scale=thrust_scale)
    return make_plant(scenario.model_copy(update={"truth": truth}), vehicle)


@pytest.fixture
def scenario():
    return descent_case
