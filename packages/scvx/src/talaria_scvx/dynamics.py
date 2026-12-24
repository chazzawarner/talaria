"""The rigid lander's equations of motion, their derivatives, and how both carry across a step.

A state is mass, position, velocity, quaternion (scalar first, body to world) and turn rate (body
axes): 14 numbers. A control is thrust in body axes. Everything takes stacks of them.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]

NX, NU = 14, 3
MASS, POSITION, VELOCITY = 0, slice(1, 4), slice(4, 7)
QUATERNION, RATE = slice(7, 11), slice(11, 14)


def _cross_matrix(a: Array) -> Array:
    m = np.zeros((*a.shape[:-1], 3, 3))
    m[..., 0, 1], m[..., 0, 2], m[..., 1, 2] = -a[..., 2], a[..., 1], -a[..., 0]
    m[..., 1, 0], m[..., 2, 0], m[..., 2, 1] = a[..., 2], -a[..., 1], a[..., 0]
    return m


def _dot(a: Array, b: Array) -> Array:
    return np.asarray(np.sum(a * b, axis=-1, keepdims=True))


@dataclass(frozen=True)
class Dynamics:
    gravity: Array
    inertia: Array  # about the body's axes
    engine: Array  # from the centre of mass
    flow: float  # mass per unit thrust and time

    def rate(self, x: Array, u: Array) -> Array:
        m, q, w = x[..., [MASS]], x[..., QUATERNION], x[..., RATE]
        s, a = q[..., [0]], q[..., 1:]
        turned = u + 2 * np.cross(a, s * u + np.cross(a, u))
        spin = np.cross(self.engine, u) - np.cross(w, self.inertia * w)
        return np.concatenate(
            [
                -self.flow * np.linalg.norm(u, axis=-1, keepdims=True),
                x[..., VELOCITY],
                turned / m + self.gravity,
                -_dot(a, w) / 2,
                (s * w + np.cross(a, w)) / 2,
                spin / self.inertia,
            ],
            axis=-1,
        )

    def derivatives(self, x: Array, u: Array) -> tuple[Array, Array]:
        """Of `rate`, by state and by control."""
        m, q, w = x[..., [MASS]], x[..., QUATERNION], x[..., RATE]
        s, a = q[..., [0]], q[..., 1:]
        eye = np.eye(3)
        by_x = np.zeros((*x.shape[:-1], NX, NX))
        by_u = np.zeros((*x.shape[:-1], NX, NU))
        ax, ux = _cross_matrix(a), _cross_matrix(u)
        rotation = eye + 2 * (s[..., None] * ax + ax @ ax)

        size = np.linalg.norm(u, axis=-1, keepdims=True)
        by_u[..., MASS, :] = -self.flow * u / np.maximum(size, 1e-12)
        by_x[..., POSITION, VELOCITY] = eye
        by_x[..., VELOCITY, MASS] = -(rotation @ u[..., None])[..., 0] / m**2
        by_x[..., VELOCITY, 7] = 2 * np.cross(a, u) / m
        by_x[..., VELOCITY, 8:11] = (
            2
            * (
                -s[..., None] * ux
                + _dot(a, u)[..., None] * eye
                + a[..., :, None] * u[..., None, :]
                - 2 * u[..., :, None] * a[..., None, :]
            )
            / m[..., None]
        )
        by_u[..., VELOCITY, :] = rotation / m[..., None]
        by_x[..., 7, 8:11] = -w / 2
        by_x[..., 7, RATE] = -a / 2
        by_x[..., 8:11, 7] = w / 2
        by_x[..., 8:11, 8:11] = -_cross_matrix(w) / 2
        by_x[..., 8:11, RATE] = (s[..., None] * eye + ax) / 2
        momentum = _cross_matrix(self.inertia * w) - _cross_matrix(w) * self.inertia
        by_x[..., RATE, RATE] = momentum / self.inertia[:, None]
        by_u[..., RATE, :] = _cross_matrix(self.engine) / self.inertia[:, None]
        return by_x, by_u

    def linearise(
        self, x: Array, u0: Array, u1: Array, total: float, fraction: float, substeps: int
    ) -> tuple[Array, Array]:
        """The end of a step lasting `fraction` of the `total` flight, and its derivatives.

        The columns of the derivative are the starting state, u0, u1 and the total time.
        """

        def rate(x: Array, s: Array, at: float) -> tuple[Array, Array]:
            u = u0 + (u1 - u0) * at
            f = self.rate(x, u)
            by_x, by_u = self.derivatives(x, u)
            ds = total * by_x @ s
            ds[..., NX : NX + NU] += total * (1 - at) * by_u
            ds[..., NX + NU : NX + 2 * NU] += total * at * by_u
            ds[..., -1] += f
            return total * f, ds

        s = np.zeros((*x.shape[:-1], NX, NX + 2 * NU + 1))
        s[..., :NX] = np.eye(NX)
        h = fraction / substeps
        for i in range(substeps):
            at = [(i + f) / substeps for f in (0, 0.5, 1)]
            k1, l1 = rate(x, s, at[0])
            k2, l2 = rate(x + h / 2 * k1, s + h / 2 * l1, at[1])
            k3, l3 = rate(x + h / 2 * k2, s + h / 2 * l2, at[1])
            k4, l4 = rate(x + h * k3, s + h * l3, at[2])
            x = x + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
            s = s + h / 6 * (l1 + 2 * l2 + 2 * l3 + l4)
        return x, s
