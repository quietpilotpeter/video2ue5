"""Analytic structure regressions. No videos, solved projects or editors."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'scripts'))
from examples.passage.run import fixture, run, inventory
from structure import audit, export, intersect
from structure_model import cylinder_hit
from survey_structure import level, planes, survey, triangulate


class SurveyTests(unittest.TestCase):
    def setUp(self):
        self.motion, self.basis, self.tracks, _ = fixture()

    def test_rotated_scaled_solve_and_reserve_leakage(self):
        Q = Rotation.from_euler('xyz', [33, -28, 77], degrees=True).as_matrix()
        source = [[(Q @ p*3.7+[3, 5, 9]).tolist(), (Q @ r).tolist(), f] for p, r, f in self.motion]
        for track in self.tracks:
            for i in self.basis['holdout']:
                track[i][1] = 80.
        aligned, data = survey(source, self.basis, self.tracks)
        np.testing.assert_allclose(aligned[1][0], self.motion[1][0], atol=2.e-4)
        self.assertEqual(data['accepted'], 503)
        self.assertCountEqual([r['kind'] for r in data['candidates']], ['vertical', 'vertical', 'horizontal'])
        p = intersect(dict(planes=[0, 1, 2]), data['candidates'])
        np.testing.assert_allclose(p, [-1.3, 5.3, 0], atol=2.e-4)

    def test_survey_rejects_degenerate_tracks_and_false_scale(self):
        self.basis['x_metres'] = 0
        with self.assertRaises(ValueError):
            level(self.motion, self.basis)
        self.basis['x_metres'] = 1
        self.basis['floor'] = self.basis['x']
        with self.assertRaises(ValueError):
            level(self.motion, self.basis)
        weak = [[i, 480, 270] for i in range(6)]
        pts, stats = triangulate(self.motion, [weak, self.tracks[0][:2]], self.basis)
        self.assertEqual(pts.shape, (0, 3))
        self.assertEqual((stats['short'], stats['weak']), (1, 1))
        self.assertEqual(planes(np.array([[k, 2, 1] for k in range(100)])), [])

    def test_intersections_and_parallel_planes(self):
        pair = [dict(id=0, normal=[1, 0, 0], d_m=-2), dict(id=1, normal=[0, 1, 0], d_m=3)]
        self.assertEqual(intersect(dict(planes=[0, 1], z=1), pair), [2, -3, 1])
        pair[1]['normal'] = [1, .000001, 0]
        with self.assertRaises(ValueError):
            intersect(dict(planes=[0, 1], z=0), pair)

    def test_curved_wall_reserves_and_weak_angles(self):
        from fit_arc import fit, silhouette
        target = np.array([.27, 4.2])
        basis = [[1., 0., 0.], [0., 0., 1.], [0., -1., 0.]]
        cam = [[[x, 0., 1.], basis, 640.] for x in (-1.4, -.6, -.3, .4, .6, 1.8)]
        for side in ('left', 'right'):
            marks = [[i, silhouette(p, target, .71, side, 250, (960, 540)), 250] for i, p in enumerate(cam)]
            marks[1][1] += 24.
            spec = dict(size=[960, 540], marks=marks, holdout=[1], side=side)
            result = fit(cam, spec)
            np.testing.assert_allclose(result['center_xy'], target, atol=.0001)
            self.assertAlmostEqual(result['radius'], .71, places=4)
            self.assertAlmostEqual(result['checks'][1]['dx_px'], -24., places=4)
            for m in marks:
                m[1] = 500.
            with self.assertRaises(ValueError):
                fit([cam[0]]*6, spec)

    def test_flow_correction_and_repeats(self):
        from densify import correct, interval
        simple = [[[-1, 0, 0], np.eye(3), 600], [[1, 0, 0], np.eye(3), 610]]
        xy = np.mgrid[125:821:80, 50:501:90].reshape(2, -1).T
        rays = np.c_[(xy-[480, 270])/605, np.ones(len(xy))]
        rot = Rotation.from_rotvec([.002, -.004, .001]).as_matrix()
        target = rays@rot
        uv = [480, 270]+605*target[:, :2]/target[:, 2:]
        uv[0] += 11.
        pose, metrics = correct(simple, .5, xy, uv, (960, 540), 960)
        np.testing.assert_allclose(pose[0], [0, 0, 0])
        np.testing.assert_allclose(pose[1], rot, atol=.00008)
        self.assertEqual(pose[2], 605)
        self.assertLess(metrics['median_residual_px'], .02)
        obs = {i: dict(enumerate(xy)) for i in [0, 3]}
        self.assertEqual(list(interval(0, 3, {}, obs, [0, 0, 1, 1])), [])
        with self.assertRaises(ValueError):
            list(interval(0, 3, {}, {0: {}, 3: {}}, [0, 1, 2, 3]))

    def test_one_vote_per_camera(self):
        from survey_structure import unique_observations, training
        raw = [[1, 7., 2.], [0, 2., 3.], [1, 8., 3.], [2, 5., 0.], [2, 9., 0.]]
        stats = {}
        self.assertEqual(list(unique_observations(raw, stats=stats)), [[0, 2., 3.], [1, 7.5, 2.5]])
        self.assertEqual(stats, dict(merged_views=1, ambiguous_views=1))
        with self.assertRaises(ValueError):
            training(raw, self.motion, self.basis)

    def test_sparse_view_contract(self):
        self.motion[1] = None
        with self.assertRaisesRegex(ValueError, 'unregistered'):
            level(self.motion, self.basis)


class BlockoutTests(unittest.TestCase):
    def setUp(self):
        self.motion, _, _, self.spec = fixture()

    def check(self):
        return audit(self.motion, self.spec)[1]

    def failed(self):
        return {c['kind'] for c in self.check()['checks'] if not c['ok']}

    def test_positive_and_reserved_click(self):
        scene, data = audit(self.motion, self.spec, evidence=inventory())
        self.assertEqual(data['status'], 'pass')
        self.assertEqual(data['checked_holdout'], [2, 5])
        self.assertEqual(len(scene['objects']), 11)
        self.assertNotEqual(scene['fovs'][0], scene['fovs'][-1])
        self.spec['anchors']['NearL']['vertical'][2][1] += 43
        changed = self.check()
        self.assertEqual(changed['anchors'], data['anchors'])
        self.assertEqual(changed['failed'], 1)
        self.assertEqual(changed['status'], 'fail')

    def test_width_and_common_shift(self):
        m = self.spec['spans'][0]['marks'][0]
        m[2] += 18
        m[3] += 18
        self.assertEqual(self.failed(), {'span'})
        m[3] -= 36
        self.assertEqual(self.failed(), {'span'})

    def test_disconnected_branches(self):
        self.spec['routes'][0]['edges'].pop()
        self.assertEqual(self.failed(), {'route'})
        self.spec['routes'][0]['edges'].append(['Tee', 'Supply'])
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            self.check()

    def test_portal_block_and_contact(self):
        self.spec['boxes'].append(dict(name='Crate', anchor='DoorL', size=[.5, .5, .7],
                                       offset=[1.3, 0, .35], yaw=35))
        self.assertIn('opening', self.failed())
        self.spec['anchors']['Floor']['xyz'][2] -= .1
        self.assertIn('contact', self.failed())

    def test_visibility_and_camera_inside_mesh(self):
        self.spec['visibility'][0]['views'][0][1] = 'clear'
        self.assertEqual(self.failed(), {'visibility'})
        self.spec['anchors']['Collision'] = dict(xyz=self.motion[1][0])
        self.spec['boxes'].append(dict(name='Inside', anchor='Collision', size=[.08]*3))
        self.assertIn('camera', self.failed())

    def test_opening_overlap(self):
        wall = self.spec['walls'][-1]
        wall['openings'].append(dict(name='Overlapping', along=[1, 2], z=[0, 1]))
        with self.assertRaisesRegex(ValueError, 'Overlapping'):
            self.check()

    def test_cylinder_sight_and_axis(self):
        a, b = np.array([0., 0., 0.]), np.array([0., 0., 1.])
        self.assertAlmostEqual(cylinder_hit(a-2*b, a+3*b, a, b, .1), .4)
        self.assertIsNone(cylinder_hit(a+[1, 0, 0], b+[1, 0, 0], a, b, .1))
        self.assertAlmostEqual(cylinder_hit(b*.5-[1, 0, 0], b*.5+[1, 0, 0], a, b, .1), .45)
        scene, r = audit(self.motion, self.spec)
        for obj, (start, end) in zip(scene['objects'][-3:], self.spec['routes'][0]['edges']):
            delta = np.subtract(r['anchors'][end], r['anchors'][start])
            axis = Rotation.from_euler('xyz', obj['rot'], degrees=True).apply([0, 0, obj['size'][2]])
            np.testing.assert_allclose(axis, delta, atol=1.e-6)

    def test_no_reserve_never_passes(self):
        self.spec['holdout'] = []
        self.assertEqual(self.check()['status'], 'review')
        self.spec['holdout'] = [2, 2]
        with self.assertRaises(ValueError):
            self.check()

    def test_offline_example_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'demo'
            self.assertEqual(run(out, 'en')['status'], 'pass')
            def load(f):
                return json.loads((out/f).read_text(encoding='utf8'))
            poses, spec, result = map(load, ['motion.json', 'structure.json', 'survey.json'])
            for lang in ('en', 'zh-CN'):
                target = out/lang
                export(poses, spec, target, lang, result)
                html = (target/'review.html').read_text(encoding='utf8')
                self.assertIn('const initialLanguage='+repr(lang), html)
                self.assertNotIn('/*DATA*/null', html)
                self.assertNotIn(tmp, html)
                with self.assertRaises(ValueError):
                    export(poses, spec, target)
            spec['holdout'] = [1]
            with self.assertRaisesRegex(ValueError, 'original survey'):
                audit(poses, spec, result)
            spec['holdout'] = [2, 5]
            poses[0][2] += 1
            with self.assertRaisesRegex(ValueError, 'original survey'):
                audit(poses, spec, result)
