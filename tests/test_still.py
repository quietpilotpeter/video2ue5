"""Small synthetic still-life tests, independent of the photographed example."""

import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import ConvexHull

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from caustics import bake
from still_fit import outline_errors, project


class StillFit(unittest.TestCase):
    def test_partly_hidden_rim(self):
        a = np.linspace(0, 2 * np.pi, 80, endpoint=False)
        rim = np.column_stack((2 * np.cos(a), np.sin(a), 8 + np.sin(a)))
        frame = (800, 600)
        xy = project(rim, frame, 520, 0.18)
        observed = [xy[:, 0].min(), xy[:, 1].min(), xy[:, 0].max(), None]

        def error(params):
            p = project(rim, frame, *params)
            return np.r_[p[4] - xy[4], outline_errors(p, observed)]

        fit = least_squares(error, [440, 0])
        np.testing.assert_allclose(fit.x, [520, 0.18], atol=1.0e-6)
        np.testing.assert_allclose(project(rim[[30]], frame, *fit.x), xy[[30]], atol=1.0e-6)

    def test_limits_and_coordinates(self):
        xy = project([[0, 1, 2], [1, 0, 2]], (100, 80), 40)
        np.testing.assert_allclose(xy, [[50, 20], [70, 40]])
        limits = [[49, None, 72, np.nan], [None, 22, None, 39]]
        np.testing.assert_array_equal(outline_errors([xy, xy], limits), [1, -2, -2, 1])
        self.assertEqual(outline_errors(xy, [None] * 4).size, 0)
        with self.assertRaises(ValueError):
            outline_errors(xy, [20, None, 10, None])
        with self.assertRaises(ValueError):
            project([[0, 0, 0]], (100, 80), 40)


@unittest.skipUnless(find_spec("embreex"), "Install requirements-bake.txt for light transport")
class Glass(unittest.TestCase):
    def test_sphere_scale_and_tint(self):
        normals = np.random.default_rng(8).normal(size=(500, 3))
        normals /= np.linalg.norm(normals, axis=1, keepdims=True)
        vertices = normals * 0.45 + [0.24, -0.18, 0.6]
        triangles = ConvexHull(vertices).simplices
        tint = np.array([1, 0.6, 0.1])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "glass.npz"

            def trace(scale, sun):
                np.savez(
                    path,
                    sun=sun,
                    bead_v=vertices * scale,
                    bead_n=normals,
                    bead_t=triangles,
                    bead_p=np.zeros(len(triangles), bool),
                )
                return bake(
                    path,
                    {"bead": tint ** (1 / scale)},
                    span=2 * scale,
                    resolution=96,
                    spread=0.02,
                    batches=1,
                )

            light = trace(1, [0, 0, 1])
            self.assertTrue(np.isfinite(light).all())
            y, x = np.unravel_index(light[..., 0].argmax(), light.shape[:2])
            np.testing.assert_allclose([x, y], [59, 39], atol=3)
            self.assertTrue((np.diff(light.sum(axis=(0, 1))) < 0).all())
            larger = trace(100, [0, 0, 1])
            np.testing.assert_allclose(larger.mean((0, 1)), light.mean((0, 1)), rtol=0.01)
            shifted = trace(1, [0.5, 0, 1])
            self.assertLess(shifted[..., 0].argmax() % 96, x - 5)
            with self.assertRaises(ValueError):
                trace(1, [0, 0, -1])
            with self.assertRaises(ValueError):
                bake(path, {"bead": tint}, span=0)
