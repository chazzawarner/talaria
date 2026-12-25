// C interface over Basilisk's MuJoCo scene: bodies that touch, joints and latches.
// No exception crosses it. The caller must not overlap creating and freeing (see craft.cpp).
#include "air.h"
#include "plumbing.h"
#include "ropes.h"
#include "simulation/mujocoDynamics/NBodyGravity/NBodyGravity.h"
#include "simulation/mujocoDynamics/_GeneralModuleFiles/MJScene.h"
#include "simulation/dynamics/_GeneralModuleFiles/gravityEffector.h"
#include "simulation/dynamics/_GeneralModuleFiles/pointMassGravityModel.h"

#include <cstdio>
#include <map>
#include <memory>
#include <vector>

namespace {
struct Thruster {
    Message<ForceAtSiteMsgPayload> force;
    Message<TorqueAtSiteMsgPayload> torque;
};

// A falling origin pulls on nothing. Basilisk calls it a central body, and takes the planet's pull on
// it away from the pull on everything else.
struct Weightless : GravityModel {
    std::optional<std::string> initializeParameters() override { return {}; }
    std::optional<std::string> initializeParameters(const GravBodyData&) override { return {}; }
    Eigen::Vector3d computeField(const Eigen::Vector3d&) const override { return Eigen::Vector3d::Zero(); }
    double computePotentialEnergy(const Eigen::Vector3d&) const override { return 0; }
};

struct Motor {
    Message<SingleActuatorMsgPayload> effort;
};

struct Orbit {
    Message<SpicePlanetStateMsgPayload> planet, origin;
    NBodyGravity gravity;
};

// Whenever a mass changes, MuJoCo works out its constants again, and with them how each weld holds: as the
// bodies were drawn, not as they were when it closed. This puts that right before the welds are used.
struct Grips : SysModel {
    MJScene* scene = nullptr;
    std::map<int, std::vector<mjtNum>> held;
    void Reset(uint64_t) override {}
    void UpdateState(uint64_t) override {
        for (const auto& [id, data] : held)
            mju_copy(scene->getMujocoModel()->eq_data + mjNEQDATA * id, data.data(), mjNEQDATA);
    }
};

struct Scene {
    std::vector<std::unique_ptr<Thruster>> thrusters;  // the scene reads these messages
    std::vector<std::unique_ptr<Motor>> motors;
    std::unique_ptr<Orbit> orbit;                      // and these, when it falls round a planet
    std::unique_ptr<Air> air;
    std::map<std::string, Message<SCMassPropsMsgPayload>> flows;
    Tanks tanks;
    Pipes pipes;
    Ropes ropes;
    Grips grips;
    std::unique_ptr<MJScene> basilisk;
    double gravity[3];
    bool stale = true;  // MuJoCo's data does not match Basilisk's states yet
    uint64_t now = 0;

    mjModel* model() { return basilisk->getMujocoModel(); }
    mjData* data() { return basilisk->getMujocoData(); }
    // Basilisk zeroes MuJoCo's gravity whenever it compiles the model, without saying so.
    void restoreGravity() { for (int i = 0; i < 3; ++i) model()->opt.gravity[i] = gravity[i]; }
    void refresh() {
        if (!stale) return;
        restoreGravity();
        // Ropes are paid out by the clock. Scenes without them are read as if at time zero, as they always were:
        // in orbit that takes the planet from where it was long ago, which moves loads by under 1 part in 10,000.
        basilisk->equationsOfMotion(ropes.scene ? static_cast<double>(now) * 1e-9 : 0, 0);
        stale = false;
    }
};

template <typename F>
int guarded(void* self, const char* what, F&& body) {
    try {
        return body(*static_cast<Scene*>(self));
    } catch (const std::exception& e) {
        std::fprintf(stderr, "Basilisk scene, %s: %s\n", what, e.what());
        return 1;
    } catch (...) { return 1; }
}
}  // namespace

extern "C" {
// `sites` are where a force and torque can be applied, in each site's own axes. With `mu` above zero the
// origin is falling round a planet of that strength, and scene_planet says where the planet is. `joints` are
// those with a motor on them.
void* scene_new(const char* xml, const double gravity[3], double mu, const char* const* sites, size_t count,
                const char* const* joints, size_t motors) {
    try {
        auto s = std::make_unique<Scene>();
        s->basilisk = std::make_unique<MJScene>(xml);
        s->basilisk->extraEoMCall = true;  // leave MuJoCo's contacts matching the final state
        for (size_t i = 0; i < count; ++i) {
            auto& t = *s->thrusters.emplace_back(std::make_unique<Thruster>());
            auto& a = s->basilisk->addForceTorqueActuator("thruster_" + std::to_string(i), std::string(sites[i]));
            a.forceInMsg.subscribeTo(&t.force);
            a.torqueInMsg.subscribeTo(&t.torque);
            ForceAtSiteMsgPayload f{};
            TorqueAtSiteMsgPayload q{};
            t.force.write(&f, 1, 0);
            t.torque.write(&q, 1, 0);
        }
        for (size_t i = 0; i < motors; ++i) {
            auto& motor = *s->motors.emplace_back(std::make_unique<Motor>());
            auto& a = s->basilisk->addJointSingleActuator("motor_" + std::to_string(i), std::string(joints[i]));
            a.actuatorInMsg.subscribeTo(&motor.effort);
            SingleActuatorMsgPayload none{};
            motor.effort.write(&none, 1, 0);
        }
        if (mu > 0) {
            auto& o = *(s->orbit = std::make_unique<Orbit>());
            o.gravity.ModelTag = "orbit";
            auto point = std::make_shared<PointMassGravityModel>();
            point->muBody = mu;
            o.gravity.addGravitySource("planet", point, false).stateInMsg.subscribeTo(&o.planet);
            o.gravity.addGravitySource("origin", std::make_shared<Weightless>(), true).stateInMsg.subscribeTo(&o.origin);
            std::vector<std::string> bodies;
            const mjModel* m = s->model();
            for (int i = 1; i < m->nbody; ++i) {
                const char* name = mj_id2name(m, mjOBJ_BODY, i);
                if (!name || !*name) throw std::invalid_argument("every body in orbit needs a name");
                bodies.emplace_back(name);
            }
            for (const auto& name : bodies) o.gravity.addGravityTarget(name, s->basilisk->getBody(name));
            s->basilisk->AddModelToDynamicsTask(&o.gravity);
            SpicePlanetStateMsgPayload where{};
            o.origin.write(&where, 2, 0);
            where.PositionVector[2] = -1e7;  // anywhere: scene_planet speaks before anything moves
            o.planet.write(&where, 2, 0);
        }
        if (s->model()->neq > 0) {
            s->grips.ModelTag = "grips";
            s->grips.scene = s->basilisk.get();
            s->basilisk->AddModelToDynamicsTask(&s->grips, MJScene::FWD_KINEMATICS_PRIORITY + 1);
        }
        s->basilisk->SelfInit();
        s->basilisk->Reset(0);
        if (s->orbit) s->orbit->gravity.Reset(0);
        for (int i = 0; i < 3; ++i) s->gravity[i] = gravity[i];
        return s.release();
    } catch (const std::exception& e) {
        std::fprintf(stderr, "Basilisk scene: %s\n", e.what());
        return nullptr;
    } catch (...) { return nullptr; }
}

// Linear velocity in world axes, turn rate in the body's. Before the first step only.
int scene_set_velocity(void* self, const char* body, const double v[3], const double w[3]) {
    return guarded(self, "set velocity", [&](Scene& s) {
        auto& b = s.basilisk->getBody(body);
        b.setVelocity(Eigen::Vector3d(v[0], v[1], v[2]));
        b.setAttitudeRate(Eigen::Vector3d(w[0], w[1], w[2]));
        s.stale = true;
        return 0;
    });
}

// Air round the body that holds `site`, which must be a place at rest in that body. `air` is density at the
// world's z = 0, scale height, wind (3), and the drag areas for flow at the nose and at the tail. Each slice
// is 3 numbers and each plate 13, in the order Air declares them. Before the first step only.
int scene_air(void* self, const char* site, const double air[7], const double* slices, size_t n_slices,
              const double* plates, size_t n_plates) {
    return guarded(self, "air", [&](Scene& s) {
        if (s.air) return 1;
        const auto three = [](const double* x) { return Eigen::Vector3d(x[0], x[1], x[2]); };
        auto a = std::make_unique<Air>();
        a->ModelTag = "air";
        a->density = air[0];
        a->scale_height = air[1];
        a->wind = three(air + 2);
        a->nose_drag_area = air[5];
        a->tail_drag_area = air[6];
        for (size_t i = 0; i < n_slices; ++i, slices += 3) a->slices.push_back({slices[0], slices[1], slices[2]});
        for (size_t i = 0; i < n_plates; ++i, plates += 13)
            a->plates.push_back({three(plates), three(plates + 3), three(plates + 6), three(plates + 9), plates[12]});
        a->site.subscribeTo(&s.basilisk->getSite(site).stateOutMsg);
        ForceAtSiteMsgPayload f{};
        TorqueAtSiteMsgPayload q{};
        a->force.write(&f, 1, 0);
        a->torque.write(&q, 1, 0);
        auto& push = s.basilisk->addForceTorqueActuator("air", std::string(site));
        push.forceInMsg.subscribeTo(&a->force);
        push.torqueInMsg.subscribeTo(&a->torque);
        s.basilisk->AddModelToDynamicsTask(a.get());
        s.air = std::move(a);
        s.stale = true;
        return 0;
    });
}

// Turns a plate about its hinge.
int scene_plate(void* self, size_t plate, double angle) {
    return guarded(self, "plate", [&](Scene& s) {
        if (!s.air || plate >= s.air->plates.size()) return 1;
        s.air->plates[plate].angle = angle;
        s.stale = true;
        return 0;
    });
}

// The air's force and torque at its site as things stand, in the site's axes.
int scene_air_load(void* self, double out[6]) {
    return guarded(self, "air load", [&](Scene& s) {
        if (!s.air) return 1;
        s.refresh();
        for (int i = 0; i < 3; ++i) { out[i] = s.air->last_force[i]; out[3 + i] = s.air->last_torque[i]; }
        return 0;
    });
}

// How fast a body loses mass, until the next call. Its shape does not change: inertia falls in step with mass.
int scene_burn(void* self, const char* name, double flow, uint64_t now) {
    return guarded(self, "burn", [&](Scene& s) {
        auto& body = s.basilisk->getBody(name);
        auto& message = s.flows[name];
        SCMassPropsMsgPayload rate{};
        rate.massSC = -flow;
        message.write(&rate, 1, now);
        s.pipes.burns[name] = flow;
        if (!body.derivativeMassPropertiesInMsg.isLinked()) body.derivativeMassPropertiesInMsg.subscribeTo(&message);
        return 0;
    });
}

// Makes a body the liquid in a tank. `joint` slides it along the tank, and reads the height of its middle on the
// same scale as `bottom` and `top`. See plumbing.h.
int scene_tank(void* self, const char* body, const char* joint, double kg_per_m, double bottom, double top) {
    return guarded(self, "tank", [&](Scene& s) {
        const mjModel* m = s.model();
        const int b = mj_name2id(m, mjOBJ_BODY, body), j = mj_name2id(m, mjOBJ_JOINT, joint);
        if (b < 0 || j < 0) return 2;
        if (m->jnt_bodyid[j] != b || m->jnt_type[j] != mjJNT_SLIDE || !m->jnt_limited[j])
            throw std::invalid_argument("a tank needs a sliding joint of its own body, with limits");
        if (!s.tanks.scene) {
            s.tanks.ModelTag = "tanks";
            s.tanks.scene = s.basilisk.get();
            s.basilisk->AddModelToDynamicsTask(&s.tanks, MJScene::FWD_KINEMATICS_PRIORITY + 1);
        }
        s.tanks.tanks.push_back({body, joint, kg_per_m, bottom, top});
        s.stale = true;
        return 0;
    });
}

// A pipe from one body to another through sites, in order. Its number is how many there were before it.
int scene_pipe(void* self, const char* from, const char* to, const char* const* through, size_t count) {
    return guarded(self, "pipe", [&](Scene& s) {
        const mjModel* m = s.model();
        for (const char* name : {from, to}) if (mj_name2id(m, mjOBJ_BODY, name) < 0) return 2;
        for (size_t i = 0; i < count; ++i) if (mj_name2id(m, mjOBJ_SITE, through[i]) < 0) return 2;
        if (!s.pipes.scene) {
            s.pipes.ModelTag = "pipes";
            s.pipes.scene = s.basilisk.get();
            s.pipes.flows = &s.flows;
            s.basilisk->AddModelToDynamicsTask(&s.pipes);
        }
        auto p = std::make_unique<Pipes::Pipe>();
        p->from = from;
        p->to = to;
        p->through.assign(through, through + count);
        ForceAtSiteMsgPayload f{};
        TorqueAtSiteMsgPayload q{};
        p->force.write(&f, 1, 0);
        p->torque.write(&q, 1, 0);
        auto& push = s.basilisk->addForceTorqueActuator("pipe_" + std::to_string(s.pipes.pipes.size()), p->through.front());
        push.forceInMsg.subscribeTo(&p->force);
        push.torqueInMsg.subscribeTo(&p->torque);
        for (const auto& name : {p->from, p->to}) {
            auto& message = s.flows[name];
            SCMassPropsMsgPayload none{};
            message.write(&none, 1, 0);
            auto& in = s.basilisk->getBody(name).derivativeMassPropertiesInMsg;
            if (!in.isLinked()) in.subscribeTo(&message);
        }
        s.pipes.pipes.push_back(std::move(p));
        s.stale = true;
        return 0;
    });
}

// Brings a pipe's flow evenly to `flow` between now and `until`.
int scene_pump(void* self, size_t pipe, double flow, uint64_t now, uint64_t until) {
    return guarded(self, "pump", [&](Scene& s) {
        auto& p = *s.pipes.pipes.at(pipe);
        p.target = flow;
        p.until = until;
        if (until <= now) p.flow = flow;
        return 0;
    });
}

// Makes one of the model's tendons a rope, of which `paid` metres are out. See ropes.h. Its number is how many
// there were before it.
int scene_rope(void* self, const char* tendon, double stiffness, double damping, double paid) {
    return guarded(self, "rope", [&](Scene& s) {
        if (mj_name2id(s.model(), mjOBJ_TENDON, tendon) < 0) return 2;
        if (!s.ropes.scene) {
            s.ropes.ModelTag = "ropes";
            s.ropes.scene = s.basilisk.get();
            s.basilisk->AddModelToDynamicsTask(&s.ropes);
        }
        s.ropes.ropes.push_back({tendon, stiffness, damping, paid});
        s.stale = true;
        return 0;
    });
}

// Pays out `by` more over so many seconds, gathering speed evenly in the first of them and losing it in the last.
int scene_pay_out(void* self, size_t rope, double by, double over, double gathering, double slowing, uint64_t now) {
    return guarded(self, "pay out", [&](Scene& s) {
        auto& r = s.ropes.ropes.at(rope);
        r.paid = r.at(now).first;
        r.by = by;
        r.from = now;
        r.over = over;
        r.gathering = gathering;
        r.slowing = slowing;
        s.stale = true;
        return 0;
    });
}

int scene_cut(void* self, size_t rope) {
    return guarded(self, "cut", [&](Scene& s) {
        s.ropes.ropes.at(rope).cut = true;
        s.stale = true;
        return 0;
    });
}

// The distance between a rope's ends, how much of it is out, and how hard it pulls.
int scene_rope_state(void* self, size_t rope, double out[3]) {
    return guarded(self, "rope state", [&](Scene& s) {
        s.refresh();
        const auto& r = s.ropes.ropes.at(rope);
        out[0] = r.length;
        out[1] = r.out;
        out[2] = r.pull;
        return 0;
    });
}

int scene_mass(void* self, const char* name, double* out) {
    return guarded(self, "mass", [&](Scene& s) {
        const int id = mj_name2id(s.model(), mjOBJ_BODY, name);
        if (id < 0) return 2;
        *out = s.basilisk->getBody(name).getMass();
        return 0;
    });
}

int scene_push(void* self, size_t thruster, const double force[3], const double torque[3], uint64_t now) {
    return guarded(self, "push", [&](Scene& s) {
        auto& t = *s.thrusters.at(thruster);
        ForceAtSiteMsgPayload f{};
        TorqueAtSiteMsgPayload q{};
        for (int i = 0; i < 3; ++i) { f.force_S[i] = force[i]; q.torque_S[i] = torque[i]; }
        t.force.write(&f, 1, now);
        t.torque.write(&q, 1, now);
        return 0;
    });
}

// A motor's force along a sliding joint, or torque about a hinge. It pushes back on what holds the joint.
int scene_drive(void* self, size_t motor, double effort, uint64_t now) {
    return guarded(self, "drive", [&](Scene& s) {
        SingleActuatorMsgPayload e{};
        e.input = effort;
        s.motors.at(motor)->effort.write(&e, 1, now);
        return 0;
    });
}

// Where the planet is, and how it moves, as seen from the falling origin.
int scene_planet(void* self, const double r[3], const double v[3], uint64_t now) {
    return guarded(self, "planet", [&](Scene& s) {
        if (!s.orbit) return 1;
        SpicePlanetStateMsgPayload where{};
        s.orbit->origin.write(&where, 2, now);
        for (int i = 0; i < 3; ++i) { where.PositionVector[i] = r[i]; where.VelocityVector[i] = v[i]; }
        s.orbit->planet.write(&where, 2, now);
        s.stale = true;
        return 0;
    });
}

// Closing holds the two bodies as they are now, joined at the origin of the first.
int scene_latch(void* self, const char* name, int closed) {
    return guarded(self, "latch", [&](Scene& s) {
        auto& latch = s.basilisk->getEquality(name);
        s.refresh();
        mjModel* m = s.model();
        mjData* d = s.data();
        const int id = mj_name2id(m, mjOBJ_EQUALITY, name);
        if (id < 0 || m->eq_type[id] != mjEQ_WELD) return 2;
        if (closed) {
            const int a = m->eq_obj1id[id], b = m->eq_obj2id[id];
            mjtNum* data = m->eq_data + mjNEQDATA * id;
            mjtNum gap[3], back[4];
            mju_sub3(gap, d->xpos + 3 * a, d->xpos + 3 * b);
            mju_mulMatTVec3(data, d->xmat + 9 * b, gap);  // the joint, in the second body
            mju_zero3(data + 3);                          // and in the first
            mju_negQuat(back, d->xquat + 4 * a);
            mju_mulQuat(data + 6, back, d->xquat + 4 * b);
            s.grips.held[id].assign(data, data + mjNEQDATA);
        }
        latch.setActive(closed != 0);
        return 0;
    });
}

int scene_step(void* self, uint64_t now_ns, uint64_t until_ns) {
    return guarded(self, "step", [&](Scene& s) {
        s.restoreGravity();
        s.pipes.begin(now_ns);
        s.basilisk->UpdateState(until_ns);
        s.pipes.end(until_ns);
        s.now = until_ns;
        s.stale = false;
        return 0;
    });
}

// Position, quaternion (scalar first, body to world), velocity in world axes, turn rate in body axes.
int scene_body(void* self, const char* name, double out[13]) {
    return guarded(self, "body", [&](Scene& s) {
        s.refresh();
        mjModel* m = s.model();
        mjData* d = s.data();
        const int id = mj_name2id(m, mjOBJ_BODY, name);
        if (id < 0) return 2;
        mjtNum v[6];
        mj_objectVelocity(m, d, mjOBJ_XBODY, id, v, 0);  // BODY would mean its centre of mass
        // Its own "local" option would use the axes of inertia, not the body frame.
        mjtNum rate[3];
        mju_mulMatTVec3(rate, d->xmat + 9 * id, v);
        for (int i = 0; i < 3; ++i) { out[i] = d->xpos[3 * id + i]; out[7 + i] = v[3 + i]; out[10 + i] = rate[i]; }
        for (int i = 0; i < 4; ++i) out[3 + i] = d->xquat[4 * id + i];
        return 0;
    });
}

int scene_joint(void* self, const char* name, double* out) {
    return guarded(self, "joint", [&](Scene& s) {
        s.refresh();
        const int id = mj_name2id(s.model(), mjOBJ_JOINT, name);
        if (id < 0) return 2;
        *out = s.data()->qpos[s.model()->jnt_qposadr[id]];
        return 0;
    });
}

// Mass, centre of mass (3), momentum (3), angular momentum about the world origin (3), kinetic
// energy, potential energy (gravity and springs), contacts, total contact force on the upper of each
// pair (3), sum of normal forces, total force of closed latches on the first body of each (3).
int scene_totals(void* self, double out[20]) {
    return guarded(self, "totals", [&](Scene& s) {
        s.refresh();
        mjModel* m = s.model();
        mjData* d = s.data();
        mj_subtreeVel(m, d);
        mj_energyPos(m, d);
        mj_energyVel(m, d);
        const double mass = m->body_subtreemass[0];
        const mjtNum *c = d->subtree_com, *v = d->subtree_linvel;
        mjtNum p[3], orbital[3];
        mju_scl3(p, v, mass);
        mju_cross(orbital, c, p);
        out[0] = mass;
        for (int i = 0; i < 3; ++i) {
            out[1 + i] = c[i];
            out[4 + i] = p[i];
            out[7 + i] = d->subtree_angmom[i] + orbital[i];
            out[13 + i] = 0;
            out[17 + i] = 0;
        }
        out[10] = d->energy[1];
        out[11] = d->energy[0];
        out[12] = d->ncon;
        out[16] = 0;
        for (int i = 0; i < d->ncon; ++i) {
            mjtNum f[6], world[3];
            mj_contactForce(m, d, i, f);
            mju_mulMatTVec3(world, d->contact[i].frame, f);
            for (int k = 0; k < 3; ++k) out[13 + k] += world[k];
            out[16] += f[0];
        }
        // A weld has six rows: its first three are the force, in world axes.
        for (int row = 0; row < d->nefc; ++row) {
            const int id = d->efc_id[row];
            if (d->efc_type[row] != mjCNSTR_EQUALITY || m->eq_type[id] != mjEQ_WELD) continue;
            for (int k = 0; k < 3; ++k) out[17 + k] += d->efc_force[row + k];
            row += 5;
        }
        return 0;
    });
}

// What one body feels where another touches it: the force in world axes (3), and the sum of the forces that press
// the two together. Bodies that either carries are not counted. MuJoCo orders the two shapes of a contact by kind,
// so which of them is `on` has to be looked up each time.
int scene_touch(void* self, const char* on, const char* from, double out[4]) {
    return guarded(self, "touch", [&](Scene& s) {
        s.refresh();
        const mjModel* m = s.model();
        const mjData* d = s.data();
        const int a = mj_name2id(m, mjOBJ_BODY, on), b = mj_name2id(m, mjOBJ_BODY, from);
        if (a < 0 || b < 0) return 2;
        for (int k = 0; k < 4; ++k) out[k] = 0;
        for (int i = 0; i < d->ncon; ++i) {
            const int first = m->geom_bodyid[d->contact[i].geom[0]], second = m->geom_bodyid[d->contact[i].geom[1]];
            if (!((first == a && second == b) || (first == b && second == a))) continue;
            mjtNum f[6], world[3];
            mj_contactForce(m, d, i, f);
            mju_mulMatTVec3(world, d->contact[i].frame, f);  // on the second
            for (int k = 0; k < 3; ++k) out[k] += second == a ? world[k] : -world[k];
            out[3] += f[0];
        }
        return 0;
    });
}

void scene_free(void* self) { delete static_cast<Scene*>(self); }
}
