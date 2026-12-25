"""Small reproducible checks for output inspection, camera movement and material controls."""
from importlib.util import find_spec
from pathlib import Path
import sys
import tempfile
import unittest

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from camera_shutter import Shutter
from scan_luma import region_stats, tail_percentages
from scan_blocks import boxes, scan, images
from import_bundle import validate_lights, reflection_footprints


def camera(x=0., f=480.):
    return [[x, 0., 0.], np.eye(3).tolist(), f]


class CameraTests(unittest.TestCase):
    def test_no_motion_or_disabled(self):
        image = np.arange(64 * 48 * 3, dtype=np.uint8).reshape(48, 64, 3)
        for motion, span in (([camera()], .5), ([camera(), camera(4.)], .5),
                             ([camera(), camera(f=850)], 0)):
            shot = Shutter(motion, 64, 48, grid=32, shutter=span)
            np.testing.assert_array_equal(shot.process(image, 0), image)
        with self.assertRaises(ValueError):
            shot.process(image.astype('f'), 0)
        with self.assertRaises(IndexError):
            shot.vectors(-1)

    def test_cut_and_cap(self):
        motion = [camera(), camera(), camera(f=960), camera(f=960)]
        shot = Shutter(motion, 80, 60, grid=40, shutter=1, limit=.05)
        cut = Shutter(motion, 80, 60, grid=40, shutter=1, cuts=[2])
        for i in range(4):
            self.assertEqual(np.max(np.abs(cut.vectors(i))), 0.)
        v = shot.vectors(1)
        self.assertAlmostEqual(float(np.linalg.norm(v,axis=-1).max()), 4., places=4)
        self.assertLess(v[10, 0, 0], 0.)
        self.assertGreater(v[10, -1, 0], 0.)
        src = np.zeros((60, 80, 3), np.uint8)
        src[:, 70] = 255
        dst = shot.process(src, 1)
        self.assertTrue(np.any(dst[:, 71]))
        self.assertEqual(src[:, 71].max(), 0)
        self.assertEqual(dst.shape, src.shape)

    def test_reject_malformed(self):
        for kw in (dict(grid=8),dict(cuts=[0]),dict(cuts=[1]),dict(limit=.6),dict(shutter=1.1)):
            with self.assertRaises(ValueError):
                Shutter([camera()], 80, 60, **kw)
        with self.assertRaises(ValueError):
            Shutter([camera(f=0.)], 80, 60)

    @unittest.skipUnless(find_spec('embreex'), 'Install requirements-bake.txt for depth tests')
    def test_depth_and_translation(self):
        wall = np.array([[[-8., -8., 2.], [8., -8., 2.], [0., 8., 2.]]], dtype='f')
        shot = Shutter([camera(), camera(.2)], 96, 72, wall, grid=32, shutter=.5)
        # 48 px focal length * .2 m shift / 2 m distance * half exposure.
        for i in [0, 1]:
            np.testing.assert_allclose(shot.vectors(i)[12, 16], [-2.4, 0.], atol=.001)
        with self.assertRaises(ValueError):
            Shutter([camera()], 80, 60, wall[0])


class InspectionTests(unittest.TestCase):
    def test_tail_levels_before_rounding(self):
        for a, limited in (([24, 25, 226, 227], True), ([10, 11, 244, 245], False)):
            y = np.array([a], dtype=np.uint8)
            self.assertEqual(tail_percentages(y,limited), (25., 25.))
            box = region_stats(y, limited, (0,0,2,1))
            self.assertEqual(box['near_black_pct'],50.)
            self.assertEqual(box['near_white_pct'],0.)

    def test_candidates_and_intervals(self):
        base = np.full((64, 80), 155, np.uint8)
        base[0:8, 0:40] = 0
        hit = base.copy()
        hit[21:37, 43:59] = 4
        self.assertEqual(boxes(hit), [[43,21,16,16]])
        self.assertEqual(boxes(hit, minimum=17), [])
        found = scan([base, hit, hit, base, hit], expected=5)
        self.assertEqual(found['groups'], [dict(start=1,end=2),dict(start=4,end=4)])
        self.assertEqual(found['size'], [80,64])
        for sequence in ([], [base], [base, hit[:50]]):
            with self.assertRaises(ValueError):
                scan(sequence, expected=2)

    def test_sequence_gap(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            for i in (0, 2):
                self.assertTrue(cv2.imwrite(str(folder / f'{i:04d}.png'),np.full((32,32,3),255,np.uint8)))
            with self.assertRaises(ValueError):
                scan(images(folder))

    def test_blur_in_capture_pixels(self):
        cfg = dict(planes=[dict(material='clear'),dict(material='tile',width=800,soften=[.01,.03])])
        expected = [dict(material='tile',size=[800,450],diameter=[16.,27.])]
        for w,h in ((1280,720),(3840,2160)):
            self.assertEqual(reflection_footprints(cfg,dict(width=w,height=h)),expected)

    def test_light_parameters(self):
        def check(**light):
            validate_lights(light, dict(motion=[camera()]), {'a':{'label':'glass'}})
        lamp = dict(name='fill', type='point', power=1, p=[0,0,0])
        plane = dict(material='glass', p=[0,0,0], normal=[1,0,0])
        check(lights=[dict(lamp,dynamic=0.,dynamic_shadow=True)],bloom=0.,
              planes=[dict(plane,soften=[0.,.03],tint=[.8,1.,1.],omit_parts=['inner'])],
              paint={'wall':dict(response=1.1)})
        for bad in (dict(bloom=-1),dict(paint={'p':{'response':0}}),
                    dict(lights=[dict(lamp,dynamic=-1)]),dict(lights=[dict(lamp,dynamic_shadow='no')])):
            with self.assertRaises(ValueError):
                check(**bad)
        for bad in (dict(tint=[1.,1.]),dict(soften=[0.,.3]),dict(gain=-1),
                    dict(omit_parts=['a','a']),dict(opacity=1.1)):
            with self.assertRaises(ValueError):
                check(planes=[dict(plane,**bad)])


if __name__ == '__main__':
    unittest.main()
