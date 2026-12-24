"""Cross products and rotations of one vector at a time, for loops that run thousands of times.

NumPy's `cross` and SciPy's `Rotation` are made for many at once. On one they take ten times longer
than the sums do. Use those anywhere that is not in such a loop. Quaternions are scalar first, from
body to world.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

Vector = NDArray[np.float64]


def cross(a: Vector | Sequence[float], b: Vector | Sequence[float]) -> Vector:
    ax, ay, az = a.tolist() if isinstance(a, np.ndarray) else a
    bx, by, bz = b.tolist() if isinstance(b, np.ndarray) else b
    return np.array([ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx])


def matrix(quaternion: Vector | Sequence[float]) -> Vector:
    """Takes body axes to world axes: its columns are the body's axes."""
    w, x, y, z = quaternion.tolist() if isinstance(quaternion, np.ndarray) else quaternion
    s = 2 / (w * w + x * x + y * y + z * z)
    xx, yy, zz = s * x * x, s * y * y, s * z * z
    xy, xz, yz, wx, wy, wz = s * x * y, s * x * z, s * y * z, s * w * x, s * w * y, s * w * z
    return np.array(
        [
            [1 - yy - zz, xy - wz, xz + wy],
            [xy + wz, 1 - xx - zz, yz - wx],
            [xz - wy, yz + wx, 1 - xx - yy],
        ]
    )


def turned_from(one: Vector, other: Vector) -> Vector:
    """How `other` is turned from `one`, as a rotation vector in the axes of `one`, in radians."""
    a, b, c, d = one.tolist()
    w, x, y, z = other.tolist()
    # The product of the first's inverse with the second.
    r = a * w + b * x + c * y + d * z
    i = a * x - b * w - c * z + d * y
    j = a * y + b * z - c * w - d * x
    k = a * z - b * y + c * x - d * w
    if r < 0:
        r, i, j, k = -r, -i, -j, -k
    size = math.sqrt(i * i + j * j + k * k)
    scale = 2 * math.atan2(size, r) / size if size > 1e-12 else 2.0
    return np.array([scale * i, scale * j, scale * k])
