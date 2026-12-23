// C interface over Basilisk's MuJoCo scene. No exception crosses it.
#include "simulation/mujocoDynamics/_GeneralModuleFiles/MJScene.h"

#include <cstdio>
#include <memory>

extern "C" {
void* scene_new(const char* xml, double gravity_z) {
    try {
        auto s = std::make_unique<MJScene>(xml);
        s->extraEoMCall = true;  // leave MuJoCo's contacts matching the final state
        s->SelfInit();
        // Basilisk zeroes the gravity written in the XML and expects a gravity model instead. Uniform
        // gravity is what this scene needs, so set it on the compiled model. Reset recompiles, which
        // would lose it, and so would any later change to the scene.
        s->Reset(0);
        s->getMujocoModel()->opt.gravity[2] = gravity_z;
        s->UpdateState(0);
        return s.release();
    } catch (const std::exception& e) { std::fprintf(stderr, "scene_new: %s\n", e.what()); return nullptr; }
    catch (...) { return nullptr; }
}

// Writes position (3), quaternion (4), velocity (3), angular rate (3), then total normal contact force.
int scene_step(void* self, uint64_t until_ns, double out[14]) {
    try {
        auto* s = static_cast<MJScene*>(self);
        s->UpdateState(until_ns);
        const Eigen::VectorXd q = s->assembleFullQpos(), v = s->assembleFullQvel();
        if (q.size() != 7 || v.size() != 6) return 2;
        for (int i = 0; i < 7; ++i) out[i] = q(i);
        for (int i = 0; i < 6; ++i) out[7 + i] = v(i);
        out[13] = 0;
        mjData* d = s->getMujocoData();
        for (int i = 0; i < d->ncon; ++i) {
            mjtNum f[6];
            mj_contactForce(s->getMujocoModel(), d, i, f);
            out[13] += f[0];
        }
        return 0;
    } catch (const std::exception& e) { std::fprintf(stderr, "scene_step: %s\n", e.what()); return 1; }
    catch (...) { return 1; }
}

void scene_free(void* self) { delete static_cast<MJScene*>(self); }
}
