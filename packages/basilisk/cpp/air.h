// The push of still or steadily moving air on a long round body with plates hinged to it, as a Basilisk
// model. The scene asks for it at every stage of every step, so it follows the motion within a step.
//
// Body: Jorgensen's method for slender bodies at any angle of attack (NASA TR R-474, equations 2.3 to 2.6),
// slice by slice along the site's z axis, so that it also damps turning. Along the axis it adds the drag of
// a flow straight at the nose or straight at the tail. Plates: a force square to each, in proportion to the
// speed times its part square to the plate. Low speed only: nothing here depends on Mach number.
#pragma once
#include "architecture/_GeneralModuleFiles/sys_model.h"
#include "architecture/messaging/messaging.h"
#include "architecture/msgPayloadDefC/ForceAtSiteMsgPayload.h"
#include "architecture/msgPayloadDefC/SCStatesMsgPayload.h"
#include "architecture/msgPayloadDefC/TorqueAtSiteMsgPayload.h"
#include "architecture/utilities/avsEigenMRP.h"

#include <Eigen/Dense>
#include <algorithm>
#include <cmath>
#include <vector>

struct Air : SysModel {
    // Station along z, area seen from the side times its crossflow drag, and growth of the cross-section.
    struct Slice { double z, drag_area, growth; };
    // At angle zero: hinge, then from it to the middle of the area, and the plate's normal. Turning is
    // right-handed about `axis`.
    struct Plate { Eigen::Vector3d hinge, axis, arm, normal; double drag_area, angle = 0; };

    double density = 0, scale_height = 1;  // at the world's z = 0
    Eigen::Vector3d wind = Eigen::Vector3d::Zero();
    double nose_drag_area = 0, tail_drag_area = 0;  // flow along the axis, from ahead and from behind
    std::vector<Slice> slices;
    std::vector<Plate> plates;

    ReadFunctor<SCStatesMsgPayload> site;
    Message<ForceAtSiteMsgPayload> force;
    Message<TorqueAtSiteMsgPayload> torque;

    void Reset(uint64_t) override {}
    void UpdateState(uint64_t now) override {
        using V = Eigen::Vector3d;
        const auto at = site();
        const Eigen::MRPd sigma(Eigen::Map<const V>(at.sigma_BN));
        const Eigen::Matrix3d to_site = sigma.toRotationMatrix().transpose();
        const V v = to_site * (Eigen::Map<const V>(at.v_BN_N) - wind);
        const V w = Eigen::Map<const V>(at.omega_BN_B);
        const double half = 0.5 * density * std::exp(-at.r_BN_N[2] / scale_height);

        V f = V::Zero(), q = V::Zero();
        const auto add = [&](const V& where, const V& push) { f += push; q += where.cross(push); };
        add(V::Zero(), V(0, 0, -half * std::abs(v.z()) * v.z() * (v.z() > 0 ? nose_drag_area : tail_drag_area)));
        for (const auto& s : slices) {
            const V where(0, 0, s.z), u = v + w.cross(where);
            const V across(u.x(), u.y(), 0);
            const double speed = u.norm(), side = across.norm();
            if (side < 1e-9) continue;
            const double cosine = u.z() / speed;
            // sin(2a) cos(a/2), which is lift from the nose; past 90 degrees the flow has parted from it.
            const double lift = cosine > 0 ? 2 * (side / speed) * cosine * std::sqrt((1 + cosine) / 2) : 0;
            add(where, -half * (s.growth * speed * speed * lift + s.drag_area * side * side) / side * across);
        }
        for (const auto& p : plates) {
            const Eigen::AngleAxisd turn(p.angle, p.axis);
            const V where = p.hinge + turn * p.arm, normal = turn * p.normal, u = v + w.cross(where);
            add(where, -half * p.drag_area * u.norm() * u.dot(normal) * normal);
        }
        ForceAtSiteMsgPayload out_f{};
        TorqueAtSiteMsgPayload out_q{};
        for (int i = 0; i < 3; ++i) { out_f.force_S[i] = f[i]; out_q.torque_S[i] = q[i]; }
        force.write(&out_f, moduleID, now);
        torque.write(&out_q, moduleID, now);
        last_force = f;
        last_torque = q;
    }
    Eigen::Vector3d last_force = Eigen::Vector3d::Zero(), last_torque = Eigen::Vector3d::Zero();
};
