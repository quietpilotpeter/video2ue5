"""Independent synthetic observations. No project data or editor required."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from check_alignment import check
from fit_vertical import fit
from import_bundle import validate_lights


class EdgeTest(unittest.TestCase):
    def setUp(self):
        self.poses, self.marks = [], []
        self.xy = [.45, 4.7]
        camera = np.array([[1., 0, 0], [0, 0, 1], [0, -1, 0]])
        for i, a in enumerate([.12, .21, -.1, -.16, -.09]):
            s, c = np.sin(a), np.cos(a)
            r = camera @ np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])
            p = np.array([i*.35-.64, i*.2, 1.6])
            f = 740.+12*i
            self.poses.append([p.tolist(), r.tolist(), f])
            ray = (np.array([*self.xy, .72+i*.3])-p) @ r
            x, y = np.array([358, 644])+ray[:2]*f*.75/ray[2]
            self.marks.append([i, float(x), float(y)])

    def solve(self, marks, **kw):
        return fit(self.poses, marks, (720, 1280), center=[358, 644], **kw)

    def test_roll_zoom_prior_and_heights(self):
        result = self.solve(self.marks, prior=[.61, 4.85])
        np.testing.assert_allclose(result['fitted']['xy'], self.xy, atol=1e-7)
        self.assertLess(result['fitted']['worst_px'], 1e-6)
        self.assertGreater(result['prior']['median_px'], 10)
        self.assertAlmostEqual(result['fitted']['views'][2]['z'], 1.32)
        self.assertFalse(result['warnings'])

    def test_outlier_is_reported(self):
        self.marks[2][1] += 50
        result = self.solve(self.marks)
        self.assertTrue(result['warnings'])
        self.assertGreater(result['fitted']['worst_px'], 45)
        self.assertLess(result['fitted']['median_px'], 2)

    def test_insufficient_or_bad_observations(self):
        a, b = self.marks[:2]
        for marks in [None, [], [None, a], [a, [1, True, 5]], [a], [a, a], [a, [1, -1, 90]], [a, [12, 0, 0]],
                      [a, [1, 33, float('nan')]], [a, [True, 33, 50]]]:
            with self.subTest(marks=marks), self.assertRaises(ValueError):
                self.solve(marks)
        self.assertTrue(self.solve([a, b])['warnings'])
        self.poses[1] = self.poses[0]
        with self.assertRaisesRegex(ValueError, 'parallax'):
            self.solve([a, b])
        self.poses[1] = None
        with self.assertRaises(ValueError):
            self.solve([a, b])

    def test_weak_baseline(self):
        r = [[1, 0, 0], [0, 0, 1], [0, -1, 0]]
        poses = [[[i*.001, 0, 0], r, 750] for i in range(3)]
        result = fit(poses, [[i, 480-.25*i, 270] for i in range(3)], [960, 540])
        self.assertTrue(any('Weak' in msg for msg in result['warnings']))


class AlignmentTest(unittest.TestCase):
    def setUp(self):
        self.data = dict(width=600, frames=60, fps=24, samples=[[25, 21, 18], [4, 100, 128, 210, 207]],
                         events=[dict(name='exit', reference=18, render=15)])

    def test_signed_offsets_and_limits(self):
        result = check(self.data, 28, 30, 2)
        self.assertEqual(result['samples'][0], dict(frame=4, near_px=28, far_px=-3, relative_px=31))
        self.assertEqual(result['events'][0]['delta_seconds'], -.125)
        self.assertEqual(result['exceeded'], ['relative_px', 'event_frames'])
        self.assertEqual(check(self.data)['exceeded'], [])

    def test_missing_boundary_or_invalid(self):
        for bad in [dict(samples=[[1, 0, 1, 2]]), dict(fps=0), dict(events=[None]),
                    dict(samples=[[1, 9, 600]]), dict(samples=[[1, 2, 3], [1, 2, 4]]),
                    dict(samples=[[1, True, 1]]), dict(events=[dict(name='end', reference=60, render=1)]),
                    dict(events=self.data['events']*2), dict(samples=[], events=[])]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check({**self.data, **bad})
        with self.assertRaises(ValueError):
            check({**self.data, 'samples': [[0, 1, 1]]}, max_relative_px=0)
        with self.assertRaises(ValueError):
            check(self.data, max_error_px=float('nan'))

    def test_slope_and_offset(self):
        data = dict(width=240, height=120, frames=3, fps=24, segments=[
            ['seam', 2, 10, 110, 107, 7, 10, 110],
            ['seam', 0, 10, 110, 100, 90, 107, 97]])
        report = check(data, max_angle_deg=10, max_vertical_px=102)
        a, b = report['segments']
        self.assertEqual((a['y0_px'], a['y1_px'], a['delta_deg']), (7, 7, 0))
        self.assertFalse(a['opposite_slopes'])
        self.assertTrue(b['opposite_slopes'])
        self.assertAlmostEqual(b['delta_deg'], 90.)
        self.assertEqual(report['exceeded'], ['vertical_px', 'angle_deg'])
        self.assertEqual(check(data, max_angle_deg=90, max_vertical_px=103)['exceeded'], [])

    def test_segment_validation(self):
        row = ['beam', 0, 1, 41, 24, 23, 25, 26]
        for rows in (None, [None], [row, row], [row[:-1]], [[*row[:2], 41, 1, *row[4:]]],
                     [[*row[:3], 1, *row[4:]]], [[*row[:-1], True]], [[*row[:-1], 50]],
                     [[*row[:-1], float("nan")]], [['  ', *row[1:]]], [['a', 60, *row[2:]]]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                check(dict(**self.data, height=50, segments=rows))
        with self.assertRaises(ValueError):
            check(dict(**self.data, segments=[row]))
        with self.assertRaises(ValueError):
            check(self.data, max_angle_deg=3)
        self.assertNotIn("segments", check(self.data))

    def test_lighting_curves(self):
        camera = dict(motion=[None, None])
        validate_lights({}, camera, {})
        validate_lights(dict(white_temp_keys=[1500, 15000], lens_flare_intensity=0.), camera, {})
        for keys in [None, [], [5000], [2000, 4000, 5000], [1499, 6000], [6500, 15001],
                     [6500, True], [6500, '5800'], [6500, float('nan')]]:
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                validate_lights(dict(white_temp_keys=keys), camera, {})
        for value in [True, -1, 9, float('nan'), '2']:
            with self.assertRaises(ValueError):
                validate_lights(dict(lens_flare_intensity=value), camera, {})
