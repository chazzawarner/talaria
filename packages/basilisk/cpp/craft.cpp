// C interface over Basilisk's spacecraft, tank and gravity. No exception crosses it.
// Creating and freeing touch Basilisk's global counters, so the caller must not overlap them.
#include "simulation/dynamics/FuelTank/fuelTank.h"
#include "simulation/dynamics/extForceTorque/extForceTorque.h"
#include "simulation/dynamics/spacecraft/spacecraft.h"

namespace {
// Basilisk has no uniform gravity, so it comes from a planet. At this distance the lander's own
// position is lost to rounding when the two are subtracted, which makes gravity exactly uniform.
constexpr double PLANET_DISTANCE_M = 1e30;

struct Craft {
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
    void read(double out[13]) {
        auto& states = craft.dynManager;
        const Eigen::MatrixXd r = states.getStateObject(craft.hub.nameOfHubPosition)->getState();
        const Eigen::MatrixXd v = states.getStateObject(craft.hub.nameOfHubVelocity)->getState();
        for (int i = 0; i < 3; ++i) { out[i] = r(i, 0); out[3 + i] = v(i, 0); }
        out[6] = dryMass + states.getStateObject("propellant")->getState()(0, 0);
        const Eigen::MatrixXd s = states.getStateObject(craft.hub.nameOfHubSigma)->getState();
        const Eigen::MatrixXd w = states.getStateObject(craft.hub.nameOfHubOmega)->getState();
        for (int i = 0; i < 3; ++i) { out[7 + i] = s(i, 0); out[10 + i] = w(i, 0); }
    }
};
}  // namespace

extern "C" {
// Attitude is Basilisk's modified Rodrigues parameters. Inertia is symmetric, and constant: the
// tank is a point at the centre of mass. `mu` of zero means uniform gravity `g`; otherwise a planet of that
// strength sits at the origin and `g` is ignored.
void* craft_new(double dry, double propellant, const double inertia[9], const double r[3], const double v[3],
                const double sigma[3], const double omega[3], const double g[3], double mu) {
    try {
        auto owner = std::make_unique<Craft>();
        auto* l = owner.get();
        l->dryMass = dry;
        auto& c = l->craft;
        c.hub.mHub = dry;
        c.hub.r_BcB_B.setZero();
        c.hub.IHubPntBc_B = Eigen::Map<const Eigen::Matrix3d>(inertia);
        c.hub.r_CN_NInit = Eigen::Vector3d(r[0], r[1], r[2]);
        c.hub.v_CN_NInit = Eigen::Vector3d(v[0], v[1], v[2]);
        c.hub.sigma_BNInit = Eigen::Vector3d(sigma[0], sigma[1], sigma[2]);
        c.hub.omega_BN_BInit = Eigen::Vector3d(omega[0], omega[1], omega[2]);

        l->model->propMassInit = propellant;
        l->model->r_TcT_TInit.setZero();
        l->model->radiusTankInit = 0.0;
        l->tank.setTankModel(l->model);
        l->tank.setR_TB_B(Eigen::Vector3d::Zero());
        l->tank.setNameOfMassState("propellant");
        l->tank.fuelLeakRateInMsg.subscribeTo(&l->flow);
        c.addStateEffector(&l->tank);
        c.addDynamicEffector(&l->force);

        const Eigen::Vector3d gravity(g[0], g[1], g[2]);
        SpicePlanetStateMsgPayload where{};
        for (int i = 0; i < 3; ++i) {
            where.PositionVector[i] = mu > 0 ? 0.0 : gravity.normalized()(i) * PLANET_DISTANCE_M;
            where.J20002Pfix[i][i] = 1.0;
        }
        l->planetState.write(&where, 2, 0);
        l->planet->planetName = "planet";
        l->planet->mu = mu > 0 ? mu : gravity.norm() * PLANET_DISTANCE_M * PLANET_DISTANCE_M;
        l->planet->radEquator = 1.0;
        l->planet->planetBodyInMsg.subscribeTo(&l->planetState);
        c.gravField.gravBodies = {l->planet};

        l->setFlow(0, 0);
        for (SysModel* m : {static_cast<SysModel*>(&l->force), static_cast<SysModel*>(&l->tank),
                            static_cast<SysModel*>(&c)}) { m->SelfInit(); }
        l->force.Reset(0); l->tank.Reset(0); c.Reset(0);
        l->force.UpdateState(0); l->tank.UpdateState(0); c.UpdateState(0);
        return owner.release();
    } catch (...) { return nullptr; }
}

// Holds a force along the inertial axes, a force and torque along the body's, and a flow (kg/s) until
// `until_ns`. Returns 0 on success.
int craft_step(void* self, const double force_n[3], const double force_b[3], const double torque_b[3],
               double flow, uint64_t until_ns, double out[13]) {
    try {
        auto* l = static_cast<Craft*>(self);
        l->force.extForce_N = Eigen::Vector3d(force_n[0], force_n[1], force_n[2]);
        l->force.extForce_B = Eigen::Vector3d(force_b[0], force_b[1], force_b[2]);
        l->force.extTorquePntB_B = Eigen::Vector3d(torque_b[0], torque_b[1], torque_b[2]);
        l->setFlow(flow, until_ns);
        l->force.UpdateState(until_ns);
        l->tank.UpdateState(until_ns);
        l->craft.UpdateState(until_ns);
        l->read(out);
        return 0;
    } catch (...) { return 1; }
}

void craft_free(void* self) { delete static_cast<Craft*>(self); }
}
