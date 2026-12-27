// Ropes that are paid out and cut, as a Basilisk model. The scene asks for it at every stage of every step.
//
// MuJoCo's tendon says how long a rope is, how fast that changes and which way it pulls. Its spring can go slack.
// Its damper cannot: it pushes on a slack rope, and drags on one that is being paid out. So the pull is worked
// out here, and the tendon's spring is set to give it:
//   pull = max(0, (stiffness (length - paid) + damping (rate of length - rate of paying out)) / paid)
// Stiffness is that of a metre of rope, so a short rope is stiff and a long one gives. The rope weighs nothing,
// lies straight between its ends and touches nothing.
#pragma once
#include "simulation/mujocoDynamics/_GeneralModuleFiles/MJScene.h"

#include <algorithm>
#include <string>
#include <vector>

struct Ropes : SysModel {
    struct Rope {
        std::string tendon;
        double stiffness, damping, paid;  // paid: how much was out when the latest paying out began
        double by = 0;                    // how much more: faster, then at an even rate, then slower to a stop
        uint64_t from = 0;
        double over = 0, gathering = 0, slowing = 0;  // seconds in all, and of them the first and the last
        bool cut = false;
        double length = 0, out = 0, pull = 0;  // as the scene last saw it

        // How much is out, and how fast more follows.
        std::pair<double, double> at(uint64_t now) const {
            const double t = now > from ? static_cast<double>(now - from) * 1e-9 : 0;
            if (by == 0) return {paid, 0};
            if (t >= over) return {paid + by, 0};
            const double rate = by / (over - (gathering + slowing) / 2), late = t - (over - slowing);
            if (t < gathering) return {paid + rate * t * t / (2 * gathering), rate * t / gathering};
            const double even = paid + rate * (t - gathering / 2);
            if (late <= 0) return {even, rate};
            return {even - rate * late * late / (2 * slowing), rate * (1 - late / slowing)};
        }
    };
    MJScene* scene = nullptr;
    std::vector<Rope> ropes;

    void Reset(uint64_t) override {}
    // Runs once the scene knows where everything is, and before it adds up the forces.
    void UpdateState(uint64_t now) override {
        mjModel* m = scene->getMujocoModel();
        mjData* d = scene->getMujocoData();
        for (auto& r : ropes) {
            const int id = mj_name2id(m, mjOBJ_TENDON, r.tendon.c_str());
            const auto [out, rate] = r.at(now);
            const double k = r.stiffness / out, stretch = d->ten_length[id] - out;
            r.length = d->ten_length[id];
            r.out = out;
            r.pull = r.cut || stretch <= 0 ? 0 : std::max(0.0, k * stretch + r.damping / out * (d->ten_velocity[id] - rate));
            m->tendon_stiffness[id] = k;
            m->tendon_damping[id] = 0;
            m->tendon_lengthspring[2 * id] = 0;
            m->tendon_lengthspring[2 * id + 1] = r.length - r.pull / k;
        }
        mj_passive(m, d);  // springs again, now that they are right
    }
};
