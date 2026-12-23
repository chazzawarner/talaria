"""Spike: Basilisk as a stepped truth backend, behind the SimulationBackend contract.

    uv run --with bsk==2.13.0 python spikes/basilisk/step_through.py

Flat gravity comes from one very distant point mass, so Basilisk's own gravity model is used
and the result is comparable with the analytic plant. Not production code: it needs control
ticks on a fixed grid, and it handles neither propellant exhaustion nor a partial last tick.
"""

from __future__ import annotations

import numpy as np
from Basilisk.architecture import messaging
from Basilisk.simulation import extForceTorque, fuelTank, gravityEffector, spacecraft
from Basilisk.utilities import SimulationBaseClass
from talaria_contracts import (
    STANDARD_GRAVITY_M_S2,
    AdvanceResult,
    CommandRejected,
    PlantEvent,
    ThrustCommand,
    TruthState,
)

PLANET_DISTANCE_M = 1e14


def column(v):
    return [[float(x)] for x in v]


class BasiliskPlant:
    def __init__(self, vehicle, gravity_m_s2, thrust_scale=1.0, tick_ns=20_000_000):
        self._vehicle, self._scale, self._tick = vehicle, thrust_scale, tick_ns
        self._gravity = np.array(gravity_m_s2, dtype=float)

    def describe(self):
        return dict(backend="basilisk", version="2.13.0", integrator="RK4", tick_ns=self._tick)

    def reset(self, state: TruthState) -> None:
        self._state = state
        self._sim = sim = SimulationBaseClass.SimBaseClass()
        sim.CreateNewProcess("dynamics").addTask(sim.CreateNewTask("dynamics", self._tick))
        self._craft = craft = spacecraft.Spacecraft()
        craft.hub.mHub = self._vehicle.dry_mass_kg
        craft.hub.r_BcB_B = column([0, 0, 0])
        craft.hub.IHubPntBc_B = np.diag([900.0, 900.0, 900.0]).tolist()
        craft.hub.r_CN_NInit = column(state.position_m)
        craft.hub.v_CN_NInit = column(state.velocity_m_s)

        self._tank = tank = fuelTank.FuelTank()
        self._tank_model = model = fuelTank.FuelTankModelConstantVolume()
        model.propMassInit = state.mass_kg - self._vehicle.dry_mass_kg
        model.r_TcT_TInit = column([0, 0, 0])
        model.radiusTankInit = 0.5
        tank.setTankModel(model)
        tank.setR_TB_B(column([0, 0, 0]))
        tank.setNameOfMassState("propellant")
        self._flow = messaging.MassFlowRateMsg()
        tank.fuelLeakRateInMsg.subscribeTo(self._flow)
        craft.addStateEffector(tank)

        self._force = extForceTorque.ExtForceTorque()
        craft.addDynamicEffector(self._force)

        g = np.linalg.norm(self._gravity)
        self._planet = planet = gravityEffector.GravBodyData()
        planet.planetName = "flat"
        planet.mu = float(g * PLANET_DISTANCE_M**2)
        planet.radEquator = 1.0
        where = messaging.SpicePlanetStateMsgPayload()
        where.PositionVector = (self._gravity / g * PLANET_DISTANCE_M).tolist()
        where.J20002Pfix = np.eye(3).tolist()
        self._planet_msg = messaging.SpicePlanetStateMsg().write(where)
        planet.planetBodyInMsg.subscribeTo(self._planet_msg)
        craft.gravField.gravBodies = spacecraft.GravBodyVector([planet])

        for module in (self._force, tank, craft):
            sim.AddModelToTask("dynamics", module)
        self._write_flow(0.0)
        sim.InitializeSimulation()
        sim.ConfigureStopTime(0)
        sim.ExecuteSimulation()

    def _write_flow(self, kg_s: float) -> None:
        payload = messaging.MassFlowRateMsgPayload()
        payload.massFlowRate = float(kg_s)
        self._flow.write(payload, self._sim.TotalSim.CurrentNanos)

    def _state_vector(self, name: str) -> np.ndarray:
        return np.array(self._craft.dynManager.getStateObject(name).getState()).ravel()

    def advance(self, command: ThrustCommand, until_ns: int) -> AdvanceResult:
        start = self._state
        if not (command.valid_from_ns <= start.time_ns and until_ns <= command.expires_ns):
            raise CommandRejected("command does not cover the step")
        if until_ns - start.time_ns != self._tick:
            raise ValueError("this spike only takes whole ticks")
        engine = self._vehicle.engine
        magnitude = float(np.linalg.norm(command.force_n))
        clipped = float(np.clip(magnitude, engine.min_thrust_n, engine.max_thrust_n))
        clipped = clipped if magnitude > 0 else 0.0
        force = command.force_n / (magnitude or 1.0) * clipped * self._scale

        self._force.extForce_N = column(force)
        self._write_flow(clipped / (engine.isp_s * STANDARD_GRAVITY_M_S2))
        self._sim.ConfigureStopTime(until_ns)
        self._sim.ExecuteSimulation()

        r = self._state_vector(self._craft.hub.nameOfHubPosition)
        v = self._state_vector(self._craft.hub.nameOfHubVelocity)
        # Read the integrated state itself: the fuel message lags it by one tick.
        mass = self._vehicle.dry_mass_kg + self._state_vector("propellant")[0]
        event, end_ns = PlantEvent.NONE, until_ns
        if r[2] < 0:  # Basilisk stepped through the ground; go back to the crossing
            a = (v[2] - start.velocity_m_s[2]) / (self._tick * 1e-9)
            root = (-v[2] - np.sqrt(max(v[2] ** 2 - 2 * a * r[2], 0.0))) / a if a else 0.0
            back = root if -self._tick * 1e-9 <= root <= 0 else -r[2] / v[2]
            r, v = r + v * back, v + a * back * np.array([0, 0, 1.0])
            event, end_ns = PlantEvent.GROUND_CONTACT, until_ns + round(back * 1e9)
        self._state = TruthState(end_ns, r, v, float(mass))
        return AdvanceResult(self._state, force, clipped != magnitude, event)
