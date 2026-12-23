// C interface over the few Basilisk classes a point-mass lander needs. No exception crosses it.
// Creating and freeing touch Basilisk's global counters, so the caller must not overlap them.
#include "simulation/dynamics/FuelTank/fuelTank.h"
#include "simulation/dynamics/extForceTorque/extForceTorque.h"
#include "simulation/dynamics/spacecraft/spacecraft.h"

namespace {
// Basilisk has no uniform gravity, so it comes from a planet. At this distance the lander's own
// position is lost to rounding when the two are subtracted, which makes gravity exactly uniform.
constexpr double PLANET_DISTANCE_M = 1e30;

struct Lander {
    // Declared before the spacecraft, which holds pointers to all of these.
    std::shared_ptr<GravBodyData> planet = std::make_shared<GravBodyData>();
    Message<SpicePlanetStateMsgPayload> planetState;
    Message<MassFlowRateMsgPayload> flow;
    FuelTank tank;
    std::shared_ptr<FuelTankModelConstantVolume> model = std::make_shared<FuelTankModelConstantVolume>();
    ExtForceTorque force;
    Spacecraft craft;
    double dryMass = 0;

    void setFlow(double kgPerS, uint64_t now) {
        MassFlowRateMsgPayload p{};
        p.massFlowRate = kgPerS;
        flow.write(&p, 1, now);
    }
    void read(double out[7]) {
        auto& states = craft.dynManager;
        const Eigen::MatrixXd r = states.getStateObject(craft.hub.nameOfHubPosition)->getState();
        const Eigen::MatrixXd v = states.getStateObject(craft.hub.nameOfHubVelocity)->getState();
        for (int i = 0; i < 3; ++i) { out[i] = r(i, 0); out[3 + i] = v(i, 0); }
        out[6] = dryMass + states.getStateObject("propellant")->getState()(0, 0);
    }
};
}  // namespace

extern "C" {
void* lander_new(double dry, double propellant, const double r[3], const double v[3], const double g[3]) {
    try {
        auto* l = new Lander;
        l->dryMass = dry;
        auto& c = l->craft;
        c.hub.mHub = dry;
        c.hub.r_BcB_B.setZero();
        c.hub.IHubPntBc_B = 900.0 * Eigen::Matrix3d::Identity();
        c.hub.r_CN_NInit = Eigen::Vector3d(r[0], r[1], r[2]);
        c.hub.v_CN_NInit = Eigen::Vector3d(v[0], v[1], v[2]);

        l->model->propMassInit = propellant;
        l->model->r_TcT_TInit.setZero();
        l->model->radiusTankInit = 0.5;
        l->tank.setTankModel(l->model);
        l->tank.setR_TB_B(Eigen::Vector3d::Zero());
        l->tank.setNameOfMassState("propellant");
        l->tank.fuelLeakRateInMsg.subscribeTo(&l->flow);
        c.addStateEffector(&l->tank);
        c.addDynamicEffector(&l->force);

        const Eigen::Vector3d gravity(g[0], g[1], g[2]);
        SpicePlanetStateMsgPayload where{};
        for (int i = 0; i < 3; ++i) {
            where.PositionVector[i] = gravity.normalized()(i) * PLANET_DISTANCE_M;
            where.J20002Pfix[i][i] = 1.0;
        }
        l->planetState.write(&where, 2, 0);
        l->planet->planetName = "flat";
        l->planet->mu = gravity.norm() * PLANET_DISTANCE_M * PLANET_DISTANCE_M;
        l->planet->radEquator = 1.0;
        l->planet->planetBodyInMsg.subscribeTo(&l->planetState);
        c.gravField.gravBodies = {l->planet};

        l->setFlow(0, 0);
        for (SysModel* m : {static_cast<SysModel*>(&l->force), static_cast<SysModel*>(&l->tank),
                            static_cast<SysModel*>(&c)}) { m->SelfInit(); }
        l->force.Reset(0); l->tank.Reset(0); c.Reset(0);
        l->force.UpdateState(0); l->tank.UpdateState(0); c.UpdateState(0);
        return l;
    } catch (...) { return nullptr; }
}

// Holds `force` (N) and `flow` (kg/s) until `until_ns`. Returns 0 on success.
int lander_step(void* self, const double force[3], double flow, uint64_t until_ns, double out[7]) {
    try {
        auto* l = static_cast<Lander*>(self);
        l->force.extForce_N = Eigen::Vector3d(force[0], force[1], force[2]);
        l->setFlow(flow, until_ns);
        l->force.UpdateState(until_ns);
        l->tank.UpdateState(until_ns);
        l->craft.UpdateState(until_ns);
        l->read(out);
        return 0;
    } catch (...) { return 1; }
}

void lander_free(void* self) { delete static_cast<Lander*>(self); }
}
