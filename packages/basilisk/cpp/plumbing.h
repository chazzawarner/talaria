// Liquid in tanks, and liquid moving between tanks through pipes, as Basilisk models. The scene asks for
// both at every stage of every step.
//
// Basilisk lets a body's mass change and nothing more. That is right for propellant that leaves with the
// speed of its tank. It is not enough for two things that matter when one craft fills another.
//
// A tank's contents have a depth, so their middle moves as they drain. The liquid is a body on a joint that
// slides along the tank, free between the ends; `Tanks` moves the joint's stops so that it rests where a flat
// layer of its present mass would.
//
// Mass taken from one body and given to another is somewhere else at once. The real liquid crosses the gap,
// so it carries momentum while it flows, and pushes on the pipe as it starts, stops and turns. `Pipes` works
// out that push from the sums below, with r and v those of the points a pipe passes through and w its flow:
//   momentum in the pipe           w (r_last - r_first)
//   angular momentum in the pipe   w sum(r_i x r_i+1)
// Both must come out of the bodies, and so must the difference between what a kilogram had in the first body
// and has in the last. The liquid in the pipe itself is taken to weigh nothing.
#pragma once
#include "simulation/mujocoDynamics/_GeneralModuleFiles/MJScene.h"
#include "architecture/messaging/messaging.h"
#include "architecture/msgPayloadDefC/ForceAtSiteMsgPayload.h"
#include "architecture/msgPayloadDefC/SCMassPropsMsgPayload.h"
#include "architecture/msgPayloadDefC/TorqueAtSiteMsgPayload.h"

#include <map>
#include <memory>
#include <string>
#include <vector>

struct Tanks : SysModel {
    struct Tank { std::string body, joint; double kg_per_m, bottom, top; };
    MJScene* scene = nullptr;
    std::vector<Tank> tanks;

    void Reset(uint64_t) override {}
    // Runs before the scene works out where its joints are against their stops.
    void UpdateState(uint64_t) override {
        mjModel* m = scene->getMujocoModel();
        for (const auto& t : tanks) {
            const double half = scene->getBody(t.body).getMass() / t.kg_per_m / 2;
            mjtNum* range = m->jnt_range + 2 * mj_name2id(m, mjOBJ_JOINT, t.joint.c_str());
            range[0] = t.bottom + half;
            range[1] = t.top - half;
        }
    }
};

struct Pipes : SysModel {
    struct Pipe {
        std::string from, to;
        std::vector<std::string> through;  // sites; the first carries the push
        double flow = 0, slope = 0, target = 0;
        uint64_t began = 0, until = 0;     // of the step being taken, and of the change in flow
        Message<ForceAtSiteMsgPayload> force;
        Message<TorqueAtSiteMsgPayload> torque;
        double at(uint64_t now) const { return flow + slope * (static_cast<double>(now) - static_cast<double>(began)) * 1e-9; }
    };
    MJScene* scene = nullptr;
    std::vector<std::unique_ptr<Pipe>> pipes;
    std::map<std::string, double> burns;
    std::map<std::string, Message<SCMassPropsMsgPayload>>* flows = nullptr;

    void Reset(uint64_t) override {}
    // Flow changes evenly within a step, so that each step sees one slope from end to end.
    void begin(uint64_t now) {
        for (auto& p : pipes) {
            p->began = now;
            p->slope = now < p->until ? (p->target - p->flow) / (static_cast<double>(p->until - now) * 1e-9) : 0;
        }
    }
    void end(uint64_t now) {
        for (auto& p : pipes) {
            p->flow = now >= p->until ? p->target : p->at(now);
            p->began = now;
        }
    }
    void UpdateState(uint64_t now) override {
        using V = Eigen::Vector3d;
        using M = Eigen::Matrix<double, 3, 3, Eigen::RowMajor>;
        const mjModel* m = scene->getMujocoModel();
        const mjData* d = scene->getMujocoData();
        std::map<std::string, double> rates;
        for (const auto& [name, burn] : burns) rates[name] -= burn;
        for (auto& p : pipes) {
            const double w = p->at(now);
            rates[p->from] -= w;
            rates[p->to] += w;
            const int site = mj_name2id(m, mjOBJ_SITE, p->through.front().c_str());
            const V here = Eigen::Map<const V>(d->site_xpos + 3 * site);
            std::vector<V> r, v;
            const auto pass = [&](int kind, int id, const mjtNum* at) {
                mjtNum moving[6];
                mj_objectVelocity(m, d, kind, id, moving, 0);
                r.push_back(Eigen::Map<const V>(at) - here);
                v.push_back(Eigen::Map<const V>(moving + 3));
            };
            // What a kilogram of a body has for turning about its own middle.
            const auto own = [&](int id) -> V {
                mjtNum moving[6];
                mj_objectVelocity(m, d, mjOBJ_BODY, id, moving, 0);
                const Eigen::Map<const M> axes(d->ximat + 9 * id);
                const V each = Eigen::Map<const V>(m->body_inertia + 3 * id) / m->body_mass[id];
                return axes * each.cwiseProduct(axes.transpose() * Eigen::Map<const V>(moving));
            };
            const int a = mj_name2id(m, mjOBJ_BODY, p->from.c_str()), b = mj_name2id(m, mjOBJ_BODY, p->to.c_str());
            pass(mjOBJ_BODY, a, d->xipos + 3 * a);
            for (const auto& name : p->through) {
                const int id = mj_name2id(m, mjOBJ_SITE, name.c_str());
                pass(mjOBJ_SITE, id, d->site_xpos + 3 * id);
            }
            pass(mjOBJ_BODY, b, d->xipos + 3 * b);
            V swept = V::Zero(), sweeping = V::Zero();
            for (size_t i = 0; i + 1 < r.size(); ++i) {
                swept += r[i].cross(r[i + 1]);
                sweeping += v[i].cross(r[i + 1]) + r[i].cross(v[i + 1]);
            }
            const V f = -2 * w * (v.back() - v.front()) - p->slope * (r.back() - r.front());
            const V q = -w * (r.back().cross(v.back()) - r.front().cross(v.front()) + own(b) - own(a) + sweeping)
                        - p->slope * swept;
            const Eigen::Map<const M> axes(d->site_xmat + 9 * site);
            const V f_s = axes.transpose() * f, q_s = axes.transpose() * q;
            ForceAtSiteMsgPayload out_f{};
            TorqueAtSiteMsgPayload out_q{};
            for (int i = 0; i < 3; ++i) { out_f.force_S[i] = f_s[i]; out_q.torque_S[i] = q_s[i]; }
            p->force.write(&out_f, moduleID, now);
            p->torque.write(&out_q, moduleID, now);
        }
        for (const auto& [name, rate] : rates) {
            SCMassPropsMsgPayload out{};
            out.massSC = rate;
            (*flows)[name].write(&out, moduleID, now);
        }
    }
};
