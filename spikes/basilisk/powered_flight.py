"""Spike: can the pinned Basilisk wheel represent the lander's translational plant?

Not part of the workspace. Run with:
    uv run --no-project --python 3.13 --with bsk==2.13.0 python spikes/basilisk/powered_flight.py

Constant inertial thrust, FuelTank depletion driven through fuelLeakRateInMsg, no
gravity; compared with the closed-form rocket equation. Then a Mars central-gravity
free fall from 1500 m, compared with constant 3.711 m/s^2, to size the flat-Mars error.
"""

import numpy as np
from Basilisk.architecture import messaging
from Basilisk.simulation import extForceTorque, fuelTank, spacecraft
from Basilisk.utilities import SimulationBaseClass, macros, simIncludeGravBody

G0, ISP, DRY, PROP = 9.80665, 300.0, 1000.0, 800.0
MARS_RADIUS_M = 3_396_190.0


def run(thrust_n, seconds, dt, mars=False):
    sim = SimulationBaseClass.SimBaseClass()
    proc = sim.CreateNewProcess("dyn")
    proc.addTask(sim.CreateNewTask("dynTask", macros.sec2nano(dt)))
    sc = spacecraft.Spacecraft()
    sc.ModelTag = "lander"
    sc.hub.mHub = DRY
    sc.hub.r_BcB_B = [[0.0], [0.0], [0.0]]
    sc.hub.IHubPntBc_B = [[900.0, 0, 0], [0, 900.0, 0], [0, 0, 900.0]]
    r0 = np.array([0.0, 0.0, MARS_RADIUS_M + 1500.0]) if mars else np.zeros(3)
    sc.hub.r_CN_NInit = r0
    sc.hub.v_CN_NInit = [0.0, 0.0, 0.0]

    tank = fuelTank.FuelTank()
    model = fuelTank.FuelTankModelConstantVolume()
    model.propMassInit = PROP
    model.r_TcT_TInit = [[0.0], [0.0], [0.0]]
    model.radiusTankInit = 0.5
    tank.setTankModel(model)
    tank.setR_TB_B([[0.0], [0.0], [0.0]])
    rate = messaging.MassFlowRateMsgPayload()
    rate.massFlowRate = thrust_n / (ISP * G0)
    rate_msg = messaging.MassFlowRateMsg().write(rate)
    tank.fuelLeakRateInMsg.subscribeTo(rate_msg)
    sc.addStateEffector(tank)

    force = extForceTorque.ExtForceTorque()
    force.extForce_N = [[0.0], [0.0], [thrust_n]]
    sc.addDynamicEffector(force)
    if mars:
        factory = simIncludeGravBody.gravBodyFactory()
        factory.createMars().isCentralBody = True
        factory.addBodiesTo(sc)

    sim.AddModelToTask("dynTask", tank)
    sim.AddModelToTask("dynTask", force)
    sim.AddModelToTask("dynTask", sc)
    states, fuel = sc.scStateOutMsg.recorder(), tank.fuelTankOutMsg.recorder()
    sim.AddModelToTask("dynTask", states)
    sim.AddModelToTask("dynTask", fuel)
    sim.InitializeSimulation()
    sim.ConfigureStopTime(macros.sec2nano(seconds))
    sim.ExecuteSimulation()
    return np.array(states.r_CN_N)[-1] - r0, np.array(states.v_CN_N)[-1], fuel.fuelMass[-1]


if __name__ == "__main__":
    T, tf, m0, ve = 12_000.0, 40.0, DRY + PROP, ISP * G0
    mdot = T / ve
    mf = m0 - mdot * tf
    v_exact = ve * np.log(m0 / mf)
    r_exact = ve * (tf - (mf / mdot) * np.log(m0 / mf))
    for dt in (0.5, 0.1, 0.02):
        r, v, fuel = run(T, tf, dt)
        print(
            f"dt={dt:4}: r err {r[2] - r_exact:+.3e} m  v err {v[2] - v_exact:+.3e} m/s  "
            f"fuel err {fuel - (PROP - mdot * tf):+.3e} kg"
        )
    r, v, _ = run(0.0, 25.0, 0.02, mars=True)
    print(
        f"Mars central gravity, 25 s free fall: dz={r[2]:.4f} m; "
        f"constant g: {-0.5 * 3.711 * 25**2:.4f} m"
    )
