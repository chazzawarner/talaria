"""The quick sums for one vector, against NumPy's and SciPy's for many."""

import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from talaria_lab.turning import cross, matrix, turned_from

RNG = np.random.default_rng(1)
QUATERNIONS = Rotation.random(50, rng=RNG).as_quat(scalar_first=True)


def test_cross():
    for a, b in RNG.normal(size=(50, 2, 3)):
        np.testing.assert_array_equal(cross(a, b), np.cross(a, b))
        np.testing.assert_array_equal(cross(a.tolist(), b), np.cross(a, b))


def test_matrix():
    for q in QUATERNIONS:
        expected = Rotation.from_quat(q, scalar_first=True).as_matrix()
        np.testing.assert_allclose(matrix(q), expected, atol=1e-14)
        np.testing.assert_allclose(matrix(-3 * q), expected, atol=1e-14)


@pytest.mark.parametrize("angle", [None, 0, 1e-14, 1e-7, 3.14159])
def test_turned_from(angle):
    for one, other in zip(QUATERNIONS, QUATERNIONS[::-1], strict=True):
        a, b = (Rotation.from_quat(q, scalar_first=True) for q in (one, other))
        if angle is not None:
            b = a * Rotation.from_rotvec(angle * np.array([0.6, 0, -0.8]))
        expected = (a.inv() * b).as_rotvec()
        q = b.as_quat(scalar_first=True)
        for sign in (1, -1):  # the same turn, written the other way
            np.testing.assert_allclose(turned_from(one, sign * q), expected, atol=1e-12)
